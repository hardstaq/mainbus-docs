# Components

What each MainBus component does, the open-source project it is built on,
and why that project was chosen over the alternatives.

Components have plain names ([Naming](naming.md)). The licence of each one,
and what it asks of MainBus, is in [Licences](licences.md).

## Kubernetes

- **Function:** Kubernetes cluster.
- **Open-source base:** RKE2 on openSUSE Leap Micro nodes, Multus enabled.

### RKE2

RKE2 has a small footprint. OKD, the main alternative, needs three
control-plane nodes at 4 vCPU, 16 GB of RAM and 120 GB of disk each before
any workload runs. RKE2 also fits the layer model (Ansible configures the
hosts and installs the cluster, GitOps takes over; OKD manages its hosts
itself), has a predictable lifecycle (about 14 months per minor) and secure
defaults (CIS profile, FIPS 140-2 crypto, SELinux). OKD publishes no
end-of-life dates.

The local environment runs the same RKE2 as every other installation.
MainBus does the upgrade work that OKD's cluster version operator would do,
with `mainbus maintain` ([Node maintenance](maintenance.md)). The manifests
avoid OpenShift-only resources.

### openSUSE Leap Micro

Leap Micro is immutable: a read-only root, atomic updates into snapshots
with automatic rollback, no configuration drift and a small attack surface.
Harvester builds on the same base (RKE2, KubeVirt, Longhorn, Canal). Rocky
and Alma have a weaker rollback and no protection against drift.

What to know before you choose it:

- Leap Micro is **not in RKE2's official support matrix**; SUSE Linux Micro
  6.0 to 6.2 is. MainBus certifies its releases on Leap Micro nodes
  ([Releases and versions](releasing.md)). SUSE Linux Micro is the commercially
  supported variant for a customer who wants vendor support.
- A package change needs a reboot. Debugging uses a toolbox container.
- GPU passthrough is out of scope.
- RKE2, the operating system and Longhorn all come from SUSE. All are open
  source, and plain CSI volumes and S3 are the way out.
- Third-party agents (EDR, backup) go inside customer VMs, not on the nodes.
  If a customer's policy requires EDR on the hypervisor, settle it before
  the installation.

## Networking

- **Function:** Networking.
- **Open-source base:** Canal, kube-vip for the control-plane VIP and
  LoadBalancer services, Traefik ingress (RKE2 default) with a public and a
  VPN entrypoint, CoreDNS, and a mandatory VPN (wg-portal, WireGuard).

