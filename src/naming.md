# Naming

Every installation uses the same names for components, hostnames, groups,
buckets and policies, so manuals and runbooks apply to all of them as
written.

## The rule

Components have plain names. A component is named by its upstream product
where it is one product (Forgejo, authentik, Longhorn, Vaultwarden,
KubeVirt), and by its function where it is several or where the function is
what the reader needs (monitoring, backups, networking).

The code IDs follow the plain names: namespaces, directories,
Kustomizations, Secrets, alerts, Ansible roles and variables, the keys of
`environment.yml` and the release file, and the login source (the button
"Sign in with MainBus" in Forgejo and Grafana). These pages cite an ID
exactly, in code format: "the platform database (namespace `mainbus-db`)".

## Names in use

| Name | What it is | Built on |
|---|---|---|
| MainBus | The platform | Everything below |
| Kubernetes | The cluster | RKE2 on openSUSE Leap Micro |
| Networking | CNI, load balancer addresses, ingress, cluster DNS, the VPN | Canal, kube-vip, Traefik, CoreDNS, wg-portal |
| Automation | Install, upgrade, maintain | Ansible, run by `mainbus` |
| GitOps | The cluster's desired state, from Git | Flux, through the Flux Operator |
| Git hosting, CI, registry | Repositories, pipelines, images and packages | Forgejo, Forgejo Actions (Forgejo Runner, BuildKit and MainBus's own spawner in Rust), Forgejo's registry |
| Storage | Persistent volumes | Longhorn |
| The platform database ("the database", `db`) | PostgreSQL for the platform's tools | CloudNativePG |
| Backups | The backup gateway in the cluster and the backup store outside it | rclone (`serve s3` over crypt), Garage in the local environment, a provider's S3 elsewhere |
| Secrets and certificates | Machine secrets, certificates, the platform CA | SOPS and age, cert-manager, mainbus-ca |
| Identity | Users, groups, sign-in for every tool and the Kubernetes API | authentik |
| Password manager | Passwords for people | Vaultwarden |
| Monitoring | Metrics, logs, alerts, dashboards | Prometheus, Alertmanager, Grafana, Loki, Alloy |
| VMs | Virtual machines | KubeVirt and CDI |
| Mail Relay | Outbound mail | Postfix |
| Cluster UI | Workloads, events, Flux state in the browser | Headlamp |
| The MainBus UI | Links to every tool, support, customer namespaces and backups | MainBus's own (Rust) |
| VPN leavers | Removes the VPN peers of people who left | MainBus's own (Rust) |

## BYOC (bring your own cloud)

The customer provides the infrastructure and pays its provider directly: the
installation runs in the customer's own cloud account or on its own servers,
and MainBus is operated on it.

## Self-healing and high availability

Two terms for how a component survives a failure:

- **Self-healing:** the component runs as one pod. After a failure the pod
  is restarted or moved to another node without anyone acting, after a short
  interruption. Examples: the password manager, the VPN, Git hosting, logs.
- **High availability (HA):** the component runs as several pods, so one can
  fail while the others keep serving. Examples: Identity, the platform
  database, the Cluster UI, the MainBus UI, dashboards and metrics.

[Replication](replication.md) lists every component, with the interruption
to expect.

## The backup bucket

The backup bucket of an environment is named `mainbus<env>`: the
environment's name with its hyphens left out, 3 to 63 lowercase letters and
digits. The example environment `hcloud1` uses `mainbushcloud1`, the sample
`hcloud-sample` uses `mainbushcloudsample`.

The name has no hyphen because the Hetzner Object Storage console does not
accept one in a bucket's name. Every provider follows the same convention.
Other Hetzner objects accept hyphens and are named `mainbus-<env>`
([Hetzner Cloud](hcloud.md)).

On Hetzner Cloud and AWS, `mainbus up` refuses a `backup_store.bucket` that
breaks the rule (`mainbus_hcloud_problems` in
`ansible/filter_plugins/mainbus_env.py`, `mainbus_aws_problems` in
`ansible/filter_plugins/mainbus_aws.py`). On libvirt the rule is a
convention: Garage also accepts hyphens.

**On AWS a name can be taken.** S3's bucket names are global across every
AWS account. Where `mainbus<env>` is taken, `backup_store.bucket` may add at
most 8 lowercase letters or digits after it, and `logs.bucket` follows it.

MainBus never trusts the name alone. Every S3 request carries
`x-amz-expected-bucket-owner` with `aws.account_id`, so a bucket of that
name in another account fails the request (HeadBucket answers 403) instead
of receiving the backups, and the preflight names it
([AWS](aws.md#the-buckets)).

## The logs bucket

Loki's bucket, `logs.bucket`, is named `mainbus<env>logs`: the backup
bucket's name with `logs` after it, 3 to 63 lowercase letters and digits
([the logs component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-logs/README.md)).

| Environment | Logs bucket |
|---|---|
| `local` | `mainbuslocallogs` |
| `hcloud1` | `mainbushcloud1logs` |
| `aws1` | `mainbusaws1logs` |
| The samples | `mainbuslibvirtsamplelogs`, `mainbushcloudsamplelogs`, `mainbusawssamplelogs` |

- **It is never the backup bucket.** Loki deletes what its retention drops,
  and the backup bucket keeps every version under Object Lock on Hetzner
  Cloud and on AWS at stage `pre` and `prod`.
- **It is at the backup bucket's endpoint.** On Hetzner Cloud it is in the
  cluster project, and the backup bucket in the backup project
  ([Hetzner Cloud](hcloud.md#the-buckets)). On AWS it is in the same region,
  and its name is exactly the backup bucket's name and `logs`.
- **It is checked.** `mainbus up` refuses a wrong name on every provider
  (`mainbus_logs_bucket_problems`), and two environments that share a bucket
  at one endpoint (`mainbus_cross_env_problems`).

## Names on AWS

An environment's objects on [AWS](aws.md):

| Object | Name |
|---|---|
| The stack | `mainbus-<env>`, in `aws.region` |
| The bootstrap stack | `mainbus-<env>-iam`, deployed by hand |
| IAM users | `mainbus-<env>-cluster-read`, `-cluster-write`, `-cluster-failover`, `-backup-write`, `-backup-store`, `-logs-store` |
| The nodes' role and instance profile | `mainbus-<env>-node` |
| Security groups | `mainbus-<env>-nodes`, `mainbus-<env>-ingress` |
| The load balancer and its target groups | `mainbus-<env>`; `mainbus-<env>-http`, `-https`, `-api` |
| Elastic IPs (Name tag) | `mainbus-<env>-<node>`, `mainbus-<env>-vpn`, `mainbus-<env>-ingress` |
| Network interfaces | `mainbus-<env>-<node>` |
| The placement group | a name CloudFormation generates, tagged `Name` `mainbus-<env>` (in `provider.yml`) |
| The AMI | `mainbus-<env>-<raw image name without .raw.xz>-<YYYYmmddHHMM>` |
| Instances (Name tag) | `<env>-<node>` |
| Buckets | `mainbus<env>`, `mainbus<env>logs` (above) |

**Length.** An environment's name follows `^[a-z][a-z0-9-]{0,11}$`, at most
12 characters; only the samples in the code are longer. That fits AWS's limits: a target group's name has at most 32
characters, and `mainbus-<env>-https` adds 14 to the environment's name.

**Tags.** Every taggable object carries `mainbus/env=<env>`. The IAM
policies' denies use it to keep each environment's keys inside its own
objects. The other tags:

| Tag | On |
|---|---|
| `mainbus/node=<node>` | A node's interface, Elastic IP, instance, volumes and seed |
| `mainbus/role` | One of `server`, `root`, `data`, `images`, `seed`, `vpn`, `ingress`, `image` |
| `mainbus/first-boot=pending` | An instance during its first boot |
| `mainbus/os`, `mainbus/arch`, `mainbus/sha256`, `mainbus/disk-size` | The AMI and its snapshot |

**CloudFormation logical ids** come from the node names: `mainbus-node-1`
gives `MainbusNode1`, with `MainbusNode1Eni`, `MainbusNode1Address` and
`MainbusNode1AddressAssociation`.

## Hostnames

Every installation answers the same names under its own domain:

| Hostname | What | Key |
|---|---|---|
| `auth.<domain>` | Identity (authentik): sign-in for every tool and the Kubernetes API | `authentik` |
| `git.<domain>` | Git hosting, registry and CI (Forgejo): web, API, registry, support tickets | `forgejo` |
| `console.<domain>` | Cluster UI (Headlamp) | `headlamp` |
| `pass.<domain>` | Password manager (Vaultwarden) | `vaultwarden` |
| `grafana.<domain>` | Monitoring (Grafana) | `monitoring_metrics` |
| `vpn.<domain>` | The VPN's portal (wg-portal) | `wg_portal` |
| `ui.<domain>` | The MainBus UI: links to every tool, support | `mainbus_ui` |

`api.<domain>` is the Kubernetes API. It belongs to the cluster, not to a
platform tool, so it is not in this table.

**The names are fixed.** Only the domain differs between installations. The
names are not configurable per environment, so manuals, runbooks and support
answers apply to every customer as written.

**One source.** The names are written once, in `mainbus_hostnames` in
`ansible/inventory/group_vars/all.yml`, keyed by component (the key column).
Each reaches Flux in full as `<key>_host` (`git.<domain>` as
`${forgejo_host}`) through the ConfigMap `mainbus-environment`, which
`mainbus up` refreshes. The Ingresses, certificates, OIDC settings,
authentik's blueprints, CoreDNS, the nodes' `/etc/hosts` and the libvirt
network's DNS all read it. `mainbus test` fails if a manifest spells a name
itself.

## Group names

The customer's groups in authentik start with `customer-` and the operator's
with `mainbus-`. The prefix decides what a tool does with a group (the
groups claim, the invariant alert, the Kubernetes bindings), so choose a
group's name with care.

| Group | Term in these pages | Meaning |
|---|---|---|
| `mainbus-vpn-users` | the base group | Everybody at a customer: VPN and password manager. The one `mainbus-*` group a customer admin may fill |
| `customer-admins` | customer admins | The customer's one or two administrators |
| `customer-developers` | developers | Whoever builds and deploys: Kubernetes `edit` |
| `customer-viewers` | viewers | Whoever only looks: Kubernetes `view` |
| `mainbus-admins`, `mainbus-viewers` | the operator, the operator's read-only account | Operator only; the claim drops both for everyone else |

- "Developers" and "viewers" mean these groups, not Grafana's role "Viewer",
  which all three customer groups hold.
- "Read only" is the choice on a namespace's creation form, where developers
  get `view`.
- The customer chooses the names of a contractor's groups (`customer-<x>`).

## Network policies

Every NetworkPolicy and ClusterNetworkPolicy MainBus ships comes from Git,
applied by Flux from `platform/` or `layouts/`. It is named
`mainbus-<component>-<purpose>`, so a policy found on a cluster says whose
it is. No role, playbook or script creates one, apart from the short-lived
fixtures of the live checks, such as the public ingress probe's
`mainbus-canary`. Policies that a chart or Flux itself makes (Longhorn's,
Flux's own) keep their upstream names.

| Policy | Kind | What it does |
|---|---|---|
| `mainbus-customer-boundary` | ClusterNetworkPolicy | keeps customer pods away from the platform ([Security model](security.md#the-customer-boundary-from-the-operators-side)) |
| `mainbus-smtp-egress` | ClusterNetworkPolicy | no platform pod but the Mail Relay's reaches an SMTP port |
| `mainbus-alertmanager-ingress`, `mainbus-prometheus-ingress`, `mainbus-loki-ingress` | ClusterNetworkPolicy | named callers only for the monitoring stack's APIs |
| `mainbus-alertmanager-egress` | NetworkPolicy | where Alertmanager may send |
| `mainbus-traefik-ingress` | NetworkPolicy | who reaches Traefik's `vpn` entrypoint |
| `mainbus-datasource-filter` | NetworkPolicy | the data source filter: the nginx in front of Loki and Prometheus that Grafana's traffic goes through ([the metrics component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-metrics/README.md)) |
| `mainbus-mail-relay-isolation`, `mainbus-wg-portal-isolation`, `mainbus-vpn-dns-isolation`, `mainbus-vpn-leavers-isolation`, `mainbus-ui-isolation` | NetworkPolicy | each component's own ingress and egress |
| `mainbus-ci-default-deny`, `mainbus-ci-dns-and-traefik`, `mainbus-ci-job`, `mainbus-ci-cache`, `mainbus-ci-spawner` | NetworkPolicy | isolates CI runner jobs, the cache server and the spawner in `mainbus-ci` |
| `mainbus-flux-operator-metrics` | NetworkPolicy | the Flux Operator's metrics port |

## Reserved names

`int` is reserved: no platform hostname is `int.<domain>` or under it. The
subzone belongs to the customer's VPN-only applications.

Cluster DNS answers every name under `int.<domain>`, at any depth, with the
address of Traefik's VPN entrypoint, so `wiki.int.<domain>` needs no DNS
record. On libvirt the network's dnsmasq gives the nodes and the workstation
the same answer. A customer Ingress for such a name must use exactly the
`vpn` entrypoint
([Customer manual](customer-manual.md#vpn-only-applications-names-under-intdomain)).

`mainbus test` fails if a name in `mainbus_hostnames` falls under it.
