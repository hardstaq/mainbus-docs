# Cluster access through authentik

This page shows how people reach the Kubernetes API of an environment: signed
in through authentik with their own identity, and authorised by Kubernetes RBAC
on their authentik groups.

The same sign-in serves the command line (`mainbus kubeconfig` or kubelogin),
the cluster UI
([platform/headlamp](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/headlamp/README.md))
and [the MainBus UI's backups pages](#the-mainbus-uis-backups-pages). The
configuration is in
[platform/cluster-access](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/cluster-access/README.md).

## Who may do what

| authentik group | Kubernetes group | Bound to | Can |
|---|---|---|---|
| `mainbus-admins` | `oidc:mainbus-admins` | `cluster-admin` | everything |
| `mainbus-viewers` (**operator only**) | `oidc:mainbus-viewers` | `view` (every namespace) | read workloads, events, Services, ConfigMaps, Flux objects; no Secrets, no Nodes |
| `customer-admins` | `oidc:customer-admins` | `admin` in each customer namespace (`c-*`), `mainbus-namespace-list` | everything in their namespaces; list namespaces |
| `customer-developers` | `oidc:customer-developers` | `edit` in each customer namespace (`view` where the namespace was made "developers: read only"), `mainbus-namespace-list` | deploy, read Secrets, exec, port-forward in their namespaces (no Secrets where `view`); no RoleBindings, quotas or namespaces; list namespaces |
| `customer-viewers` | `oidc:customer-viewers` | `view` in each customer namespace, `mainbus-namespace-list` | read workloads, events, Flux objects; no Secrets, no exec; list namespaces |
| any other, `mainbus-vpn-users` included | none | nothing | sign in only |

**The operator's groups.** `mainbus-viewers` is for a read-only account of the
operator, not for a customer. The groups claim carries it only for the
operator's user names (`platform/authentik/blueprints/claims.yaml`), so a
customer's person put in it gets nothing.

**The customer's groups.** Everybody at a customer is in `mainbus-vpn-users`,
engineers also in `customer-developers` or `customer-viewers`, and
administrators in `customer-admins`
([platform/authentik](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/authentik/README.md)).

These groups reach a customer namespace through RoleBindings in the customer
repository (`namespaces/c-<name>/access.yaml` and `team-access.yaml`), never
cluster-wide. `mainbus-namespace-list` gives them the names and labels of all
namespaces (`kubectl get ns`, Headlamp's selector), and no right inside a
namespace they are not bound in. An admission policy refuses a RoleBinding in a
customer namespace that names `system:authenticated` or any `oidc:mainbus-*`
group.

The [customer manual](customer-manual.md#your-people-who-may-do-what) says it
for the customer, and
[platform/customer-namespaces](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/customer-namespaces/README.md)
how it is configured.

### Change a person's groups

The operator adds people to its groups in authentik (`https://auth.<domain>`,
Directory, Groups). A customer administrator may add and remove members of
`mainbus-vpn-users`, `customer-developers` and `customer-viewers` only.

A change reaches a running session at its next token:

| Client | A group change applies within |
|---|---|
| The cluster UI | an hour (authentik's default token lifetime) |
| kubelogin | 24 hours, at its next refresh |
| `mainbus kubeconfig` | 24 hours, when the token expires; it is never refreshed |

## The command line

| Client | For | Signs in |
|---|---|---|
| [`mainbus kubeconfig`](#a-kubeconfig-from-any-browser-mainbus-kubeconfig) | anyone; also a server without a browser | from any browser on any device; a 24-hour token |
| [kubelogin](#the-command-line-with-kubelogin) | daily work on a workstation with a browser | in the local browser; the token refreshes itself |

The MainBus UI gives no kubectl login command and no token, so that an
operator's cluster-admin token never passes through the UI's process. Its page
`https://ui.<domain>/kubectl` ("Command line" in the header, for everyone signed
in) shows the `mainbus kubeconfig` command with the installation's domain filled
in, and says that the API server is reached through the VPN and that the token
lasts 24 hours.

## A kubeconfig from any browser: mainbus kubeconfig

`mainbus kubeconfig` gives a person of the installation a kubeconfig with their
own token. The sign-in runs in any browser on any device, a phone too, so the
command works on a headless server:

```sh
mainbus kubeconfig -e <env>                       # writes ./mainbus-<env>.kubeconfig
mainbus kubeconfig -e <env> --output ~/mainbus.kubeconfig --force   # another file, replaced if there
mainbus kubeconfig --domain <domain>              # anyone: no environment repository, the binary alone
mainbus kubeconfig --domain <domain> --ca mainbus-ca.crt   # trust only this CA, not the system's
```

Name the installation in exactly one of two ways:

- **`-e <env>`**, for the operator, reads it from the environment's repository.
- **`--domain <domain>`**, for anyone else, reads it from the installation's
  MainBus UI (`https://ui.<domain>/kubectl/cluster`).

The sign-in and the file are the same either way.

### What it needs

| | `-e <env>` | `--domain <domain>` |
|---|---|---|
| Software | the code checkout, the environment's repository, `curl` | the `mainbus` binary alone, `curl` |
| Network | `auth.<domain>` and the API server | the same, and `ui.<domain>` |
| CA | from the environment's repository | `mainbus-ca` in the system's CA store, or `--ca` |

`auth.<domain>` and `ui.<domain>` are reached through the VPN while they are
exposed on `vpn` only.

**Hand the binary to a customer.** Send the link to the installation's release,
which carries the CLI for Linux x86_64 from v0.2.2 on, and how to
[check it](releasing.md#check-the-downloaded-cli). For an older release, build
`scripts/cli-release.sh <directory>` from a v0.2.2 checkout. Send the API
server's address and the fingerprint of its CA with it ([below](#give-the-customer-the-cluster-values)).

### Sign in

1. The command asks authentik for a device code (the OAuth 2.0 device
   authorization grant, RFC 8628) and shows where to sign in:

   ```text
   Sign in to MainBus (<env>) from any browser, on any device:

     open      https://auth.<domain>/device
     and type  123456789

   or open this, which has the code in it:

     https://auth.<domain>/device?code=123456789

   Waiting for the sign-in (the code is good for 10 minutes)...
   ```

2. The person opens the address and signs in to authentik as for any MainBus
   tool. The complete address has the code filled in.
3. The person approves on the consent page.
4. The command asks authentik's token endpoint every 5 seconds. After the
   approval it writes the file, and says who Kubernetes takes the person for
   and until when:

   ```text
   Kubernetes will know you as:
     user    oidc:<hashed user ID> (<user name>)
     groups  oidc:customer-developers
   Valid until 2026-12-15T09:10:00Z (24 hours); not refreshed: run mainbus kubeconfig -e <env> again then.
   ```

5. Use the file: `KUBECONFIG=./mainbus-<env>.kubeconfig kubectl auth whoami`.

authentik gives one address at most 20 device codes an hour; the command says
so when that is reached.

### Give the customer the cluster values

With `--domain`, the command first shows where the token will go, and shows the
same two lines again with the file:

```text
The cluster, from the MainBus UI at https://ui.<domain>; your token will be sent to this API server:
  API server  https://<mainbus_api_endpoint>:6443
  its CA      SHA256 AB:CD:...:EF
If your operator gave you other values, do not sign in: stop here (Ctrl-C).
```

The fingerprint is the SHA-256 of the cluster CA's certificate. The operator
reads both values from the environment's repository:

1. The API server is the `server` line of `.secrets/kubeconfig`.
2. Check that the CA is one certificate. This must say 1; if it says more, the
   CA is being rotated, and `--domain` refuses it until it is one again:

   ```sh
   grep certificate-authority-data .secrets/kubeconfig | awk '{print $2}' | base64 -d | grep -c 'BEGIN CERTIFICATE'
   ```

3. Print its fingerprint:

   ```sh
   grep certificate-authority-data .secrets/kubeconfig | awk '{print $2}' | base64 -d | openssl x509 -noout -fingerprint -sha256
   ```

Give both to the customer with the binary.

### The token

The token is the person's own ID token of the application `kubernetes-device`,
a public client with the device code grant only. The API server trusts it as it
trusts kubelogin's: the same user `oidc:<sub>`, the same groups, the same RBAC.
Operators sign in with their own identity too; the administrator's kubeconfig is
for emergencies.

It lives 24 hours (the provider's `access_token_validity`, `hours=24`) and is
never refreshed. When it expires, kubectl answers 401: run the command again,
with `--force` to replace the file. Changes to the person's groups apply only
then.

> **Warning:** The token is a bearer credential. Whoever reads the file is that
> person to the API server until it expires, and signing the person out in
> authentik does not end it: the API server checks the token's signature and
> expiry, not authentik's sessions. Keep the file private and delete it when
> done.

If the API server answers 401 to a fresh token, run `mainbus up -e <env>`: it
writes the clients the API server trusts (`cluster_access_oidc_clients`).

### Consent every time

Anyone can ask authentik for a device code and send its complete address
(`https://auth.<domain>/device?code=...`) to someone already signed in. Whoever
approves a code hands their token to whoever asked for it.

So both command line clients, `kubernetes-device` and kubelogin's `kubernetes`,
authorize through the flow `mainbus-cluster-authorization`. Its consent stage
asks every time (`always_require`) and remembers nothing. The page says: "you are
authorizing a device or command line to act as you in Kubernetes. Approve only
if you started it yourself, on your own device. If someone sent you this link,
do not continue."

Until the click nothing is issued, and the code expires after 10 minutes. One
careless approval gives away one 24-hour token, never a refresh token.

### The file

The command writes a new file with mode 0600: `mainbus-<env>.kubeconfig` in the
current directory (`mainbus-<installation>.kubeconfig` with `--domain`), unless
`--output` names another.

- It replaces an existing file only with `--force`, and refuses before the
  sign-in otherwise.
- It never writes the default kubeconfig (`$KUBECONFIG`'s files, else
  `~/.kube/config`) or the environment's `.secrets/kubeconfig`, even with
  `--force`.
- Its entries are `mainbus-<env>` (the cluster), `authentik-<env>-token` (the
  user) and `mainbus-<env>-token` (the current context), so it merges with the
  other kubeconfigs on this page (`KUBECONFIG=a:b`) without hiding an entry.

### Where the values come from

**With `-e <env>`,** everything is read from the environment's repository on
the machine that runs the command:

| Value | Source |
|---|---|
| authentik's address | `https://auth.<domain>`, from the environment's `domain` |
| authentik's CA | mainbus-ca's root, `.secrets/mainbus-ca.crt` |
| The API server's address and CA | the `server` and `certificate-authority-data` lines of `.secrets/kubeconfig` |

The administrator's client certificate is never read, used or copied.

**With `--domain <domain>`,** the command reads
`https://ui.<domain>/kubectl/cluster`, a public document of the MainBus UI with
the installation's name, the API server's address, the cluster's CA,
authentik's issuer and the client ID. Nothing in it is secret or personal
([platform/mainbus-ui](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ui/README.md)).

curl reads it over https, trusting the system's CA store or, with
`--ca <file>`, that file only. It follows no redirect and reads no `~/.curlrc`.
authentik is trusted the same way.

The command refuses the document when:

- its issuer is not exactly
  `https://auth.<domain>/application/o/kubernetes-device/`, or its client ID is
  not `kubernetes-device`;
- its CA is not exactly one PEM certificate, because kubectl would trust a
  second one too;
- its server's port is not 1 to 65535.

So nothing in the document can send the sign-in elsewhere: the device code and
the token always come from `https://auth.<domain>`.

A UI without the document (its command line page is off, or it is an older
release) answers 404, and the command says to ask the operator.

### Operator accounts and --domain

The API server's address and CA are the document's, so a compromised UI could
send the written token to another server. Two things limit that:

- **`--domain` never writes an operator's token.** When the person's groups hold
  `mainbus-admins` or `mainbus-viewers`, the command stops after the sign-in,
  writes nothing, exits 1 and says:

  ```text
  mainbus kubeconfig: error: your account is in mainbus-admins, so it is a MainBus operator account.
    Operator accounts cannot use --domain due to security risks; nothing was written.
    Run mainbus kubeconfig -e <env> instead (requires your own environment repository).
  ```

- **The person compares the two lines** with the operator's values and sees
  another server before any token exists.

What a compromised UI could take is at most a customer's rights.

### Settings in authentik

The clients and flows are in platform/authentik/blueprints (`kubernetes.yaml`,
`device-code.yaml`):

| | `kubernetes-device` (`mainbus kubeconfig`) | `kubernetes` (kubelogin) |
|---|---|---|
| Grants | device code only | authorization code and refresh token |
| Redirect URI | none | loopback ports |
| `offline_access` | no, so no refresh token | yes |
| Lifetimes | token 24 hours, code 10 minutes | token 24 hours, refresh token 30 days |

Both authorize through `mainbus-cluster-authorization` and its consent stage
`mainbus-cluster-consent`. The default brand's device code flow is
`mainbus-device-code`; without it `https://auth.<domain>/device` answers 404.
The application's policies apply at the sign-in, as in the browser flow.

## The command line with kubelogin

[kubelogin](https://github.com/int128/kubelogin) is a kubectl plugin
(`kubectl oidc-login`). It opens the browser at authentik, receives the tokens
on a loopback port (8000, or 18000 if 8000 is taken) and hands kubectl the ID
token, refreshing it while the refresh token is valid.

MainBus does not install it. The pinned version is in the release file,
`releases/<release>.yaml` in
[releases/](https://github.com/hardstaq/mainbus/tree/v0.2.2/releases)
(`cluster_access.kubelogin`).

### Install kubelogin

Install it for your user, next to the pinned workstation tools of the
environment's release (`~/.cache/mainbus/bin/<release>`,
`scripts/tools-bin.sh`), and check the release's checksum:

```sh
ENV=<env>                                     # the environment, from the code checkout
BIN=$(scripts/tools-bin.sh $ENV)              # its release's pinned tools
export PATH=$BIN:$PATH
cd "$(mktemp -d)"
curl -fsSLO https://github.com/int128/kubelogin/releases/download/v1.36.5/kubelogin_linux_amd64.zip
echo "7be27e33aa15ff05c951037e504c45714581f84e7e261a70cb6707bc7e3138c4  kubelogin_linux_amd64.zip" | sha256sum -c
unzip kubelogin_linux_amd64.zip kubelogin
install -m 0755 kubelogin "$BIN/kubectl-oidc_login"
kubectl oidc-login --version
```

kubectl finds a plugin by its name on `PATH`: `kubectl-oidc_login` is
`kubectl oidc-login`.

### A kubeconfig that signs in through authentik

You need two things from the environment:

- **The API server's address and CA certificate,** from the administrator's
  kubeconfig (`bin/mainbus locate <env> --field kubeconfig`). An administrator
  hands them out without the client certificate.
- **`mainbus-ca`,** the CA of authentik's web certificate. Copy
  `$(bin/mainbus locate <env> --field ca)`, the root, which survives rebuilds,
  to `~/.kube/mainbus-ca-<env>.crt`. Or trust it on the workstation with
  `mainbus trust-ca -e <env>`, and drop the argument `--certificate-authority`
  below. `mainbus trust-ca-list` shows whether the system store holds the
  environment's root.

```sh
ENV=<env>                                     # the environment, from the code checkout
DOMAIN=$(bin/mainbus locate $ENV --field domain)
ADMIN=$(bin/mainbus locate $ENV --field kubeconfig)   # the administrator's kubeconfig
export KUBECONFIG=~/.kube/mainbus-$ENV-authentik

# The cluster: address and CA from the administrator's kubeconfig.
kubectl --kubeconfig "$ADMIN" config view --raw --minify --flatten \
  -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' | base64 -d > /tmp/$ENV-api-ca.crt
kubectl config set-cluster mainbus-$ENV \
  --server="$(kubectl --kubeconfig "$ADMIN" config view --minify -o jsonpath='{.clusters[0].cluster.server}')" \
  --certificate-authority=/tmp/$ENV-api-ca.crt --embed-certs

# The user: kubelogin against authentik's "kubernetes" application. profile
# carries the groups, offline_access gives a refresh token.
kubectl config set-credentials authentik-$ENV \
  --exec-api-version=client.authentication.k8s.io/v1 \
  --exec-interactive-mode=IfAvailable \
  --exec-command=kubectl \
  --exec-arg=oidc-login --exec-arg=get-token \
  --exec-arg=--oidc-issuer-url=https://auth.$DOMAIN/application/o/kubernetes/ \
  --exec-arg=--oidc-client-id=kubernetes \
  --exec-arg=--oidc-extra-scope=profile \
  --exec-arg=--oidc-extra-scope=email \
  --exec-arg=--oidc-extra-scope=offline_access \
  --exec-arg=--certificate-authority=$HOME/.kube/mainbus-ca-$ENV.crt

kubectl config set-context mainbus-$ENV-authentik --cluster=mainbus-$ENV --user=authentik-$ENV
kubectl config use-context mainbus-$ENV-authentik
kubectl auth whoami
```

The entries are `mainbus-<env>` (the cluster), `authentik-<env>` (the user) and
`mainbus-<env>-authentik` (the context), so the files of several environments
merge (`KUBECONFIG=a:b`) without one hiding another.

The first `kubectl` command opens the browser, and the tokens are then cached in
`~/.kube/cache/oidc-login`. `kubectl auth whoami` shows the user as
`oidc:<hashed user ID>`, the groups as `oidc:<group>`, and the readable user
name under the extra key `mainbus.hardstaq.com/username`.

authentik shows the consent page at every kubelogin sign-in
([Consent every time](#consent-every-time)). A refresh does not, so the page
comes once per refresh token (30 days), or after the cache is deleted.

No client secret is involved: `kubernetes` is a public client, protected by PKCE
and by its loopback redirect URIs. For a machine without a browser use
`mainbus kubeconfig`; the client `kubernetes` has no device code grant.

**To sign out,** delete `~/.kube/cache/oidc-login`, and sign out at authentik
for the browser session.

## The MainBus UI's backups pages

The Backups pages of the MainBus UI (`https://ui.<domain>`,
[platform/mainbus-ui](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ui/README.md))
are for the customer's people who may manage backups in a namespace. They show
the namespace's claims, volume snapshots, databases with their recovery window,
and quota. They offer four writes:

- snapshot a claim now;
- restore a snapshot into a new claim;
- create a database;
- restore a database to a point in time into a new database.

A restore always makes something new. Nothing existing is overwritten or
deleted.

**The person's own rights.** The UI sends the API server the ID token it
received at the person's sign-in, so the API server sees the same user and the
same groups as with `kubectl` or Headlamp. RBAC, the customer namespaces'
admission policies and the quota decide. A namespace where the person has no
right shows nothing, and a refusal is shown with the API server's own message.
The UI holds no write right of its own in any customer namespace.

**Not for the operator.** The API server refuses a MainBus UI token that carries
`mainbus-admins` or `mainbus-viewers`, the groups bound cluster-wide, so a token
passing through the UI is never worth more than a customer's
([platform/cluster-access](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/cluster-access/README.md)).
The operator manages backups with kubectl or Headlamp.

**The token.** authentik's application `mainbus-ui` is a confidential client
([mainbus-ui.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/authentik/blueprints/mainbus-ui.yaml)).
Its ID token lives one hour (`access_token_validity: hours=1`), without a
refresh token. When it ends, or when a form needs more time than it has left,
the UI sends the person through authentik again, silently while their authentik
session lasts. A group change reaches the pages at the next sign-in, at most an
hour later.

The UI keeps the token only in an encrypted, HttpOnly cookie limited to its
`/backups` pages, sends it only to the API server, and never logs it.

**If the page says the Kubernetes API did not accept the sign-in,** the API
server does not trust the UI's client. Run `mainbus up -e <env>`: it applies the
client's line in `cluster_access_oidc_clients`
(`ansible/roles/cluster_access/defaults/main.yml`), and the API server reloads
it without a restart. The page shows how Kubernetes knows the person
("Kubernetes knows you as ..."), the answer `kubectl auth whoami` gives.

## How the API server reaches authentik

To check an authentik token, kube-apiserver fetches the issuer's discovery
document and signing keys from `https://auth.<domain>/application/o/<app>/`. It
runs on the host network, so it resolves `auth.<domain>` through the node's
resolver, not CoreDNS, and authentik is reachable only on Traefik's `vpn`
entrypoint.

Each node therefore carries the platform names in `/etc/hosts`, pointing at the
pinned address of the `traefik-vpn` Service (`.44` of the service CIDR, for
example 10.43.0.44). kube-proxy routes that address on the node. Ansible writes
the entries (`cluster_access`, a managed block), and `mainbus up` restores them.

> **Note:** If an OIDC sign-in to the cluster fails with authentik otherwise
> healthy, check this block on the servers first.

**The nodes are not VPN peers.** A node reaches any ClusterIP natively, because
kube-proxy programs the Service addresses on the node itself. `traefik-vpn` has
`internalTrafficPolicy: Local`, so the request goes to the Traefik pod on the
same node, and NetworkPolicy always admits a node's own traffic to its pods.
containerd uses the same entries to pull MainBus's own image from the registry
at `git.<domain>`
([platform/mainbus-ui](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ui/README.md)).

`/etc/hosts` depends on nothing but Ansible and works the same with every
provider. The alternatives do not:

| Alternative | Why not |
|---|---|
| An internal issuer URL | The issuer must equal the token's `iss` exactly. A separate `discoveryURL` does not help: the discovery document names the keys at `auth.<domain>`, so the name still has to resolve |
| The node's resolver pointed at CoreDNS | Circular. The kubelet and RKE2 need DNS before CoreDNS exists, and a cluster that does not come up would leave its nodes without DNS |
| The provider's or libvirt's DNS | Not under MainBus's control, absent on some providers, and it would publish an internal address |

## The API server without authentik

The API server does not need authentik to start or to run. It polls authentik's
discovery document every 10 seconds and rejects tokens until it answers;
`/readyz` and `/livez` do not wait for it.

An authentik outage therefore stops OIDC sign-ins, not the cluster, and
[the certificate kubeconfig](#break-glass-the-certificate-kubeconfig) still
works. [Identity and access](identity.md#when-authentik-is-down) says what the
other tools do meanwhile.

## API audit logging

MainBus configures no Kubernetes API audit policy and no audit log; RKE2's own
default applies. A request made with `kubectl` directly is not recorded by
MainBus.

To see who changed what, read:

- Git, for every change through GitOps;
- authentik's Events, for who signed in;
- the tools' own logs in Loki.

## Break-glass: the certificate kubeconfig

The administrator's kubeconfig does not depend on authentik, and keeps working
when authentik, Traefik or the CA are down. It is for administrators only: never
hand it to customers.

| | |
|---|---|
| File | `environments/<env>/.secrets/kubeconfig` of the environment repository (`bin/mainbus locate <env> --field kubeconfig`) |
| Written by | `mainbus up -e <env>` |
| Rights | a client certificate in `system:masters` |
| Cluster, user and context | `mainbus-<env>` |

Load it into your shell with:

```sh
eval "$(bin/mainbus env <env>)"
```