**Canal.** Canal with Multus is RKE2's default and what Harvester ships with
KubeVirt. Calico's engine enforces the NetworkPolicies. Cilium offers a
kube-proxy replacement and Hubble's flow visibility, but departs from that
stack and has caveats for KubeVirt. With Canal there is no flow visibility
of that kind, and pod traffic between nodes is VXLAN in clear unless
`network.encrypt_pod_traffic` (flannel's WireGuard backend) is set before
the cluster's first start
([Node firewall](node-firewall.md#pod-traffic-encryption)).

**kube-vip.** One static pod per server holds the control-plane VIP and
announces LoadBalancer Services by ARP. It allocates nothing: a Service gets
an address only by naming it in the annotation `kube-vip.io/loadbalancerIPs`,
from `loadbalancer.addresses` in `environment.yml`. There is no cloud
provider and no IPAM controller to run. ARP needs layer 2; on routed cloud
networks the provider's load balancer or floating address takes that role
([Hetzner Cloud](hcloud.md), [AWS](aws.md)).

**Traefik.** RKE2's bundled chart, configured by a `HelmChartConfig` and not
installed by Flux. `allowCrossNamespace` and ExternalName Services are off
([the Traefik component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/traefik/README.md)).
Its entrypoints:

| Entrypoint | Port | Use |
|---|---|---|
| `web` | 80 | Redirects to HTTPS only |
| `websecure` | 443 | Public |
| `vpn` | container port 8444, no host port | Reached only through the ClusterIP Service `traefik-vpn` |

> **Note:** Traefik's default read timeout of 60 seconds applies. A request
> not read whole in 60 seconds is ended, which cuts slow uploads: a large
> Git push or LFS object, or a large Vaultwarden attachment on a slow link.
> WebSockets are not cut.

**wg-portal and the mandatory VPN.** Every platform tool is behind a VPN in
every installation. wg-portal is one pod with kernel WireGuard, which is
faster than a userspace implementation. It keeps its state in the platform
database, signs people in through authentik by group, and hands out peers as
a file, a QR code or a mail. Its UDP endpoint is the only public port it
adds. The alternatives were wg-easy, Headscale, NetBird, Firezone, Defguard
and plain WireGuard. The path of a request is in
[Architecture](architecture.md#reaching-a-tool).

## Automation

- **Function:** Automation, alternative to AAP.
- **Open-source base:** Ansible run from the `mainbus` CLI, no separate
  controller.

Playbooks run from the operator's workstation through the `mainbus` CLI,
with Git history and run logs as the audit trail. A controller product would
be one more service: AWX is heavy and has had no release since 24.6.1,
Semaphore Community has no SSO, and modern SSO in Rundeck needs the paid
edition. Why Ansible covers provisioning too is in
[Architecture](architecture.md#why-ansible-provisions-too).

## GitOps

- **Function:** GitOps.
- **Open-source base:** Flux via the Flux Operator.

Flux is chosen over Argo CD for four reasons:

- **Footprint:** controllers only, about 150 MB, against about 500 MB or
  more for Argo CD's API server, repository server, controller, Redis and
  Dex.
- **Native SOPS decryption,** which solves bootstrap secrets with no extra
  component.
- **`dependsOn` with health checks,** for a platform of many components in a
  fixed order.
- **Real Helm releases** that a customer can inspect and roll back with
  `helm`. Argo CD renders Helm as plain templates.

Flux has no UI of its own here: Headlamp's Flux plugin shows its state.
Fewer engineers know Flux, so cover it in a handover. Helm values and
Kustomize overlays carry over to Argo CD if a customer needs it. How Flux is
wired is in [Architecture](architecture.md#how-gitops-is-wired).

## Git hosting

- **Function:** Git hosting.
- **Open-source base:** Forgejo, tracking LTS releases.

One Forgejo serves Git, Actions and the package and container registry. It
starts on 1 core and 512 MB, where GitLab CE's baseline is 8 vCPU and 16 GB.
A non-profit (Codeberg e.V.) governs it, with no paid edition to move
features into, unlike GitLab CE (open core) and Gitea (a company with an
Enterprise edition). It has explicit LTS releases, and Actions with OIDC
tokens, schedules and ephemeral runners.

How it is set up
([the Forgejo component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/forgejo/README.md)):

- **Data.** Forgejo runs rootless. Its database is on the platform database;
  repositories, packages and LFS are on the Longhorn volume `forgejo-data`,
  which is backed up.
- **Sign-in.** People sign in through authentik (the login source
  `MainBus`). Accounts are created at the first sign-in, and administrators
  come from `mainbus-admins`. The local account `mainbus-admin` is the
  break-glass. The sidecar `login-source` registers the login source, so
  Forgejo starts while authentik is down
  ([Identity and access](identity.md#when-authentik-is-down)).
- **Access.** Git over HTTPS only (`DISABLE_SSH`) and no self-registration.
  New users and organisations are `limited` by default, seen only by
  signed-in users.
- **Accounts.** Every authentik user gets an account, because Forgejo is the
  support channel. Limits apply per owner
  ([Environments](environments.md#the-forgejo-section)).
- **Secrets.** MainBus generates Forgejo's `SECRET_KEY` and JWT secrets and
  keeps them encrypted in Git, so a restored database can be decrypted.
- **Actions** resolve `uses:` against `data.forgejo.org`, an outside
  dependency.
- **One replica** (`Recreate`). An upgrade or a node failure is a short
  outage ([Replication](replication.md)).

> **Note:** A user removed from authentik keeps the access tokens they made
> in Forgejo, which Forgejo does not check against authentik.

## CI

- **Function:** CI/CD pipelines.
- **Open-source base:** Forgejo Actions, its jobs on runners in
  `mainbus-ci`: Forgejo Runner (ephemeral, one job per pod), rootless
  BuildKit for images, and MainBus's own spawner
  ([the CI runners component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/ci-runners/README.md)).

## Registry

- **Function:** Container and package registry.
- **Open-source base:** Forgejo's built-in container and package registry.

## Storage

- **Function:** Persistent volumes.
- **Open-source base:** Longhorn: replicated block storage, migratable
  volumes for KubeVirt, native backups to S3.

Longhorn runs with the V1 engine, the combination Harvester runs. It fits
the footprint and brings native incremental backups to S3. Rook and Ceph
have a large footprint and need real Ceph knowledge for a recovery. With
local volumes only, a lost node is lost data. The V2 engine (SPDK) is not
used: it dedicates CPU cores and needs hugepages.

Limits
([the Longhorn component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/longhorn/README.md)):

- **Network policies.** `networkPolicies.enabled` is off. The chart's policies
  for Longhorn's internal traffic are on: they admit the manager's API port
  9500 and the instance-managers' iSCSI port 3260 from Longhorn's own pods
  only. Who reaches port 3260 can read and write the blocks of the volumes
  attached on that node. A node always reaches its own instance-manager, so
  volumes attach.
- **Resource requests.** longhorn-manager, longhorn-global-manager, the seven
  CSI containers and instance-manager have resource requests. Neither the chart nor Longhorn
  has a setting for longhorn-ui, the driver deployer, engine-image,
  share-manager and the Jobs.
- **Memory pressure.** instance-manager's request is CPU only, so the
  kernel's OOM killer picks it almost first (an OOM score adjustment of
  999). Losing it fails every volume attached on that node.
- **Metrics** are not scraped, because their port is Longhorn's
  unauthenticated API. Volumes are watched from their state, disks from the
  nodes' filesystem metrics ([Monitoring and logs](monitoring.md)).
- **Over-provisioning** is 200%, so watch `MainBusLonghornDiskFillingUp`,
  not Longhorn's scheduling, for a disk that is filling.
- **No volume encryption**
  ([Security model](security.md#secrets-and-encryption)).
- **PostgreSQL on Longhorn** stores every write twice over
  ([Replication](replication.md#the-platform-database)).

## Platform database

- **Function:** PostgreSQL, for the platform and as a service for customer
  applications.
- **Open-source base:** CloudNativePG: one shared platform cluster,
  separate clusters per customer application.

One shared cluster inside Kubernetes keeps the footprint and the number of
services low. Each component has its own database and role, and customer
applications never use it. Every component takes a connection string, so a
managed PostgreSQL could replace it. Highly available PostgreSQL outside
Kubernetes would be several services (Patroni, its etcd, HAProxy or a
floating address, pgBackRest) on extra machines outside GitOps.

How it is set up
([the database component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/README.md)):

- Three instances with required anti-affinity (one per node), automatic
  failover and a switchover on updates.
- Data and WAL on separate volumes.
- Connections with `sslmode=require` (not `verify-full`).
- No network superuser (`enableSuperuserAccess: false`). Superuser access is
  `kubectl cnpg psql` with cluster-admin.
- authentik reaches it through a PgBouncer pooler.

Limits:

- Replication is asynchronous, so a failover can lose the last committed
  transactions
  ([Replication](replication.md#the-platform-database)).
- A PostgreSQL major upgrade reaches every platform component at once.

**A new replica waits for a checkpoint.** CloudNativePG clones a new replica
with `pg_basebackup` and without `--checkpoint=fast`, so the join waits for a
spread checkpoint on the primary: up to `checkpoint_completion_target` x
`checkpoint_timeout`, about four and a half minutes with the defaults. This
happens only for a new instance volume (a fresh `mainbus up`, a scale-up, a
lost volume), not in `mainbus maintain` or `mainbus rebuild`.

The `db` health check needs the primary and one replica, so on a fresh
installation authentik, Forgejo, Vaultwarden, wg-portal and the step of
`mainbus up` that waits for authentik all wait for that first join. Let it
finish, or run a manual `CHECKPOINT;` on the primary, which releases it
within a second. The upstream request for a fast checkpoint on joins is
[cloudnative-pg#11728](https://github.com/cloudnative-pg/cloudnative-pg/issues/11728).

## Backups

- **Function:** Backup and recovery.
- **Open-source base:** No extra service: RKE2 etcd snapshots, Longhorn
  volume backups and CloudNativePG WAL archiving, all to external
  S3-compatible object storage. Cluster configuration is restored from Git.

The object store is outside the cluster and reached only through an
encrypting gateway inside it (rclone's `serve s3` over a `crypt` remote), so
the store never sees a name or a byte in clear. Only what cannot be rebuilt
from Git is backed up.

One gateway replaces encryption per layer, which would need three
mechanisms: Longhorn encrypts only encrypted volumes, Barman offers only
server-side encryption that the store sees, and etcd snapshots have none. A
bucket inside the cluster would not survive the cluster. MinIO as the
gateway is heavier and its community edition is in maintenance; s3proxy, a
JVM, needs several times the memory. Details and limits are in
[Backups and restore](backups.md).

## Secrets and certificates

- **Function:** Machine secrets and certificates.
- **Open-source base:** SOPS with age for encrypted secrets in Git,
  cert-manager, and the private platform CA (`mainbus-ca`).

The platform CA's root stays outside the cluster
([Security model](security.md#the-platform-ca)). How encrypted secrets flow
from Git into Kubernetes is in [Secrets](secrets.md).

## Identity

- **Function:** Identity and access; source of truth for users and groups.
- **Open-source base:** authentik.

One authentik service covers its own directory, OIDC and SAML, and can sync
from AD and LDAP, sign people in from Entra ID or Google and serve LDAP to
legacy devices. It uses about 750 MB for server and worker and needs no
Redis. The alternatives:

| Alternative | Why not |
|---|---|
| Keycloak | Heavier, about 1.25 GB per instance, and cannot serve LDAP. It is the fallback |
| FreeIPA with Keycloak | FreeIPA is six subsystems on machines outside the cluster, and its CA duplicates the platform CA |
| Authelia with LLDAP | Three moving parts, no SAML and no Entra ID upstream |
| Zitadel | Controlled by its vendor, relicensed from Apache 2.0 to AGPL |
| Pocket ID, Canaille | Passkeys only, or a young project |

**Replacing it.** A company controls authentik, with an MIT core and a
public commitment that no open-source feature becomes Enterprise-only.
Every component reaches authentik only through OIDC, SAML or LDAP, so
Keycloak can replace it by reconfiguring the clients and migrating the
users.

**Federation.** MainBus does not configure federation with a customer's
directory, although authentik has it
([Identity and access](identity.md#federation-with-a-customers-directory)).

## Cluster access and cluster UI

- **Function:** Kubernetes sign-in through authentik for the command line and the
  browser; a web UI for workloads, events and Flux state; RBAC on authentik
  groups.
- **Open-source base:** Headlamp, replaceable.

Headlamp gives people a way into the cluster without the command line. It
runs in the cluster, signs in through authentik, holds no rights of its own
and calls the API with the person's own token. The API server trusts
authentik as an issuer, so the same sign-in serves kubelogin.

The alternatives: Kubernetes Dashboard (its project points to Headlamp as
its successor), Rancher (its own authentication, several GiB, built for many
clusters), Portainer (its own users, a paid edition) and desktop tools
(every user installs something; Lens is paid for companies).

Limits: a viewer's cluster overview stays partly empty (`view` has no
Nodes). A pending OIDC sign-in, and what renews a session, are held in the
memory of one pod, so Traefik's sticky cookie keeps a browser on that pod
([Replication](replication.md)).

## Password manager

- **Function:** Password manager for people.
- **Open-source base:** Vaultwarden; official Bitwarden
  Enterprise as an option.

Vaultwarden is light, free and works with the official Bitwarden clients.
Self-hosting the official Bitwarden server needs an Enterprise licence per
user. It is an option for a regulated customer who needs directory sync,
audited software and a vendor, with the customer holding the licence.

People sign in only through authentik
([Identity and access](identity.md#how-each-tool-signs-in-and-its-break-glass)).
Limits:

- Vaultwarden is not the official project and has not had Bitwarden's
  third-party audits.
- There is no AD or LDAP sync, so review a leaver's account by hand.
- One replica (`Recreate`): about 40 seconds down per rollout.
- Mobile apps sync only with the VPN up.

## Monitoring

- **Function:** Metrics, logs, alerting.
- **Open-source base:** Prometheus, Alertmanager, Loki, Grafana; Grafana
  Alloy as the only collector.

Grafana Alloy collects both metrics and logs. Alertmanager sends to the
environment's webhook. The stack, the dashboards and what is watched are in
[Monitoring and logs](monitoring.md).

## Support

- **Function:** Operator support and ticket tracking.
- **Open-source base:** Forgejo (`mainbus-support/support` repository).

Every installation has the organisation `mainbus-support` with the
repository `support`, created by a Job through GitOps. A ticket is an issue,
with forms (incident, request, question) and scoped labels (`type/*`,
`priority/p1` to `p4`). Every signed-in user can read and open issues.
`mainbus-admins` own it and get mail on new issues.

Mail is the fallback, shown under authentik's sign-in and in the manuals.
Use it when the installation is down, because its support channel is then
down too ([Customer manual](customer-manual.md#getting-help)).

There are no internal notes, no SLA timers and no mail-to-issue, and a
ticket of priority 1 pages nobody.

## VMs

- **Function:** Virtual machines (optional per environment).
- **Open-source base:** KubeVirt and CDI (with Multus from Kubernetes and
  migratable volumes from Longhorn); community KubeVirt plugin in Headlamp.

VMs run on the same cluster as containers, which is less flexible than a
classic hypervisor. Each VM is QEMU and KVM in a pod, CDI imports disks, and
Longhorn gives migratable ReadWriteMany block volumes. KubeVirt's and CDI's
operators bring their own ServiceMonitors and upstream alerts
([Alerts](alerts.md)).

Limits
([the VM component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/vms/README.md)):

- VM disks are not in the nightly backup (`longhorn-migratable` joins no
  backup group). Back up the data inside the VM.
- Plan for VM downtime during node maintenance.
- Run a VM with your own image on a non-production environment before you
  rely on the component.
- VMs use the pod network only. Multus is installed, without a bridge for
  VMs.
- The UI has no VNC console.

## Mail Relay

- **Function:** Outbound mail of the platform.
- **Open-source base:** Postfix in relay-only mode.

One relay in the cluster submits to the environment's upstream provider on
port 587 with STARTTLS, a verified certificate and authentication.
Components send to it inside the cluster without credentials. It has no
mailboxes, receives nothing and does not use port 25. DKIM signing stays
with the upstream.

The relay keeps the upstream credential in one place, queues mail while the
provider is unreachable, and makes a change of provider one value and one
secret. Delivering directly would need port 25, a clean address, reverse DNS
and bounce handling. Microsoft 365 is retiring basic
authentication for SMTP AUTH, and its relay connector excludes applications
hosted by third parties.

A customer installation uses the customer's own provider, or a transactional
provider on the customer's domain
([Environments](environments.md#the-mail-section)).

Limits:

- It is reachable inside the cluster only, for one sender domain, with plain
  SMTP inside the cluster.
- Only authentik, Forgejo, the monitoring stack, Vaultwarden and wg-portal
  may send through it. Customer applications cannot. No other platform pod
  reaches an SMTP port at all
  ([Security model](security.md#the-customer-boundary-from-the-operators-side)).
- Each of its two replicas has its own queue, so mail queued on a pod whose
  node is down waits for that node.
- It has no metrics of its own ([Monitoring and logs](monitoring.md)).

## MainBus UI

- **Function:** The first page a person opens, at `ui.<domain>`.
- **Open-source base:** MainBus's own program, in Rust, with a short list of
  pinned crates.

The MainBus UI
([the component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ui/README.md)):

- signs people in through authentik (OIDC authorization code with PKCE, a
  confidential client);
- links to every tool with its function;
- has a support page that works without sign-in;
- creates customer namespaces as a commit to the customer repository, as the
  Forgejo machine account `mainbus-ui`;
- has backups pages that act with the person's own token.

It uses no JavaScript, and its Content-Security-Policy forbids scripts. The
session is a stateless signed cookie valid for 12 hours. Signing out ends
the UI's session, then authentik's.

## Customer namespaces

- **Function:** The customer's own namespaces, self service through Git.
- **Open-source base:** Kubernetes' admission policies and Calico's
  ClusterNetworkPolicy, applied by Flux: no extra controller.

A customer administrator creates `c-<name>` in the MainBus UI, which commits
it to `mainbus-operator/customer-objects` in Forgejo. Flux applies that
repository with a ServiceAccount that may only create namespaces,
ResourceQuotas, LimitRanges and RoleBindings of the built-in `admin`, `edit`
and `view` roles to `oidc:customer-*` groups.

ValidatingAdmissionPolicies enforce these rules, whoever wrote the object:

- the format of the name;
- Pod Security `baseline` enforced and `restricted` warned;
- exactly one quota and one LimitRange before any pod;
- no LoadBalancer or NodePort Service;
- Ingresses only on `websecure` and `vpn`, never for a platform hostname;
- certificates from `mainbus-ca` only for names under `<domain>` that are
  not platform names.

A MutatingAdmissionPolicy gives every customer pod the PriorityClass
`mainbus-customer` (value -1000, never preempting), and any other class is
refused, so under pressure a platform pod wins. Only the operator deletes a
namespace, by hand.

See [the customer namespaces component](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/customer-namespaces/README.md)
for the details and the [Customer manual](customer-manual.md#your-namespaces)
for the customer's view.
