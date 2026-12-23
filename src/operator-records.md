# What the operator keeps

For every environment, the operator keeps what MainBus cannot recreate on
its own. This page lists each item, whether it can be regenerated, and what
losing it costs.

> **Warning:** Everything under `environments/<env>/.secrets/` lives only on
> the operator's workstation and is gitignored. A lost workstation without
> backups loses all of it at once.

## What to back up

Back up these files of every environment, together and outside the
workstation:

- `age.key`
- `mainbus-ca.key.age`, with `mainbus-ca.crt`
- `id_ed25519`
- `rke2-token`

Do not keep them in a MainBus that the same keys protect. Everything else in
`.secrets/` can be regenerated.
[Keeping secrets off the cluster](operator-secrets.md) says where the copies
go, how often to refresh them and how to restore them on a new laptop.

## In Git (backed up by the repository)

| Item | Where | Note |
|---|---|---|
| The environment's settings | `environments/<env>/inventory/` | The one configuration file and the secret declarations |
| Encrypted secrets | `clusters/<env>/secrets/**/*.sops.yaml` | Readable only with the age key below |
| The SOPS recipient | `.sops.yaml` | Public key only |

## On the workstation, `environments/<env>/.secrets/`

| File | What it is | Regenerable? | If it is lost |
|---|---|---|---|
| `age.key` | Decrypts every `*.sops.yaml` of the environment | **No** | Every encrypted secret is unreadable and must be re-created ([If the key is lost](secrets.md#if-the-key-is-lost)). **Back it up** |
| `id_ed25519`, `.pub` | Root SSH to the nodes (key only, no passwords) | A new one can be made, but the nodes accept only the old one | No SSH to any node, nor to the backup store VM ([below](#go-on-without-a-lost-file)). **Back it up** |
| `mainbus-ca.key.age` | The key of the environment's root CA, encrypted to `age.key`, kept outside the cluster ([the platform CA component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/mainbus-ca/README.md)) | **No** | A new root is a new CA, trusted again on every device, and every certificate is re-issued. Useless without `age.key`. **Back it up with `age.key`** |
| `rke2-token` | The cluster's join token, made before the first node | Readable from a server (`/var/lib/rancher/rke2/server/token`) while SSH works | With SSH also lost, no node can join the cluster again and the environment is rebuilt. **Back it up** |
| `kubeconfig` | Cluster-admin certificate, the break-glass access to the API | Yes, from a server, by `mainbus up` | Recreated by the next `mainbus up` (needs SSH) |
| `known_hosts` | The nodes' SSH host keys | Yes | Re-collected; check the fingerprints |
| `flux-deploy-key`, `.pub`, `flux-known_hosts` | Flux's read-only access to the environment repository | Yes: a new key, added again as a deploy key | Flux stops pulling until the new key is registered |
| `flux-code-key`, `.pub`, `flux-code-known_hosts` | Flux's read-only access to the code repository | Yes: a new key, added again as a deploy key of the code repository | Flux stops pulling the code until the new key is registered |
| `wg-<env>.conf` | The operator's own VPN peer | Yes, from wg-portal (through the API, `mainbus up`) | No VPN until re-created; break-glass is the kubeconfig |
| `mainbus-ca.crt` | The root CA's certificate, public: what clients trust | From the cluster while it runs (`ca.crt` of `cert-manager/mainbus-ca`) | `mainbus up` stops while the key is there and this is not. Restore it from the backup or the cluster; the error gives the command. Back it up with the key |
| `credentials.md` | The default logins, derived from the secrets | Yes, `mainbus credentials` | Never edit it; regenerate |
| `alertmanager-webhook.token` | The token a webhook receiver checks on Alertmanager's webhook calls ([Receivers](alerts.md#receivers)) | Yes, `mainbus credentials`, from the encrypted Secret `alertmanager-webhook` | Alerts stop reaching that receiver until it is written again; rerun after a rotation |

## Outside both

| Item | Note |
|---|---|
| The GitHub deploy key registration | Re-added by hand after a new Flux key |
| The upstream mail account and its SMTP token | Typed into a sops file. The account belongs to the customer, or to the operator for an installation of their own |
| The operator's own authentik user | Created by hand after every fresh installation; no automation creates authentik users |
| Provider accounts (servers, DNS, object storage) | Per provider ([Hetzner Cloud](hcloud.md), [AWS](aws.md)) |
| Backups of data (databases, volumes, etcd snapshots) | [Backups and restore](backups.md) |

## What `mainbus up` checks

Before they generate anything, `mainbus up` (in its
[preflight](local-environment.md#preflight)) and `mainbus secrets-init` look
for the environment's nodes: libvirt domains carrying MainBus's metadata for
the environment, and any node address in the inventory that answers on its
SSH port.

- **There are nodes, and `id_ed25519`, `rke2-token` or `mainbus-ca.key.age`
  is missing** (for `id_ed25519`, an existing backup store VM is enough): the
  run stops, says which file and what a new one would
  break, and changes nothing.
- **There are no nodes:** the run generates the missing files.

The age key has its own check ([Secrets](secrets.md#guards)).

`mainbus secrets-init`, or `mainbus up` right after its preflight, makes the
RKE2 token, and only while no node exists. Nothing else creates one. An
interrupted `mainbus up` therefore resumes with the token its first run made.

### Go on without a lost file

**SSH key.** Rebuild every node, one at a time, with `mainbus rebuild -e
<env> --node <node>`. The first run creates the new key, and each rebuilt
node gets it. Until the last one is done, `mainbus up` cannot reach the nodes
still on the old key ([Node maintenance](maintenance.md#rebuild-a-node)).

- The backup store VM gets the new public key in its
  `/root/.ssh/authorized_keys` by hand ([Backups and restore](backups.md)).
  `mainbus purge` keeps the SSH key while the store exists.
- On Hetzner Cloud the rescue system takes only the project's SSH key
  `mainbus-<env>`, a copy of the old key that Hetzner cannot change. The
  rebuild refuses until you delete that key in the Hetzner console and run
  `mainbus reserve -e <env>`, which uploads the new one
  ([On Hetzner Cloud](maintenance.md#on-hetzner-cloud)).

**Root CA key.** Only if it is lost for good, run `mainbus up` once with
`-e env_secrets_allow_new_ca=true`. It makes a new root and re-issues every
certificate. Then run `mainbus trust-ca` and replace every other copy of the
CA.

**RKE2 token.** Read it from a server while SSH still works
(`/var/lib/rancher/rke2/server/token`) into `rke2-token`. If RKE2 never
started on any server, or SSH is lost too, rebuild the environment:
`mainbus down`, then `mainbus up`.

## Replacing the root CA

A root CA signs only for the environment's domain, through its name
constraints. Replace it when:

- **the domain changes,** before the first `mainbus up` under the new domain;
- **`mainbus up` or `mainbus trust-ca` reports a root without name
  constraints.** Its key could sign a certificate for any name, and every
  workstation that ran `mainbus trust-ca` would accept it;
- **its key is lost.**

MainBus never replaces a root on its own, and `mainbus down` and `mainbus
purge` keep it. If the domain changes, change it in `environment.yml` first:
the new root is constrained to the domain `mainbus up` finds.

```sh
ENV=<env>                                              # from the code checkout
s=$(bin/mainbus locate $ENV --field secrets_dir)
mv $s/mainbus-ca.crt $s/mainbus-ca.crt.unconstrained
mv $s/mainbus-ca.key.age $s/mainbus-ca.key.age.unconstrained
bin/mainbus up $ENV -e env_secrets_allow_new_ca=true   # plain mainbus up -e $ENV when no node exists
mainbus trust-ca -e $ENV
```

That `mainbus up` makes the new root and a new intermediate, re-issues every
certificate of `mainbus-ca`, restarts the pods that read `ca.crt`, and gives
the API server and the nodes' registry configuration the new root.

Afterwards:

1. Put the new root wherever the old one was copied by hand:
   `~/.kube/mainbus-ca-<env>.crt` for kubelogin, phones, other browsers.
2. Back up the new pair with `age.key`.
3. Delete the `.unconstrained` pair once every client trusts the new root.
   `mainbus purge` removes it too.
