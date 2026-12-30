# Node maintenance

Update the operating system and RKE2 on every node, one node at a time, and
replace or roll back a node when you need to.

```sh
mainbus maintain -e <environment>
```

`mainbus maintain` drains a node, installs its updates into a new snapshot,
reboots it, waits until the cluster is healthy again, and only then goes on
to the next node. Nodes never update or reboot by themselves.

## Before you start

- **At least three servers.** With fewer, a reboot stops etcd, so `mainbus
  maintain` and `mainbus rebuild` refuse the environment. A single-node
  environment has no rolling maintenance.
- **An announced window.** Maintenance is rolling, but it is not free of
  downtime. See
  [What users see during maintain](#what-users-see-during-maintain).
- **On stage prod, the agreed window.** `maintenance.window` in
  `environment.yml` sets it ([The maintenance
  section](environments.md#the-maintenance-section)). The preflight refuses a run outside it, or without one,
  unless you give a reason, which the run's log keeps:

  ```sh
  mainbus maintain -e <env> --reason '...'
  ```

- **Time.** Expect 30 to 50 minutes for three nodes.

After the run, check the installation:

```sh
kubectl -n mainbus-vpn create job --from=cronjob/vpn-leavers vpn-leavers-now
mainbus smoke -e <env>
```

The first command repeats the hourly CronJob `vpn-leavers`. The job retries for
about five minutes. A run that found authentik down for longer has failed, and
`mainbus smoke` then fails on it until the next run.

## What it does, per node

A first pass applies the host firewall that the environment declares, one
node at a time ([Node firewall](node-firewall.md)). It changes nothing when
the firewall is current. Then, for each node:

1. **Checks the cluster** from another server, through the VIP:
   - every node is Ready, and no other node is cordoned;
   - every etcd member is healthy, there is one per server and none is a
     learner;
   - no Longhorn volume is `degraded` or `faulted`;
   - no snapshot is pending on this node
     ([A snapshot is pending](#a-snapshot-is-pending));
   - the RKE2 version change is allowed: no downgrade and no skipped minor
     version.
2. **Moves the VPN address away**, on Hetzner Cloud and AWS
   ([The VPN address on Hetzner Cloud](#the-vpn-address-on-hetzner-cloud)).
   If no other server takes it, the run stops and the node is not touched.
3. **Cordons the node, moves its single replicas and drains it**
   ([Single replicas move before the drain](#single-replicas-move-before-the-drain)).
   PodDisruptionBudgets hold, a pod without a controller stops the drain, and
   Longhorn refuses to evict the last healthy replica of a volume.
4. **Upgrades RKE2** into a new snapshot, if the installed version differs
   from `kubernetes.rke2.version` in the release file. Before the first server
   moves, the run saves an etcd snapshot `mainbus-pre-<version>` on it.
5. **Updates the OS** into the same snapshot with `transactional-update up`.
   `node_maintenance_update_method` selects `up`, `patch` or `dup`.
6. **Reboots, only if a new snapshot is pending**, and checks that the node
   booted that snapshot and runs the release's RKE2 version.
7. **Waits** for `rke2-server`, the API through the VIP, the node Ready and
   etcd healthy with every member. On Hetzner Cloud and AWS keepalived runs
   again.
8. **Uncordons** the node.
9. **Waits for Longhorn** until no volume is degraded, up to 30 minutes
   (`node_maintenance_longhorn_timeout`). The replicas of this node are
   rebuilt before the next node goes down.
10. **On Hetzner Cloud and AWS, checks that the node can take the VPN address
    again**: keepalived must be MASTER or BACKUP within 120 s.

The first failure stops the whole run, and no other node is touched. The node
it failed on stays cordoned, unless it failed in step 9 or 10. See
[When a run stopped](#when-a-run-stopped).

The playbook is `ansible/playbooks/50-maintain.yml`, with the role
`ansible/roles/node_maintenance`.

### Why RKE2 comes before the OS

A `transactional-update` run builds its snapshot on the **booted** one unless
it gets `--continue`, and the RKE2 installer cannot pass that option. So the
installer runs first and the OS update continues from its snapshot: one
snapshot, one reboot. In the other order the OS update would be discarded.

### RKE2 stays where the release file puts it

The RKE2 installer leaves a zypper repository for the whole minor channel. If
it stayed enabled, an OS update would move RKE2 to the newest patch of the
channel, past the release file. So MainBus disables it, on the running system
and in each snapshot the installer creates. The installer enables it again
whenever it runs, so an RKE2 upgrade needs no preparation.

### The VPN address on Hetzner Cloud

On Hetzner Cloud the VPN's Floating IP is routed to the server whose
keepalived is MASTER ([The VPN address on the
servers](hcloud.md#the-vpn-address-on-the-servers)). `maintain` moves the address before the drain, so that the reboot
does not cut every VPN user off:

1. It stops keepalived on the node. Another server becomes MASTER within a few
   seconds and assigns the address to itself. Until then the address stays
   with this node, which still runs.
2. It waits up to `node_maintenance_vpn_address_timeout` (120 s) until another
   server reports that it holds the address.
3. If none does, it starts keepalived again and stops, with every server's
   report in the message.

At the end of the node's turn keepalived runs again. The address does not move
back. The run waits up to `node_maintenance_vpn_address_timeout` until
keepalived is MASTER or BACKUP, and stops when it is not
([When a run stopped](#when-a-run-stopped)): the next node would leave one
server less to take the address. The run needs no Hetzner token. On AWS the same steps move the VPN's
Elastic IP.

> **Note:** Before v0.2.1, `maintain` could stop at step 3 on the last server
> after it had updated the others. An OS update with a new SELinux policy left
> each updated server unable to take the address. The VPN keeps working, but
> without a server to take over. Move to v0.2.1 or later: `mainbus up` repairs
> the servers, then run `mainbus maintain` again.

## Upgrade RKE2 {#how-an-rke2-upgrade-flows}

The RKE2 version belongs to the release file. `mainbus up` only installs RKE2;
an installed one is upgraded by `mainbus maintain`.

> **Warning:** Rehearse the upgrade on a non-production environment first. An
> older Kubernetes minor version comes back only with a restore of etcd
> ([Rolling back a node](#rolling-back-a-node)).

1. In the next release file (`releases/vX.Y.Z.yaml`), set
   `kubernetes.rke2.version` and the installer of that tag: `installer_url`
   (`https://raw.githubusercontent.com/rancher/rke2/<tag>/install.sh`, with
   `+` as `%2B`) and `installer_sha256`. Move one minor version at a time.
2. In the same file, move what goes with RKE2: the bundled Traefik entries
   under `networking.traefik`, and the workstation's `kubectl` (same minor).
   Then run `mainbus pins`, which writes the new versions wherever they are
   repeated.
3. Set `release` and `code.ref` in the environment's `environment.yml` to that
   release, commit and push it, and run `mainbus up -e <environment>`.

   > **Warning:** If the release also has a new Longhorn, run no
   > `mainbus maintain` or `mainbus rebuild` and migrate no VM until every
   > volume is on the new engine
   > ([Longhorn](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/longhorn/README.md),
   > "The upgrade, step by step"). A drain migrates the VMs, and a migration
   > during the engine upgrade can leave a VM's disk stuck between two engines.

4. Run `mainbus maintain -e <environment>`.

## What users see during maintain

Most tools run two replicas and stay available while a node goes down; expect
no more than an occasional failed request. A tool with one replica is down while it
restarts on another node:

| Tool | Interruption |
|---|---|
| authentik, the MainBus UI, Grafana | None, or an occasional failed request |
| Headlamp | None, but people may have to sign in again within the hour |
| Forgejo (git) | About 30 to 60 seconds |
| Vaultwarden (pass) | About 20 to 60 seconds |
| wg-portal (vpn) | About 10 to 60 seconds |

When the node runs the platform database's primary, CloudNativePG switches to
another instance before the drain. The tools that use the database can return
errors until they reconnect.

These times are approximate. They depend on the hardware, on
`storage.replicas` and on where the single replicas run. Agree a window with
the users, and do not promise zero downtime. See
[Replication](replication.md) for the replicas of each component.

## Single replicas move before the drain

A drain evicts a pod, and only then does its controller start the
replacement. To shorten that gap, `maintain` and `rebuild` cordon the node and
move every workload that runs as a single replica there before they drain it.
Each workload gets one action, chosen from its own settings:

| Action | Which workloads | Downtime |
|---|---|---|
| surge | Deployment, 1 replica, `RollingUpdate` that keeps the old pod until the new one is Ready (the default), no ReadWriteOnce claim | None |
| restart | Deployment, 1 replica, `Recreate`, or `RollingUpdate` that may stop the old pod first (Forgejo, Vaultwarden, wg-portal, Barman Cloud, source-controller) | Its restart |
| delete | Deployment, 1 replica, `RollingUpdate` on a ReadWriteOnce claim; StatefulSet, 1 replica | Its restart |
| skip | More than one replica, DaemonSet, Job, CloudNativePG, KubeVirt, static pod, pod without a controller, paused workload | Left to the drain |

- **surge** and **restart** use `kubectl rollout restart`, then wait with
  `rollout status`.
- **delete** removes the pods on the node, waits until the volume is
  released, then until a new pod is Ready on another node.

Surges run first, then the restarts and deletes, one at a time. The run prints
its plan and the measured seconds of each restart.

A workload that is not Ready elsewhere within `node_evacuate_timeout` (900 s)
stops the run with the node cordoned. So does a single replica that is still
on the node at the end. You can run the command again: what already moved is
not touched.

Keep in mind:

- **Room on the other nodes.** The new pod needs its CPU and memory requests
  free on the nodes that are left. Otherwise it stays Pending and the run
  stops at the timeout.
- **HelmReleases with drift correction.** A restart sets the annotation
  `kubectl.kubernetes.io/restartedAt` on the pod template. A HelmRelease with
  drift correction reverts it, which costs one more restart.
- **`rebuild` of a node that is down** moves and drains nothing.

## Customer workloads during maintain

Customer namespaces (`c-*`) get the same treatment as the platform's:

| Workload | What happens |
|---|---|
| Deployment, one replica | Restarted on another node, without a gap if it can surge, otherwise down for its restart. The customer sees the annotation `kubectl.kubernetes.io/restartedAt` on the pod template |
| StatefulSet, one replica, or a one-replica Deployment on a ReadWriteOnce claim | Its pod is deleted and starts elsewhere: down for its restart |
| Two or more replicas, or a Job | Left to the drain |
| DaemonSet | Keeps running; stops only if the node reboots |
| Pod without a controller | **Stops the drain**, and the run, with the node cordoned |
| `emptyDir` volume | Deleted with its pod, each time the pod moves |

Every pod stops the normal way: its `preStop` hook, then SIGTERM, within its
`terminationGracePeriodSeconds`. PodDisruptionBudgets hold.

> **Warning:** A PodDisruptionBudget that allows no disruption blocks the
> drain, for example `minAvailable: 1` on one replica, or `maxUnavailable: 0`.
> The run stops after the 900 s drain timeout
> (`node_maintenance_drain_timeout`) with the node cordoned. A pod whose grace
> period is longer than the timeout has the same effect. No policy refuses
> either, so check for them before the window:

```sh
kubectl get poddisruptionbudgets -A   # look for ALLOWED DISRUPTIONS 0
```

### Prepare an application

To survive one node at a time, an application needs:

- two or more replicas, spread by `kubernetes.io/hostname`
  (`topologySpreadConstraints` or anti-affinity);
- a PodDisruptionBudget that allows one disruption (`maxUnavailable: 1`, or
  `minAvailable` below the replica count);
- a `preStop` hook for an orderly stop (drain connections, finish work), and a
  `terminationGracePeriodSeconds` that covers it, well below 900 s.

`maintain` runs no customer hooks of its own; use `preStop` for an orderly
stop.

### Virtual machines

Plan for VM downtime during node maintenance.

- **On a ReadWriteOnce disk**, a VM is shut down and started elsewhere by its
  run strategy. Its guest must shut down cleanly on ACPI.
- **On `longhorn-migratable`**, the cluster's `evictionStrategy:
  LiveMigrateIfPossible` asks for a live migration. Rehearse it with your VM
  before you rely on it.
- **With its own `evictionStrategy: LiveMigrate` on a ReadWriteOnce disk**, a
  VM blocks the drain until the timeout.

See [Virtual machines](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vms/README.md).

## Unattended updates

Leap Micro updates and reboots by itself by default. Three nodes that reboot
in the same window, without a drain, lose etcd's quorum. So MainBus turns this
off on every node:

- `REBOOT_METHOD=none` in `/etc/transactional-update.conf`;
- `transactional-update.timer` disabled and stopped;
- `rebootmgr.service` disabled and stopped, if present.

The first-boot script (Combustion) sets all three before the system first
boots, `mainbus up` sets them again before it creates a snapshot, and every
reboot into a new snapshot is followed by a check. A run stops if a node could
update or reboot itself.

Two services stay on: `transactional-update-cleanup.timer`, which removes old
snapshots, and health-checker, which rolls a snapshot back if it fails to
boot.

### Schedule maintenance

To run maintenance without a person, schedule `mainbus maintain -e
<environment>` on a runner of the operator, in the window agreed with the
customer, and have it report a failure. The runner needs SSH to the nodes with
the environment's key. The customers' CI runners in `mainbus-ci` cannot do
this: they are blocked from the nodes.

### `/etc` and snapshots

Each snapshot has its own `/etc`, copied from the running system when the
snapshot is created:

- A change to the running `/etc` after that is copied into the new snapshot at
  its first boot, **except** for files that the snapshot changed itself. For
  those the snapshot wins.
- When a `transactional-update` run changes nothing outside `/etc`, the RKE2
  installer's option `--drop-if-no-change` discards the snapshot and restores
  `/etc` from it. A change that another process made meanwhile is lost.

So do not edit `/etc` on a node by hand while a run is active, and check the
file again after the reboot.

## What happens if maintain is skipped

Nothing on the nodes updates or restarts by itself, so the following waits
until you run it:

| What | Limit | Alert |
|---|---|---|
| **RKE2's certificates** | Valid for 365 days; renewed only when RKE2 starts with less than 120 days left. After that the kubelet, API server and etcd stop accepting each other | `MainBusRKE2CertificateExpiringSoon`, 30 days left |
| **The platform CA's intermediate** | Valid for one year; renewed only by `mainbus up`, with less than 90 days left. `maintain` does not renew it | `mainbus smoke` fails at 90 days or fewer; `MainBusIngressCertificateExpiringSoon` at 21 days, `MainBusIngressCertificateExpiryImminent` at 7 |
| **Security patches and the kernel** | Installed only by the next run | `MainBusNodeMaintenanceOverdue`, a node without a reboot for 40 days |

- `maintain` restarts RKE2 only when it reboots the node, so a run without
  updates does not renew RKE2's certificates. See
  [RKE2, Certificate Management](https://docs.rke2.io/security/certificates).
- Run both commands regularly: `mainbus maintain` every month, and `mainbus
  up` at least every two months.
- No alert reports a pending security patch. Follow the upstream advisories
  and run `maintain` outside the window, with a reason, when one cannot wait.

[Alerts](alerts.md) describes each alert.

## When a run stopped

Find the node from the failed task. It is cordoned, unless the run failed in
the last steps of its turn. Look before you act:

```sh
kubectl get nodes
kubectl -n longhorn-system get volumes.longhorn.io
ssh root@<node> snapper list
ssh root@<node> journalctl -b -u rke2-server
```

Fix the cause, then run `mainbus maintain` again. It starts from the
beginning; a node that is already up to date is drained, checked and
uncordoned without a reboot. If you do not want to run it again, uncordon the
node by hand:

```sh
kubectl uncordon <node>
```

After an uncordon by hand, also do the following where it applies.

**Hetzner Cloud and AWS: start keepalived.** A run that stopped after the
drain began leaves it stopped, so the node cannot take the VPN address:

```sh
ssh root@<node> systemctl start keepalived
ssh root@<node> cat /run/mainbus/vrrp-state   # BACKUP once its etcd member is healthy
```

**Hetzner Cloud and AWS: "is back in service but cannot take the VPN".** The
node is updated and uncordoned, but its keepalived is in FAULT, has reported
no state or does not run. The VPN works while another server holds the
address. Read the reason with `journalctl -b -u keepalived`, then run
`mainbus up -e <env>`, which repairs keepalived's scripts and starts it. When
`/run/mainbus/vrrp-state` says MASTER or BACKUP, run `mainbus maintain` again.
[MainBusVPNAddressServerNotReady](alerts.md#mainbusvpnaddressservernotready)
has each cause.

**`storage.replicas: 1`: let Longhorn use the node again.** With one replica
per volume, the run asks Longhorn to move the node's replicas away before the
drain and waits up to `node_maintenance_longhorn_evict_timeout` (1800 s). A
run that stopped there lists the replicas still on the node, and leaves the
request set. Clear it:

```sh
kubectl -n longhorn-system patch nodes.longhorn.io <node> --type merge \
  -p '{"spec": {"allowScheduling": true, "evictionRequested": false}}'
```

### A snapshot is pending

`maintain` refuses a node whose next boot is not the running system: someone
ran `transactional-update` by hand, or a run stopped before its reboot. On the
node:

```sh
snapper list                      # "*" marks the booted and default snapshot
transactional-update rollback     # discard it: the booted snapshot becomes default again
```

Or drain the node and reboot into the new snapshot. Then run `maintain`
again.

## Rolling back a node

Leap Micro keeps the previous snapshots. Roll back by hand, one node at a
time:

```sh
kubectl drain <node> --ignore-daemonsets --delete-emptydir-data
ssh root@<node> snapper list
ssh root@<node> transactional-update rollback <number>   # or: rollback last
ssh root@<node> reboot
kubectl uncordon <node>
```

`rollback <number>` makes that snapshot the default; `rollback last` picks the
last one that booted successfully. The change takes effect at the reboot.

> **Warning:** This is enough for an OS update, not for an RKE2 minor upgrade.
> An older Kubernetes minor version also needs the etcd data from before the
> upgrade.

To go back an RKE2 minor version, follow RKE2's rollback procedure on all
servers: `rke2-killall.sh`, the old binaries, then a cluster reset restore
from the etcd snapshot `mainbus-pre-<version>` that `maintain` saved.

These snapshots have no retention. Delete old ones by hand:

```sh
rke2 etcd-snapshot delete <name>
```

## A node cut off from the network

**Symptom.** A node lost its network for longer than about a minute. After the
link is back it stays NotReady, SSH times out, and its console shows I/O
errors on the Longhorn devices (`sda`, `sdd`: "device offline", "Journal has
aborted", remounted read only). `MainBusNodeNotReady` fires, and
`MainBusLonghornVolumeFaulted` or `MainBusLonghornVolumeDegraded` with it
([Alerts](alerts.md)).

**Cause.** Longhorn's storage path uses the cluster network. A node that loses
it loses the replicas on the other nodes, and the volumes attached there fail.
Processes that wait on the failed devices can then hang the node.

**What to do.** If the node is not back within 5 minutes of its link, reset
it; do not wait.

1. Reset the machine: `virsh reset <node>` on libvirt, the provider's console
   elsewhere.
2. Wait until it is Ready, usually about a minute after the boot.
3. Check the installation with `mainbus smoke -e <env>`.

The platform fails over meanwhile: the platform database gets a new primary
after about three minutes, during which the tools behind authentik can answer
503. The old primary rejoins as a replica after the reset.

A planned drain does not have this problem. `maintain`, `rebuild` and `stop`
detach every volume while its replicas are still reachable.

### Let a hung node reboot by itself

`node_recovery.enabled` in `environment.yml` makes a hung node reboot without
a person. It is `false` by default ([The node_recovery
section](environments.md#the-node_recovery-section)), and `mainbus up` applies it.

| Mechanism | When | Setting |
|---|---|---|
| Hung task detector | Always | A task blocked for 300 s is written to the kernel log with its stack (`kernel.hung_task_timeout_secs`). No reboot |
| Hung task panic | With `node_recovery` | The same condition panics the kernel, and the node reboots 10 s later (`kernel.hung_task_panic`, `kernel.panic`) |
| Hardware watchdog | With `node_recovery` | The watchdog resets the node when systemd stops feeding it for 60 s (`RuntimeWatchdogSec`) |

> **Warning:** With `node_recovery` on, a slow or rebuilding volume that
> blocks a task for five minutes, or a stall of systemd for 60 s under heavy
> I/O, reboots a node that would have recovered. Run the drill below on a
> non-production environment before you turn it on in production.

The watchdog needs a device. On libvirt every node has one (iTCO, action
`reset`); on bare metal it is the board's `iTCO_wdt` or `sp5100_tco`. On a
cloud server, check:

```sh
ls -l /dev/watchdog*
cat /sys/class/watchdog/watchdog0/identity
```

Without a device `mainbus up` prints a warning, and only the hung task panic
works.

### The node recovery drill

Check on a libvirt environment of stage `lab` that a hung node comes back by
itself. The drill cuts a node off and resets it, so use an environment without
data you need. Choose a node with Longhorn volumes attached.

**Prepare.** Set the variables, with the node's MAC address from
`libvirt.macs` and its address from `ansible_host`:

```sh
ENV=local
eval "$(bin/mainbus env $ENV)"             # KUBECONFIG and the release's tools, from the code checkout
NODE=mainbus-node-2; MAC=<mac>; ADDRESS=<address>
SEC=$(bin/mainbus locate $ENV --field secrets_dir)   # the environment's key and known_hosts
nssh() { ssh -o BatchMode=yes -o IdentitiesOnly=yes -i "$SEC/id_ed25519" -o UserKnownHostsFile="$SEC/known_hosts" root@$ADDRESS "$@"; }
kubectl -n longhorn-system get volumes.longhorn.io -o wide        # some attached on $NODE
```

In two more terminals, keep the serial console in a file and watch libvirt's
watchdog events:

```sh
script -q -f <file> -c "virsh console $NODE"
virsh event --domain $NODE --event watchdog --loop --timestamp
```

**1. Test the watchdog device**, with `node_recovery` still off. Drain the
node, then open the device once and never feed it:

```sh
kubectl drain $NODE --ignore-daemonsets --delete-emptydir-data
nssh 'echo 1 > /dev/watchdog0'
```

The VM resets within about a minute, with a `watchdog` event of action
`reset`, and the node becomes Ready by itself. Then run `kubectl uncordon
$NODE`. Without a reset the device does not work, and only the hung task panic
can bring the node back.

**2. Turn recovery on.** Set this in `environment.yml` and run `mainbus up -e
$ENV`:

```yaml
node_recovery:
  enabled: true
```

Check what the node runs:

```sh
nssh sysctl kernel.hung_task_timeout_secs kernel.hung_task_panic kernel.panic   # 300, 1, 10
nssh busctl get-property org.freedesktop.systemd1 /org/freedesktop/systemd1 \
  org.freedesktop.systemd1.Manager RuntimeWatchdogUSec                          # t 60000000
nssh cat /sys/class/watchdog/watchdog0/state                                    # active
```

**3. Cut the node off** for four minutes:

```sh
virsh domif-setlink $NODE $MAC down
sleep 240
virsh domif-setlink $NODE $MAC up
kubectl get node $NODE -w
```

**4. Judge the result.** The drill passes when the node is Ready by itself
within 15 minutes of the cut, `mainbus smoke` is green and CloudNativePG has
rejoined the old primary as a replica. The console shows what brought it back:
`Kernel panic - not syncing: hung_task: blocked tasks`, or a `watchdog` event
without a panic.

If the node does not come back, reset it with `virsh reset $NODE` and read
which tasks were blocked:

```sh
nssh 'journalctl -k -b -1 | grep -A 40 "blocked for more than"'
```

**5. Check for false alarms** after the next `mainbus maintain` or a period of
heavy load. On every node the first command prints 0, and the second shows
only reboots you asked for:

```sh
nssh 'journalctl -k | grep -c "blocked for more than"'
nssh journalctl --list-boots
```

If a step fails, remove the `node_recovery` section and run `mainbus up`
again.

## Rebuild a node

Replace a server that `maintain` cannot repair, such as one with a corrupt
root or a failed snapshot:

```sh
mainbus rebuild -e <environment> --node <node>
```

Rebuild every node, one at a time, to move to a new environment SSH key after
the old one is lost ([What the operator keeps](operator-records.md)).

- On **libvirt** the node gets a new VM with new disks.
- On **Hetzner Cloud** the same server is rebuilt in place
  ([On Hetzner Cloud](#on-hetzner-cloud)).
- On **AWS** `mainbus rebuild` is not available; the command stops before any
  change.

> **Note:** Rehearse a rebuild on a non-production installation, the first
> server included, before you need it in production.

The command asks for confirmation like `mainbus down`; `--force` skips the
questions, except on stage prod. There it also runs only in the maintenance
window, or with `--reason '...'`.

A rebuild never connects to the node it replaces. It works through the API and
the provider, so it also works when the node is down, its sshd is broken or
its key is lost. It takes about 10 to 15 minutes, and longer while attached
Longhorn volumes move.

### What a rebuild does

It stops at the first failure.

1. **Checks, before any change:**
   - the environment has at least three servers, and every other node is
     uncordoned;
   - at least two other servers are Ready with a healthy etcd member;
   - no Longhorn volume is faulted or would be left without a healthy replica
     on another node;
   - the machine, if it exists, belongs to this environment.
2. **Cordons the node** and, if it is Ready, moves its single replicas and
   drains it.
3. **Moves its Longhorn replicas** to other nodes and waits for them
   ([Volumes during a rebuild](#volumes-during-a-rebuild)).
4. **Powers the machine off.**
5. **Removes the node from etcd and Kubernetes:** its member, its Node object
   and RKE2's node password Secret (`<node>.node-password.rke2`).
6. **Removes the node from Longhorn**, with the replicas left on it.
7. **Deletes the VM and its disks.** On Hetzner Cloud the server stays.
8. **Creates the node again** and prepares it as `mainbus up` does. It joins
   through another server, so a rebuilt first server does not start a new
   cluster.
9. **Waits** until the node is Ready, etcd has one healthy member per server,
   Longhorn uses the node and no volume is degraded or faulted.

Longhorn moves replicas to the new node when a volume needs them. With fewer
replicas than nodes, volumes can stay where they are.

The next `mainbus up` rewrites the rebuilt node's configuration to join
through the first server and restarts RKE2 on it once.

### If a rebuild stops

Run `mainbus rebuild` again. It accepts a node that is down or already
removed, and skips what is done.

> **Warning:** Do not run `mainbus up` to bring a missing first server back:
> it could start a second cluster beside the running one. `up` refuses this
> and names the rebuild.

The same check protects a first server that lost its etcd data any other way,
such as a replaced disk. `up` stops if another server runs or holds etcd
data, or cannot be checked. Rebuild that server.

### Volumes during a rebuild

- **An attached volume** is waited for until it has its replicas on other
  nodes.
- **A volume that is not attached** goes ahead with the healthy replicas it
  has elsewhere, at least one, because Longhorn rebuilds replicas only of an
  attached volume. The run names it.

> **Warning:** A volume that is not attached can have a single healthy copy
> until it is attached again and Longhorn has rebuilt the second. Make sure
> its backup is current before you rebuild a node.

Each poll prints what it waits for, for example "Waiting on 1 Longhorn volume:
longhorn-system/pvc-... has 1 healthy replica outside mainbus-node-2, waiting
for 2".

The platform database's instance on the node stays Pending until the new node
joins, because its three instances run on three different nodes. The other two
keep the database up.

### On Hetzner Cloud

The server is never deleted, so its id, Primary IP, private IP, Firewall,
placement group and Load Balancer target stay. Its disk is written again from
the snapshot of `mainbus node-image`, and its Volumes are formatted again.

The run decrypts the Write token and the servers' failover token, as `mainbus
up` does (one PIN and touch). The preflight stops it before any change if the
snapshot or an object of `mainbus reserve` is missing.

The steps that differ:

- **Checks.** The server must carry the labels `mainbus/env` and
  `mainbus/node` and have no rebuild protection. A server that is gone is
  created again on its Primary IP. If the node holds the VPN address, another
  server must run.
- **Power off.** If the server held the VPN's Floating IP, another server
  takes it within about a minute, and VPN users reconnect once. If no server
  can take it, the run stops and names the fix.
- **Rebuild.** The server boots into the rescue system, where its data and
  images Volumes are formatted, and then into its new disk. The label
  `mainbus/first-boot` marks it meanwhile.

**After an interrupted run**, `mainbus up` refuses a server with the label
`mainbus/first-boot=rebuild` and names the command that finishes it:
`mainbus rebuild -e <env> --node <node>`.

**After a lost environment SSH key**, the run makes a new key and then stops,
because Hetzner cannot change a project's key:

1. Delete the key `mainbus-<env>` in the Hetzner console.
2. Run `mainbus reserve -e <env>`, which uploads the new public key.
3. Run `mainbus rebuild` again.

### Move a node onto its own images disk

Each node VM has a third disk for container images
(`libvirt.node.images_disk_gib`, [Environments](environments.md)), so that
images cannot fill the root disk that holds etcd. `mainbus up` prints a
warning for a node that was created without one. It does not change that node.

Rebuild such nodes to give them the disk, one at a time, the first server
last. Wait until the cluster is healthy before the next:

```sh
ENV=<env>
mainbus rebuild -e $ENV --node mainbus-node-3
mainbus smoke -e $ENV
mainbus rebuild -e $ENV --node mainbus-node-2
mainbus smoke -e $ENV
mainbus rebuild -e $ENV --node mainbus-node-1
mainbus smoke -e $ENV
mainbus up -e $ENV   # rewrites the rebuilt nodes' config.yaml (server:), restarting RKE2 once on each
```

Between nodes, check:

```sh
kubectl get nodes                                    # all Ready, none cordoned
kubectl -n longhorn-system get volumes.longhorn.io \
  -o custom-columns=NAME:.metadata.name,ROBUSTNESS:.status.robustness   # all healthy
ssh root@<node> 'findmnt /var/lib/rancher/rke2/agent/containerd; df -h / /var/lib/rancher/rke2/agent/containerd'
```

`findmnt` shows `/dev/vdc` as `xfs`, and `/` has the space of the images free
again, about 15 GiB.

## Adding nodes

MainBus has no procedure for adding a node to a running installation, and on
Hetzner Cloud the Volumes of a running node are not grown. Plan the number of
nodes and their size when you create the installation
([Hetzner Cloud](hcloud.md)).

## Settings

`ansible/roles/node_maintenance/defaults/main.yml`:

| Variable | Default | |
|---|---|---|
| `node_maintenance_update_method` | `up` | `up`, `patch` or `dup` |
| `node_maintenance_drain_timeout` | `900s` | `kubectl drain --timeout` |
| `node_maintenance_reboot_timeout` | `900` | seconds for the node to come back |
| `node_maintenance_ready_timeout` | `600s` | node Ready after the reboot |
| `node_maintenance_etcd_retries` | `30` | every 10 s, etcd healthy again |
| `node_maintenance_longhorn_timeout` | `1800` | seconds for Longhorn to rebuild |
| `node_maintenance_longhorn_evict_timeout` | `1800` | with `storage.replicas: 1`, seconds for Longhorn to move the node's replicas away |
| `node_maintenance_vpn_address_timeout` | `120` | Hetzner Cloud and AWS: seconds for another server to hold the VPN address |

`ansible/roles/node_evacuate/defaults/main.yml` (also used by `rebuild`):

| Variable | Default | |
|---|---|---|
| `node_evacuate_timeout` | `900s` | per workload: `rollout status` and `delete pod --timeout` |
| `node_evacuate_poll_delay` | `5` | seconds between reads after a delete |
| `node_evacuate_poll_retries` | `180` | reads after a delete before the run stops |

`ansible/roles/node_rebuild/defaults/main.yml` (the waits of a rebuild):

| Variable | Default | |
|---|---|---|
| `node_rebuild_drain_timeout` | `900s` | `kubectl drain --timeout` |
| `node_rebuild_poll_delay` | `10` | seconds between reads |
| `node_rebuild_longhorn_retries` | `180` | reads while Longhorn moves the replicas |
| `node_rebuild_release_retries` | `60` | reads while Longhorn releases the node |
| `node_rebuild_back_retries` | `180` | reads until the node is back |
| `node_rebuild_vpn_retries` | `6` | Hetzner Cloud: reads until another server holds the VPN Floating IP |
| `node_rebuild_vpn_delay` | `10` | Hetzner Cloud: seconds between those reads |
