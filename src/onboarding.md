# Onboarding a customer environment

This page takes you from nothing to a customer's running environment, in the
order you do it as the operator.

It adds what only a customer needs to
[Creating an environment repository](environments.md#creating-an-environment-repository),
which has the mechanics. Run everything from the code checkout,
`~/src/mainbus`, and name the environment with `-e <env>` in every command
that changes something. The example environments are `acme-pre` and
`acme-prod`.

## Before you start

- **Choose the release.** Stage `prod` runs exactly `refs/tags/<release>` of a
  release whose file says `status: certified`. A `draft` release is for stages
  `lab` and `pre` only ([Releases and versions](releasing.md)).
- **Choose an alert receiver** that the installation can reach
  ([step 6](#6-alert-receiver)).
- **Rehearse on a non-production installation** on the same provider before
  the customer's `prod`, `mainbus rebuild` included.
- **Have the customer open the Hetzner account early,** at least a month before
  you need production-size servers ([step 2](#2-hetzner-projects)).

## 1. The repository and its names

Keep one private repository per customer, `mainbus-env-<name>`, with all of its
environments. Each environment's name matches `^[a-z][a-z0-9-]{0,11}$` and is
unique across every registered repository (`acme-pre`, `acme-prod`).

1. Copy `examples/environments/hcloud-sample` and
   `examples/clusters/hcloud-sample` from the code, under the environment's
   name.
2. Edit every value, and the rules in `.sops.yaml` that hold placeholders.
3. Run `git init`, with `origin` equal to `flux_sync.url`.
4. Register and check the repository:

   ```sh
   bin/mainbus repo add ~/src/mainbus-env-<name>
   bin/mainbus check --repo ~/src/mainbus-env-<name> --all
   ```

[Creating an environment repository](environments.md#creating-an-environment-repository)
describes each step in full.

Start with the customer's `pre`. Its `prod` is a second environment of the same
repository, added the same way.

## 2. Hetzner projects

The installation runs in the customer's own Hetzner account (bring your own
cloud). The customer opens a full account with its own payment method and pays
Hetzner directly. Hetzner raises a new account's limits only after a month and
a paid invoice.

**The customer:**

1. creates two projects per installation by hand in the Hetzner console, one
   for the cluster and one for the backups, and stays their owner. The owner is
   invoiced for everything in a project, whoever created it;
2. invites the operator's Hetzner account to both (Security, Members, Add
   Member) with the role Admin. Admin manages API tokens and S3 credentials;
   Member does not;
3. sets a cost alert on each project (Usage page), above the expected monthly
   cost.

**You** write the values into `environment.yml`:

| Key | Value |
|---|---|
| `hcloud.projects.cluster` | the cluster project's name |
| `hcloud.projects.backup` | the backup project's name |
| `hcloud.location` | the servers' location: `fsn1`, `nbg1` or `hel1` |
| `hcloud.backup_location` | a location in another country than the servers' |

[Hetzner Cloud](hcloud.md) has every key of the section. No two environments
share a project: `mainbus check --all` and the preflight of `mainbus up` refuse
it.

**On exit** the customer removes the operator's account from both projects and
deletes the tokens and S3 keys of steps 3 and 4. Nothing moves between
accounts.

## 3. Tokens

You create the Hetzner tokens in the customer's projects, as Admin. They are
encrypted only to your hardware keys, never to the environment's age key
([Store the tokens on hardware keys](hcloud.md#the-token-ceremony)).

1. Make one identity pair per customer repository, so that no key opens every
   customer: run `age-plugin-yubikey --generate` on each YubiKey, and write the
   stubs to `~/.config/mainbus/identities/mainbus-env-<name>.txt`. MainBus uses
   that file for the repository's environments when it exists
   (`bin/mainbus locate <env> --field identities`), and
   `~/.config/mainbus/operator-identities.txt` otherwise.
2. Write the recipients into the repository's `.sops.yaml` with
   `mainbus hcloud-operator-recipients -e <env>`, and commit it.
3. Install the pinned tools with `mainbus tools -e <env>`, which the next
   command needs. In each project, create the tokens (Security, API tokens), and store each
   one:

   ```sh
   ENV=<env>
   mainbus hcloud-token-set -e $ENV --project cluster                   # a Read and Write token
   mainbus hcloud-token-set -e $ENV --project backup                    # optional: no command uses it
   mainbus hcloud-token-set -e $ENV --project cluster --kind failover   # the servers' own
   ```

4. Commit `environments/<env>/secrets/hcloud.sops.yaml` in the environment
   repository.

## 4. The backup bucket

Every backup goes to one S3 compatible store, encrypted by the gateway
([Backups and restore](backups.md)). Name it in `environment.yml` with
`backup_store.endpoint`, `.bucket` and `.region`.

**Create the bucket by hand in the backup project;** MainBus does not create
it.

| Property | Value |
|---|---|
| Region | `hcloud.backup_location`, in the other country. `mainbus up` refuses a bucket in the servers' country |
| Name | `mainbus<env>` without hyphens, lowercase letters and digits only, because Hetzner's console refuses a hyphen ([The backup bucket](naming.md#the-backup-bucket)) |
| Object Lock | On for stages `pre` and `prod`, where the preflight refuses a bucket without it. Off for stage `lab` |
| Sharing | No endpoint and bucket shared with another environment |

`mainbus up` sets the default retention, Compliance 14 days, on `pre` and
`prod`. Every backup tier keeps at least those 14 days
([The backups section](environments.md#the-backups-section)).

**Store its key.** The key is typed in, never generated. Declare
`backup/backup-store.sops.yaml` in `typed_secrets.yml`, as the hcloud sample
does; `mainbus secrets-init` refuses an hcloud environment without it. Then
write the key that Object Storage issues ([The store](backups.md#the-store)):

```sh
mainbus secret-set -e <env> --file clusters/<env>/secrets/backup/backup-store.sops.yaml
```

### The logs bucket

Loki's bucket is `logs.bucket` in `environment.yml`, named `mainbus<env>logs`
([The logs bucket](naming.md#the-logs-bucket)). On Hetzner Cloud `mainbus up`
creates it in the **cluster** project, at the same endpoint, **without** Object
Lock ([Buckets](hcloud.md#the-buckets)).

Its key is the cluster project's, typed in. Declare
`monitoring/logs-store.sops.yaml` in `typed_secrets.yml` and write it
([platform/monitoring-logs](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-logs/README.md)):

```sh
mainbus secret-set -e <env> --file clusters/<env>/secrets/monitoring/logs-store.sops.yaml
```

The preflight refuses a logs key that sees the backup bucket, and a backup key
that sees the logs bucket.

## 5. Mail upstream

Every component's mail leaves through the Mail Relay to the environment's
upstream
([platform/mail-relay](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/mail-relay/README.md)).
Use the customer's own provider, or a transactional provider on the customer's
domain, never the operator's account.

1. Fill the `mail` section of `environment.yml`: `upstream.host`,
   `upstream.port`, `from`, `from_name`, `reply_to` and `sender_domain`.
2. Set `support.email`, the fallback support address the installation shows.
3. Store the login. The command has two hidden prompts, `RELAYHOST_USERNAME`
   and `RELAYHOST_PASSWORD`:

   ```sh
   mainbus secret-set -e <env> --file clusters/<env>/secrets/mail-relay/mail-relay-upstream.sops.yaml
   ```

4. Commit and push the encrypted file in the environment repository.

## 6. Alert receiver

The receiver must be reachable from the installation's network. A receiver on
your workstation is not reachable from Hetzner Cloud: use Discord, or a webhook
receiver you host on the internet. Without a receiver that answers, alerts stay
in the installation's Alertmanager and Grafana, and nobody is notified.

**Discord:** follow [Discord](alerts.md#discord).

**A webhook:**

1. Fill `alerting.webhook` in `environment.yml`: the receiver's `url`, its
   `port`, and every address it resolves to as `cidrs`. Alertmanager's egress
   allows only these.
2. Run `mainbus secrets-init -e <env>`, which generates the environment's bearer
   token (Secret `alertmanager-webhook`).
3. Run `mainbus credentials -e <env>`, which writes the token to the
   environment's `.secrets/alertmanager-webhook.token`, and give it to the
   receiver.

Every alert carries `mainbus_environment` and `mainbus_stage`, so one receiver
can serve several installations
([Customer environment](alerts.md#customer-environment)).

## 7. Maintenance window

Agree the window with the customer in writing, and set `maintenance.window`
(`day`, `start`, `hours`, `timezone`)
([The maintenance section](environments.md#the-maintenance-section)).

On stage `prod`, `mainbus maintain` and `mainbus rebuild` run only in the
window, or with `--reason '...'`, which the run's log keeps. Announce each
window to the customer yourself, with the notice period you agreed.

## 8. Stage prod

`stage: prod`, or no `stage`, is the customer's production. The preflight of
`mainbus up`, the `flux` role and `mainbus check` refuse to run it with:

- fewer than 2 Longhorn replicas on hcloud;
- the firewall off;
- `0.0.0.0/0` among the operator sources, unless `firewall.open_accepted: true`
  records it;
- retention below the floors: 7 days of metrics and logs, and the backups'
  minimums;
- a `code.ref` other than the exact tag of a certified release.

`mainbus down`, `mainbus purge` and `mainbus rebuild` always ask their typed
confirmation on `prod` and ignore `--force`. You type the environment's name,
then the code; the question names PRODUCTION and the domain.

Do not run `mainbus test-full`, `mainbus test-customer-network`, the
`etcd-restore` drill or load tests on `prod`. See
[Stage prod](environments.md#stage-prod).

## 9. Deploy keys

Each environment has two read-only deploy keys, generated by
`mainbus secrets-init -e <env>` ([Two sources](environments.md#two-sources)):

| Key | Reads | Secret |
|---|---|---|
| `flux-deploy-key` | the customer's repository | `flux-system` |
| `flux-code-key` | the code | `mainbus-code` |

Add both to their repositories:

```sh
ENV=<env>
SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)
gh repo deploy-key add "$SECRETS/flux-deploy-key.pub" -R <owner>/mainbus-env-<name> -t mainbus-$ENV-flux
gh repo deploy-key add "$SECRETS/flux-code-key.pub" -R <owner>/mainbus -t mainbus-$ENV-code
```

Only an admin of a repository can add a deploy key. `<owner>/mainbus` is the
repository `code.url` names: your own fork or mirror of
[hardstaq/mainbus](https://github.com/hardstaq/mainbus). MainBus reads the code
over SSH with a key, also when the code is public.

The preflight of `mainbus up` names a missing key with the command that adds
it.

## 10. The check's CI secret

The repository's `.github/workflows/check.yml` runs yamllint and `mainbus check`
on every push and pull request, with the code at each environment's `code.ref`.
It reads the code with the Actions secret `MAINBUS_CODE_KEY`, a read-only
deploy key of the code repository. Add it once per repository:

```sh
NAME=<name>
ssh-keygen -t ed25519 -N '' -f code-read
gh repo deploy-key add code-read.pub -R <owner>/mainbus -t mainbus-env-$NAME-ci
gh secret set MAINBUS_CODE_KEY -R <owner>/mainbus-env-$NAME < code-read
rm code-read code-read.pub
```

## 11. The first mainbus up

1. Run `mainbus secrets-init -e <env>` and back up the age key
   ([Keeping secrets off the cluster](operator-secrets.md)).
   Commit and push.
2. Bring the environment up. Each command takes `-e <env>` and asks for one
   hardware key PIN and touch
   ([First installation](hcloud.md#the-first-mainbus-up)):
   1. `mainbus reserve`;
   2. copy `vpn.endpoint` from the new `provider.yml`;
   3. `mainbus node-image`;
   4. push the environment repository;
   5. `mainbus up`.
3. Connect the workstation, one MainBus tunnel at a time:
   1. `mainbus trust-ca -e <env>`;
   2. `mainbus vpn-import -e <env>`;
   3. `mainbus vpn-up -e <env>`;
   4. `mainbus credentials -e <env>`.

## 12. The first administrator

Create the first administrator by hand
([First administrator, by hand](environments.md#first-administrator-by-hand)):

1. Sign in at `https://auth.<domain>` as `akadmin` in a private window.
2. Create the operator's own user, under one of the names in
   `operator.usernames`. Put it in `mainbus-admins`, and give it a passkey or
   TOTP.
3. Create an account for every other name in `operator.usernames`.

> **Warning:** Finish this before the customer's first administrator exists. A
> name in `operator.usernames` without an account can be taken by a user that a
> customer administrator made, who then counts as the operator.

The customer's people and namespaces come after:
[Customer manual](customer-manual.md).

## 13. Checking the installation

A finished `mainbus up` and a passing `mainbus smoke` do not show that a person
outside can use the installation. Run
[Verifying an installation](verify-installation.md) after steps 11 and 12. It
covers what depends on things outside MainBus: the VPN endpoint, the domain and
its DNS, the mail provider, the object storage, the certificates and the first
administrator, with a test user and a peer that is not the operator's.
