# Local environment

Run a complete MainBus installation on one workstation: three RKE2 nodes as
libvirt virtual machines, with the same platform and the same configuration
file as an installation on a cloud provider.

This page uses the example environment `local`, whose repository is
`mainbus-env-local`, checked out at `~/src/mainbus-env-local`. Every value of
the environment (addresses, names, sizes) is defined once, in
`environments/local/inventory/environment.yml` of that repository;
[Environments](environments.md) explains each key.

`bin/mainbus` finds an environment through its registry: add the repository
once with `mainbus repo add ~/src/mainbus-env-local`. Flux reads two sources:

- `flux-system` reads `mainbus-env-local` at `refs/heads/master`, path
  `clusters/local`;
- the GitRepository `mainbus` reads the code at the `code.ref` that
  `environment.yml` names.

## What it builds

| | |
|---|---|
| Nodes | Three hosts in `mainbus_nodes`, named with `libvirt.vm_prefix`: openSUSE Leap Micro 6.2, each an RKE2 server running etcd, the control plane and workloads |
| Size per node | `libvirt.node.*`: vCPUs, memory, and three disks: root (OS, etcd, logs), data (Longhorn) and images (containerd). See [Disks](#disks) |
| Network | The libvirt network `libvirt.network.name` on its bridge, `network.cidr` with `network.gateway`, NAT to the outside. Nodes get fixed addresses by DHCP reservation (their `ansible_host` and `libvirt.macs`) |
| Control-plane VIP | `api_vip` (`api.<domain>`), held by kube-vip |
| Ingress | Traefik (packaged with RKE2): public entrypoints on `loadbalancer.addresses.ingress`, announced by kube-vip, and a VPN-only entrypoint for the web tools. See [Addresses and names](#addresses-and-names) |
| TLS | cert-manager with the ClusterIssuer `mainbus-ca`: an intermediate in the cluster under a root kept on the workstation. Every web service uses it |
| Persistent volumes | Longhorn on each node's data disk, `storage.replicas` copies per volume. Use 2 here: the three nodes share one physical disk, and a third copy slows etcd's disk syncs |
| PostgreSQL | CloudNativePG cluster `platform` in namespace `mainbus-db`: three PostgreSQL 18 instances, one per node, at `platform-rw.mainbus-db.svc` ([Platform database](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/db/README.md)) |
| Observability | Namespace `mainbus-monitoring`: Prometheus, Alertmanager, Grafana at `https://grafana.<domain>`, Loki (its data in the bucket `logs.bucket` of the backup store), and Grafana Alloy on every node as the only collector ([Monitoring](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/monitoring-metrics/README.md)) |
| Git, CI, registry | Forgejo 15 LTS at `https://git.<domain>`, admin `mainbus-admin`; Forgejo Actions runners in `mainbus-ci`. Git over HTTPS only, with an access token: `https://git.<domain>/<owner>/<repo>.git` ([Forgejo](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/forgejo/README.md)) |
| Identity | authentik at `https://auth.<domain>`, configured as code through blueprints. Grafana, Forgejo, Headlamp, wg-portal, Vaultwarden and the MainBus UI sign in through it over OIDC ([authentik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/authentik/README.md)) |
| Cluster access | Headlamp at `https://console.<domain>` for operator and customer groups; `mainbus kubeconfig` or kubelogin for the command line. The certificate kubeconfig is the break-glass path ([Cluster access](cluster-access.md)) |
| Passwords for people | Vaultwarden at `https://pass.<domain>`, single sign-on through authentik only (`SSO_ONLY`); admin panel `/admin` with the admin token ([Vaultwarden](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vaultwarden/README.md)) |
| Virtual machines | Optional component (KubeVirt and CDI), off without a `virtualization` section in `environment.yml`. To turn it on or off, see [Virtual machines](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vms/README.md) and [The VM component](environments.md#the-vm-component) |
| Secrets | SOPS-encrypted files in `clusters/local/secrets/` of `mainbus-env-local`, decrypted by Flux with the environment's age key ([Secrets](secrets.md)) |
| Backups | Garage on its own VM outside the cluster, the host of `backup_store` (`libvirt.backup_store`: sizes, MAC and pool). Everything reaches it encrypted by the gateway in `mainbus-backup` ([Backups and restore](backups.md)) |

### Disks

Node disks are thin qcow2 files in the libvirt pool `libvirt.pool`. The
workstation pays for what the guests write, not for the full size.

- **Root:** an overlay on one shared, read-only base image.
- **Data:** an empty disk for Longhorn.
- **Images:** an empty disk for RKE2's containerd, XFS at
  `/var/lib/rancher/rke2/agent/containerd`, so container images cannot fill
  the root disk that holds etcd. Expect about 15 GiB of images per node.

Leave memory for the workstation itself when you size the nodes: the guests
keep most of what they get as page cache.

### Addresses and names

`*.<domain>` resolves to the public ingress address through the network's
dnsmasq. The platform's web tools (auth, git, console, grafana, pass, vpn,
ui) are different: they are only on Traefik's `vpn` entrypoint, at the
ClusterIP `.44` of the service CIDR (Service `traefik-vpn`, 10.43.0.44 on
RKE2's defaults), which only the VPN reaches. See
[Reaching the web tools: the VPN](#reaching-the-web-tools-the-vpn).

LoadBalancer addresses come from `loadbalancer.pool`, assigned per Service
([Traefik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/traefik/README.md)).

Choose a node network that overlaps neither your home or office network nor
RKE2's default pod and service ranges (10.42.0.0/16 and 10.43.0.0/16). Those
defaults apply while `network.pod_cidr` and `network.service_cidr` are absent.

## Differences from a cloud installation

A workstation gives some things that a cloud network does not. Keep them in
mind when you use this environment to prepare a change for another one:

| | Local environment | Cloud installation |
|---|---|---|
| **Service addresses** | kube-vip announces any address on the libvirt bridge (ARP) | The API VIP, Traefik's public address and the VPN's UDP endpoint use the provider's floating IP or load balancer. Hetzner Cloud's load balancers do not carry UDP |
| **Name resolution** | libvirt's dnsmasq resolves the domain for the workstation and the nodes | Nodes get their names from Ansible (`/etc/hosts`), VPN clients from CoreDNS |
| **Access to the nodes** | The workstation reaches every node and port directly | Only the allowlisted API VIP and the VPN endpoint are reachable from outside, and SSH only where the provider firewall allows it |
| **Exposure** | The network exists only on the workstation | Nodes can have a public address, so an open port matters |

The host firewall is the same everywhere ([Node firewall](node-firewall.md));
here the libvirt gateway is the operator's address.

## Safety: what it touches on the workstation

**What MainBus creates:**

- the environment's libvirt network and pool (`libvirt.network.name`,
  `libvirt.pool.name`) and the domains named `<libvirt.vm_prefix>*`;
- the environment's secrets directory, `environments/local/.secrets/` of the
  `mainbus-env-local` checkout (gitignored; `bin/mainbus locate local --field
  secrets_dir` prints it);
- `~/.cache/mainbus/images`, `~/.cache/mainbus/tools` and
  `~/.cache/mainbus/bin`: pinned `sops`, `age`, `kubectl`, `helm`,
  `virtctl`, Rust, `promtool`, `amtool` and `alloy`, checked against their
  checksums. Nothing is installed system-wide.

**What it never touches:** the workstation's own network connection, and any
other libvirt network, pool or domain.

**How it tells its own objects apart:**

- *Network:* it carries metadata that names its environment
  (`<mainbus:network>`, `virsh net-dumpxml --inactive <network>`). `up` and
  `start` refuse to define or restart, and `purge` to remove, a network of
  that name that belongs to another environment. A network without metadata
  is adopted by `up` only if it has this environment's domain and bridge.
- *Pool:* one of the same name in another directory than `libvirt.pool.path`
  is refused by `up`, `down` and `purge` before anything changes.
- *Node VMs:* `up` starts an existing domain only if its metadata names this
  environment. `down` removes only domains whose name starts with
  `libvirt.vm_prefix` **and** whose metadata names this environment. A VM you
  made by hand with that prefix is left alone.
- *Backup store:* it counts as this environment's only by its
  `<backup:installation>` metadata. `down` and `purge` never select it or its
  pool, so the backups stay. Remove them by hand if you mean to
  ([Backups and restore](backups.md)).

Several environments can share one workstation: see
[Environments side by side](environments.md#environments-side-by-side).

**Nothing starts at boot:** neither the network, the pool nor the VMs. After
a workstation reboot, run `mainbus start`.

> **Warning:** Keep a copy of the age key outside the workstation. Without it
> no committed encrypted file can be read.

`mainbus purge` deletes `.secrets/` except `age.key`; deleting that takes
`mainbus purge -e local --delete-age-key`. While the backup store VM exists,
purge keeps the environment SSH key too, because the store accepts only that
key. `git clean -xfd` in the environment repository's checkout deletes both:
back them up first ([What the operator keeps](operator-records.md)).

## First time

Create the environment from the code checkout, with the environment
repository (here `mainbus-env-local`) cloned next to it.

1. Prepare the workstation. The script is for Arch Linux; on any other
   distribution, do the same by hand as
   [A new workstation](new-workstation.md#what-to-install) describes.

   ```sh
   sudo scripts/prepare-workstation.sh   # Arch Linux: packages, libvirtd, libvirt group, ufw rules for the bridge
   # log out and back in
   ```

2. Install the tools, register the environment and generate its secrets:

   ```sh
   bin/mainbus deps                         # Python toolchain, Ansible collections, pinned tools, the CLI
   bin/mainbus repo add ../mainbus-env-local   # the registry finds local there
   bin/mainbus envs                      # local, its repository, provider, stage, code ref
   bin/mainbus secrets-init -e local       # pinned tools, keys, age key, generated secrets
   ```

3. **Back up the age key** (`bin/mainbus locate local --field age_key`)
   somewhere outside the workstation. MainBus does not copy it for you.
4. Add both Flux deploy keys, read-only, on the Git host. You need admin
   rights on both repositories. The keys are in the directory
   `bin/mainbus locate local --field secrets_dir` prints:

   - `flux-deploy-key.pub` on the environment repository;
   - `flux-code-key.pub` on the code repository that `code.url` names: your
     own fork or mirror of
     [hardstaq/mainbus](https://github.com/hardstaq/mainbus), shown as
     `<owner>/mainbus` below.

   On GitHub, use each repository's Settings, Deploy keys, and leave write
   access off. With the GitHub CLI logged in:

   ```sh
   SECRETS=$(bin/mainbus locate local --field secrets_dir)
   gh repo deploy-key add "$SECRETS/flux-deploy-key.pub" \
     -R <owner>/mainbus-env-local -t mainbus-local-flux   # the environment repository
   gh repo deploy-key add "$SECRETS/flux-code-key.pub" \
     -R <owner>/mainbus -t mainbus-local-code              # the code; read-only by default
   ```

   Flux reads the code over SSH with this key, also when the repository is
   public.

5. Write the typed secrets, such as the Mail Relay's upstream login, with
   `mainbus secret-set -e local --file ...` ([Secrets](secrets.md)).
6. Commit `.sops.yaml` and the new `*.sops.yaml` files in
   `mainbus-env-local`, and push.
7. Create the installation:

   ```sh
   mainbus up -e local
   ```

   A first run takes about half an hour.

8. Check it from inside with `mainbus smoke -e local`, which changes nothing.
9. Open the web tools: trust the environment's CA
   ([Trust the environment's CA](#trust-the-environments-ca)) and connect the
   VPN ([Reaching the web tools](#reaching-the-web-tools-the-vpn)).
10. Create the first administrator by hand
    ([First administrator](environments.md#first-administrator-by-hand)):
    MainBus creates no account for a person. Then go through
    [Verifying an installation](verify-installation.md).

Flux reads what is **pushed**: `clusters/local` on `master` of
`mainbus-env-local`, and the code at `code.ref`, not either checkout. If a
step is missing, `mainbus up` lists every problem with its fix within
seconds, before it changes anything (see [Preflight](#preflight)).

### What `secrets-init` creates

`mainbus secrets-init` generates the environment's SSH key, RKE2 token, both
Flux deploy keys and the age key, and writes the age public key into the
environment repository's `.sops.yaml`.

It also creates the encrypted secrets that the code declares in
`ansible/inventory/group_vars/hypervisor/generated_secrets.yml` (random
passwords and keys) under `clusters/local/secrets/`, without writing them in
clear anywhere, and lists the new files. It never overwrites an existing one.

### What `prepare-workstation.sh` changes

The script changes only the following:

- It installs `qemu-base`, `libvirt`, `dnsmasq`, `nftables`, `gcc` and
  `pkgconf`, enables `libvirtd` and adds the user to the `libvirt` group.
- If ufw is active, it allows DHCP, DNS, forwarding and alerts to a webhook
  receiver on the workstation (TCP 9095, [Alerts](alerts.md)), on the bridges
  of the registered libvirt environments only. Run `mainbus repo add` first;
  `scripts/prepare-workstation.sh --bridges` lists the bridges.
- It installs a libvirt network hook (`scripts/libvirt-network-hook.sh`).
  While a MainBus network runs, systemd-resolved sends that environment's
  domain (`*.<domain>`, and nothing else) to its dnsmasq.

Run the script again after you add another libvirt environment, for its ufw
rules.

### Trust the environment's CA

Once the cluster is up, trust its CA in the system store and the browser:

```sh
mainbus trust-ca -e local         # system store and the browsers' NSS database
mainbus trust-ca-list             # what this workstation trusts
mainbus trust-ca-remove -e local  # take it off again
```

The entry is `MainBus CA (local, <domain>)` in the user NSS database, which
Chromium-based browsers read, and `mainbus-ca-local.crt` in the system store
([Trust the environment's CA in the browser](environments.md#trust-the-environments-ca-in-the-browser)).

## Reaching the web tools: the VPN

Every web tool (authentik, Forgejo, Grafana, Headlamp, Vaultwarden) is
VPN-only (`exposure` in `environment.yml`). Its name, and every name under
`int.<domain>`, resolves to the ClusterIP of `traefik-vpn` (10.43.0.44 on the
default service CIDR), which the workstation reaches only through WireGuard.
Without the VPN, `https://auth.<domain>` and the others time out.

`mainbus up` creates the operator's own WireGuard peer and writes its
configuration, `wg-local.conf`, to the environment's secrets directory. The
tunnel routes only the service CIDR and uses `vpn-dns` (`.53` of it) for
`<domain>`. Its endpoint is `vpn.endpoint` in `environment.yml` (the
LoadBalancer address `vpn`). See
[wg-portal](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/wg-portal/README.md).

Import the configuration once, then bring the tunnel up when you need it:

```sh
mainbus vpn-import -e local   # once per fresh install: wg-local, split DNS for the domain, no autoconnect
mainbus vpn-up -e local       # day to day; brings any other environment's wg-<env> down first
getent hosts auth.$(bin/mainbus locate local --field domain)   # check: the address of traefik-vpn
mainbus vpn-down -e local
```

These commands take no lock and need no sudo; nmcli asks for authorisation
where NetworkManager's policy requires it.

**Import again after every fresh install.** A new wg-portal has no peers, so
`mainbus up` creates one with new keys and rewrites the file; the old
connection no longer connects. `vpn-import` replaces an earlier import of the
same name.

**One MainBus tunnel at a time.** This keeps installations isolated from each
other: nothing passes from one customer's installation to another's through
the workstation. Environments can also share the same address ranges. So
`vpn-up` first brings down the connection of every other registered
environment, and says so. It never touches another WireGuard connection.

Each environment has its own file and NetworkManager connection, both named
`wg-<env>`. Linux limits an interface name to 15 characters, so an
environment's name has at most 12.

### Without NetworkManager

Use wg-quick with systemd-resolved, one tunnel at a time. Run the two
`resolvectl` lines every time: without them the workstation sends every DNS
query through the tunnel, and resolves nothing while the environment is down.
`sudo wg-quick down "$CONF"` recovers.

```sh
ENV=local
CONF=$(bin/mainbus locate $ENV --field wg_conf)
DOMAIN=$(bin/mainbus locate $ENV --field domain)
sudo wg-quick up "$CONF"                           # needs root
sudo resolvectl domain wg-$ENV "~$DOMAIN"          # split DNS
sudo resolvectl default-route wg-$ENV false
sudo wg-quick down "$CONF"
```

### When the VPN is down

`kubectl` with the certificate kubeconfig does not need the VPN: the API VIP
does not go through Traefik. That is the break-glass path.

## Day to day

Every command that touches the environment takes it on the command line,
`-e local`; there is no default
([Choosing the environment](environments.md#choosing-the-environment)).
`eval "$(bin/mainbus use local)"` sets it for the read commands of one shell
(status, smoke, credentials, ca-key-readers, the VPN commands), never for the
ones that change the environment.

Operate the environment:

```sh
mainbus status -e local    # the environment's VMs
eval "$(bin/mainbus env local)"   # KUBECONFIG for the cluster, through the VIP
mainbus up -e local        # converge again; idempotent
mainbus stop -e local      # hibernate the platform database, then shut the VMs down in place
mainbus start -e local     # boot them, wake the platform database, wait until the cluster is healthy
mainbus maintain -e local  # OS updates and RKE2 upgrades, one node at a time
mainbus rebuild -e local --node <node>   # replace one node with a new VM and new disks
```

Manage secrets and logins:

```sh
mainbus secret-set -e local --file clusters/local/secrets/<component>/<name>.sops.yaml  # hidden prompts;
                         # FILE relative to mainbus-env-local, commit and push there
mainbus secret-new -e local --file ... --namespace <ns>   # or edit in nvim/vim/vi
mainbus secret-edit -e local --file ...
mainbus credentials -e local   # every default login, to .secrets/credentials.md (gitignored)
```

Remove the environment:

```sh
mainbus down -e local      # remove the VMs and their disks; asks for confirmation
mainbus down -e local --force   # the same without the questions; ignored on stage prod
mainbus purge -e local     # also remove image, pool, network and secrets (not the age key);
                         # the next up needs both Flux deploy keys added to the Git host again
```

Check the environment repository or a change to the code, without touching the
environment:

```sh
bin/mainbus check --repo ~/src/mainbus-env-local --all   # the environment repository, offline
mainbus lint                # yamllint, ansible-lint, cargo fmt and clippy, no libvirt needed
mainbus test                # every suite: render and validate every template, the offline tests
mainbus test --suite render,node_firewall   # only those (mainbus test-list names them)
```

The same commands run from the environment repository's checkout, once
`mainbus cli-install` has installed `mainbus`.

Nodes never update or reboot by themselves. See
[Node maintenance](maintenance.md) for `maintain` and `rebuild`.

### Confirm a destructive command

A command that destroys something asks two questions, after a headline that
says what it will destroy and in which environment. These are `down`,
`purge`, `rebuild`, `test-full`, the drills `etcd-restore` and `all`, `drill
pitr` on prod, and breaking a Lease with `--break-lock`.

```
mainbus down DESTROYS environment local: its VMs and their disks, so every workload and its data.
It cannot be undone. To skip this question: mainbus down --force.
Type the environment's name to continue:
> local
Type JKADY to continue:
> JKADY
```

1. Type the environment's name exactly, in the case it has.
2. Type the five random capitals shown.

A wrong name ends the run at once, before anything is decrypted or changed:
`Not confirmed: that is not the name of environment local. The run was
stopped and nothing was changed.` One exception: `purge --logs-bucket` first
reads the bucket's name, object count and size with the logs key, to show
them in the question. It deletes nothing before both answers.

`--force` skips both questions, for unattended runs. On stage prod it is
ignored and both are always asked. `--break-lock` always asks.

### Stop and start

`mainbus stop` and `mainbus start` pause the environment and keep its data;
`mainbus down` deletes the disks. Both work through the API VIP with the
admin kubeconfig and need no SSH to a node. Stopping usually takes 3 to 7
minutes and starting about 5.

```sh
mainbus stop -e local
mainbus start -e local
```

> **Warning:** Always use `mainbus stop` before you shut the workstation
> down. Shutting nodes down with Longhorn volumes attached can hang a VM and
> damage a filesystem.

#### What `stop` does

1. **Checks the API** through the VIP. If it does not answer, `stop` warns
   that PostgreSQL is powered off while running, and shuts the VMs down
   anyway.
2. **Hibernates the platform database.** It annotates `Cluster/platform` in
   `mainbus-db` with `cnpg.io/hibernation=on`; CloudNativePG shuts every
   instance down cleanly and keeps the volumes. The wait is up to 600 s
   (`env_power_hibernate_timeout`).
3. **Detaches every Longhorn volume.** It cordons each node, marks it with
   the annotation `mainbus.hardstaq.com/cordoned-by=stop`, and deletes every
   running pod that mounts a claim; the controller recreates it, Pending,
   until `start`. The wait is up to 300 s (`env_power_detach_timeout`).
4. **Shuts the nodes down** with an ACPI request, all at once, and waits up
   to 300 s (`env_power_shutdown_timeout`). If a VM still runs then, `stop`
   fails and names it. See
   [A VM that does not power off](#a-vm-that-does-not-power-off).
5. **Shuts the backup store down**, if it runs, once every node is off
   ([The store](backups.md#the-store)).

If a wait of step 2 or 3 runs out, `stop` prints a warning that names what
is left and goes on. If every node is off already, it only shuts down the
store.

Step 3 deletes pods rather than evicting them, so PodDisruptionBudgets do not
apply: every node goes down. It leaves running, and names in a warning, a pod
without a controller and a CloudNativePG instance that the hibernation did
not stop. Pods of a running Job count the deletion as a failure of that Job.

#### What `start` does

1. **Refuses a VM that never finished its shutdown**, before it boots
   anything, and names it with the next step.
2. **Activates the libvirt network and pool** and boots the VMs, the backup
   store first. If the network's definition changed while the VMs ran, the
   new one applies now.
3. **Waits for the API** through the VIP (600 s) and adds to the ConfigMap
   `flux-system/mainbus-environment` the Flux variables it lacks. It changes
   none that exist.
4. **Wakes the platform database** and uncordons the nodes that `stop`
   cordoned. A node cordoned for another reason stays cordoned.
5. **Waits until the cluster is healthy** (1200 s,
   `env_power_healthy_timeout`, checked every 15 s).

Healthy means:

- every node is Ready and has reported since its boot;
- no Longhorn volume is `degraded` or `faulted`;
- `Cluster/platform` is awake, Ready, "Cluster in healthy state", with all
  its instances ready;
- every Flux Kustomization is Ready;
- every pod that has not finished is Ready, and was made Ready after the boot
  of its node.

`start` ends with a one-line summary, or fails after the timeout and names
what is missing, for example "Longhorn volume longhorn-system/pvc-c is
degraded". Run it again to wait again: on VMs that already run it only waits.

If it names a Kustomization with "variable not set (strict mode)", fix
`environment.yml` if `start` warned about it; otherwise bring the checkout to
the code that Flux runs. Then run `mainbus up`.

Expect restart warnings from `mainbus smoke` after a full stop.

#### If you uncordoned a node by hand

A node that `stop` cordoned and you uncordoned keeps the annotation, and a
later `mainbus start` uncordons it even if you cordoned it again for another
reason. Clear both, or let `mainbus start` do it:

```sh
kubectl uncordon <node>
kubectl annotate node <node> mainbus.hardstaq.com/cordoned-by-
```

#### `up` refuses a stopped environment

`mainbus up` does not start an environment that is stopped or partly
stopped, because it would leave the platform database hibernated. The same
check runs before `rebuild` and `maintain`. It reports, for example:

> Environment local is stopped: mainbus-node-1 shut off (shutdown),
> mainbus-node-2 shut off (shutdown), mainbus-node-3 shut off (shutdown).
> `mainbus stop` may have hibernated its database, or it may not have shut down
> cleanly (a workstation reboot or crash rather than `mainbus stop`). Run `mainbus
> start` first, which waits until the cluster is healthy, then run this again.

The reason in parentheses is libvirt's: `shutdown` is the ACPI shutdown that
`mainbus stop` sends; any other means the VM went down some other way. In
every case, run `mainbus start`. The check also refuses an environment whose
VMs run while the database is hibernated or the nodes are still cordoned by
`stop`.

#### Wake the database by hand

Set and remove the hibernation annotation with the field manager
`mainbus-power`:

```sh
kubectl -n mainbus-db annotate cluster platform cnpg.io/hibernation- --field-manager=mainbus-power
```

The field manager matters. Flux takes over the fields of every manager whose
name starts with `kubectl` and drops what its manifests do not set, so an
annotation set without `--field-manager` is lost at the next reconcile.

### A VM that does not power off

**Symptom.** `mainbus stop` fails after 300 s and names a VM that is still
running, or `mainbus start` refuses a VM that never finished its shutdown.

**Cause.** Usually a Longhorn volume was still attached when the node shut
down. The volume's iSCSI target stops with the other services, and the node
then waits on a filesystem whose device is gone. `mainbus stop` detaches
every volume first; check its output for "Every Longhorn volume is detached",
or for a warning that names a volume still attached.

**What to do.** Look at the VM's console with virt-manager or
`virt-viewer --connect qemu:///system mainbus-node-2` (`virsh console` shows
only new output):

| The console shows | Do this |
|---|---|
| systemd's last stage: "Syncing filesystems and block devices", "Unmounting", "issuing SIGKILL" | Every service, etcd included, has stopped. Power the VM off: `virsh --connect qemu:///system destroy mainbus-node-2` |
| Services still stopping: "A stop job is running for ...", iSCSI or I/O errors | Do not destroy it yet; this stage can take more than 10 minutes. Look again in a few minutes, or run `mainbus stop` again |
| A login prompt | It did not act on the request. Run `mainbus stop` again |

Then run `mainbus start`.

If the refused VM runs normally (a `stop` was interrupted), remove the mark
that `stop` left on it:

```sh
virsh --connect qemu:///system metadata --domain <name> \
  --uri https://hardstaq.com/ns/mainbus-power/1 --live --remove
```

KubeVirt VMs with Longhorn disks are shut down by `stop` within their grace
period. A VM with `runStrategy: Always` starts again after `mainbus start`;
check one with another run strategy and start it yourself if it stayed
stopped.

### Graceful node shutdown

Every node stops its pods in order before systemd stops anything, whatever
asked for the shutdown: the ACPI power key, a hypervisor or provider shutting
the machine down, `systemctl poweroff` or `reboot`, or the reboot of
`mainbus maintain`.

The kubelet stops pods by priority, lowest first, and waits until each
group's volumes are unmounted, up to its limit:

| Group | Priority | Up to |
|---|---|---|
| Workloads, customers' included, and RKE2's static pods | below 1000000000 | 90 s |
| Longhorn and KubeVirt (`longhorn-critical`, `kubevirt-cluster-critical`) | 1000000000 | 60 s |
| CoreDNS (`system-cluster-critical`) | 2000000000 | 20 s |
| Canal (`system-node-critical`) | 2000001000 | 20 s |

So every mount is gone before Longhorn stops. A group ends as soon as its
pods have stopped, so a drained node goes down in seconds.

`mainbus up` configures this on each server, one at a time:

- the kubelet's `shutdownGracePeriodByPodPriority`, a drop-in in
  `/var/lib/rancher/rke2/agent/etc/kubelet.conf.d/`;
- logind's `InhibitDelayMaxSec`, the sum of the table (190 s), in
  `/etc/systemd/logind.conf.d/50-mainbus-kubelet-shutdown.conf`.

A changed table restarts `rke2-server`, with health checks before and after;
the pods keep running. `up` then checks that the running kubelet and logind
have these values and that the kubelet holds its shutdown lock
(`systemd-inhibit --list`), and stops on a node that does not.

**After a shutdown**, the pods the kubelet stopped stay as objects in phase
Failed, reason `Terminated`. `mainbus start` deletes them, except those of a
Job. After any other shutdown, list what is left, since `mainbus smoke` fails
on them:

```sh
kubectl get pods -A --field-selector=status.phase=Failed
```

#### Power loss

A graceful shutdown cannot help a node that stops without one: power lost, a
kernel panic, `virsh destroy`.

- **One node.** Longhorn acknowledges a write once every healthy replica has
  it, so synced data survives on the other nodes. Data that an application
  had not synced is lost, as on any disk. PostgreSQL and etcd recover what
  they committed.
- **Every node that holds a replica at once.** Longhorn's replicas do not
  flush the disk's own write cache, so an acknowledged write can be lost. Use
  disks with power-loss protection, or place the replicas in separate power
  domains. In a local environment all replicas share one host disk, so a
  power cut of the workstation is this case.

### One run at a time

`up`, `down`, `stop`, `start`, `maintain`, `rebuild`, `drill` and `test-full`
take two locks per environment. A second run stops at once and names the run
that holds them: wait for it.

| Lock | Protects against | Where |
|---|---|---|
| Host lock | Another run on the same workstation, from any checkout or user | `/tmp/mainbus-<environment>.lock` (`MAINBUS_LOCK_DIR` moves it). It names the holder: pid, command, user and host, checkout, start time |
| Lease | A run from another workstation or runner | `flux-system/mainbus-run` (coordination.k8s.io), with the holder `user@host`, the command, the checkout and the start time |

A run renews the Lease every 60 s and deletes it at exit. If the cluster does
not answer, the run says so, goes on with the host lock only and takes the
Lease as soon as the API answers. A host without a hostname takes no Lease.

What happens with a Lease that already exists:

- **Another host's, renewed in the last 5 minutes:** the run is refused, with
  the holder, command and age.
- **Another host's, older:** its run probably died. The run is refused unless
  you add `--break-lock` (`mainbus up -e local --break-lock`). Check first
  that the other run has ended.
- **This host's own:** taken over without asking. `stop` leaves one behind,
  and the next `start` takes it over.

A run that is killed leaves the host lock held until its playbook ends, so no
second run starts beside it. Ctrl-C stops the playbook, releases the Lease and
exits 130 (143 for SIGTERM, 129 for SIGHUP).

### Default logins

`mainbus credentials -e local` writes every default login to one file. To
read a break-glass login by hand:

| Tool | Login |
|---|---|
| Vaultwarden | The admin token: [Vaultwarden](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vaultwarden/README.md), "Admin panel" |
| Forgejo | User `mainbus-admin`, password from the first command below |
| Grafana | User `admin`, password from the second command below. Day to day, use the `MainBus` button as a member of the authentik group `mainbus-admins` |
| authentik | User `akadmin`: [authentik](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/authentik/README.md), "Break-glass" |

```sh
kubectl -n mainbus-forgejo get secret forgejo-admin -o jsonpath='{.data.password}' | base64 -d
kubectl -n mainbus-monitoring get secret grafana -o jsonpath='{.data.admin-password}' | base64 -d
```

Bitwarden clients need the self-hosted server URL and must trust
`mainbus-ca`.

### Receive support tickets

Support tickets are issues in the repository
`https://git.<domain>/mainbus-support/support`, which the Flux Kustomization
`forgejo-support` creates. To receive them by mail:

1. Add your authentik user to `mainbus-admins`, and only then sign in to
   Forgejo through authentik. The sign-in puts you into the team `Owners` of
   `mainbus-support`, which watches the repository.
2. Check that the repository page shows "Unwatch", and that the email
   notification preference (Settings, Account) is "Enabled".
3. If it does not show "Unwatch", **sign out of Forgejo and sign in again
   with authentik**. The mapping is applied only at an authentik sign-in,
   never in the background.

See [Forgejo](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/forgejo/README.md),
"Support organisation".

### Run logs

Every `bin/mainbus` run that plays Ansible (up, down, rebuild, maintain,
stop, start, drill) also writes its output to a file and names it at the
start:

```
${XDG_STATE_HOME:-~/.local/state}/mainbus/logs/<env>/<env>-<command>-<playbook>-<UTC time>.log
```

The newest 20 runs of each environment are kept (`MAINBUS_LOG_KEEP`). The
logs hold what the terminal shows, so secrets are kept out of them too.

### The full test cycle

`mainbus test-full` takes an environment through its whole life, from an empty
workstation to decommissioning. Use it to check a release or a change of the
code. It takes about three hours.

> **Warning:** The cycle destroys the environment it runs on, first and last.
> Use an environment without data you need.

```sh
mainbus test-full -e local                  # asks for confirmation; --force skips it
mainbus test-full -e local --keep           # leave the environment running at the end
mainbus test-full -e local --ref <branch>   # Flux reads the code at that pushed branch
```

It runs, in order: `down` (never a purge), `up`, a second `up` whose changed
tasks it lists, `smoke`, the check of `mainbus test-customer-network`, the
PITR drill, the etcd drill, `maintain`, `rebuild` of the last server, `stop`,
`start`, `smoke`, and `down`.

The cycle stops at the first failure, still writes its report and still takes
the environment down. Two failures do not stop it at once:

- a failed customer network check fails the run, but the drills still run;
- after a failed drill, the cycle goes on if the recovery check that follows
  (`mainbus drill --drill health`) passes.

The report goes to `~/.local/state/mainbus/test-full/<UTC time>/`: each
phase's time, result and output, every failed phase, and every phase clearly
slower than in the previous report (more than 30% and at least 30 s).

`--ref` applies to the whole cycle without a change to `environment.yml`; the
next `mainbus up` without it switches Flux back. The cycle needs libvirt and
KVM, so run it on a workstation or a self-hosted runner.

## Preflight

Every `mainbus up` starts with the preflight. In a few seconds it checks
everything the run needs, and it stops with **one** message that lists every
problem with its fix, before anything changes.

| Group | What | Fix it names |
|---|---|---|
| workstation | KVM and libvirt answer; `git`, `ssh`, `ssh-keygen`, `openssl`, `curl`, `tar`, `sha256sum`, `base64`, `timeout` on PATH; the release's pinned `sops`, `age`, `age-keygen`, `kubectl` in `~/.cache/mainbus/bin/<release>` | `scripts/prepare-workstation.sh`, the distribution's packages, `mainbus tools` |
| environment | `environment.yml`: every required key (with a MAC per node), the release file, `exposure` (authentik vpn), `stage`, `firewall.operator_sources`; nothing shared with another environment that only one may have | the key and where it is documented |
| running | the environment is not stopped, and the platform database is not hibernated ([Stop and start](#stop-and-start)) | `mainbus start` |
| secrets | the irreplaceable files while nodes exist ([What the operator keeps](operator-records.md)); the age key matches `.sops.yaml`; every generated and typed secret exists; the registry account `forgejo-images` decrypts | `mainbus secrets-init`, restore from backup, `mainbus secret-set` |
| `flux` | each deploy key exists and reads its repository, its ref is on the remote, and every secret is in the commit Flux reads | `mainbus secrets-init`, the deploy keys on the Git host ([First time](#first-time), step 4), commit and push |
| image | docker with buildx answers (`up` builds MainBus's image with it) | install docker and buildx |
| cluster | only when the cluster already answers: no Certificate of a root CA is left inside the cluster; `release` is not older than the one the cluster runs | push first, wait for Flux; [go back](releasing.md#go-back-to-the-previous-release) with a new installation |

It warns, without stopping, about:

- a commit on the remote that this checkout lacks (`git fetch`);
- a secret pushed with other content than on disk;
- the release the cluster runs, when it could not be read;
- a node VM without an images disk
  ([Move a node onto its own images disk](maintenance.md#move-a-node-onto-its-own-images-disk)).

Other commands run the groups they need: `mainbus rebuild` all but `flux` and
`image`, and the cluster must answer; `mainbus maintain` workstation,
environment and running; `mainbus start` workstation and the kubeconfig.

## How `up` works

`mainbus up` converges the whole installation and is safe to repeat. An
interrupted run resumes at the next one. Versions come from the release file
in [releases/](https://github.com/hardstaq/mainbus/tree/v0.2.1/releases) and
nowhere else.

| Step | Playbook | Result |
|---|---|---|
| 0. [Preflight](#preflight) | `preflight.yml` | Every requirement checked; nothing changed |
| 1. [Hypervisor](#1-hypervisor) | `00-hypervisor.yml` | Tools, keys, network, pool, base image |
| 2. [VMs](#2-vms-and-the-backup-store) | `10-vms.yml`, `15-backup-store.yml` | Node VMs and the backup store |
| 3. [Nodes](#3-nodes) | `20-nodes.yml`, `25-firewall.yml` | Packages, disks, host firewall |
| 4. [RKE2](#4-rke2) | `30-rke2.yml` | The cluster |
| 5. [Flux](#5-flux) | `40-flux.yml` | Flux syncing the environment repository |
| 6. [Platform](#6-platform) | (Flux) | Every component, from Git |
| 7. [Platform CA and cluster access](#7-platform-ca-and-cluster-access) | `42-mainbus-ca.yml`, `45-cluster-access.yml` | The CA's intermediate; the API trusts authentik |
| 8. [The operator's VPN peer](#8-the-operators-vpn-peer) | `46-vpn-operator.yml` | `wg-local.conf` |
| 9. [MainBus's own images](#9-mainbuss-own-images) | `47-mainbus-image.yml` | Images in Forgejo's registry |

### 1. Hypervisor

The step installs the pinned workstation tools, generates the keys and
secrets that `mainbus secrets-init` has not, defines the network (with the
wildcard DNS entry) and the pool, and uploads the Leap Micro image.

**Base image.** The image is checked against the checksum in the release file
before the upload and again in the pool, so an interrupted upload is found. A
different image is replaced if no node disk of the environment is in the
pool. Otherwise the run stops and asks for `mainbus down` first, because the
node disks are overlays on it.

**Network changes.** A changed network definition (a new name in
`mainbus_dns_hosts`, for example) takes effect when the network restarts:

- If no node of the environment runs, `up` restarts the network. A running
  backup store loses the bridge; [The store](backups.md#the-store)
  says what brings it back.
- If nodes run, `up` prints a warning that names them, because a restart
  would detach them. The new definition applies at the next `mainbus stop`
  and `mainbus start`.

`virsh net-dumpxml mainbus` shows the definition that runs, and
`virsh net-dumpxml --inactive mainbus` the one after the restart.

### 2. VMs and the backup store

For each node that does not exist, the step creates a root overlay, a data
disk, an images disk (serial `mainbus-images`) and a domain with MainBus
metadata. If an existing domain of that name belongs to another environment,
the run stops first.

A first-boot script, handed to Combustion through QEMU fw_cfg, sets the
hostname, the root SSH key and sshd, and turns automatic updates and reboots
off before the node ever boots ([Unattended
updates](maintenance.md#unattended-updates)).

Where the inventory has a host in the group `backup_store`, the step also
creates its VM `mainbus-backup-store` with its own pool, and installs Garage
on it: the pinned binary, configuration, service, layout, buckets and the key
from `backup-store` ([The store](backups.md#the-store)).

### 3. Nodes

The step works on every node:

1. Check that it runs Leap Micro and that the root filesystem has room.
2. Install `open-iscsi`, `nfs-client` and `nftables` with
   `transactional-update`, and reboot into the new snapshot.
3. Mount the data disk at `/var/lib/longhorn` and the images disk (XFS, label
   `rke2-images`) at `/var/lib/rancher/rke2/agent/containerd`. A drop-in keeps
   `rke2-server` down while the images disk is not mounted.
4. Load the host firewall, `/etc/mainbus/firewall.nft`, one node at a time,
   with an automatic rollback unless it is confirmed from outside. RKE2 does
   not start without it ([Node firewall](node-firewall.md)).

After every reboot the run waits for the system to be up and checks the
machine ID, so a node that was replaced meanwhile stops the run with a clear
message.

A node that already keeps its images on `/` is left as it is, with a warning.
A new disk is never mounted over existing images.

### 4. RKE2

One node at a time, the step writes RKE2's configuration, runs the pinned
installer (checked against its digest) into a new snapshot, reboots, and
starts `rke2-server`. The first node initialises the cluster; the others join
it by its address. The configuration covers:

- `/etc/rancher/rke2/config.yaml`: Canal and Multus, SELinux on, the VIP in
  the certificates;
- `/etc/rancher/rke2/resolv.conf`, so that pods resolve external names
  without the node's search domain;
- the API server's authentication configuration, empty until step 7;
- the kube-vip static pod;
- the kubelet's image garbage collection: from 75% use of the images
  filesystem down to 65%;
- the kubelet's reservations and memory eviction, from the `kubelet` section
  of `environment.yml` ([Environments](environments.md)).

A changed configuration restarts `rke2-server` on that node. The cluster is
checked before and after (the API through the VIP, every node Ready, etcd
healthy) before the next node starts. New kubelet reservations apply only if
the node's pods still fit. Pointing the environment at a new release restarts
nothing by itself.

Finally the step fetches the kubeconfig and points it at the VIP.

### 5. Flux

On the first server the step applies:

- the pinned Flux Operator manifest, checked against its digest;
- the ConfigMap `mainbus-environment`, the environment's values for Flux;
- the sync secret and the code's Secret `mainbus-code` (deploy keys and
  pinned Git host keys);
- the secret `sops-age`, so the first sync can decrypt;
- a `FluxInstance` that syncs `clusters/local` of `mainbus-env-local`.

No key file is written on the node. The step waits until Flux reports Ready.

### 6. Platform

Flux deploys the platform from Git, in dependency order: Longhorn;
cert-manager and `mainbus-ca`; Traefik's configuration; the CloudNativePG
operator and the `platform` cluster; monitoring; Forgejo; Vaultwarden;
authentik; cluster access and Headlamp. A component whose secret is not
pushed waits for it and retries.

Each is a Flux Kustomization of the code's `layouts/libvirt`, with health
checks. See where a rollout stands with:

```sh
flux get kustomizations
```

Components with a database wait for it before they start
([Platform database](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/db/README.md),
"Start order").

### 7. Platform CA and cluster access

The platform CA's intermediate is signed on the workstation, with the root
kept there, and written to the Secret `cert-manager/mainbus-ca`. `up` renews
it when it has less than 90 days left and re-issues every certificate of the
previous one
([mainbus-ca](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/mainbus-ca/README.md)).

Then each API server is configured to trust authentik as an OIDC issuer, one
node at a time, without a restart ([Cluster access](cluster-access.md)).

### 8. The operator's VPN peer

Once wg-portal is Ready, the step creates its interface `wg0` and the peer
`mainbus-operator`, once, and writes the client file `wg-local.conf` to the
environment's secrets directory (mode 0600). If wg-portal is not Ready within
30 minutes the step says so, and the next `mainbus up` does it.

### 9. MainBus's own images

MainBus's own image (the MainBus UI, the VPN leavers job and the CI runner
spawner) and the CI job image (`mainbus-operator/ci-job`) go into Forgejo's
registry. If the registry lacks the digest of the release file, the step
builds the image with docker, refuses a build with another digest, and pushes
it. Only then does it set `mainbus_image` and `ci_job_image` in
`mainbus-environment`, so running workloads serve until the new image is
there.

If Forgejo is not ready within 30 minutes the step says so; only the
components that use these images wait. See
[MainBus UI](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/mainbus-ui/README.md),
"Image".

### What `up` does not do

- **Upgrade an installed RKE2.** It only installs; use `mainbus maintain`
  ([Upgrade RKE2](maintenance.md#how-an-rke2-upgrade-flows)).
- **Restore backups.** A fresh install is an empty platform that already
  backs itself up. Run the restore after it
  ([Restore](backups.md#restore)).
- **Create people in authentik.** Create the first personal administrator by
  hand, so that a person sets its first password
  ([First administrator](environments.md#first-administrator-by-hand)).
- **Start a stopped environment.** Use `mainbus start`
  ([Stop and start](#stop-and-start)).
- **Recreate a missing first server while other nodes exist.** It would start
  a second cluster with the same VIP. Use `mainbus rebuild --node`
  ([Rebuild a node](maintenance.md#rebuild-a-node)).

## What to expect {#status}

| | |
|---|---|
| `mainbus up` from nothing | About 25 to 40 minutes |
| `mainbus up` with nothing changed | About two minutes |
| `mainbus smoke` after a fresh install or a full stop | Clean but for restart warnings |

A fresh install that seems to hang on authentik is often waiting for the
platform database's first replica, which waits for a checkpoint on the
primary: up to about 4.5 minutes
([Platform database](components.md#platform-database)).

### One node down

With two of three nodes the platform keeps working, GitOps included. Every
tool answers over HTTPS, etcd keeps quorum, Longhorn keeps every volume, and
the platform database runs with its primary and one replica. Alerts and a
failing `mainbus smoke` are expected meanwhile.

To check, with the node down:

```sh
kubectl get nodes                                   # one NotReady
kubectl -n mainbus-db get cluster platform \
  -o jsonpath='{.status.readyInstances}/{.status.instances}'   # 2/3
kubectl -n flux-system get kustomization            # all Ready but those of the node
```

Then push a harmless change to a component that depends on the platform
database and see Flux apply it.

### Expected warnings

- **KubeVirt `AdvancedFeatureUse`** events every few seconds on virt-api,
  virt-controller and virt-exportproxy, where the VM component runs with
  `infra_replicas: 1`. Use 2 in production
  ([Virtual machines](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vms/README.md)).
- **`KubeCPUOvercommit`** on nodes with 4 vCPUs: the CPU requests exceed what
  is left after the loss of one node. Some pods then stay Pending during a
  drain, and `mainbus maintain` can stop at its timeout. With 6 vCPUs per
  node, lower some CPU requests in the `sizing` section to make them fit
  ([Node capacity](environments.md#node-capacity)).
