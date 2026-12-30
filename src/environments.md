# Environments

An environment is one cluster and everything MainBus manages on it. This page is the reference of its configuration file, `environment.yml`, of the repository that holds it and of the commands that act on it.

Everything that differs between environments is written once, in that file. Everything else is shared code that reads it. The examples use the environments `local` (libvirt, on a workstation), `hcloud1` (Hetzner Cloud) and `aws1` (AWS).

| To do this | Read |
|---|---|
| Create an environment | [Creating an environment repository](#creating-an-environment-repository) |
| Look up a setting | [The configuration file](#the-configuration-file) |
| Sign in and work with an environment | [Using an environment from the workstation](#using-an-environment-from-the-workstation) |
| Find out what a command does on your provider | [The commands by provider](#the-commands-by-provider) |

## What an environment is

| Path | What | Edited by hand |
|---|---|---|
| `environments/<env>/inventory/environment.yml` | **The configuration file**: every value that differs between environments, as plain data, and the environment's hosts | Yes |
| `environments/<env>/inventory/group_vars/hypervisor/typed_secrets.yml` | The secrets the operator types in: file, name, namespace and keys, never their values ([Adding a secret](secrets.md#adding-a-secret)) | When a component needs one |
| `.sops.yaml`, the rule for `^clusters/<env>/` | Which age key encrypts the environment's secrets. `mainbus secrets-init` writes the recipient | Once, to add the rule |
| `environments/<env>/.secrets/` | Keys and state on the workstation: SSH key, Flux deploy key, Flux code key, age key, kubeconfig, RKE2 token. Ignored by Git. Back up `age.key` ([What the operator keeps](operator-records.md)) | No, generated |
| `clusters/<env>/` | What Flux applies: `platform.yaml` (the code's source and the provider's [layout](https://github.com/hardstaq/mainbus/blob/v0.2.1/layouts/README.md)) and `secrets/` with the encrypted Secrets | Only to choose the layout's Components |

The paths are relative to the environment's **data root**, its [environment repository](#environment-repositories). The code repository holds no environment. `bin/mainbus locate <env>` prints where each path is.

**Generated secrets** are not per environment. The code declares them in `ansible/inventory/group_vars/hypervisor/generated_secrets.yml`, and every environment gets that list ([Generated secrets](secrets.md#generated-secrets)). An environment that needs another list keeps a whole copy in `environments/<env>/inventory/group_vars/hypervisor/generated_secrets.yml`, which wins.

**The name** of an environment is its directory's name. No file repeats it: Ansible derives it from the inventory path, and Flux gets it from a ConfigMap. It must:

- match `^[a-z][a-z0-9-]{0,11}$`, at most 12 characters, so that its WireGuard interface `wg-<name>` fits Linux's limit of 15;
- be unique across every registered repository, because the host lock `/tmp/mainbus-<name>.lock`, the interface and the CA's anchor are named after it.

## Environment repositories

The code and the environments' data are separate. Each customer gets one private environment repository, `mainbus-env-<name>`, which holds all of its environments (`acme-pre`, `acme-prod`). An operator's own environments live in such repositories too, for example `~/src/mainbus-env-local`. [Creating an environment repository](#creating-an-environment-repository) has the steps.

An environment repository has `.sops.yaml`, `environments/<env>/` and `clusters/<env>/` at its root. `environments/<env>/.secrets/` is inside its checkout and ignored by Git.

### The registry

The workstation finds the repositories through `~/.config/mainbus/repos`, one absolute path per line:

```sh
bin/mainbus repo add ~/src/mainbus-env-hcloud1
bin/mainbus repo list          # each repository and its environments
bin/mainbus envs               # every environment, one line each
```

`MAINBUS_REPOS=<path>:<path>` replaces the file when it is set. A name that no registered repository has gives `No such environment`, with the registry's path and the command to add a repository.

### Where an environment is

`bin/mainbus locate <env> [--json|--sh|--field <f>]` turns a name into paths and values. Every command and script uses the same resolver. It returns:

- the repository (the data root) and the environment's directory, inventory and secrets directory (`MAINBUS_SECRETS_DIR` overrides the last one for that environment only);
- the kubeconfig and the CA;
- the provider, stage, release and domain, and the code's URL and ref;
- the host lock;
- the operator identities: `~/.config/mainbus/identities/<repository>.txt` if it exists, else `~/.config/mainbus/operator-identities.txt`.

Use `--field` for one value, for example `bin/mainbus locate <env> --field secrets_dir`. The fields include `data_root`, `env_dir`, `kubeconfig`, `ca`, `age_key`, `wg_conf`, `domain` and `bin_dir`; `--json` lists all of them.

`bin/mainbus` resolves once per run and exports `MAINBUS_ENV`, `MAINBUS_ENV_DIR`, `MAINBUS_DATA_ROOT`, `MAINBUS_SECRETS_DIR` and `MAINBUS_CODE_DIR` to what it starts. It runs in the code checkout, which holds `ansible.cfg`, `.collections` and `.venv`.

### What is refused

The resolver and `repo add` refuse:

- a name in two registered repositories;
- a name that does not match `^[a-z][a-z0-9-]{0,11}$` (the samples are exempt);
- a repository whose `origin` is not its environments' `flux_sync.url`, the code repository's URL included: Flux would apply something other than what you change here;
- a sample environment (under the code's `examples/`) for every command that acts on a cluster;
- `repo add` of the code checkout itself.

### What `mainbus envs` shows

One line per environment: name, provider, stage, release, code ref, domain, repository, whether the kubeconfig and the age key are on the workstation, whether the tunnel `wg-<name>` is up, and whether the CA is trusted. The shell's environment is marked with `*`. A refusal makes the command exit 1.

| CA | Meaning |
|---|---|
| `yes` | The browser's NSS database and the system's anchors both hold this environment's root |
| `nss-only`, `system-only` | Only one of them does |
| `stale` | An entry holds another CA, or has a name that `mainbus trust-ca` replaces |
| `no` | Neither holds anything |
| `unknown` | The workstation cannot tell: no anchors directory, no `certutil` for an NSS database, or no root to compare with. The VPN column shows it where there is no `/sys/class/net` |

## Choosing the environment

Name the environment in every command that changes something. There is no default environment.

```sh
mainbus up -e hcloud1
bin/mainbus up hcloud1         # the same, from the code checkout
```

- **The name counts only on the command line.** An `ENV` or `MAINBUS_ENV` exported in the shell never decides where a change runs. A command that needs the name says so ("ENV=hcloud1 from the shell is ignored").
- **Read commands can use the shell's environment.** `eval "$(bin/mainbus use hcloud1)"` sets `MAINBUS_ENV`, `KUBECONFIG` (the admin kubeconfig) and the tools' directory first on `PATH`, for that shell only. `eval "$(bin/mainbus use --none)"` clears them.
- **These commands take `MAINBUS_ENV` when no name is given:** `env`, `status`, `locate`, `envs`, `check`, `vpn-import`, `vpn-up`, `vpn-down`, `smoke`, `credentials` and `ca-key-readers`. A name on the command line that differs from `MAINBUS_ENV` wins, with a notice.
- **There is no global "current environment"**, because two terminals would compete for it. The working directory does not select one either, because one repository can hold both pre and prod.

`mainbus` is `bin/mainbus`, linked by `mainbus cli-install`. It takes the name as `-e hcloud1` or `--env hcloud1`. `mainbus conf env <name> <dir | remote [ref]>` can name an environment's repository in the CLI's own configuration file; without such an entry the registry decides.

## The configuration file

`environment.yml` is an Ansible YAML inventory. `all.vars.mainbus_env` holds the values, and `all.children` lists the hosts. It contains no Jinja and nothing derived.

The preflight of `mainbus up` and `mainbus check` judge the file before anything changes, and name each key to correct. A top-level key that MainBus does not know is refused. The example values below are those of `local`.

### General

| Key | What |
|---|---|
| `release` | The MainBus release the environment runs (`releases/<release>.yaml`) |
| `stage` | `lab`, `pre` or `prod`; `prod` when absent. It decides [which code may run](#which-code-each-stage-runs) and [what is refused](#stage-prod). Load tests may create test users and put load only on `lab` and `pre` |
| `domain` | The DNS domain: `api.<domain>`, and `<service>.<domain>` for every web service. The names under it are the same in every environment ([Hostnames](naming.md#hostnames)) |
| `operator.usernames` | Required. The operator's authentik user names ([below](#operator-user-names)) |
| `support.email` | Required. The support address for someone who has no account, or when Forgejo, the sign-in or the installation is down ([below](#support-address)). Example: `support@example.com` |

#### Operator user names

`operator.usernames` lists the only users whose privileged `mainbus-*` groups reach the tools, and whose changes raise no invariant alert. `akadmin` is always one and is not listed. The list has at least one name, each lowercase without commas or spaces, none `akadmin` or `mainbus-*`.

> **Warning:** MainBus does not create these users ([First administrator](#first-administrator-by-hand)), so **every name in `operator.usernames` must exist in authentik before the first customer admin is appointed**. Otherwise a user that a customer admin made can rename itself to a listed name that has no account, and be taken for the operator. `mainbus smoke` fails on such a user.

#### Support address

`support.email` is one address. It appears in authentik's footer links, in the support repository's issue chooser, README and first wiki page, and on the MainBus UI's support page. The first wiki page is created once and never rewritten, so correct the address there by hand if it changes.

### Network and addresses

| Key | What |
|---|---|
| `network.cidr`, `network.gateway` | **libvirt only.** The nodes' network |
| `network.service_cidr`, `network.pod_cidr` | Optional. The cluster's Service and pod networks; `10.43.0.0/16` and `10.42.0.0/16` when absent. Fixed at the cluster's first start ([Cluster networks](#cluster-networks)) |
| `network.encrypt_pod_traffic` | `true` or `false`, `false` when absent. Pod traffic between nodes over WireGuard instead of VXLAN ([Pod traffic encryption](node-firewall.md#pod-traffic-encryption)). Set it before the cluster's first start: the preflight refuses a change on a running cluster unless you pass `-e preflight_pod_network_change=true` |
| `api_vip` | **libvirt only.** The control plane's virtual IP (kube-vip) |
| `loadbalancer.pool` | **libvirt only.** The range LoadBalancer addresses come from. kube-vip does not allocate from it |
| `loadbalancer.addresses.<name>` | **libvirt only.** One address per LoadBalancer Service: `ingress` (Traefik) and `vpn` (WireGuard, UDP). Git uses HTTPS only, so there is no address for SSH |
| `vpn.endpoint` | What WireGuard clients connect to, `host:port`. `mainbus up` writes it into the operator's peer. It is separate from `loadbalancer.addresses.vpn`, because a provider may put another address in front. Example: `10.77.0.22:51820` |
| `vpn.peer_cidr` | Optional. The addresses WireGuard peers get; `10.44.0.0/24` when absent ([Cluster networks](#cluster-networks)) |
| `exposure.<component>` | `vpn` or `public` for each web component ([The exposure section](#the-exposure-section)) |
| `firewall` | The nodes' host firewall ([The firewall section](#the-firewall-section)) |

### Provider and nodes

Exactly one provider section is present, and it names the provider ([The provider](#the-provider)).

| Key | What |
|---|---|
| `hcloud` | **Hetzner Cloud only.** Location, projects, the private Network, the nodes' type and number ([Hetzner Cloud](hcloud.md)) |
| `aws` | **AWS only.** Account, region, Availability Zone, the backups' region, the instance type and number, the VPC's ranges, and optional volume sizes and budget alert ([AWS](aws.md)) |
| `libvirt` | **libvirt only.** How the nodes are created as VMs: URI, VM name prefix, network name, bridge, netmask and DHCP range, pool, VM sizes, MACs |
| `libvirt.node.vcpus`, `.memory_mib` | Required on libvirt. Each node VM's CPUs and memory. Example: 6 and 12288 |
| `libvirt.node.root_disk_gib`, `.data_disk_gib`, `.images_disk_gib` | Required on libvirt. Each node VM's thin qcow2 disks: the root (OS, etcd, logs), Longhorn's data, and container images (mounted at `/var/lib/rancher/rke2/agent/containerd`; plan 13 to 17 GiB of images per node). Example: 40, 100 and 60 |
| `libvirt.backup_store` | **Local only.** The backup store VM (Garage): `vcpus`, `memory_mib`, `data_disk_gib`, `mac` and its own `pool`. Example: 2, 4096 and 50. What the commands do to it: [The store](backups.md#the-store) |
| `node_recovery.enabled` | Optional. Whether a node that hangs reboots by itself ([The node_recovery section](#the-node_recovery-section)) |
| `kubelet` | Required. What the kubelet keeps off its pods, and when it evicts them ([The kubelet section](#the-kubelet-section)) |
| Hosts in `hypervisor`, `mainbus_nodes`, `backup_store` | The workstation, each node with its `ansible_host`, and the object store VM where there is one; `ansible_user` for the nodes and the VM |

A VM keeps the sizes it was created with. A change to `libvirt.node` applies to new VMs, or to one you rebuild with `mainbus rebuild` ([Node maintenance](maintenance.md)).

On Hetzner Cloud and AWS the nodes' private addresses are the host variable `mainbus_node_ip`. Their public addresses, the load balancer's and the VPN's are in `provider.yml`, which `mainbus reserve` generates.

### Storage, sizes and retention

| Key | What |
|---|---|
| `storage.replicas` | Longhorn's replica count per volume: 3 by default, 2 for a local environment, 1 on AWS, where EBS replicates each volume in its zone ([AWS](aws.md)) |
| `sizing` | Optional. The CPU and memory requests and limits that differ from the defaults ([The sizing section](#the-sizing-section)) |
| `metrics` | Prometheus's retention and volume ([The metrics section](#the-metrics-section)) |
| `logs` | Loki's retention, volume and bucket ([The logs section](#the-logs-section)) |
| `forgejo` | Forgejo's volume, each owner's quota and the largest LFS object ([The forgejo section](#the-forgejo-section)) |
| `db` | The platform database's volumes and memory per instance ([The db section](#the-db-section)) |
| `vaultwarden` | Vaultwarden's volume ([The vaultwarden section](#the-vaultwarden-section)) |
| `backups` | How long each backup is kept ([The backups section](#the-backups-section)) |
| `backup_store.endpoint`, `.bucket`, `.region` | Required. The S3 compatible object store every backup goes to ([below](#backup-store)) |

#### Backup store

Every backup goes to this store, outside the cluster, through the encrypting gateway ([Backups and restore](backups.md)). Loki keeps its logs in the same store, in another bucket. The key is the Secret `backup-store`, typed in on Hetzner Cloud and AWS ([The store](backups.md#the-store)).

- The bucket is `mainbus<env>` without hyphens, lowercase letters and digits only ([The backup bucket](naming.md#the-backup-bucket)). On Hetzner Cloud and AWS `mainbus up` refuses another name.
- On AWS the endpoint is S3's regional endpoint, `https://s3.<aws.backup_region>.amazonaws.com`, and `region` is `aws.backup_region`. `mainbus up` creates the bucket ([Buckets](aws.md#the-buckets)).
- Example, Garage on its VM: `http://10.77.0.5:3900`, `mainbus-local`, `garage`.

### Components and operation

| Key | What |
|---|---|
| `authentik.web_workers` | Optional. authentik's web worker processes per pod ([The authentik section](#the-authentik-section)) |
| `ci_runners.jobs` | Optional. CI job pods at a time ([The ci_runners section](#the-ci_runners-section)) |
| `customer_namespaces` | What one customer namespace may use ([The customer_namespaces section](#the-customer_namespaces-section)) |
| `mail` | Outbound mail ([The mail section](#the-mail-section)) |
| `alerting` | Where Alertmanager sends the operator's alerts ([The alerting section](#the-alerting-section)) |
| `maintenance.window` | Optional. The monthly maintenance window. On stage `prod`, `mainbus maintain` and `mainbus rebuild` run only in it ([The maintenance section](#the-maintenance-section)) |
| `virtualization.infra_replicas` | Optional. Selects [the VM component](#the-vm-component) and sets the replicas of KubeVirt's virt-api, virt-controller and virt-exportproxy: 2 is KubeVirt's default, 1 suits a local environment |

### Git sources

| Key | What |
|---|---|
| `flux_sync.url`, `.ref`, `.known_hosts` | The environment repository, which Flux syncs (`clusters/<env>`): its URL, a branch written in full (`refs/heads/master`), and the pinned host keys. Read with the deploy key `flux-deploy-key` (Secret `flux-system`) |
| `code.url`, `code.ref` | Required. The code Flux applies the platform from: its URL and its full ref, a branch or a tag [by stage](#which-code-each-stage-runs). Read with a deploy key of its own, `flux-code-key` (Secret `mainbus-code`) |
| `code.known_hosts` | Optional. The code's pinned host keys; `flux_sync.known_hosts` when absent |

[Two sources](#two-sources) explains how the two work together.

### The `customer_namespaces` section

The size of a customer namespace `c-<name>` ([Customer namespaces](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/customer-namespaces/README.md)). Required. Kubernetes quantities, written as strings.

| Key | What | Example |
|---|---|---|
| `customer_namespaces.quota.cpu`, `.memory`, `.storage` | What a new namespace gets. The MainBus UI writes it into the namespace's ResourceQuota `customer-quota`: CPU and memory requests, memory limits, and storage requests of every volume claim, VM disks included | `"2"`, `4Gi`, `20Gi` |
| `customer_namespaces.max_quota.cpu`, `.memory`, `.storage` | The most self service may set per namespace. A ValidatingAdmissionPolicy refuses a quota above it; the customer then asks the operator, who raises it here | `"4"`, `8Gi`, `50Gi` |
| `customer_namespaces.container.cpu`, `.memory` | Each container's default request (LimitRange `customer-limits`). Memory is also its default limit | `50m`, `128Mi` |

`mainbus check` checks the keys, that every value is a quantity and that `quota` is within `max_quota`.

### The `ci_runners` section

The [CI runners](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/ci-runners/README.md). Optional.

| Key | What | Default |
|---|---|---|
| `ci_runners.jobs` | Job pods at a time, a whole number from 0 to 20. 0 runs no job | `2` |

```yaml
ci_runners:
  jobs: 2
```

The ResourceQuota of `mainbus-ci` holds this many job pods, the spawner and the cache server. Size a job pod's containers in [the `sizing` section](#the-sizing-section) (`ci-runners.job.*`, `ci-runners.buildkit.*`): each requests 500m and 1Gi, with limits of 2Gi and 3Gi. The quota follows them.

The preflight refuses another key in the section and a `jobs` that is not a whole number from 0 to 20.

### The `metrics` section

How long Prometheus keeps the platform's metrics, and its volume ([Metrics](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/monitoring-metrics/README.md), "Retention"). Required.

| Key | What | Example |
|---|---|---|
| `metrics.retention` | Whole days, like `14d`: Prometheus deletes older blocks. At least `7d` on stage `prod` | `3d` |
| `metrics.volume_gib` | Prometheus's volume in GiB, a whole number, at least 2. It takes `storage.replicas` times that on the nodes' disks, and is not backed up | `10` |

Recommended retention: 14 days on `prod`, 7 on `pre`, 3 on `lab`.

Size the volume from what the installation, or its `pre`, ingests. The README has the queries and the arithmetic. A volume can grow on a running installation, with the README's resize steps, and never shrinks.

**The size limit** is derived: 80% of the volume in whole GB, so `10` gives `8GB`. Whichever limit comes first deletes the oldest data, so a volume that is too small keeps less than the retention promises. The alert `MainBusMetricsRetentionCutBySize` says when ([Alerts](alerts.md)).

`mainbus check`, the preflight of `mainbus up` and the `flux` role refuse a wrong format, less than 7 days on `prod`, and a size limit that is not below the volume.

### The `forgejo` section

The limits of [Forgejo](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/forgejo/README.md) ("Limits"): what one owner, a user or an organisation, may keep, and the volume they share. Required. Whole numbers.

| Key | What | Example |
|---|---|---|
| `forgejo.volume_gib` | The volume `forgejo-data` in GiB: every repository, LFS object, package, attachment and Actions artifact, MainBus's own image included. It takes `storage.replicas` times that on the nodes' disks, and is backed up. Grows online, never shrinks | `10` |
| `forgejo.quota_gib` | Each owner's quota in GiB, everything counted. The quota is soft: the action that crosses it completes. The operator's organisations and accounts have no quota (quota group `mainbus-unlimited`) | `2` |
| `forgejo.lfs_max_file_mib` | The largest LFS object in MiB, at most the quota | `512` |

Set the values for production from the customer's plan. `mainbus check`, the preflight and the `flux` role refuse values that could fill the volume: one owner at its quota, plus one LFS object, plus 2 GiB for the operator's data, must leave at least 20% of the volume free. That is the share at which `MainBusForgejoVolumeFillingUp` fires.

### The `logs` section

How long Loki keeps the platform's logs, its volume and its bucket ([Loki](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/monitoring-logs/README.md)). Required.

| Key | What | Example |
|---|---|---|
| `logs.retention` | Whole days, like `14d`: Loki deletes older logs. At least `7d` on stage `prod` | `7d` |
| `logs.volume_gib` | Loki's volume in GiB, a whole number: the WAL, the index being written and its cache. It takes `storage.replicas` times that on the nodes' disks, and is not backed up. A bigger volume needs the StatefulSet recreated; a volume never shrinks | `10` |
| `logs.bucket` | Loki's bucket for chunks and index, in the object store of `backup_store` | `mainbuslocallogs` |

**The bucket's name** is `mainbus<env>logs` without hyphens, lowercase letters and digits only, and never `backup_store.bucket` ([The logs bucket](naming.md#the-logs-bucket)). `mainbus check`, the preflight and the `flux` role refuse anything else. `mainbus up` creates the bucket:

| Provider | Where | Loki's key, the Secret `logs-store` |
|---|---|---|
| libvirt | On Garage, next to the backup bucket | A copy of the backup store's key, generated |
| Hetzner Cloud | In the cluster project, without Object Lock ([Buckets](hcloud.md#the-buckets)) | The cluster project's key, typed in; `mainbus up` creates the bucket with it too |
| AWS | Next to the backup bucket in `aws.backup_region` ([Buckets](aws.md#the-buckets)) | A key of its own, typed in; `mainbus up` creates the bucket with the `cluster_write` key |

Loki writes to the bucket directly, not through the backup gateway, so the gateway does not encrypt the logs. The README explains why.

### The `db` section

The size per instance of the [platform database](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/db/README.md) ("Sizing"). Required. Whole numbers.

| Key | What | Example |
|---|---|---|
| `db.volume_gib` | Each instance's data volume in GiB. Its backup is the database's own archive. Grows online, never shrinks | `5` |
| `db.wal_gib` | Each instance's WAL volume in GiB, separate so that a WAL build-up cannot fill the data volume. Grows online, never shrinks | `2` |
| `db.memory_mib` | Each instance's memory in MiB, request and limit, at least 512. `shared_buffers` (a quarter) and `effective_cache_size` (half) are derived | `1024` |

- **Memory.** Set 3072 for a customer installation: it holds every connection busy at once. 1024 suits a local environment. A change restarts the instances one at a time, the primary last, after a switchover.
- **Disk.** There are three instances, so three of each volume, each times `storage.replicas` on the nodes' disks.
- **Growing a volume.** Raise the value and run `mainbus up`. Never lower it: Kubernetes refuses to shrink a claim, and Flux fails on the database until the value is raised again.

### The `vaultwarden` section

| Key | What | Example |
|---|---|---|
| `vaultwarden.volume_gib` | The volume `vaultwarden-data` in GiB: attachments, Sends and the key that signs login tokens. The vault itself is in the platform database. Backed up. Grows online, never shrinks | `1` |

### The `authentik` section

Optional.

| Key | What | Default |
|---|---|---|
| `authentik.web_workers` | The web worker processes in each `authentik-server` pod, a whole number of at least 1. Each uses one core at most, so 2 give a pod about 2 cores | `2` |

A password sign-in costs about 0.7 CPU seconds in the server and about 1.9 across the stack ([authentik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/authentik/README.md), "What a sign-in costs").

Each worker holds direct connections to the platform database, and 2 is the most its connection budget allows, so the key can only lower the number ([Platform database](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/db/README.md), "How many web workers fit"). The preflight, the `flux` role and `mainbus check` refuse a higher value. A change restarts the server pods, one after the other, at the next `mainbus up`.

### The `sizing` section

What this environment's workloads request and may use, where it differs from the defaults. Optional.

Every CPU request, memory request and memory limit in `platform/` has a default. [Sizing](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/sizing.md) lists every key with its default. Write only the values you change, never one equal to its default.

```yaml
mainbus_env:
  sizing:
    forgejo:                    # the platform/ directory
      forgejo:                  # the container
        requests: {cpu: 300m, memory: 512Mi}
        limits: {memory: 2Gi}
    monitoring-metrics:
      prometheus:
        limits: {memory: 4Gi}
    vms:
      virt-handler:
        requests: {memory: 128Mi}
```

| Level | What |
|---|---|
| `sizing.<dir>` | A top-level directory of `platform/`: `forgejo`, `db`, `monitoring-metrics`, `longhorn`, `vms` and so on |
| `sizing.<dir>.<workload>` | The container's name in that directory, or `<workload>-<container>` where the name is not unique there. For a chart block that sizes several containers at once, the block's name (`grafana-sidecar`, `config-reloader`) |
| `.requests.cpu`, `.requests.memory` | The requests: CPU as `<n>m` or a decimal number of cores, memory as whole `Mi` or `Gi`, written as strings |
| `.limits.memory` | The memory limit, only where the code sets one |
| `.limits.cpu` | A CPU limit, which the code never sets. Accepted with a warning |

**Before you raise requests**, check that the nodes still hold them with one node drained ([Node capacity](#node-capacity)).

#### Apply a change

Run `mainbus up`. A merge to the environment repository alone changes nothing, and neither does `mainbus start`, which only adds missing keys. An override you remove keeps its value in the cluster until the next `mainbus up`.

A changed value restarts the pods it sizes. Forgejo has a short outage, and with Longhorn's CSI pods attaching and provisioning volumes waits about a minute.

#### What is refused

The preflight of `mainbus up`, the `flux` role and `mainbus check` refuse, before Flux sees the value:

- a directory, workload or field that does not exist (the message names the closest key);
- a value in the wrong unit, or not a string;
- a request above its limit;
- a memory limit where the code has none;
- a CPU limit below the effective CPU request;
- a Flux controller's CPU request (`sizing.flux.<controller>.requests.cpu`) above upstream's CPU limit of 1000m, unless the section also sets that controller's `limits.cpu`;
- the database's memory (`sizing.db.postgres.requests.memory` or its limit): set `db.memory_mib` instead;
- a key under `sizing.vms` in an environment without a `virtualization` section;
- a top-level key of `mainbus_env` that MainBus does not know, such as a misspelt `sizng:` or a `resources:` section.

These give a warning, and the run goes on:

- on stage `prod`, a request below its default;
- every CPU limit. A limit throttles the container even when the node has CPU to spare, so a burst takes longer. Set one only where something requires it, such as a customer's cluster policy, and at the burst's need, not at the average.

#### How a value reaches a workload

`mainbus up` turns each value into one key of the ConfigMap `flux-system/mainbus-environment`: `sizing.<dir>.<workload>.<requests|limits>.<cpu|memory>` becomes `sizing_<dir>_<workload>_<requests|limits>_<cpu|memory>`, with `-` turned into `_`. The manifest reads it with its default, for example `${sizing_monitoring_metrics_prometheus_limits_memory:=3Gi}`.

**A CPU limit** takes another way, because the manifests have no field for it: `mainbus up` renders a patch into the FluxInstance. The patch is built from the checkout that `mainbus up` runs from, while Flux follows `code.ref`. If the code changes the part that the patch replaces, the workload's Kustomization stops with a failed `test` operation until the next `mainbus up`. On an environment that follows a branch, run `mainbus up` after a code change to a workload that has a CPU limit.

### The `node_recovery` section

Whether a node that hangs reboots by itself ([A node cut off from the network](maintenance.md#a-node-cut-off-from-the-network)). Optional.

| Key | What | Default |
|---|---|---|
| `node_recovery.enabled` | `true` or `false` | `false` |

When it is on:

- a task blocked in uninterruptible sleep (D state) for 300 seconds panics the kernel, which reboots the node 10 seconds later (`kernel.hung_task_panic`);
- systemd arms the hardware watchdog (`RuntimeWatchdogSec=60`), which resets a node whose PID 1 stops for 60 seconds.

It is off by default because it changes how every node fails.

> **Warning:** Before you turn it on in production, test on a non-production installation of the same provider that a hung node recovers by itself.

On either setting, the kernel log gets the stacks of tasks blocked for 300 seconds (`kernel.hung_task_timeout_secs`).

The watchdog needs a device. On libvirt every node has one (the q35 chipset's iTCO). On a node without `/dev/watchdog0`, `mainbus up` prints a warning and only the hung task panic works. Check for the device on your provider's nodes.

A change reaches the nodes with `mainbus up`, or with `mainbus rebuild` for one node. It applies at once, without a restart of the node. `mainbus maintain` does not apply it. The preflight refuses anything but one boolean `enabled`.

### The `kubelet` section

What each node's kubelet keeps off its pods for the node itself, and when it evicts pods for memory. Required: the values depend on the nodes, so there are no defaults, and the preflight names a missing key.

| Key | What | Example (`local`, `hcloud1`) |
|---|---|---|
| `kubelet.system_reserved.cpu`, `.memory` | For the operating system: systemd, journald, sshd, iscsid and the rest of `system.slice` | `100m`, `512Mi` |
| `kubelet.kube_reserved.cpu`, `.memory` | For `rke2-server.service`: the RKE2 supervisor, the kubelet, containerd and every container's shim. etcd and the API server are pods with their own requests | `200m`, `1Gi` |
| `kubelet.eviction.hard_memory` | `memory.available` at which the kubelet evicts at once | `500Mi` |
| `kubelet.eviction.soft_memory`, `.soft_grace_seconds` | `memory.available` at which it evicts once it held that long. More than `hard_memory` | `1Gi`, `90` |
| `kubelet.eviction.max_pod_grace_seconds` | The most time a pod evicted at the soft threshold gets to stop, at least 1 | `60` |

**Why it is required.** RKE2 reserves nothing for the node and evicts for disk only. Without these values pods can take the memory that `rke2-server` needs, and the node goes NotReady.

**What it does:**

- Allocatable, what the scheduler places requests against, becomes the capacity less both reservations, and for memory also less `hard_memory`.
- The pods together are limited to the capacity less both reservations, so pods run out of memory before `rke2-server.service` does.
- The two disk signals of RKE2's own eviction stay as they are.

**What it does not do.** The kubelet evicts first the pods that use more memory than they request. A customer pod within its request is not among them, so under memory pressure the platform's own pods above their requests go first. Give the platform requests that cover its real use, in [the `sizing` section](#the-sizing-section).

#### Node capacity

Size the nodes so that two of three hold every request while one is drained. With the example values above:

| Nodes | Allocatable per node | What two nodes hold |
|---|---|---|
| 3 of 6 vCPU and 12 GiB (`local`) | 5700m, about 9.7 GiB | 11.4 cores, about 19.4 GiB |
| 3 of 8 vCPU and 16 GB (CPX42) | 7700m, about 13.2 GiB | 15.4 cores, about 26.4 GiB |

At the default sizing, which is for the average load of 50 people, the platform requests about 12 to 13 cores and 19 to 26 GiB with one node down, depending on `db.memory_mib` and the components you select. Customer workloads come on top. So:

- **6 vCPU and 12 GiB** do not hold the default CPU requests with a node drained, and pods stay Pending. Lower the CPU requests of Grafana, Prometheus, Alloy and longhorn-manager in the `sizing` section for a local environment. A Longhorn engine upgrade and a restart of the authentik server do not fit at the same time either.
- **8 vCPU and 16 GB** hold the CPU requests, but the memory is at its limit. With a larger `db.memory_mib` or more components the requests exceed what two nodes hold, and some pods stay Pending while a node is drained. At the peak load of 50 people the memory in use can exceed it too.
- **12 vCPU and 24 GB** (CPX52) is what `mainbus sizing` recommends on Hetzner Cloud for 50 people.

An environment with a `sizing` section redoes the sums with its own values. Read the live figures after the first install and before you drain a node:

```sh
kubectl get nodes -o custom-columns=NAME:.metadata.name,CPU:.status.allocatable.cpu,MEM:.status.allocatable.memory
kubectl top nodes
# the requests per node: the script in platform/longhorn/README.md, "Free CPU on every node"
kubectl describe node <node> | sed -n '/Allocated resources/,/Events/p'
```

#### Apply a change to a running cluster

Run `mainbus up`. `mainbus rebuild` applies the values too; `mainbus maintain` does not. `mainbus up` restarts `rke2-server` on each node whose kubelet has other values, one node at a time, with the cluster's health checked before and after. Pods keep running.

Before each restart the run stops, and names the numbers, if on that node:

- the requests of its pods do not fit the new Allocatable;
- its pods hold more memory than the new limit less `hard_memory`;
- its available memory is already under `soft_memory`.

Move what uses the memory (`mainbus maintain` drains the node) or lower the reservations, then run `mainbus up` again. A refused run leaves the node's settings as they were.

The preflight and `mainbus check` also refuse:

- a missing key or another key;
- CPU that is not in millicores, or memory that is not in `Mi` or `Gi`;
- a `soft_memory` that is not above `hard_memory`, or a grace period below 1;
- reservations of more than a quarter of a node's CPU or memory.

### The `backups` section

How long each backup is kept ([Backups and restore](backups.md)). Required. Whole numbers of at least 1.

| Key | What | Example |
|---|---|---|
| `backups.db_days` | Days of point in time recovery of the platform database | `7` |
| `backups.volumes.daily`, `.weekly` | Daily and weekly backups kept per volume | `7`, `4` |
| `backups.volumes.concurrency` | Volumes backed up at a time. `2` where the nodes share one disk; more where each node has its own | `2` |
| `backups.etcd.daily` | RKE2's daily snapshots kept on each node. The store keeps as many of each server | `7` |
| `backups.etcd.weekly` | The weekly copies kept in the store. A CronJob copies every Sunday and deletes copies older than 7n - 2 days | `4` |

`mainbus check`, the preflight of `mainbus up` and the `flux` role refuse values that are not whole numbers, and less than:

- on stage `prod`: 7 days for the database, and 7 daily and 4 weekly copies of volumes and of etcd;
- on Hetzner Cloud: 14 days for every tier, a weekly count times 7. The bucket's Compliance Object Lock keeps every version for 14 days, so a shorter retention frees nothing.

**Changing `backups.etcd.daily`** takes two steps, because the count in the store is in a Secret that `mainbus secrets-init` writes once and never rewrites:

1. Run `mainbus up` or `mainbus maintain`, which changes the count on the nodes.
2. Set `etcd-s3-retention` to `backups.etcd.daily` times the number of servers, then commit and push. RKE2 reads the Secret at every snapshot.

   ```sh
   mainbus secret-edit -e <env> --file clusters/<env>/secrets/backup/rke2-etcd-snapshot-s3.sops.yaml
   ```

### The `mail` section

Every component sends its mail to the Mail Relay in the cluster, which submits it to the environment's upstream provider. This section names the upstream and the sender. The upstream's credential is the Secret `mail-relay-upstream`, typed in by the operator ([Mail Relay](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/mail-relay/README.md)).

| Key | What | Example |
|---|---|---|
| `mail.upstream.host` | The provider's SMTP submission host, used without an MX lookup, with STARTTLS, a verified certificate and SMTP authentication | `smtp.example.com` |
| `mail.upstream.port` | Its submission port, a number. Besides DNS, the only port the relay may reach outside | `587` |
| `mail.from` | The sender of every mail, inside `sender_domain`. Where the provider insists, the address the credential belongs to | `mainbus-local@example.com` |
| `mail.from_name` | The display name next to it (Forgejo, authentik, Vaultwarden, Grafana) | `MainBus (local)` |
| `mail.reply_to` | Reply-To, for the components that can set it (Forgejo) | `mainbus-local@example.com` |
| `mail.sender_domain` | The only sender domain the relay accepts | `example.com` |

For a customer, name the customer's own mail provider or a transactional provider on the customer's domain, never the operator's own mail account.

`mainbus check` checks that the values are plain strings without `#`, `;` or `"`, and that `from` is in `sender_domain`.

### The `exposure` section

Whether each web component is reachable only through the VPN, or from the internet too ([Traefik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/traefik/README.md), "Exposure"). One key per component with an Ingress; `mainbus check` fails if one is missing or extra.

| Key | Component | Example |
|---|---|---|
| `exposure.authentik` | authentik, `auth.<domain>`. Must be `vpn`: anything else is refused | `vpn` |
| `exposure.forgejo` | Forgejo, `git.<domain>` | `vpn` |
| `exposure.headlamp` | Cluster UI, `console.<domain>` | `vpn` |
| `exposure.monitoring_metrics` | Grafana, `grafana.<domain>` | `vpn` |
| `exposure.vaultwarden` | Vaultwarden, `pass.<domain>` | `vpn` |
| `exposure.wg_portal` | The VPN's own portal, `vpn.<domain>` | `vpn` |
| `exposure.mainbus_ui` | The MainBus UI, `ui.<domain>` | `vpn` |

`vpn`, the value for every component of a new environment, puts the Ingress on Traefik's `vpn` entrypoint only. `public` puts it on `websecure` and `vpn`.

> **Warning:** `public` puts the tool on the internet and under the operator's support. Set it only on a decision recorded for the environment.

### The `alerting` section

Where Alertmanager sends the operator's alerts, critical and warning ([Alerts](alerts.md)). Set exactly one of `webhook` or `discord`.

| Key | What | Example |
|---|---|---|
| `alerting.webhook.url` | Alertmanager's webhook receiver URL. The request carries the bearer token of the generated Secret `alertmanager-webhook` | `http://10.77.0.1:9095/alertmanager` |
| `alerting.webhook.cidr` | The address the URL reaches, as a network. Alertmanager's egress NetworkPolicy allows only this | `10.77.0.1/32` |
| `alerting.webhook.cidrs` | Instead of `cidr`: a list of networks, for a receiver at several addresses. Not empty | Not set |
| `alerting.webhook.port` | The URL's port, for the same policy | `9095` |
| `alerting.discord` | Instead of `webhook`: `{}`. Alertmanager's own Discord receiver, its URL the typed secret `alertmanager-discord` | Not set |

`mainbus up` and `mainbus check` refuse both receivers, neither, another key, a `discord` with keys, and both or neither of `cidr` and `cidrs`. When the URL names an address, one of the networks must hold it. Several environments can share one receiver.

### The `firewall` section

The host firewall on every node ([Node firewall](node-firewall.md)). It closes everything except what the cluster needs between the nodes and what the operator needs.

| Key | What | Example |
|---|---|---|
| `firewall.enabled` | `true` or `false`; **`true` when absent**. Set `false` only where the provider's firewall covers the nodes instead | `true` |
| `firewall.operator_sources` | Addresses or networks (`a.b.c.d/32`) that reach SSH and the API, the API VIP included. Must hold the workstation Ansible runs on. Required while the firewall is on | `[10.77.0.1/32]`, the libvirt gateway |
| `firewall.node_networks` | Optional. The provider's private network between the nodes, allowed like the nodes' own addresses | Not set |
| `firewall.open_accepted` | Optional. `true` records that `operator_sources` may hold `0.0.0.0/0` on [stage `prod`](#stage-prod) | Not set |

`mainbus check` checks that each value is an address or a network, and that an enabled firewall has operator sources. A run with an empty list stops before it touches a node.

A change reaches the nodes with `mainbus up` or `mainbus maintain`, one node at a time with an automatic rollback.

### Cluster networks

Every cluster has three networks of its own, inside it. All three keys are optional.

| Key | Network | Default |
|---|---|---|
| `network.pod_cidr` | The pods' (RKE2's `cluster-cidr`) | `10.42.0.0/16` |
| `network.service_cidr` | The Services' (RKE2's `service-cidr`) | `10.43.0.0/16` |
| `vpn.peer_cidr` | The VPN peers' (wg-portal's network) | `10.44.0.0/24` |

**When to set them.** Only where a customer's own networks, its offices or other VPNs, use 10.42 to 10.44. The tunnel routes the service network, so the customer's people could not reach their own network and the installation at once.

Ranges may repeat between environments, because the operator has one MainBus tunnel up at a time. `mainbus vpn-up` brings every other environment's tunnel down first, which also keeps the installations isolated from each other.

> **Warning:** The Service and pod networks are fixed once the cluster exists. `mainbus up` refuses a run that would change them. To move an environment to other ranges, build it again from scratch.

**What is checked.** The preflight, the `flux` role and `mainbus check` require that:

- each range is a private IPv4 network;
- the service network is a /12 to a /20;
- the pod network has a /24 for each node;
- the peers' network is a /16 to a /29;
- none overlaps another, or the nodes' networks (`network.cidr` on libvirt, `hcloud.network.cidr`, `aws.network.cidr`, `firewall.node_networks`).

The ranges of different environments are not compared.

**What is derived.** These addresses are fixed positions in the service network, and you never write them: CoreDNS at `.10`, Traefik's VPN Service at `.44`, the backup gateway at `.45` and the VPN peers' DNS at `.53`. The operator's peer, wg-portal's firewall and the nodes' firewall follow the three keys.

#### Build an environment again on other ranges

1. Remove its nodes with `mainbus down -e <env>`. This deletes the cluster and its data, so back up first ([Before the cycle](backups.md#before-the-cycle)).
2. Set the new ranges in `environment.yml`.
3. In `clusters/<env>/secrets/backup/`, delete `rke2-etcd-snapshot-s3.sops.yaml`, which names the backup gateway's address, and the three files generated with it: `backup-gateway.sops.yaml`, `longhorn-backup.sops.yaml` and `backup-s3.sops.yaml`. Keep `backup-encryption.sops.yaml`: without it no existing backup can be read.
4. Run `mainbus secrets-init -e <env>`, which generates them again with the new address, then commit and push.
5. Run `mainbus up -e <env>`.

`vpn.peer_cidr` reaches a new wg-portal interface only. An existing one keeps the network it was created with.

### The provider

Every environment has exactly one provider section, and the section names the provider:

- `libvirt`: VMs on the workstation ([Local environment](local-environment.md));
- `hcloud`: Hetzner Cloud ([Hetzner Cloud](hcloud.md));
- `aws`: Amazon Web Services ([AWS](aws.md)).

With two sections or none, `mainbus up` refuses the environment. MainBus creates the nodes itself, so it does not install on existing machines.

These values are derived from the provider, in `ansible/inventory/group_vars/all.yml`:

| Variable | libvirt | Hetzner Cloud | AWS |
|---|---|---|---|
| `mainbus_node_ip` | `ansible_host` | The host variable `mainbus_node_ip`, the node's private address. `ansible_host` is its public one, for SSH | The host variable `mainbus_node_ip`, the fixed primary address of the node's network interface. `ansible_host` is its Elastic IP |
| `mainbus_addresses` | `loadbalancer.addresses` | `ingress`: the Load Balancer's IPv4. `vpn`: the VPN Floating IP | `ingress`: the Network Load Balancer's Elastic IP. `vpn`: the floating private address `aws.network.vpn_private_ip`, to which the VPN's Elastic IP is translated |
| `mainbus_api_endpoint` | `api_vip` | The Load Balancer's IPv4 | The Network Load Balancer's Elastic IP |
| `mainbus_ingress_trusted_ips` | None | The Load Balancer's private address, /32 | The load balancer's subnet, `aws.network.loadbalancer` |
| `mainbus_node_network_mtu` | 1500 | 1450 | 1500 (the interface itself runs at 9001) |

#### Refused on Hetzner Cloud

`mainbus up` refuses:

- pod traffic in clear: `network.encrypt_pod_traffic` must be `true`;
- a node or the Load Balancer outside its subnet, on an address Hetzner reserves, or twice;
- subnets outside the Network, or overlapping;
- operator sources that are not /32, unless the list is exactly `[0.0.0.0/0]`, which gives a warning on every run;
- `firewall.node_networks` wider than the node subnet;
- a location other than fsn1, nbg1 or hel1;
- a backup bucket in the servers' country, or a `backup_store.region` other than `hcloud.backup_location`;
- an `hcloud.nodes` other than the number of hosts in `mainbus_nodes`;
- a `vpn.endpoint` other than the VPN Floating IP on port 51821;
- missing provider addresses: run `mainbus reserve` first.

#### The `aws` section

`examples/environments/aws-sample` has every key.

| Key | What |
|---|---|
| `aws.account_id` | The account, 12 digits in quotes |
| `aws.region` | Where the nodes run, an EU region: `eu-central-1` (the default), `eu-central-2`, `eu-west-1`, `eu-west-2`, `eu-west-3`, `eu-north-1`, `eu-south-1`, `eu-south-2` |
| `aws.zone_id` | The one Availability Zone, by its AZ ID (`euc1-az2`), which names the same zone in every account |
| `aws.backup_region` | The region of both buckets, in another country than `aws.region`. Equals `backup_store.region` |
| `aws.instance_type`, `aws.nodes` | The nodes' type (x86_64 only, no Graviton family) and their number, the hosts of `mainbus_nodes` |
| `aws.network.cidr` | The VPC |
| `aws.network.nodes` | The nodes' subnet, with their `mainbus_node_ip` and the VPN's floating address |
| `aws.network.loadbalancer` | The load balancer's subnet. Nothing else uses it |
| `aws.network.vpn_private_ip` | The VPN's floating private address |
| `aws.volumes` | Optional. Each node's gp3 volumes, within gp3's bounds: `root_gb` 40 (at least the AMI's disk size), `data_gb` 100, `images_gb` 40, `data_iops` 3000, `data_throughput` 125 |
| `aws.budget` | Optional. `monthly_usd` and `email`: an AWS Budgets alert |

#### Refused on AWS

`mainbus up` refuses:

- an environment name longer than 18 characters;
- a region outside the list, a zone ID of another region, or a backup region that is in the cluster's country or is not `backup_store.region`;
- an arm64 (Graviton) type;
- pod traffic in clear (`network.encrypt_pod_traffic: false`) on a type whose family AWS does not encrypt between instances in hardware. c6a, m6a, r6a, c6i, c7a and similar families are encrypted;
- subnets outside the VPC or overlapping, and a node or the VPN's address outside the nodes' subnet, on an address AWS reserves, or twice;
- operator sources that are not /32, unless the list is exactly `[0.0.0.0/0]`, which gives a warning on every run;
- `firewall.node_networks` other than the nodes' subnet;
- a `backup_store.endpoint` other than S3's regional endpoint of the backup region, and buckets other than `mainbus<env>` and `mainbus<env>logs`;
- an `aws.nodes` other than the number of hosts;
- volumes outside gp3's bounds;
- a `vpn.endpoint` other than the VPN's Elastic IP on port 51821;
- a `virtualization` section;
- missing provider addresses: run `mainbus reserve` first.

`storage.replicas: 1` is accepted on every stage.

### The VM component

[Virtual machines](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vms/README.md) (KubeVirt and CDI) are optional per environment. They need nested virtualisation on the nodes, which Hetzner Cloud and AWS nodes do not offer, so the component runs on libvirt.

The `virtualization` section of `environment.yml` selects it, and `clusters/<env>/platform.yaml` then lists `components: [../components/vms]`. `mainbus check` refuses an environment where only one of the two is present.

**Turn it on:**

1. Add the section (`infra_replicas: 2`, or 1 in a local environment) and `../components/vms` in one commit, and push.
2. Run `mainbus up -e <env>`.

**Turn it off on a running installation:**

> **Warning:** This deletes the environment's virtual machines. Copy what you need first.

1. Check that Flux has applied `deletionPolicy: Orphan` to the Kustomizations `vms` and `vms-operators`.
2. Delete every VM, VM snapshot and DataVolume.
3. Remove the section and `../components/vms` in one commit, and push the environment repository. Flux then lets go of KubeVirt without removing it.
4. Run `mainbus up -e <env>`. It removes KubeVirt and CDI in upstream's order, and refuses while a VM, a VM snapshot, a DataVolume or anything else that the removal would delete exists.

The README explains each step ("Turning the VM component on and off").

### Stage prod

What a production installation (`stage: prod`, or no `stage`) may not run with. The preflight of `mainbus up`, `maintain` and `rebuild`, the `flux` role and `mainbus check` refuse:

| Refused on prod | Accepted for one run with |
|---|---|
| `storage.replicas` below 3; below 2 on Hetzner Cloud, which keeps each Volume in 3 copies. On AWS 1 is accepted, because EBS replicates the volume; a second Longhorn replica there adds availability, not durability | `-e mainbus_prod_accept_storage_replicas=true` |
| `virtualization.infra_replicas` below 2, where the VM component runs | `-e mainbus_prod_accept_infra_replicas=true` |
| `firewall.enabled: false` | `-e mainbus_prod_accept_firewall_off=true` |
| `0.0.0.0/0`, `::/0` or any network of prefix length 0 in `firewall.operator_sources`, unless `firewall.open_accepted: true` | `-e mainbus_prod_accept_open_sources=true` |

The flag accepts the clause for that run only, with `mainbus up`, `rebuild`, `maintain` or `drill`. Only the open sources can be accepted for good, in the file, with `firewall.open_accepted`.

A `sizing` override that lowers a request below its default gives a warning on prod, and the run goes on.

**The commands are stricter on prod:**

- `mainbus down`, `mainbus purge` and `mainbus rebuild` always ask for their typed confirmation, which names PRODUCTION and the domain, and ignore `--force`.
- `mainbus purge --delete-age-key` also needs `MAINBUS_CONFIRM_PROD=<env>` in the shell's environment.
- `mainbus purge --logs-bucket` is refused.
- `mainbus drill` runs `health`, and `pitr` behind the typed confirmation. `etcd-restore` and `all` are refused ([Release drills](drills.md)).
- `mainbus test-full`, `mainbus test-customer-network` and `mainbus test-public-ingress` are refused.

### The `maintenance` section

The monthly maintenance window agreed in writing with the customer at onboarding.

| Key | What | Example |
|---|---|---|
| `maintenance.window.day` | The day of each month: a number from 1 to 28, or an ordinal and a weekday, `1st` to `4th` or `last`, then `mon` to `sun` | `2nd tue` |
| `maintenance.window.start` | When it opens, `HH:MM`, in its time zone | `"22:00"` |
| `maintenance.window.hours` | How long it lasts, 1 to 24. It may run past midnight | `6` |
| `maintenance.window.timezone` | An IANA time zone | `Europe/Berlin` |

On stage `prod`, `mainbus maintain` and `mainbus rebuild` refuse to run outside the window, or without one, and say when it opens next. On `lab` and `pre` the window does not apply. `mainbus check` checks the section on every environment.

**Work that cannot wait**, such as a security fix or a failed node, gives its reason. The run goes on and its log keeps the reason:

```sh
mainbus maintain -e <env> --reason '...'
mainbus rebuild -e <env> --node <node> --reason '...'
```

Announce each window to the customer yourself, with the notice period agreed.

## How the shared code reads it

Ansible reads `environment.yml` directly. Flux gets its values through a ConfigMap that `mainbus up` publishes. To change a value, edit `environment.yml` and run `mainbus up`.

### Ansible

Every playbook runs with two inventory sources: the shared `ansible/inventory`, then the environment's `environments/<env>/inventory`. The CLI passes both. `ansible.cfg` names only the shared one, so `ansible-playbook` without `-i` reaches no environment:

```sh
ansible-playbook -i ansible/inventory -i <data root>/environments/<env>/inventory <playbook>
```

A playbook run by hand skips `bin/mainbus`'s lock and the preflight. Prefer `mainbus up`, which is idempotent.

`ansible/inventory/group_vars/` derives every variable the roles use from `mainbus_env`. Derived values are never written in an environment.

### Flux

The `flux` role publishes the values as the ConfigMap `flux-system/mainbus-environment`, before the FluxInstance. Every Kustomization that applies the platform reads it with `postBuild.substituteFrom`.

**Identity, addresses and sources**

| Key | From |
|---|---|
| `mainbus_environment` | The directory's name |
| `mainbus_stage` | `stage`, `prod` when absent. Load test tools read it before they act |
| `mainbus_domain` | `domain` |
| `operator_usernames` | `operator.usernames`, comma separated |
| `support_email` | `support.email` |
| `api_server_url` | Derived: the Kubernetes API's URL as a workstation reaches it, for the MainBus UI's command line page |
| `<name>_ip` | Each address of [the provider](#the-provider): `ingress_ip`, `vpn_ip` |
| `<key>_host` | Each platform hostname in full, for example `forgejo_host` for `git.<domain>` ([Hostnames](naming.md#hostnames)) |
| `<component>_entrypoints` | Each `exposure.<component>`: `vpn` for `vpn`, `websecure,vpn` for `public` |
| `<component>_exposure` | Each `exposure.<component>` as written. The MainBus UI marks the tools that need the VPN |
| `ingress_trusted_ips` | Hetzner Cloud and AWS only, derived: the load balancer's addresses, whose client information Traefik trusts |
| `service_cidr`, `vpn_peer_cidr` | `network.service_cidr` and `vpn.peer_cidr`, or their defaults |
| `traefik_vpn_ip`, `backup_gateway_ip`, `vpn_dns_ip` | Derived: fixed positions in `network.service_cidr` ([Cluster networks](#cluster-networks)) |
| `mainbus_code_url`, `mainbus_code_ref`, `mainbus_release` | `code.url`, `code.ref` and `release`. The code moves only when `mainbus up` publishes a new `code.ref` |
| `headlamp_context_b64` | Derived: the environment's name in base64url without padding, for Headlamp's sign-out address |

**Sizes and retention**

| Key | From |
|---|---|
| `storage_replicas` | `storage.replicas` |
| `virtualization_infra_replicas` | `virtualization.infra_replicas`, only where the VM component runs |
| `prometheus_retention`, `prometheus_volume` | `metrics.retention`; `metrics.volume_gib` as `<n>Gi` |
| `prometheus_retention_size` | Derived: 80% of `metrics.volume_gib`, in whole GB |
| `forgejo_volume`, `forgejo_quota_total` | `forgejo.volume_gib` as `<n>Gi`; `forgejo.quota_gib` as `<n>GiB` |
| `forgejo_lfs_max_file_size` | `forgejo.lfs_max_file_mib` in bytes |
| `loki_retention`, `loki_volume` | `logs.retention` in hours; `logs.volume_gib` as `<n>Gi` |
| `logs_bucket` | `logs.bucket` |
| `db_volume`, `db_wal_volume` | `db.volume_gib`, `db.wal_gib` as `<n>Gi` |
| `db_memory`, `db_shared_buffers`, `db_effective_cache_size` | `db.memory_mib`: as `Gi` when a whole number of GiB, else `Mi`; a quarter of it in MB; half of it in MB |
| `vaultwarden_volume` | `vaultwarden.volume_gib` as `<n>Gi` |
| `authentik_web_workers` | `authentik.web_workers`, `2` when absent |
| `sizing_<dir>_<workload>_<requests\|limits>_<cpu\|memory>` | Each value of the `sizing` section, only those the environment sets |
| `customer_quota_cpu`, `customer_quota_memory`, `customer_quota_storage` | `customer_namespaces.quota.*` |
| `customer_max_quota_cpu`, `customer_max_quota_memory`, `customer_max_quota_storage` | `customer_namespaces.max_quota.*` |
| `customer_container_cpu`, `customer_container_memory` | `customer_namespaces.container.*` |

**Mail, alerts and backups**

| Key | From |
|---|---|
| `mail_upstream_host`, `mail_upstream_port` | `mail.upstream.host`, `mail.upstream.port` |
| `mail_from`, `mail_from_name`, `mail_reply_to`, `mail_sender_domain` | The `mail` keys of the same names |
| `mail_discard_access`, `mail_discard_transport` | Derived from `stage`. On `lab` and `pre` the Mail Relay accepts and discards mail for the load tests' domain `nauvis.test`; on `prod` it has no such rule |
| `alerting_receiver` | `webhook` or `discord`, the key `alerting` has |
| `alerting_webhook_url`, `alerting_webhook_port` | With a webhook only: `alerting.webhook.url`, `.port` |
| `alerting_webhook_peers` | With a webhook only: `alerting.webhook.cidrs` or `.cidr`, as the egress NetworkPolicy's peers in one JSON list |
| `backup_store_endpoint`, `backup_store_bucket`, `backup_store_region` | `backup_store.endpoint`, `.bucket`, `.region` |
| `backup_db_retention` | `backups.db_days` as `<n>d` |
| `backup_volume_daily_retain`, `backup_volume_weekly_retain`, `backup_volume_concurrency` | `backups.volumes.daily`, `.weekly`, `.concurrency` |
| `backup_object_lock_retention`, `backup_object_lock_check_suspend` | Derived: the days of Object Lock as `<n>d`; whether the daily check of the backup bucket is suspended, `false` only on Hetzner Cloud and AWS at stage `pre` and `prod` |
| `backup_etcd_weekly_min_age` | Derived from `backups.etcd.weekly`: `<7n - 2>d`, the age past which weekly copies are deleted |
| `backup_cluster_id` | Read from the cluster: the first eight characters of the UID of `kube-system`. The platform database archives under `platform-<id>` |

**CI and images**

| Key | From |
|---|---|
| `ci_jobs` | `ci_runners.jobs`, 2 when absent |
| `ci_quota_requests_cpu`, `ci_quota_requests_memory`, `ci_quota_limits_memory`, `ci_quota_requests_ephemeral_storage`, `ci_quota_limits_ephemeral_storage`, `ci_quota_pods` | Derived: the ResourceQuota of `mainbus-ci`, for the job pods at their effective sizing, the spawner and the cache server |
| `ci_private_peers` | Derived: the private networks a CI job may not reach, as one JSON list. The private and link-local ranges, and whatever of the node networks, the nodes' addresses and the VPN's address falls outside them |
| `ci_job_image` | From the release file: the CI job image in the installation's own registry, by digest |
| `mainbus_image` | From the release file: MainBus's own image in the installation's own registry, by digest |

`mainbus_image` and `ci_job_image` keep the value Flux runs until the last step of `mainbus up` has pushed the new image and sets them.

#### When a value reaches the cluster

- **A changed value** reaches Flux with the next `mainbus up`, and applies at once. Until then the cluster keeps the old one, without a warning.
- **A new variable** is needed when a release adds one. Every Kustomization that uses it fails with "variable not set" until the ConfigMap has it. Run `mainbus up` before Flux reconciles the new code, or right after.
- **`mainbus start`** adds missing keys, never changes or removes one. If `environment.yml` has problems, it adds nothing and prints them. If its health wait then ends on "variable not set", bring the checkout up to date or correct `environment.yml`, and run `mainbus up`.

Flux substitutes strictly: a `${var}` without a value, or a missing ConfigMap, fails the Kustomization. Only the sizing variables carry a default. To keep a literal `${...}` in a manifest, write `$${...}`, or `$var` without braces. The Kustomizations that apply decrypted Secrets do not substitute.

#### Values that apply differently

| Value | How it applies |
|---|---|
| `firewall.*` | By Ansible, with `mainbus up` or `mainbus maintain` |
| `vpn.endpoint` | By Ansible, into the operator's peer, with `mainbus up` |
| `node_recovery.enabled`, `kubelet.*` | By Ansible, on every node, with `mainbus up` or `mainbus rebuild`, not with `mainbus maintain` |
| `libvirt.node.*` | Only to new VMs, or to one rebuilt with `mainbus rebuild` |
| `customer_namespaces.quota.*` | Only to namespaces created after the change |
| `customer_namespaces.max_quota.*` | To every new or changed quota at once. Quotas stored before are not judged again |
| `backups.etcd.daily` | On the nodes with `mainbus up` or `mainbus maintain`; in the store once you edit the Secret ([The backups section](#the-backups-section)) |
| `logs.volume_gib` | A bigger volume needs Loki's StatefulSet recreated |
| `sizing.*`, removed | The workload keeps the old value until the next `mainbus up` |
| `storage.replicas` | Longhorn reads it when it creates a volume. Check the replica count of existing volumes after a change |

### Two sources

Flux reads two Git repositories in every environment:

- **`flux-system`**, the environment repository (`flux_sync.url`), at a branch (`flux_sync.ref`), path `clusters/<env>`. It is read with the deploy key `flux-deploy-key` (Secret `flux-system`, titled `mainbus-<env>-flux` on the repository).
- **`mainbus`**, the code (`code.url`) at `code.ref`, only `platform/` and `layouts/`. It is read with the deploy key `flux-code-key` (Secret `mainbus-code`, titled `mainbus-<env>-code`).

`clusters/<env>/platform.yaml` in the environment repository connects them. It declares the GitRepository `mainbus` and the Kustomization `platform`, which applies `./layouts/<provider>` of the code. It is copied from `examples/clusters/<sample>/platform.yaml` and names no value of the environment. The Kustomization has `prune: true` and `deletionPolicy: Orphan`, so removing `platform.yaml` never deletes the platform ([layouts](https://github.com/hardstaq/mainbus/blob/v0.2.1/layouts/README.md)).

**Upgrades.** The code's ref comes from the ConfigMap, which only `mainbus up` publishes. A merge to the environment repository therefore never moves the code ahead of RKE2, the images or the tools. An upgrade is one reviewed commit to `code.ref`, applied by `mainbus up`.

**The keys.** `mainbus secrets-init` generates both. Allow each on its repository, read-only. The preflight names a missing key and checks that each one reads its repository and finds its ref; for a repository on GitHub it prints the `gh repo deploy-key add` command.

#### Run another ref once

`MAINBUS_CODE_REF=<ref>` reads the code at another branch or tag for one run, without editing `environment.yml`. It works on stages `lab` and `pre` only, for example `MAINBUS_CODE_REF=refs/heads/<branch> mainbus up -e <env>`. `mainbus test-full --ref <branch>` does the same for a full cycle.

> **Note:** Manifests applied by hand do not last. If you suspend Kustomizations on a non-production installation and apply other manifests, any change to `flux-system/mainbus-environment` makes the Kustomization `platform` apply the code's ref again and clear `spec.suspend` on every one. The same happens every ten minutes. The last step of `mainbus up` changes that ConfigMap when it sets an image.

To return such an installation to its ref, delete what only your manifests created, resume the Kustomizations, and compare the live objects with the ref's rendered manifests (`kubectl diff --server-side`).

### Which code each stage runs

`mainbus up` and `mainbus check` refuse any other ref:

| Stage | `code.ref` |
|---|---|
| `lab` | A branch, `refs/heads/<branch>`, or a tag of its release: `refs/tags/<release>` or one of its pre-releases (`-alpha.N`, `-beta.N`, `-rc.N`) |
| `pre` | `refs/tags/<release>` or `refs/tags/<release>-rc.N` |
| `prod` | Exactly `refs/tags/<release>`, and `releases/<release>.yaml` has `status: certified` |

On every stage `flux_sync.ref` is a branch, `refs/heads/<branch>`.

The ref judged is the one the run uses: `code.ref`, or `MAINBUS_CODE_REF`. The checkout that runs Ansible is not judged. For `pre` and `prod`, run the commands from a `git worktree` of the release's tag.

## Creating an environment repository

Create the repository from the code's `examples/` ([examples/README.md](https://github.com/hardstaq/mainbus/blob/v0.2.1/examples/README.md)). For a customer, follow [Onboarding a customer](onboarding.md) too, which adds what only a customer needs.

Run everything from the code checkout, `~/src/mainbus`, with the new repository next to it. Choose the names first: the repository is `mainbus-env-<name>`, one per customer, and each environment's name follows [the rules above](#what-an-environment-is), for example `acme-pre` and `acme-prod`. `bin/mainbus envs` lists the names in use.

1. **Copy the template.** The repository's own files, and the sample of the environment's provider under the environment's name:

   ```sh
   NAME=acme ENV=acme-pre SAMPLE=hcloud-sample        # or libvirt-sample, aws-sample
   REPO=~/src/mainbus-env-$NAME
   mkdir -p "$REPO/environments" "$REPO/clusters"
   cp -a examples/.gitignore examples/.yamllint examples/.sops.yaml \
     examples/README.md examples/.github "$REPO/"
   cp -a examples/environments/$SAMPLE "$REPO/environments/$ENV"
   cp -a examples/clusters/$SAMPLE "$REPO/clusters/$ENV"
   rm -f "$REPO/environments/$ENV/inventory/provider.yml"   # hcloud, aws: mainbus reserve writes the real one
   ```

2. **Edit every value of `environments/$ENV/inventory/environment.yml`** ([The configuration file](#the-configuration-file)). The samples' values are fake, and a copy keeps every name of the sample. In particular:

   - `release`, `stage`, `domain`, `operator.usernames` and `support.email`;
   - `mail`, `alerting.webhook`, `backup_store`, `vpn.endpoint` and `firewall.operator_sources`;
   - the provider's section and the hosts;
   - `flux_sync.url`: the new repository (`ssh://git@github.com/<owner>/mainbus-env-$NAME.git`, `refs/heads/master`);
   - `code`: the code's URL and the ref [its stage may run](#which-code-each-stage-runs).

   Set the [cluster networks](#cluster-networks) only where the customer's own networks collide with the defaults. Leave `group_vars/hypervisor/typed_secrets.yml` as copied.
3. **Check `clusters/$ENV/`.** Keep the sample's `kustomization.yaml` and `platform.yaml` unchanged. `platform.yaml` lists `components: [../components/vms]` exactly where `environment.yml` has a `virtualization` section.
4. **Replace the rules in `.sops.yaml`** with the environment's, with placeholders. The template's comments explain each one.

   | Provider | `path_regex` | `age` | `encrypted_regex` |
   |---|---|---|---|
   | All | `^clusters/$ENV/.*\.sops\.yaml$` | `PLACEHOLDER_AGE_RECIPIENT_$ENV` | `^(data\|stringData)$` |
   | Hetzner Cloud, also | `^environments/$ENV/secrets/hcloud\.sops\.yaml$` | `PLACEHOLDER_OPERATOR_RECIPIENT_$ENV` | None |
   | AWS, also | `^environments/$ENV/secrets/aws\.sops\.yaml$` | `PLACEHOLDER_OPERATOR_RECIPIENT_$ENV` | None |

5. **Rewrite `README.md`**: the customer, its environments, and the warning that `git clean -xfd` in the checkout deletes the age key and the root CA's key.
6. **Publish and register the repository.** Run `git init -b master` in `$REPO`, set its `origin` to the `flux_sync.url` of step 2, commit, create the private repository on the Git host and push. Then:

   ```sh
   bin/mainbus repo add "$REPO"
   bin/mainbus envs                  # the new environment, its stage, release and code ref
   ```

7. **Check it offline**, with this checkout at the environment's `code.ref` ([Checking an environment repository](#checking-an-environment-repository)):

   ```sh
   bin/mainbus check --repo "$REPO" --all
   ```

8. **Generate the keys.** `mainbus secrets-init -e $ENV` installs the pinned tools and creates the environment's SSH key, RKE2 token, both Flux deploy keys, its age key (the recipient replaces the placeholder in `$REPO/.sops.yaml`) and the generated secrets under `$REPO/clusters/$ENV/secrets/`.

   Back up the age key at once ([Keeping secrets off the cluster](operator-secrets.md)). Then, on a cloud provider:

   - Hetzner Cloud: store the operator's recipients and the tokens as in [Store the tokens on hardware keys](hcloud.md#the-token-ceremony) (`mainbus hcloud-operator-recipients -e $ENV`, `mainbus hcloud-token-set -e $ENV --project ...`).
   - AWS: deploy the bootstrap stack (`mainbus aws-bootstrap -e $ENV`), then store the keys as in [Store the keys on hardware keys](aws.md#the-key-ceremony) (`mainbus aws-operator-recipients -e $ENV`, `mainbus aws-key-set -e $ENV --kind ...`).
9. **Type in the secrets** that a provider issues ([Adding a secret](secrets.md#adding-a-secret)). The Mail Relay's upstream login, on every provider, has two hidden prompts:

   ```sh
   mainbus secret-set -e $ENV --file clusters/$ENV/secrets/mail-relay/mail-relay-upstream.sops.yaml
   ```

   On Hetzner Cloud, also the backup store's key that Object Storage issued ([The store](backups.md#the-store)), and `logs-store`, the cluster project's key ([Buckets](hcloud.md#the-buckets)). Both are declared in `typed_secrets.yml` before `mainbus secrets-init`, which refuses the environment without them:

   ```sh
   mainbus secret-set -e $ENV --file clusters/$ENV/secrets/backup/backup-store.sops.yaml
   mainbus secret-set -e $ENV --file clusters/$ENV/secrets/monitoring/logs-store.sops.yaml
   ```

   On AWS, the same two files with the access keys of the IAM users `mainbus-$ENV-backup-store` and `mainbus-$ENV-logs-store` ([Buckets](aws.md#the-buckets)).

   Commit `.sops.yaml` and every new `*.sops.yaml` in `$REPO`, and push.
10. **Add the two deploy keys**, read-only, one per source ([Two sources](#two-sources)): `flux-deploy-key.pub` on the environment repository and `flux-code-key.pub` on the code repository. Use the Git host's web interface (on GitHub: Settings, Deploy keys), or the GitHub CLI:

    ```sh
    SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)
    gh repo deploy-key add "$SECRETS/flux-deploy-key.pub" -R <owner>/mainbus-env-$NAME -t mainbus-$ENV-flux
    gh repo deploy-key add "$SECRETS/flux-code-key.pub" -R <owner>/mainbus -t mainbus-$ENV-code
    ```

    Only an administrator of a repository can add a deploy key. The code repository is therefore the one `code.url` names, your own fork or mirror of [hardstaq/mainbus](https://github.com/hardstaq/mainbus), shown as `<owner>/mainbus`. MainBus reads the code over SSH with this key, also when the repository is public.
11. **Add the check's key**, once per repository: the Actions secret `MAINBUS_CODE_KEY` ([Check on every push](#check-on-every-push)).
12. **Install.**

    - libvirt: `mainbus up -e $ENV`.
    - Hetzner Cloud: `mainbus reserve`, set `vpn.endpoint` from the new `provider.yml`, `mainbus node-image`, push, `mainbus up` ([First installation](hcloud.md#the-first-mainbus-up)).
    - AWS: `mainbus aws-smoke`, then the same steps as on Hetzner Cloud ([First installation](aws.md#the-first-mainbus-up)).
13. **Connect the workstation**, then create the [first administrator](#first-administrator-by-hand):

    ```sh
    mainbus trust-ca -e $ENV
    mainbus vpn-import -e $ENV
    mainbus vpn-up -e $ENV
    mainbus credentials -e $ENV
    ```

**A second environment in the same repository**, `acme-prod` next to `acme-pre`, takes steps 1 to 4 for its own directories and rules, then 7 to 10, 12 and 13. It gets its own age key, deploy keys and tunnel. One `MAINBUS_CODE_KEY` serves the whole repository.

### Environments side by side

One workstation can run several libvirt environments and operate several cloud ones. No two environments may share these values:

| Where | Distinct |
|---|---|
| Everywhere | `domain` (neither equal nor one under the other), `backup_store.endpoint` with `.bucket`, every `hcloud.projects` value, `vpn.endpoint`. On AWS a bucket's name is global |
| Same `libvirt.uri` | `libvirt.network.name`, `.bridge`, `network.cidr` (no overlap), the pools' names and directories (none inside another), the VM names, every MAC, and no `libvirt.vm_prefix` that another one starts with: next to `local`, do not start a prefix with `mainbus-` |

The preflight of every `mainbus up` compares its own environment with every environment the workstation knows, `mainbus check --all` does the same offline, and each problem names the key to change. A registered repository that does not exist is left out with a warning. A registry entry that is not an absolute path stops the preflight. The [cluster networks](#cluster-networks) are not compared.

**How MainBus recognises what belongs to an environment** on libvirt:

- **Network.** Its `<mainbus:network>` metadata names the environment. `mainbus up`, `start` and `purge` refuse a network of the same name that belongs to another environment, or that has no metadata and another domain or bridge. A network without metadata but with the environment's domain and bridge is taken as its own, and `mainbus up` adds the metadata without restarting it.
- **Pool.** Its directory is `libvirt.pool.path` or `libvirt.backup_store.pool.path`. `mainbus up`, `down` and `purge` refuse a pool of that name in another directory, before they change anything.
- **VM.** Its metadata names the environment, for a node and for the backup store.

**After you add a libvirt environment** and register its repository, run `sudo scripts/prepare-workstation.sh` again: the firewall rules are per bridge. `--bridges` lists what it allows. The DNS route of each domain comes from one libvirt hook that serves every network with the metadata.

### Checking an environment repository

`bin/mainbus check` checks an environment repository offline: no cluster, no network, nothing decrypted. Run it before you push a change and before `mainbus up`.

```sh
bin/mainbus check --repo ~/src/mainbus-env-hcloud1 --all   # every environment and the uniqueness pass
bin/mainbus check --repo ../mainbus-env-acme acme-pre      # one environment of a repository
bin/mainbus check hcloud1                                  # found through the registry
bin/mainbus check --all                                    # every registered repository
bin/mainbus check --repo DIR --unique                      # the uniqueness pass alone
```

Run it with the code checkout at the environments' `code.ref`, because the verdict that counts is that of the code they run. It warns when the checkout is elsewhere, compared with the branch as last fetched from `origin` or with the tag, and when tracked files of the code have uncommitted changes.

Each line is `ok`, `FAIL`, `skip` or `WARN`. For each environment it checks:

| Check | What |
|---|---|
| Name and repository | As [the resolver takes them](#what-is-refused) |
| Stage rules | [Which code each stage runs](#which-code-each-stage-runs) and [Stage prod](#stage-prod) |
| Configuration | The values of `environment.yml`, and the files that Ansible renders from them, with throwaway keys. Skipped for an environment without a release, and for one on a cloud provider before `mainbus reserve` wrote its `provider.yml` |
| Flux | `clusters/<env>/platform.yaml` builds against this checkout's `layouts/`, and every Kustomization it applies against `platform/` |
| SOPS | Every `*.sops.yaml` holds only encrypted values where its rule encrypts, and is encrypted to exactly the recipients of its rule (else run `mainbus secret-updatekeys`). On Hetzner Cloud the token rule is a rule of its own, without `encrypted_regex`, and names the operator's recipients only, never an environment's key |
| Key material | `.gitignore` ignores `environments/<env>/.secrets/` and the key patterns, and no file Git would commit holds a private key or has a key's name. Files under `.secrets/` are never read |

`--all` adds the uniqueness pass: the environments of every registered repository and of the checked one, compared as in [Environments side by side](#environments-side-by-side). With `--repo`, only the pairs with its own environments.

The command exits 0 when every check passed, 1 when one failed and 2 when the arguments are refused. `--keep` keeps the rendered files and says where they are.

#### Check on every push

The template's `.github/workflows/check.yml` runs `mainbus check` on every push and pull request on GitHub, with the code at each environment's `code.ref`. It reads the code with the Actions secret `MAINBUS_CODE_KEY`, a read-only deploy key. Add it once per repository:

```sh
ssh-keygen -t ed25519 -N '' -f code-read
gh repo deploy-key add code-read.pub -R <owner>/mainbus -t mainbus-env-<name>-ci
gh secret set MAINBUS_CODE_KEY -R <owner>/mainbus-env-<name> < code-read
rm code-read code-read.pub
```

`<owner>/mainbus` is the code repository that `code.url` names, a fork or mirror you administer.

From the checkout of an environment repository, `mainbus check --repo . --all` checks it, and `uv run --project <code> yamllint .` lints it with the code's pinned yamllint.

### The samples

`examples/` is an environment repository of samples, the template of a new one. The samples have fake values and documentation addresses, no keys and no secret files. Every command that acts on a cluster refuses them.

| Sample | What it shows |
|---|---|
| `libvirt-sample` | Three nodes on the workstation, on `10.78.0.0/24`, stage `lab`, with [the VM component](#the-vm-component) |
| `hcloud-sample` | Three nodes on Hetzner Cloud, cluster networks of its own and one `sizing` override. The Load Balancer and the VPN Floating IP take the place of the LoadBalancer Services |
| `aws-sample` | Three `c6a.2xlarge` in one zone of `eu-central-1`, backups in `eu-west-1`, one Longhorn replica, cluster networks of its own |

Each has its configuration in `examples/environments/<sample>` and its Flux files in `examples/clusters/<sample>`. The cloud samples' `provider.yml` shows what `mainbus reserve` writes for a real environment.

### An environment without a release {#an-environment-without-a-release}

An environment whose `environment.yml` has no `release` runs no MainBus. It has no `clusters/<env>` and no `group_vars`, and `mainbus check` skips its platform checks. Use one to prove a provider account before you install: with only an `hcloud` section, `mainbus hcloud-smoke` works. Add the `release` and `clusters/<env>` to install ([First installation](hcloud.md#the-first-mainbus-up)).

## Changing the domain

> **Warning:** A domain change affects sign-in, certificates, the VPN and every client. Rehearse it on a non-production installation first. For an installation with data, plan it as a migration, not as one `mainbus up`. For a local environment, or any other without data to keep, [install again](#install-again-on-the-new-domain) instead.

### Choose the domain

`domain` may be any DNS name the operator controls. A name in a real zone, for example `hcloud1.example.com`, stays reachable through the VPN only while it has no public record under it. Check two things first:

- **Public records.** A name that the cluster's DNS does not answer itself (`api.`, or a customer's name outside `int.`) goes to the upstream resolver. A record created later under `<domain>`, a wildcard in the parent zone included, is what pods then get for it.
- **DNSSEC.** If the zone is signed, a validating resolver on a VPN client rejects the cluster's unsigned answers for `<domain>`. Check whether the zone has a DS record, and whether the workstation's resolver validates (`resolvectl status`: `DNSSEC=no/unsupported` means it does not).

The root CA is constrained to the environment's domain ([The platform CA](security.md#the-platform-ca)). Changing `domain` therefore requires [replacing the root CA](operator-records.md#replacing-the-root-ca) and running `mainbus trust-ca -e <env>` again on every workstation and device.

### What `mainbus up` changes

`mainbus up` publishes the new domain to Flux, and nothing under `clusters/<env>` names it. It updates:

- **Certificates:** cert-manager issues new ones for every platform name.
- **authentik:** its Ingress, the redirect and launch URLs, the base URL and the footer links. The OIDC issuers, `https://auth.<domain>/application/o/<slug>/`, follow the host.
- **API servers:** the authentication configuration gets the new issuer URLs, without a restart.
- **Forgejo:** `DOMAIN`, `ROOT_URL`, the clone URLs and the login source `MainBus`.
- **Vaultwarden, Grafana, Headlamp, wg-portal and the MainBus UI:** their addresses.
- **Nodes:** the platform names in `/etc/hosts`, and RKE2's `config.yaml` and `registries.yaml`, which restarts RKE2 one server at a time.
- **MainBus's image:** `git.<domain>/...`, the same image in the same registry, set in the last step.
- **wg-portal's defaults** for peers created from then on.

The API server's pod keeps a copy of the node's `/etc/hosts` from when it was created. When that copy lacks the new names, `mainbus up` recreates the pod, one server at a time, with the cluster's health checked before and after.

### What you change by hand

- **The VPN.** Existing peers in wg-portal, the operator's included, and `wg-<env>.conf` keep the old search domain. The NetworkManager connection keeps it until you run `mainbus vpn-import -e <env>` again.
- **Passkeys** and other WebAuthn credentials are bound to the old host names: authentik's MFA devices and Vaultwarden's two-step login. TOTP is not. Everyone signs in again.
- **Addresses written once:** `akadmin@<domain>` in authentik, `mainbus-admin@<domain>` and the machine accounts `<login>@<domain>` in Forgejo.
- **Outside the cluster:** Git remotes, webhooks and mirrors with the old URL, Bitwarden clients, kubeconfigs with the old issuer and their token cache ([Cluster access](cluster-access.md)), links in mails already sent, bookmarks, and a customer's Ingresses under the old `int.<domain>` in the customer's own repository.

### Install again on the new domain

> **Warning:** `mainbus down` deletes the cluster and its data.

1. Set the new `domain`, commit and push.
2. Run `mainbus down -e <env>`. On Hetzner Cloud it keeps the addresses, so the VPN endpoint stays.
3. [Replace the root CA](operator-records.md#replacing-the-root-ca). The `mainbus up` of that procedure installs the cluster on the new domain, and the new operator peer gets a new `wg-<env>.conf`.
4. Run `mainbus vpn-import -e <env>`.
5. Create the [first administrator](#first-administrator-by-hand).

## Pausing an environment

On libvirt, free the workstation's CPU and memory without losing anything:

```sh
mainbus stop -e <name>     # shuts the VMs down in place
mainbus start -e <name>    # boots them again
```

Disks, network and secrets stay as they are, so the cluster comes back as it was. `mainbus down` is different: it removes the VMs and their disks, and the next `mainbus up` builds a new cluster with new secrets. Both `down` and `purge` keep the root CA with the age key, so you do not have to trust it again.

## Using an environment from the workstation

After `mainbus up -e <name>`, wait until Flux has deployed the CA: `kubectl -n flux-system get kustomization mainbus-ca` shows Ready. Then set up `kubectl`, the VPN and the browser once, and create the first administrator.

### Use kubectl

```sh
cd ~/src/mainbus
eval "$(bin/mainbus use <name>)"     # KUBECONFIG, PATH and MAINBUS_ENV, this shell only
kubectl get nodes
```

This uses the pinned `kubectl` of the environment's release, from `~/.cache/mainbus/bin/<release>`. `bin/mainbus env <name>` prints the `KUBECONFIG` and `PATH` export lines instead, and says when `mainbus up` has not written the kubeconfig or `mainbus tools` has not installed the tools.

The admin kubeconfig points at the environment's API endpoint, an address and not `api.<domain>`: the virtual IP on libvirt, the load balancer's address on Hetzner Cloud and AWS. It holds cluster-admin certificates, so keep it for the operator and for emergencies. People get [a kubeconfig of their own](cluster-access.md).

### Connect the VPN

Every web tool is reachable only through the VPN, unless [its exposure](#the-exposure-section) says otherwise.

```sh
mainbus vpn-import -e <name>   # once per fresh install: the NetworkManager connection wg-<name>
mainbus vpn-up -e <name>
mainbus vpn-down -e <name>
```

One MainBus tunnel is up at a time: `vpn-up` brings every other environment's down first ([Reaching the web tools](local-environment.md#reaching-the-web-tools-the-vpn)).

### Trust the environment's CA in the browser

Every web service has a certificate from the environment's own CA. Its root survives rebuilds, so trust it once per workstation and environment:

```sh
mainbus trust-ca -e <name>
```

Then quit the browser completely (closing the window can leave it running: `pkill -x brave` or the equivalent) and start it again.

The command reads the root from `.secrets/mainbus-ca.crt`, and says when the cluster signs with another CA. It writes two places, and replaces whatever MainBus CA of that environment was there before:

- your NSS database, which Chromium, Brave and Chrome use;
- the system anchor `mainbus-ca-<name>.crt`, for curl and Firefox on Arch (asks for sudo).

It also shows the domain the root may sign for, and warns when a root has no such constraint. In that case, [replace the root CA](operator-records.md#replacing-the-root-ca).

```sh
mainbus trust-ca-list               # every MainBus CA trusted here, against the registry
mainbus trust-ca-remove -e <name>  # take one environment's CA off this workstation
```

`mainbus trust-ca-list` changes nothing. It marks each entry `current`, `stale` or `old name`, and flags as `ORPHAN` those of an environment that no registered repository has. `mainbus trust-ca-remove` deletes one environment's entries and its anchor, an orphan's too, and leaves `.secrets/mainbus-ca.crt` alone.

### Default logins

```sh
mainbus credentials -e <name>
```

This writes every administrator and break-glass login of the environment (Forgejo, authentik, Grafana, Vaultwarden's admin token, the kubeconfig) to `credentials.md` in the environment's `.secrets/`, readable only by you. The file ends with the VPN peer and its split DNS lines.

Generate the file again instead of editing it, and never copy it into Git or a chat. `mainbus purge` removes it.

### First administrator, by hand

Create the first personal administrator in authentik after every `mainbus up` that creates authentik's database: a new environment, or `down` then `up`. MainBus creates no users, so a person always sets the initial password. Load test tools may create test users on stages `lab` and `pre`, never on `prod`.

1. Sign in at `https://auth.<domain>` as `akadmin`, with the password from `mainbus credentials`.
2. Under Directory > Users, create your user and set its password. Its user name must be one of `operator.usernames`, or the tools never see its `mainbus-*` groups.
3. **Create a user for every other name in `operator.usernames`** before you appoint the first customer admin, or take a name nobody will use out of the list. The [warning above](#operator-user-names) explains why.
4. Under Directory > Groups > `mainbus-admins`, add your user: cluster-admin in Kubernetes, Admin in Grafana. Use `mainbus-viewers` for a second, read-only operator account, never for a customer's person.
5. Sign in as that user and add a passkey or TOTP under Settings > MFA Devices.

If `mainbus smoke` fails on a user with a listed name that a customer admin made, delete that user and create the real account.

Group membership is data in authentik, not in Git, so Flux never changes who is in a group.

> **Note:** Use `akadmin` in a private window only. Every tool that signs in through authentik receives whoever is signed in to authentik in that browser. `akadmin` is in no MainBus group, so Grafana refuses it ("IdP did not return a role attribute") and the cluster UI shows nothing. To switch users, sign out at `https://auth.<domain>` first.

### Edit secrets

`mainbus secret-new` and `mainbus secret-edit` need `nvim`, `vim` or `vi` on the workstation, tried in that order. They ignore `EDITOR`, because a graphical editor that returns at once can leave a secret in clear in a temporary file ([Secrets](secrets.md)). `scripts/prepare-workstation.sh` installs vim when none of the three is there. `mainbus secret-set` needs no editor.

### If the browser cannot resolve the names

Check that the browser's "secure DNS" setting does not force an external provider, which bypasses the resolver that answers `*.<domain>`: on libvirt the one that `scripts/prepare-workstation.sh` configures, on a cloud provider the VPN's DNS.

## The commands by provider

Every command that acts on an environment takes `-e <name>` ([Choosing the environment](#choosing-the-environment)) and reads the provider from its `environment.yml`. A command that changes something first says which environment it acts on. One that a provider does not have is refused before anything is locked, asked for or decrypted.

> **Warning:** Rehearse `down`, `purge`, `maintain`, `rebuild`, `drill` and `restore` on a non-production installation of the same provider before you run them in production.

### Install, operate and remove

| Command | libvirt | Hetzner Cloud | AWS | Notes |
|---|---|---|---|---|
| `mainbus up`, `down`, `purge` | Yes | Yes | Yes | [Hetzner Cloud](hcloud.md#mainbus-up), [AWS](aws.md#mainbus-up). On AWS `down` and `purge` take the `cluster_write` key and never touch a bucket |
| `mainbus purge --logs-bucket` | No | Yes, after `mainbus down` | No | Also deletes the environment's logs bucket. Never on prod; pre needs `--logs-bucket-pre`; it takes no `--force` and asks for its code after showing the bucket's name, objects and size ([details](hcloud.md#mainbus-down-and-mainbus-purge)). MainBus never deletes a bucket on AWS |
| `mainbus stop`, `start` | Yes | No | No | A cloud provider has no pause: `mainbus down` keeps the addresses but deletes the servers with all their data, and `mainbus up` builds a new cluster. Hetzner bills stopped servers |
| `mainbus status` | Yes | No | Yes | libvirt: the VMs. AWS: the provider's view, with the `cluster_read` key ([details](aws.md#status-drift-and-failover)). On Hetzner Cloud use `kubectl get nodes` and the Hetzner Console |
| `mainbus maintain` | Yes | Yes | Yes | One node at a time. On a cloud provider the VPN address moves before each drain. With `storage.replicas: 1` a node's Longhorn replicas move first ([Node maintenance](maintenance.md)) |
| `mainbus rebuild --node <node>` | Yes | Yes | No | On Hetzner Cloud in place: the same server, its disk written again ([Rebuild a node](maintenance.md#rebuild-a-node)) |
| `mainbus backup`, `restore` | Yes | Yes | No | [Before the cycle](backups.md#before-the-cycle), [Restore](backups.md#restore). On AWS follow the steps by hand |
| `mainbus drill` | Yes | Yes | Yes | `etcd-restore` and `all` on `lab` or `pre`; `pitr` and `health` on `prod` too ([Release drills](drills.md)) |

### Provider objects

| Command | libvirt | Hetzner Cloud | AWS | Notes |
|---|---|---|---|---|
| `mainbus reserve`, `node-image` | No | Yes | Yes | Network, addresses and load balancer; the nodes' image ([Hetzner Cloud](hcloud.md#mainbus-reserve), [AWS](aws.md#mainbus-reserve)) |
| `mainbus drift`, `failover` | No | No | Yes | `drift` compares AWS with the inventory; `failover --to <node>` moves the VPN address ([details](aws.md#status-drift-and-failover)) |
| `mainbus hcloud-smoke`, `hcloud-sweep`, `hcloud-token-set`, `hcloud-operator-recipients` | No | Yes | No | [API tokens](hcloud.md#the-tokens) |
| `mainbus aws-bootstrap`, `aws-operator-recipients`, `aws-key-set`, `aws-smoke` | No | No | Yes | [Access keys](aws.md#the-keys) |

### Access and secrets

These work on every provider.

| Command | Notes |
|---|---|
| `mainbus smoke` | Checks the installation. SSH to each node's public address when it has one, else its private one |
| `mainbus credentials` | The logins, into `.secrets/credentials.md` |
| `mainbus kubeconfig` | A person's own 24-hour kubeconfig, through authentik. With `--domain <domain>` instead of `-e` it needs no repository ([A kubeconfig from any browser](cluster-access.md#a-kubeconfig-from-any-browser-mainbus-kubeconfig)) |
| `mainbus trust-ca`, `trust-ca-remove`, `trust-ca-list` | This workstation's trust stores. `trust-ca-list` takes no `-e` |
| `mainbus ca-key-readers` | Who can read the CA's key, read only |
| `mainbus vpn-import`, `vpn-up`, `vpn-down` | NetworkManager on this workstation, connection `wg-<env>`. No sudo |
| `mainbus secrets-init`, `tools` | The environment's keys and generated secrets; the pinned tools. On Hetzner Cloud and AWS the backup store's key is typed in, never generated |
| `mainbus secret-new`, `secret-edit`, `secret-set`, `secret-updatekeys` | `--file` is relative to the environment's data root and under `clusters/<env>/`. Another environment's file is refused, with the `-e` it needs |
| `mainbus secret-check` | Tries each typed credential at its service, read only ([Check the typed credentials](secrets.md#check-the-typed-credentials)). `--skip-provider-tokens` leaves out the Hetzner or AWS ones |
| `bin/mainbus env`, `locate`, `envs`, `repo`, `use` | Where an environment is, the registry and this shell's environment |
| `mainbus deps` | Installs the Python packages and Ansible collections for every provider; `--extras hcloud` where libvirt's headers are missing |

### Tests

| Command | libvirt | Hetzner Cloud | AWS | Notes |
|---|---|---|---|---|
| `mainbus test-full` | Yes | No | No | Takes the environment down and builds it again |
| `mainbus test-customer-network` | Yes | Yes | Yes | Stage `lab` or `pre` only |
| `mainbus test-public-ingress` | No | Yes | Yes | Stage `lab` or `pre` only. Create the DNS record it prints yourself |

These take no environment: `lint`, `test`, `image`, `image-oci`, `image-check`, `test-customer-policy`, `pins`, `release-tag` and `trust-ca-list`.

### What each command destroys

The commands that destroy something ask for the environment's name and a typed code first.

| Command | Destroys data? |
|---|---|
| `mainbus up` | No: it converges, and is idempotent |
| `mainbus stop`, `start` | No: the platform database is hibernated and the VMs shut down in place, then woken again |
| `mainbus maintain` | No: one node at a time, drained first |
| `mainbus rebuild --node <node>` | That node's disks. The data has copies on the other nodes first |
| `mainbus down` | Yes: the cluster, its nodes and their disks, so every workload and its data |
| `mainbus purge` | Yes: what `down` removes, and the image, the pool, the network and the environment's secrets on the workstation, but not the age key. `--logs-bucket` (Hetzner Cloud) also deletes the logs bucket |
| `mainbus restore` | Yes: it replaces the platform database and the volumes with the backups. On prod it needs `--prod` |
| `mainbus smoke`, `status`, `credentials`, `kubeconfig`, `ca-key-readers` | No: read only, or a file on the workstation |
| `mainbus drill` | No data lost, but `etcd-restore` and `all` restore etcd on every server and stop the control plane meanwhile, so never on prod. `pitr` runs on prod after a typed confirmation |
| `mainbus test-full` | Yes: it takes the environment down and builds it again |
| `mainbus trust-ca` | No: the workstation's trust stores only |

## What is shared

Everything outside an environment's files is shared by every environment: `ansible/`, `platform/`, `layouts/`, `releases/`, `bin/mainbus` and the CLI. None of it holds a value of an environment: no address, MAC, repository URL or domain. Documentation inside `platform/` writes `<domain>` and names the key instead.
