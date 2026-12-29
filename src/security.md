# Security model

What protects an installation, where the limits are, and which page
describes each piece. Who may do what in each tool is in
[Identity and access](identity.md).

## At a glance

| Area | In place | Limits |
|---|---|---|
| Exposure | Every platform tool behind a mandatory VPN; authentik never public; the API allowlisted to the operator's addresses | No WAF; DDoS protection is the provider's |
| Hosts | Immutable OS (openSUSE Leap Micro), SELinux on, an nftables input firewall, root SSH with keys only, updates only through `mainbus maintain` | No console login; no disk encryption |
| Network inside | A boundary that keeps customer pods away from the platform; NetworkPolicies on the sensitive platform components | No default policy in every platform namespace; egress restricted for SMTP only |
| Secrets | SOPS and age in Git, generated secrets, Secrets encrypted in etcd (RKE2's `aescbc`) | Static secrets, no short-lived credentials |
| PKI | A root CA outside the cluster, a one-year intermediate, both name-constrained to the installation's domain | No public certificates |
| Access | One sign-in (authentik), RBAC on groups, the operator's groups filtered out of other people's tokens, impersonation off | Second factor optional; no API audit policy |
| Backups | Encrypted before they leave the cluster; the store sees only ciphertext | The hop to the encrypting gateway is plain HTTP |
| Supply chain | Every version pinned (images by digest, installers and tools by checksum) | Release tags signed, images not; no vulnerability scanning |
| Assurance | Offline tests of the rules (`mainbus test`), smoke checks on the installation (`mainbus smoke`) | No external penetration test, no certification |

## Exposure

Two things are public: the ingress address (Traefik's `websecure`
entrypoint, for the components an environment sets `public` and for customer
applications) and wg-portal's UDP port. Everything else, authentik always,
is on Traefik's `vpn` entrypoint, reached only through the VPN
([Architecture](architecture.md#reaching-a-tool)). Git is over HTTPS only,
without SSH ([Customer manual](customer-manual.md#git-over-https-only)).

The API address and SSH answer only `firewall.operator_sources`, through the
[node firewall](node-firewall.md) and, on Hetzner Cloud and AWS, the
provider's firewall in front of the nodes.

MainBus has **no web application firewall**. If you need one, put it in
front of the installation (a CDN or a reverse proxy), not in the cluster.
Protection against network floods is the hosting provider's.

**Client addresses.** In the local environment kube-vip announces the
addresses, and the ingress and wg-portal Services use
`externalTrafficPolicy: Cluster`. An application behind Traefik, and
wg-portal, then see a node's address, not the client's. On Hetzner Cloud and
AWS the provider's load balancer sends ports 80 and 443 to Traefik with the
PROXY protocol, which Traefik trusts from the load balancer's address only,
so applications see the client's address
([the Traefik component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/traefik/README.md)).

## Hosts

- **openSUSE Leap Micro:** read-only root, transactional updates into
  snapshots, a failed boot rolled back. Nodes never update themselves; you
  patch them with `mainbus maintain` ([Node maintenance](maintenance.md)).
- **SSH:** root with keys only (`PasswordAuthentication no`). There is no
  root password and so **no console login**. If you are locked out, the last
  resort is the provider's rescue system
  ([Node firewall](node-firewall.md#locked-out)).
- **The node firewall:** its own nftables table on `input`, applied with an
  automatic rollback. A new node's first boot is open until the firewall's
  first apply, with only `sshd` (keys only) listening.
- **SELinux:** on, with RKE2 at `selinux: true`.

## Inside the cluster

### Every network policy comes from Git

Every NetworkPolicy and ClusterNetworkPolicy MainBus ships is in Git,
applied by Flux and named after its component
([Naming](naming.md#network-policies)).

### The customer boundary, from the operator's side

The ClusterNetworkPolicy `mainbus-customer-boundary` sits in Calico's Admin
tier (priority 100), which Canal enforces before any Kubernetes
NetworkPolicy. It covers every namespace labelled
`mainbus.hardstaq.com/layer: customer` and judges egress only.

The rules, in order: cluster DNS, Traefik's public entrypoints and the two
exceptions below, all `Pass`; then `Deny` for every platform namespace.
`Pass` hands the packet to the customer's own NetworkPolicies, which can
only close further. The customer's view is in the
[Customer manual](customer-manual.md#network-what-reaches-what).

The two exceptions, and what each exposes:

- **`vpn-entrypoint`:** Traefik's `vpn` port, so a customer application can
  sign in with authentik as `auth.<domain>`. Every host on that entrypoint
  is reachable from customer pods, each behind its own sign-in. That
  includes **the local break-glass logins**: Grafana's login form, Forgejo's
  `mainbus-admin` (also over Git HTTPS), wg-portal's administrator and
  Vaultwarden's `/admin`. They ask for their password alone, without
  authentik's second factor. Forgejo content that a user made public is
  reachable too.
- **`customer-backup-gateway`:** the customer backup gateway's S3 port, for
  customer databases' archives. Its key is one per installation and reaches
  every customer namespace's archives. The process behind the port holds the
  store's whole-bucket key and the encryption keys
  ([Backups and restore](backups.md#the-customer-backup-gateway)).

The boundary does not cover:

- **The nodes' own ports.** The boundary judges pods. A node's own listeners
  (etcd, RKE2's supervisor, the kubelet, Alloy's HTTP server) answer on the
  node's address, which the boundary leaves open, and the node firewall
  admits a pod's traffic as the node's. Each has its own authentication,
  except Alloy's.
- **Multus** secondary interfaces.
- **Egress to the internet** from customer pods, SMTP included. For platform
  pods, the ClusterNetworkPolicy `mainbus-smtp-egress` closes the SMTP ports
  in every namespace that is not a customer's, except the Mail Relay's and
  `kube-system`.

Customer pods run at a priority below the platform's, so under resource
pressure a platform pod wins
([Customer manual](customer-manual.md#your-namespaces)).

## Secrets and encryption

| What | Encrypted | Notes |
|---|---|---|
| Secrets in Git | Yes, SOPS with age | [Secrets](secrets.md) |
| Secrets in etcd | Yes, `aescbc`, RKE2's default | See below |
| Backups | Yes, before they leave the cluster | The store sees no name or byte in clear ([Backups and restore](backups.md#what-is-encrypted-where)) |
| Node disks, Longhorn volumes | **No** | An encrypted node disk needs unlocking at every reboot. Longhorn's encrypted volumes are not configured |
| Pod traffic between nodes | Depends on the provider | Hetzner Cloud: WireGuard, required. AWS: by the hardware on the supported instance families, WireGuard on others. Local (libvirt): **no**, unless `network.encrypt_pod_traffic` is set before the first start ([Node firewall](node-firewall.md#pod-traffic-encryption)) |
| Traffic to the backup gateway | **No** | Plain HTTP inside the cluster. Where pod traffic is in clear, someone on the node network can read backups on their way to the gateway |

**What `aescbc` protects.** It protects an etcd data directory, snapshot or
disk image that is read on its own. The key is a file on every server, and
RKE2 also keeps it in etcd's bootstrap data, encrypted with the cluster
token. A snapshot together with the cluster token is therefore enough to
read the Secrets. Anyone who reads Secrets through the API, or has root on a
server, gets them decrypted. etcd snapshots go to the backup store, where
the gateway encrypts them.

## The platform CA

cert-manager signs every platform certificate with the ClusterIssuer
`mainbus-ca`.

| | Root | Intermediate |
|---|---|---|
| Key | ECDSA P-256 | ECDSA P-256 |
| Valid | 10 years | One year, renewed by `mainbus up` when less than 90 days are left |
| Where the key is | On the workstation, encrypted to the environment's age key; never in the cluster, never in clear on disk, not on a hardware key | In the Secret `cert-manager/mainbus-ca`, the only CA key in the cluster |
| Made | On the workstation | On the workstation, signed by the root, `CA:true` with `pathlen 0` |

A stolen etcd backup, or a reader of that Secret, gets a key that is valid
for at most a year and cannot make further CAs.

**Name constraints.** Both certificates carry a critical `nameConstraints`:
permitted DNS `<domain>` (the domain and every name under it), every IP
address excluded. Every device that ran `mainbus trust-ca` trusts this root.
The constraints limit a leaked key to impersonating that one installation,
instead of any name on the internet.

**After `mainbus down` and `up`** the cluster gets new Secrets but the same
root, so browsers keep trusting it. A root inside the cluster would be a new
CA at every rebuild. To replace a root without constraints, see
[What the operator keeps](operator-records.md#replacing-the-root-ca).

**Who can read the key.**
[platform/mainbus-ca/key-readers.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/mainbus-ca/key-readers.yaml)
names every subject with a reason: cluster administrators, cert-manager and
its cainjector, Flux's controllers, RKE2's chart install Jobs and a few
more. `mainbus ca-key-readers -e <env>` compares a live cluster's RBAC with
it and fails on any subject the file does not name.

**Who can sign with it.** cert-manager's default approver approves every
request, and Kubernetes' `admin` and `edit` include creating Certificates.

- In customer namespaces two admission policies narrow it: an issuer only of
  cert-manager's own kinds, `mainbus-ca` only for names under `<domain>`,
  and never a platform hostname, `api.<domain>` or a wildcard covering one.
- Outside customer namespaces, anyone with `admin` or `edit` can have any
  name signed. Clients refuse a name outside `<domain>` through the name
  constraints, but not a platform name. Grant those roles there with care.

**A customer certificate for a platform host.** Traefik picks the
certificate it serves by the names in it, across every namespace, so a TLS
Secret that a customer wrote by hand for a platform hostname could be served
for that host. No admission policy can read a certificate inside a Secret.
`mainbus smoke` detects it, because it fetches every platform host trusting
only the MainBus root. Nothing prevents it, so run the smoke checks
regularly.

## Least privilege of MainBus's own components

- authentik's server and worker, the backup gateway and the weekly etcd copy
  run without a Kubernetes token.
- The Barman Cloud plugin's chart RBAC is off, because it would grant every
  Secret of the cluster, the CA's key included. A ClusterRole of MainBus's
  own gives the plugin what it uses, and on Secrets only a Role on
  `backup-s3` where a database is backed up.
- kube-state-metrics runs without its `secrets` collector. Grafana's
  sidecars read ConfigMaps only, and the Prometheus Operator reads Secrets
  in `mainbus-monitoring` only. Alloy has no cluster-wide Secret access.
- Headlamp's ServiceAccount is bound to nothing: it calls the API with the
  signed-in person's own token.
- The MainBus UI holds no write right of its own in Kubernetes: it writes
  with the person's token, or commits to Git.
- authentik's own service accounts are in
  [Identity and access](identity.md#service-accounts-of-mainbuss-own-jobs).

**The nodes' registry credential can push.** Every node pulls MainBus's own
image from the installation's Forgejo registry as the machine account
`mainbus-images`, whose password is in `/etc/rancher/rke2/registries.yaml`
on every server. Its team has write access to packages, so whoever reads
that file can push to the operator's packages. The workloads pin the image
by digest, so a pushed tag does not replace what runs.

## Who reads the logs

Everybody with Grafana reads every namespace's logs and metrics. What bounds
it:

- **Redaction.** The collector replaces credentials in log lines before they
  leave the node
  ([the collector component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-collector/README.md)).
- **No deletes.** Loki's deletion API is off (`deletion_mode: disabled`), so
  nobody can erase the trail. Retention still applies.
- **Query limits,** among them `max_query_length` and `max_query_range` of
  168 h, so one reader cannot exhaust Loki.
- **The data source filter.** Grafana's data source proxy would pass any GET
  a Viewer types to Loki or Prometheus, including `/ingester/shutdown`,
  which stops Loki's writes. The filter in front of them,
  `mainbus-datasource-filter`, lets through only the query paths, and
  ClusterNetworkPolicies admit only named callers to Loki, Prometheus and
  Alertmanager.
- **No Editor role.** It would add contact points, alert rules and
  dashboards kept in Grafana's database. `mainbus test` refuses any role but
  Admin and Viewer.

Log retention is counted in days (`logs.retention`, at least 7 days at stage
`prod`). If an audit asks for months, plan a log archive of your own.

## The operator's access

The operator's access is full and permanent. It is not granted on demand,
and the customer cannot switch it off. The operator's account is named
clearly, and its actions appear in every tool's logs like anyone else's.
MainBus sets no Kubernetes API audit policy
([Cluster access](cluster-access.md#api-audit-logging)).

## Supply chain

- **Pinned:** every upstream version in one release file per release. Images
  by digest; installers, the Flux Operator manifest, the OS image and the
  workstation tools by checksum; vendored manifests by sha256; dashboards
  vendored ([Releases and versions](releasing.md)).
- **Signatures:** release tags are signed; MainBus's own image is not.
  [Verifying a release](releasing.md#verifying-a-release) says how to check
  what you run.
- **Upstream registries.** Every image but MainBus's own comes from an
  upstream registry (Docker Hub, `ghcr.io`, `quay.io`, `registry.k8s.io`,
  `code.forgejo.org` and others), with no mirror or pull-through cache. A
  registry outage, or Docker Hub's limit on anonymous pulls, can keep a pod
  from being rescheduled or a fresh installation from finishing.

## No phone-home

These are switched off:

- authentik's error reporting, update check and startup analytics. Avatars
  are initials, so there are no Gravatar lookups.
- Grafana's reporting and update checks.
- Loki's and Alloy's usage reporting.
- Vaultwarden's website icon downloads and push relay.

The exceptions:

- **Longhorn's upgrade checker** is at Longhorn's default, which is on:
  Longhorn asks its project for new versions.
- **Forgejo Actions** resolve `uses:` against `data.forgejo.org`.
- **Vaultwarden's `/admin/diagnostics` page** contacts outside services when
  an administrator opens it.

These are settings, not a network rule: egress is open except for SMTP.

## What the platform does not include

- **Policy and detection.** Admission rules use Kubernetes' built-in
  ValidatingAdmissionPolicies, without an external policy engine. There is
  no vulnerability scanning and no runtime threat detection. Run your own
  where you need them.
- **Processes.** MainBus defines no incident response or breach notification
  process for an installation. Agree on them between operator and customer in
  the service contract. How to report a vulnerability in MainBus, and which
  versions receive fixes, is in
  [SECURITY.md](https://github.com/hardstaq/mainbus/blob/v0.2.0/SECURITY.md).
