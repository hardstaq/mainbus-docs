# Verifying an installation

This checklist confirms that people outside can use a new installation: that
they reach it over the VPN, sign in, and receive its mail and alerts.

Work through it after the first `mainbus up` and the first administrator
([Onboarding a customer](onboarding.md)), and again after any change to the
domain, the mail upstream, a key or the VPN address. `mainbus up` ending
without an error says only that the playbooks finished, and `mainbus smoke`
that the cluster is healthy from the inside.

Each check gives the command or the click, what a pass looks like, and what a
failure usually means.

**Before you start:**

- Run every command from the code checkout. `<env>` is the environment and
  `<domain>` its `domain` (`mainbus locate <env> --field domain`).
- The `kubectl` commands need the kubeconfig: `eval "$(mainbus env -e
  <env>)"`.
- The platform's names are `auth`, `git`, `console` (the cluster UI),
  `grafana`, `pass`, `vpn` (the VPN portal) and `ui` (the MainBus UI), each
  `<name>.<domain>`.
- "The test user" is the person you make in
  [section 5](#5-the-first-administrator-and-single-sign-on) and give a peer
  in [section 6](#6-a-users-whole-path). You need a real mailbox outside the
  installation for them.

## 1. Run the smoke test

```sh
mainbus smoke -e <env>
```

Pass: it ends with `smoke: 0 failed, N warnings`. Read every `WARN` (a
restart in the last hour, a suspended Kustomization). On a `FAIL`, stop here
until you understand it.

The smoke test is read only. It runs on the operator's workstation with the
environment's kubeconfig and SSH key (`scripts/smoke.sh`), and checks:

- **Nodes and Flux.** Every node is Ready, Flux applies the pushed commits,
  and every Kustomization and HelmRelease is Ready.
- **Workloads.** No pod is failing, pending or not ready. There is no OOM
  kill and no failed Job. Longhorn's instance managers run.
- **Nodes' own state.** The node firewall on each node, and the images disk.
- **The platform CA.** Its root, its intermediate, every issued certificate
  chaining to it, and who can read the CA's key.
- **The customer layer.** Its policies, the MainBus UI and the VPN leavers
  job.
- **The VPN portal.** No wg-portal user but the local admin has a local
  password.
- **The customer-admin role.** It holds no right in authentik to create or
  change groups, and no group hides its members in a privileged group. When it
  names a right that the role must not hold, run the `revoke` mode of
  `scripts/authentik_customer_rights.py`.
- **Alerts.** None is firing besides `Watchdog` and `InfoInhibitor`.

It does not cover:

- **Access from outside.** It never uses the VPN, its DNS or a browser. It
  checks each tool's HTTPS with `curl` on the first node, which proves Traefik
  and the certificate, not the workstation's trust, the DNS or the tunnel.
- **Mail.** Nothing sends a mail or reads the relay's queue.
- **The object storage's contents.** No check of the backup bucket, of a
  backup, of an etcd snapshot or of Loki's bucket.
- **Single sign-on.** It signs nobody in.
- **Alert delivery.** It reads Alertmanager's firing list, not its
  notifications.
- **A restore** ([section 9](#9-what-this-checklist-does-not-cover)).

On Hetzner Cloud `mainbus status` is not available: use the smoke test there.

## 2. The VPN, as the operator

`mainbus up` makes the operator's peer, `mainbus-operator`. These checks prove
the operator's own path. A user's path is [section 6](#6-a-users-whole-path).

| Check | Command or click | Pass |
|---|---|---|
| The tunnel's file exists | `mainbus locate <env> --field wg_conf`, then `ls` that path | the file is there |
| Import and bring up | `mainbus vpn-import -e <env>` once, then `mainbus vpn-up -e <env>` | the connection `wg-<env>` is up; any other environment's came down first |
| The endpoint's UDP port is reachable from outside | `sudo wg show wg-<env>` | a `latest handshake` of seconds ago |
| The names resolve through the VPN's DNS | `resolvectl query auth.<domain>` (and `git`, `grafana`, `pass`, `vpn`, `console`, `ui`) | each answers with the VPN's resolver, the address of `traefik-vpn` |
| Each tool answers over HTTPS with a trusted certificate | `mainbus trust-ca -e <env>` once (asks for sudo), restart the browser, open `https://auth.<domain>`; or `curl -sS -o /dev/null -w '%{http_code}\n' https://<name>.<domain>/` | no certificate warning; 200, 302 or 401 from `curl` |

If a check fails:

- **No tunnel file.** wg-portal was not Ready when `mainbus up` ran, which
  then says so. Run `mainbus up` again
  ([VPN portal](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/wg-portal/README.md)).
- **The connection does not come up.** After a fresh installation the keys
  changed: import the file again
  ([Reaching the web tools](local-environment.md#reaching-the-web-tools-the-vpn)).
- **No handshake.** The provider's firewall or Load Balancer does not pass
  the UDP port named in `vpn.endpoint` (Hetzner Cloud: 51821), or
  `vpn.endpoint` is not the Floating IP of `provider.yml`.
- **A name does not resolve although the handshake is recent.** The cause is
  almost always the workstation. A global DNS configuration in NetworkManager
  overrides the connection's DNS. `resolvectl status wg-<env>` should show the
  routing domain `~<domain>`; if the global setting wins, fix that on the
  workstation.
- **A name resolves to a public address.** The lookup left the tunnel: the
  browser's secure DNS setting is a known cause.
- **A certificate warning.** The CA was not trusted, or the browser kept
  running. `mainbus trust-ca-list` shows `current`, `stale` or `old name`
  ([Using an environment from the workstation](environments.md#using-an-environment-from-the-workstation)).

## 3. The domain and public DNS

The platform's names are VPN-only. The VPN's DNS answers them and public DNS
answers `NXDOMAIN`, so an installation needs no public DNS record for its own
tools. The VPN endpoint is an address and a port, with no name.

These records are needed outside MainBus:

| Record | Who creates it | How to check it | When |
|---|---|---|---|
| The sender domain's SPF, DKIM and DMARC | the owner of `mail.sender_domain`, with the provider's values | [section 4](#4-outbound-mail-end-to-end) | always, for mail to arrive |
| `canary.<domain>`, an `A` record to the public ingress | the operator, by hand; MainBus never calls a DNS API | `mainbus test-public-ingress -e <env>` asks two public resolvers and prints the record it wants ([Tests](https://github.com/hardstaq/mainbus/blob/v0.2.1/tests/README.md)) | only to prove the public ingress, on stage `lab` or `pre` |
| A customer's public application names | the customer, to the public ingress | `dig` against a public resolver | only for a customer's public application |

Check that the platform's names are not public by mistake: `dig +short
auth.<domain> @<a public resolver>` should print nothing. If it prints an
address, someone made a record or a wildcard in the parent zone, and pods and
clients now get it ([Changing the domain](environments.md#changing-the-domain)).
The same section explains what a signed zone (DNSSEC) means for the VPN's
answers.

## 4. Outbound mail, end to end

VPN configuration mails, authentik's invitation and recovery links and
Vaultwarden's invitations all leave through the Mail Relay, and from there
through the mail provider. The rest of the platform can be healthy while no
mail arrives.

**What the relay needs**
([Mail Relay](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/mail-relay/README.md)):

- the `mail` section of `environment.yml`: `upstream.host`, `upstream.port`
  (a submission port, 587 with STARTTLS), `from` (inside `sender_domain`, and
  the address the credential belongs to where the provider insists),
  `from_name` and `sender_domain`;
- the typed secret `mail-relay-upstream` (`RELAYHOST_USERNAME` and
  `RELAYHOST_PASSWORD`), written with `mainbus secret-set` and pushed. The
  relay does not start without it.

### Check the relay

```sh
kubectl -n mainbus-mail-relay get pod,pvc          # mail-relay-0 and mail-relay-1 Running
kubectl -n mainbus-mail-relay exec mail-relay-0 -- postconf relayhost smtp_tls_security_level smtp_sasl_auth_enable
kubectl -n mainbus-mail-relay logs statefulset/mail-relay | grep -E 'Verified TLS|status=(sent|deferred)|sasl-watch'
```

Pass: both pods are Running, `relayhost` is the provider's `[host]:port`, and
`smtp_tls_security_level = secure`. Repeat the commands for `mail-relay-1`.

| Symptom | Cause |
|---|---|
| The relay does not start | the secret is missing |
| `deferred` with an authentication error | the credential |
| `553` or `554` "Sender address rejected" | the provider does not accept `mail.from` |

### Check the sender domain's records

The provider signs with DKIM for its domain; the relay never signs. The sender
domain must publish the SPF and DKIM records that the provider gave, and a
DMARC policy. Compare them with the provider's setup page, which also names
the DKIM selector:

```sh
dig +short TXT <sender_domain>                       # one v=spf1 record including the provider
dig +short TXT <selector>._domainkey.<sender_domain> # the DKIM key, or a CNAME to the provider's
dig +short TXT _dmarc.<sender_domain>                # a v=DMARC1 record
```

Then send the test mail below and open the received message's original
headers. The `Authentication-Results` line shows `spf=pass`, `dkim=pass` and
`dmarc=pass` for the sender domain. A `fail` or `none` is a record that is
missing or copied wrongly: mail then lands in spam or is refused.

### Send a test mail

Pick a mailbox you control at another domain, not at `nauvis.test` and not on
the sender domain's own server. Use one of these:

- **Forgejo:** sign in as an administrator, Site Administration,
  Configuration, Mailer configuration, Send testing email (needs
  [section 5](#5-the-first-administrator-and-single-sign-on)).
- **Vaultwarden:** `https://pass.<domain>/admin`, Settings, SMTP Email
  Settings, Send test email (the admin token: `mainbus credentials -e <env>`).
- **authentik:** `kubectl -n mainbus-authentik exec deploy/authentik-worker --
  ak test_email <address>`.

Pass: the mail arrives within a minute or two, from `from_name <from>`, and
the relay's log has a `status=sent` line for it.

If it does not arrive, look in this order:

1. The relay's log: `status=sent`, `deferred` or `bounced`, and the provider's
   reason.
2. `mailq`: the queue waits and retries for up to five days.
3. The provider's own dashboard or sent folder.
4. The recipient's spam folder.

A mail that the relay accepted and the provider sent, but the recipient never
saw, is a problem of the sender domain or the recipient's filter.

### Addresses the relay refuses or discards

- **`nauvis.test`.** On stage `lab` and `pre`, mail to this domain and its
  subdomains (the test users of load tests) is accepted and discarded: the log
  says `status=sent (test-domain)` with `relay=none`. So a test address there
  proves nothing. On `prod` the relay refuses it, `450 4.1.2 ... Domain not
  found`.
- **Every other recipient** is relayed on all stages, so a typo reaches the
  provider.
- **The operator's peer.** `mainbus-operator` belongs to wg-portal's local
  admin, whose address is a placeholder at `.local`. "Send configuration via
  e-mail" on it is refused, as it must be:

  ```
  450 4.1.2 <admin@wgportal.local>: Recipient address rejected: Domain not found
  ```

  Test with the peer of a user who has a real address, as in
  [section 6](#6-a-users-whole-path).

## 5. The first administrator and single sign-on

Do this by hand, with the VPN up and the CA trusted
([section 2](#2-the-vpn-as-the-operator)). Automation never creates users.

### The first administrator

1. Run `mainbus credentials -e <env>`. It writes the logins to
   `.secrets/credentials.md`.
2. In a private window, sign in at `https://auth.<domain>` as `akadmin`.
3. Under Directory, Users, create your own user under a name listed in
   `operator.usernames` of `environment.yml`, and set its password. Create one
   for every other name in that list too, before the first customer admin is
   appointed: a user that a customer admin made can take a listed name without
   an account.
4. Under Directory, Groups, `mainbus-admins`, add your user.
5. Sign in as that user in the normal window, and add a passkey or TOTP under
   Settings, MFA Devices.

Pass: you are in. A user name that is not in `operator.usernames` gets no
`mainbus-*` groups, and Grafana says "IdP did not return a role attribute".
`akadmin` is in no group: use it in a private window only.

### Single sign-on to each tool

Sign in as that administrator to each of these
([authentik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/authentik/README.md)):

| Tool | Address | Pass |
|---|---|---|
| Grafana | `https://grafana.<domain>` | "Sign in with MainBus" gives the role Admin |
| Forgejo | `https://git.<domain>/user/login` | "Sign in with MainBus" works, and the menu has Site administration |
| The cluster UI | `https://console.<domain>` | it signs in and shows objects |
| The VPN portal | `https://vpn.<domain>` | it signs in through authentik and shows the users and peers |
| The MainBus UI | `https://ui.<domain>` | it signs in |
| `kubectl` | the kubeconfig of [Cluster access](cluster-access.md) | `kubectl auth whoami` names you |
| The password manager | `https://pass.<domain>` | you reach the empty vault |

**The VPN portal.** An administrator (`mainbus-admins`, `customer-admins`)
sees the users and peers. A person in `mainbus-vpn-users` sees only their own
configuration. A refusal at authentik is a user in none of the three groups.

**The password manager.** Its only sign-in is single sign-on
([Vaultwarden](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vaultwarden/README.md)).
Enter your address, choose "Sign in with MainBus", sign in at authentik, and
set a master password when asked. If it fails:

- "Failed to discover OpenID provider": the pod does not reach authentik's
  discovery (the CA mount, or Traefik's `vpn` policy).
- "You need to verify your email": authentik lets that user change their own
  address (its tenant setting, or the attribute
  `goauthentik.io/user/can-change-email` on the user, a group of theirs or the
  brand).
- A refusal at authentik: the user is outside `mainbus-vpn-users`,
  `mainbus-admins` and `customer-admins`.

The admin page, `https://pass.<domain>/admin`, signs in with the admin token
only (`mainbus credentials -e <env>`).

### The test user

1. In authentik, under Directory, Users, create a second person with a real
   mailbox you control. The address is their wg-portal identifier later.
2. Choose **Send recovery link** with the stage `default-recovery-email`.
   Pass: the mail arrives, its link opens `https://auth.<domain>`, and the
   person sets a password. If no mail arrives, go back to
   [section 4](#send-a-test-mail).
3. Sign out, choose "Forgot username or password?" on the login page and enter
   the test user's address. Pass: a mail arrives and its link works.

## 6. A user's whole path

This section proves what the operator's peer cannot: that a person who is not
the operator receives a configuration by mail, connects from another network,
and signs in. Sections 2 and 4 are complete only once it passes.

You act as the customer's administrator does, from the operator's tunnel
([VPN portal](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/wg-portal/README.md),
"A peer for a new user").

### Create the user's peer

1. In authentik, add the test user to `mainbus-vpn-users`: the VPN portal
   admits them, and the leavers job keeps their peers. For the dashboards,
   also add them to `customer-admins`, `customer-developers` or
   `customer-viewers`. Grafana gives all three the Viewer role, and refuses a
   user in `mainbus-vpn-users` alone.
2. Give the test user an initial password: Directory, Users, the user, **Set
   password**. It replaces the one from section 5. The administrator needs it
   for the next step, and the test user changes it in authentik once
   connected.
3. In a private window, sign in once as the test user to
   `https://vpn.<domain>` through authentik. Then sign out of authentik as the
   test user and close the window. This sign-in creates their wg-portal user
   (source `oauth`, no local password). Do not use wg-portal's **Add user**: it
   makes a local `db` user with a local password.
4. Signed in as the administrator again, go to Interfaces, `wg0`, Add peer.
   Link the test user, and set a display name for the device and an expiry
   date 90 days ahead (wg-portal has no default).

### Send the configuration

On the peer, choose **Send mail**.

Pass: the mail reaches the test user's mailbox with the configuration file and
a QR code, and the relay's log shows `status=sent`. A refused recipient means
the wg-portal user's e-mail is not the real one. For anything else, go to
[section 4](#4-outbound-mail-end-to-end).

### Connect from another device

Import the configuration from the mail on a device that is not the operator's
workstation: the WireGuard app on a phone, or another computer. Use another
network than the operator's if possible, such as a phone's mobile data. This is
the check that someone else can reach the UDP port of `vpn.endpoint`.

Pass: the app shows a handshake. Without one, see "No handshake" in
[section 2](#2-the-vpn-as-the-operator).

On a Linux computer never run a plain `wg-quick up <file>`: it sends every DNS
query of that computer through the VPN. Import the file into NetworkManager, or
add a line to it first, as in
[The VPN on a Linux computer](customer-manual.md#the-vpn-on-a-linux-computer).
wg-quick also needs the program `resolvconf` to apply the file's `DNS =` line.
Where it is missing, wg-quick removes the interface again at once, with the
message on the terminal only: install `systemd-resolvconf`.

### Trust the CA on that device

The names must resolve (a browser on `https://auth.<domain>`; on a computer
`resolvectl query auth.<domain>`) and the page must show no certificate
warning. A warning means the root is not installed on that device.

`mainbus trust-ca` is for the operator's workstation only, so install the root
by hand. It is the public file `environments/<env>/.secrets/mainbus-ca.crt` of
the environment repository; it holds no key, so you can send it to the person.

- **iPhone or iPad:** open the file, install the profile in Settings, then go
  to Settings, General, About, Certificate Trust Settings, and switch full
  trust on for it.
- **Android:** Settings, Security, Encryption and credentials, Install a
  certificate, CA certificate. The browser then trusts it. An app may not
  honour a certificate the user installed, so check each app you need, the
  password manager's among them.
- **Another computer:** its system trust store, and Firefox's own if it does
  not use the system's.

The menu names differ between devices and versions.

### Sign in to what a person uses

As the test user, on that device:

- **Git**, `https://git.<domain>`: "Sign in with MainBus" creates the account
  on the first sign-in. A clone over HTTPS with an access token works
  ([Customer manual](customer-manual.md)).
- **The password manager**, `https://pass.<domain>`: single sign-on creates
  the account at the first sign-in, with no invitation. A Bitwarden client,
  version 2026.10.1 or later (desktop: 2026.10.2), with the server URL
  `https://pass.<domain>` does the same through the system browser; it needs the
  VPN and the trusted CA. A master password sign-in is
  refused ("SSO sign-in is required"), as intended. An invitation from
  `/admin`, Users, Invite User, works and is optional.
- **The dashboards**, `https://grafana.<domain>`: "Sign in with MainBus" gives
  the role Viewer. A user in `mainbus-vpn-users` only is refused, as intended.
- **The VPN portal**, `https://vpn.<domain>`: the test user sees their own
  peer, can download its file and QR code, and finds no button to add or
  change a peer.

A second device or a lost phone is the administrator's task. In wg-portal,
under Users, open the user and choose **Add peer** for the new device, or
**Send mail** on an existing peer to send its configuration again. Disable the
peer of a lost phone.

Then run `mainbus smoke -e <env>` again. Its section "VPN portal users" passes
when no wg-portal user but the local admin `mainbus-admin` has a local password
(source `db`). If it names the test user, delete that user in wg-portal (their
peers go with them) and repeat this section.

### Check the customer's groups

**The customer's groups.** These checks need no account:

- `kubectl -n mainbus-authentik logs deploy/authentik-worker | grep -i
  customer-groups` shows no `ValueError` and no "Entry invalid".
- In authentik, under System, Blueprints, "MainBus - Customer groups" is
  `successful`. The groups `customer-developers` and `customer-viewers` exist,
  empty, not superuser.
- `kubectl get validatingadmissionpolicy mainbus-customer-binding-subjects
  mainbus-customer-objects-bindings -o
  jsonpath='{.items[*].status.typeChecking}'` shows no warnings.
- `kubectl -n flux-system get kustomization customer-policy customer-objects`
  is Ready.
- `mainbus smoke -e <env>`, its section "Team access", has every line `ok`:
  both RoleBindings in each customer namespace, the two groups' rights, and no
  stored binding naming `system:` or `oidc:mainbus-*`.
- The repository holds `namespaces/c-<name>/team-access.yaml` for each
  namespace. On a second run the Job's log says `team-access.yaml: ...
  present, untouched` and `done: 0 change(s)`.

Check each group's rights by impersonation, which changes nothing: `kubectl
auth can-i <request> --as oidc:probe --as-group oidc:<group>`.

- `list namespaces` is `yes` for all three customer groups, and `no` for
  `mainbus-vpn-users`.
- `create deployments -n c-example` is `yes` for `customer-developers` and `no`
  for `customer-viewers`.
- `get secrets -n c-example` is `no` for `customer-viewers`.
- `get pods -n mainbus-forgejo` is `no` for all three.

**As a developer.** Put the test user in `customer-developers`, then check:

- A token from `kubectl oidc-login` carries the `groups` `mainbus-vpn-users`
  and `customer-developers`.
- In the cluster UI the namespace selector fills, and workloads open in a
  `c-*` namespace.
- Grafana gives Viewer, with Explore at `/explore` and no way to save a
  dashboard. The dashboard "Application logs" (folder MainBus) lists the `c-*`
  namespaces. A role change takes effect at the person's next Grafana sign-in.

**As a customer admin.** In authentik, check:

- Under Directory, Groups, `customer-developers`, Users, **Add existing user**
  adds and removes the test user.
- The group's edit form, creating a group, and adding a member to
  `mainbus-admins` are refused.
- Alertmanager shows no `MainBusAuthentikInvariantChanged` for the member
  changes of `customer-developers`, `customer-viewers` and
  `mainbus-vpn-users`.

> **Note:** Watch Alertmanager during the first onboarding of a customer's
> person. The alert's exception covers only the groups' own `add_user` and
> `remove_user` requests. If a membership is saved from the user's page as
> another request, the critical `MainBusAuthentikInvariantChanged` fires although
> nothing is wrong. Read the event's `http_request` in authentik's Events, and
> adjust the policy to it.

### Check the monitoring stack's network

- `kubectl get clusternetworkpolicy` lists `mainbus-loki-ingress`,
  `mainbus-prometheus-ingress` and `mainbus-alertmanager-ingress`, and the
  `calico-node` logs have no `dropping k8s rule` for them.
- Alloy's logs show no errors to Loki or Prometheus ten minutes after they
  apply.
- A pod in `flux-system` gets no answer from
  `loki.mainbus-monitoring.svc:3100`.
- The dashboards and Explore draw, and `kubectl -n mainbus-monitoring logs -l
  app.kubernetes.io/name=datasource-filter` shows no `refused` line for a path
  Grafana needs. Read that log again after the first week of use, Metrics
  Drilldown and Logs Drilldown included.

### Clean up

Remove the test user's peer, disable the user in wg-portal and deactivate them
in authentik. Or keep them as the installation's standing test user.

The leavers job disables the peers of people who are no longer in the groups,
within the hour. It starts in dry run, which only logs what it would change:
turn that off once you have read a run's log
([VPN leavers](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vpn-leavers/README.md)).
Until then, disable a leaver's peer by hand.

## 7. Backups and storage

On Hetzner Cloud the two buckets are in two projects with two keys
([Buckets](hcloud.md#the-buckets)).

### The backup bucket is reachable and written

```sh
kubectl -n mainbus-backup get deploy,pods
kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway lsd gateway:      # db, etcd, longhorn
kubectl -n mainbus-db get backups,scheduledbackups
kubectl cnpg status platform -n mainbus-db                                         # continuous archiving: working
kubectl -n longhorn-system get backuptargets                                       # available
```

Pass: the gateway lists `db`, `etcd` and `longhorn`, a `Backup` of the platform
database is completed (the first base backup runs once the cluster is Ready),
and the backup target is available.

- **`403` or `InvalidAccessKeyId`:** the key typed into `backup-store` is not
  the backup project's S3 key.
- **A missing bucket:** it was not made. The preflight of `mainbus up` (group
  `objectstore`) says which.

On the first day some backups do not exist, because they run at 02:00 and on
Sundays: the etcd snapshots and Longhorn's volume backups. `ssh root@<node>
rke2 etcd-snapshot list` lists the local snapshots, and `gateway lsl
gateway:etcd/weekly` the weekly copy in the store. To prove the path at once,
run `rke2 etcd-snapshot save` on a node.

On `pre` and `prod` of Hetzner Cloud and AWS, the CronJob
`mainbus-backup/backup-object-lock` must have succeeded (`kubectl -n
mainbus-backup get cronjob backup-object-lock`), or
`MainBusBackupObjectLockMissing` fires.

To see the bucket itself on Hetzner Cloud, open the Hetzner Console, backup
project, Object Storage, the bucket `mainbus<env>`. The objects have encrypted
names: look at their count and at recent dates.

### The logs bucket exists and Loki writes to it

```sh
kubectl -n mainbus-monitoring logs loki-0 -c loki | grep -i s3     # no S3 error
```

Pass: no error, and within the hour the bucket `mainbus<env>logs` holds objects
under `index/` and `fake/`. On Hetzner Cloud it is in the cluster project. In
Grafana, Explore, the Loki data source shows recent lines of any platform pod.

- **`403`:** the key is not the cluster project's.
- **`NoSuchBucket`:** `mainbus up` did not create the bucket.
- `MainBusLogsStoreWriteFailing` fires if it keeps failing
  ([its runbook](alerts.md#mainbuslogsstorewritefailing)).

## 8. Monitoring and alerts

### Nothing unexpected is firing

`mainbus smoke -e <env>` ends with its section "Alerts": `ok   no alert firing
besides Watchdog`. The same by hand:

```sh
kubectl -n mainbus-monitoring exec alertmanager-monitoring-alertmanager-0 -c alertmanager -- \
  amtool --alertmanager.url=http://localhost:9093 alert query
```

Or open Grafana, `https://grafana.<domain>`, Alerting. Expect `Watchdog`, which
always fires by design. A new installation may show
`MainBusDatabaseBackupTooOld` until the first base backup exists; it clears by
itself.

### Where alerts go

`critical` and `warning` alerts for the operator go to the one receiver in
`alerting` of `environment.yml`, a webhook or Discord
([Alerts](alerts.md#receivers)). `info` alerts, and alerts for the customer
(`audience: customer`), stay in Alertmanager and Grafana.

The samples' webhook points at a documentation address, so their alerts stay in
Alertmanager until you set a receiver of your own. For Discord, write its
webhook secret too. This shows which receiver an installation has:

```sh
kubectl -n flux-system get kustomization monitoring-metrics -o jsonpath='{.spec.components}'   # webhook or discord
kubectl -n mainbus-monitoring logs alertmanager-monitoring-alertmanager-0 -c alertmanager | grep -i notify
```

`Watchdog` is sent nowhere, and nothing outside the cluster notices when
Alertmanager itself stops. Watch the installation with an outside monitor of
your own.

### Deliver a test alert

Post one alert straight into Alertmanager, with the labels that the operator's
route matches (`severity` warning, no `audience`):

```sh
kubectl -n mainbus-monitoring exec alertmanager-monitoring-alertmanager-0 -c alertmanager -- \
  amtool --alertmanager.url=http://localhost:9093 alert add MainBusPostInstallTest \
  severity=warning --annotation=summary="Test alert of the post-install checklist, ignore"
```

Pass: within about a minute (the route's group wait) the message is in the
Discord channel or the webhook's own log, and this command shows it:

```sh
kubectl -n mainbus-monitoring exec alertmanager-monitoring-alertmanager-0 -c alertmanager -- \
  amtool --alertmanager.url=http://localhost:9093 alert query MainBusPostInstallTest
```

It resolves by itself after a few minutes, with a second message where the
receiver shows resolutions.

If the alert is in Alertmanager but nothing arrives, the receiver is the
documentation address, is not reachable from the cluster, or refused the post.
Read `alertmanager_notifications_failed_total` for the integration, and the
pod's log (`grep -i notify`). Write the result in the installation's record.

## 9. What this checklist does not cover

- **A restore.** Run the [release drills](drills.md) (`mainbus drill`) on the
  stages that allow them, and rehearse a full
  [restore](backups.md#restore). This checklist alone does not prove that an
  installation's backups restore.
- **Networks and devices you did not try.** The UDP port of the VPN endpoint
  and the trust of the CA are checked only for the networks and devices of
  section 6.
- **The public ingress**, unless you run `mainbus test-public-ingress`.
- **DNSSEC.** Nothing checks that the zone is unsigned or that the VPN
  resolver's answers pass a validating resolver.
- **Capacity under load.**
