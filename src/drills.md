# Release drills

`mainbus drill` rehearses the two restores that are easy to get wrong: the
platform database to a point in time (PITR), and the etcd snapshot restore
of all three servers.

A version of MainBus is published only after both pass. Use them on your own
installations as well: `pitr` is the quarterly restore test of a production
installation, and both show that a new release restores before you move
production to it.

## Run a drill

```sh
ENV=<env>                                # the environment, named once
mainbus drill -e $ENV --drill pitr           # the platform database to a point in time, into a new cluster
mainbus drill -e $ENV --drill etcd-restore   # RKE2 cluster reset restore of all three servers
mainbus drill -e $ENV --drill all            # pitr, then etcd-restore (the default of `--drill`)
mainbus drill -e $ENV --drill health         # no drill: only the checks a drill ends with
```

`bin/mainbus drill <env> <drill>` does the same.

| Drill | What it does | Stages | Confirmation |
|---|---|---|---|
| `pitr` | Writes marker rows into a scratch database and recovers a new cluster next to the platform database, whose own data it only reads | `lab`, `pre`, `prod` | on `prod`, always: `--force` does not skip it |
| `etcd-restore` | Stops the control plane and restores etcd | `lab`, `pre` | yes; `--force` skips it |
| `all` | `pitr`, then `etcd-restore` | `lab`, `pre` | yes; `--force` skips it |
| `health` | Only reads | `lab`, `pre`, `prod` | none |

The confirmation is the environment's name, then a typed code. A missing
`stage` counts as `prod`. `bin/mainbus` refuses a drill on any other stage
before it takes the lock, and the playbook refuses it again
(`release_drill_stages` in `ansible/roles/release_drill/vars/main.yml`).

`--keep` leaves a failed PITR copy in place for a look.

A drill holds the environment's locks like every other command, so no
`mainbus up`, `maintain` or `rebuild` runs under it
([One run at a time](local-environment.md#one-run-at-a-time)). It starts
with the preflight (workstation, environment, not stopped, the kubeconfig,
the cluster answering), and stops the whole run at the first failure.

The playbook is
[ansible/playbooks/drill.yml](https://github.com/hardstaq/mainbus/blob/v0.2.0/ansible/playbooks/drill.yml),
the role
[ansible/roles/release_drill](https://github.com/hardstaq/mainbus/tree/v0.2.0/ansible/roles/release_drill).

### How a drill ends

1. `scripts/rerun-cronjobs.sh` runs once each platform CronJob whose latest
   run failed since the drill started ([CronJobs](#cronjobs-that-failed-during-a-drill)).
2. `mainbus smoke` runs and must pass. It is retried five times, 30 s apart,
   because a just restored cluster may still settle.
3. A passed drill writes its record to
   `~/.local/state/mainbus/drills/<env>-<drill>-<id>.yml` (or under
   `$XDG_STATE_HOME`): the environment and its provider, the commit, the
   release, the target time, the snapshot, the CronJobs it ran again
   (`cronjob_reruns`) and the seconds it took, counted from the end of the
   preflight.

The Ansible log is under
`${XDG_STATE_HOME:-~/.local/state}/mainbus/logs/<env>/` as for every run.

### CronJobs that failed during a drill

An hourly job that runs while the restore has a component down fails for the
drill, not for itself. An example is `vpn-leavers` while authentik does not
answer for longer than the job retries, about five minutes. The drill runs such
a job again, and the smoke judges that run:

- A second run that fails, or does not finish in 600 s, is tried again up to
  five times, 30 s apart. Then it fails the drill.
- Only a CronJob annotated `mainbus.hardstaq.com/rerun-safe: "true"` runs
  again (its job is idempotent). A suspended CronJob or one in a customer
  namespace never does.
- A run that failed before the drill started does not run again, and fails
  the smoke. That includes a run that an earlier, failed drill broke.

So before you repeat a failed drill, run such a CronJob by hand: `kubectl -n
mainbus-vpn create job --from=cronjob/vpn-leavers vpn-leavers-now`.

### Only the health checks

`--drill health` runs no drill and changes nothing, so it asks for no code
and writes no record. It checks, in this order:

1. The preflight. It refuses a hibernated platform database, so the wait
   never wakes it.
2. The cluster is healthy as `mainbus start` judges it: nodes, Longhorn
   volumes, the platform database with every instance, Flux and every pod.
   It waits up to 1200 s.
3. etcd is healthy with every member, as `mainbus maintain` reads it.
4. The smoke.

After an etcd restore every status comes from the snapshot, and a dead node
turns NotReady only after a grace period. So run it a couple of minutes
after a restore, not right after. It runs no CronJob again: a run that a
failed drill broke fails its smoke until the next scheduled run, or until
you run the job by hand.

## Release checklist

Every version passes these checks before it is published
([Releases and versions](releasing.md)). Run the same on a non-production installation
before you move production to a new release:

1. `mainbus down -e <env>` (in the local environment also `mainbus purge -e
   <env>`), then `mainbus up -e <env>` with the code at that release: the
   installation itself is the first test.
2. `mainbus smoke -e <env>`: no FAIL.
3. `mainbus drill -e <env> --drill all`: both drills pass, and the smoke at
   their end.
4. For a change to MainBus's code: `mainbus lint` and `mainbus test`.

Run it on the provider that production uses, because the restores take
another path on each. On Hetzner Cloud the backups are on Object Storage with
Object Lock instead of Garage over HTTP. During an etcd restore the API goes
through the Load Balancer instead of kube-vip, and keepalived holds the VPN
address. `mainbus down` on Hetzner Cloud keeps the addresses, the Load
Balancer and the snapshot, so the new installation comes back behind the same
addresses
([mainbus down and mainbus purge](hcloud.md#mainbus-down-and-mainbus-purge)).

Keep the drill records with your own release records, one set per provider.
Each record names its `provider` and its `environment`.

### The full test cycle

In the local environment, `mainbus test-full -e local --force` runs steps 1
to 3 in one go, with each drill as a phase of its own (`drill-pitr`,
`drill-etcd`). It adds a second `up`, the customer network check, a load
test, `maintain`, a `rebuild`, `stop` and `start`, and a last `smoke` and
`down`. It needs a machine with libvirt and KVM.

- The report of every phase is under `~/.local/state/mainbus/test-full/`.
- The two records of one cycle, `<env>-pitr-<id>.yml` and
  `<env>-etcd-restore-<id>.yml`, together count as `--drill all`.
- After a failed drill it waits 120 s, runs the failed CronJobs again, then
  runs `mainbus drill --drill health`. When that passes, the cycle goes on
  and the drill's result stays failed.
- With `--keep` a failed drill stops the cycle at once, so what it left
  ([When the etcd drill stops](#when-the-etcd-drill-stops)) is not rebooted
  by `maintain` or wiped by `rebuild`.
- Before its last smoke it runs the failed platform CronJobs once more, so a
  run that `maintain` or `stop` broke is judged again.

## PITR: the platform database to a point in time

A passed drill shows that:

- a base backup and the WAL after it in the backup store are enough to
  recover the platform database to a chosen moment, through the encrypting
  gateway and the Barman Cloud plugin;
- the target time is honoured: rows written after it are not there;
- the recovery manifest works.

It does not cover the restore of `platform` in place, which is
[Restore](backups.md#restore), nor a recovery older than the newest base
backup: it recovers from the base backup just before the target time,
normally the day's 01:00 or the installation's immediate one.

### What it does

The drill runs on the workstation, through the API:

1. It reads the platform database's archive server name
   (`platform-<backup_cluster_id>`) and checks that the live cluster is
   Ready, archiving (`ContinuousArchiving`) and has a primary. It removes
   what an earlier drill left, **only by the label
   `mainbus.hardstaq.com/drill=pitr`**.
2. If the ObjectStore's recovery window for that server name has no base
   backup, it takes one (a `Backup` with the drill's label) and waits.
3. It creates the scratch database `drillpitr` on the live cluster through a
   CloudNativePG `Database` (`drill-pitr`, owner `postgres`,
   `databaseReclaimPolicy: delete`).
4. In one `psql` session on the primary, each statement its own transaction,
   it writes rows 1, 2 and 3, pauses 2 s, reads the target time **T**,
   pauses 2 s, writes rows 101, 102 and 103, and calls `pg_switch_wal()`. T
   comes from the database server's own clock (`clock_timestamp()`), so
   clock skew with the workstation does not matter. Then it waits until
   `pg_stat_archiver` reports that segment archived.
5. It creates a **new** Cluster `drill-pitr`, bootstrapped with `recovery`
   from the live cluster's archive and `recoveryTarget.targetTime: T`. The
   copy has one instance, Git's image, settings and volume sizes, and no
   managed roles. It has **no `plugins`, so it never archives**.
6. It waits for the copy to be Ready (up to 30 minutes), then reads
   `drill_marker` on it: rows 1 to 3 must be there, none of 101 to 103.
7. Passed or not (unless `--keep` after a failure), it deletes the copy, the
   `Database` (which drops `drillpitr` on the live cluster; the drill waits
   until `pg_database` no longer lists it) and its own `Backup` object. The
   copy's volumes and the plugin's Role go by owner reference.

The manifest comes from `scripts/backup-restore.py drill-pitr`, which reads
`platform/db/cluster.yaml` with the sizes of the ConfigMap
`flux-system/mainbus-environment` substituted, and refuses the name
`platform`.

The recovery follows the upstream documentation:

- CloudNativePG 1.30,
  [Recovery](https://cloudnative-pg.io/docs/1.30/recovery), "Point in time
  recovery (PITR)". A recovery fails when no transaction exists after the
  target time, hence the rows after T.
- plugin-barman-cloud,
  [Restoring a Cluster](https://cloudnative-pg.io/plugin-barman-cloud/docs/usage/#restoring-a-cluster).
  This configuration does not turn on WAL archiving for the restored
  cluster, which is what the drill wants.

### What it needs

- **Resources.** The copy requests 250m CPU and 1 GiB, and 7 GiB of Longhorn
  volumes on `longhorn-nobackup` (times `storage.replicas`), for the length
  of the drill.
- **Archive.** The scratch database's WAL stays in the archive until the
  retention drops it.
- **Alerts.** CloudNativePG's alert rules may notice the copy.
- **Time.** Plan for 10 to 20 minutes, most of it the recovery: replaying a
  day of WAL takes longer than the first minutes after an installation. On a
  fresh installation the whole drill takes about 3 minutes.

## etcd: RKE2 cluster reset restore

A passed drill shows that:

- an on-demand RKE2 snapshot restores a cluster of three servers with RKE2's
  documented procedure;
- an object changed after the snapshot is back as it was;
- the cluster is healthy afterwards, as `mainbus start` and `mainbus
  maintain` judge it, with Flux, Longhorn and the platform database working.

Plan for 10 to 30 minutes, with the API down for 5 to 10 of them (the reset
and three starts). The rest is the health waits, Flux's reconcile of every
Kustomization and the smoke.

### What the etcd drill does

1. On the workstation, it checks that the cluster is healthy: nodes Ready,
   no Longhorn volume degraded or faulted, the platform database Ready with
   every instance, every Kustomization and pod Ready, and three healthy
   voting etcd members. No PITR copy may be left, because the restore would
   bring it back. Every kubelet must use the `systemd` cgroup driver.
2. It creates the namespace `mainbus-drill` with the ConfigMap `marker`,
   value `before-<id>`, both labelled
   `mainbus.hardstaq.com/drill=etcd-restore`. It reads a fingerprint of what
   a restore would put back (`files/fingerprint.sh`): every Longhorn replica
   and engine with its node, every claim with its volume, the platform
   database's primary, target primary and instances.
3. On the first server, it runs `rke2 etcd-snapshot save --name
   mainbus-drill-<id>` and finds the file in
   `/var/lib/rancher/rke2/server/db/snapshots`.
4. On the workstation, it changes `marker` to `changed-after-the-snapshot`
   and creates `after-snapshot`. It reads the fingerprint again. **If
   anything moved since the snapshot it stops here, with nothing restored**,
   and removes its marker and snapshot.
5. On every server at once, it runs `systemctl stop rke2-server` and waits
   until no `containerd` or `kubelet` process is left. The containers stay.
   On the other servers it ends etcd (`pkill -TERM -x etcd`), which outlives
   the stop in its container, and waits until none runs. The API is down
   from here.
6. On the first server, it runs `rke2 server --cluster-reset
   --etcd-s3=false --cluster-reset-restore-path=<file>` as the transient
   service `mainbus-drill-cluster-reset` (`systemd-run --wait --pipe
   --collect`, `Type=exec`, `Delegate=yes`). The output must say "Managed
   etcd cluster membership has been reset". With no `containerd` or
   `kubelet` left and no etcd on the other servers, it starts `rke2-server`.
7. It checks that the first server's etcd is a cluster of one
   (`etcdctl member list`, `files/etcd-members.sh`). Otherwise the restore
   did not take, and the drill stops before it touches any other database.
8. On the other servers, one at a time, it checks that the first server's
   etcd lists no member of this server. It moves
   `/var/lib/rancher/rke2/server/db` aside to `db-before-drill-<id>` (not
   deleted) and starts `rke2-server`, which returns once the server is a
   member.
9. On the workstation, it checks the API through its virtual address and the
   cgroup driver of every kubelet. It restarts the pods of Longhorn's two
   managers (`longhorn-manager` and `longhorn-global-manager`) and of Traefik
   (`release_drill_etcd_restart_after`), then waits up to 25 minutes for the
   cluster to be healthy.
10. It checks what a status from the snapshot cannot fake: every node's Ready
    heartbeat is newer than the stop, every Flux Kustomization handles a
    reconcile requested now, and the platform database's primary answers SQL
    out of recovery with its two replicas streaming. After 60 s it judges the
    health once more and probes every tool's HTTPS name from the first
    server.
11. It checks the marker: `marker` holds `before-<id>` and `after-snapshot`
    is gone.
12. After a pass it cleans up: the marker namespace, the snapshot (local and
    in the store), the databases moved aside (their scheduled snapshots
    copied back first) and the `db/etcd-old-<timestamp>` that RKE2 made. A
    failure leaves the databases in place.

The procedure is RKE2's
[Backup and Restore](https://docs.rke2.io/datastore/backup_restore),
"Restoring Snapshots", with these details:

- `--etcd-s3=false`, because `config.yaml` sets `etcd-s3: true` and RKE2
  would otherwise pull the snapshot from the bucket.
- The other servers' databases are moved aside instead of removed.
- The restore runs on the first server, because the others join it
  (`server:` in their `config.yaml`). The token is the cluster's own,
  unchanged.
- The reset runs under systemd, and the drill ends etcd on the other servers.
  The [risks](#risks-of-an-etcd-restore) below say why.

### The quiet window

A restored etcd holds every object as it was at the snapshot, but the
volumes and the database are not restored. Anything that moved between
snapshot and restore would come back wrong:

- a Longhorn replica rebuilt or an engine moved: Longhorn's resources would
  point at the old replica, with the data written since on the new one;
- a CloudNativePG failover: the restored status names the old primary;
- a claim bound in between.

The drill keeps the window to a minute or two and refuses to restore if its
fingerprint changed. A restore after a real disaster has no such guarantee.

### Risks of an etcd restore

These apply to a restore by hand as well as to the drill.

**Run the reset under systemd, not from a shell.** RKE2 picks the systemd
cgroup driver only when systemd started it. From a shell the reset starts
its containerd and kubelet with `cgroupfs`, and the restarted `rke2-server`
keeps it, while every container there was made with systemd cgroups. The
kubelet then recreates every pod on the node, the Longhorn instance manager
among them, and the volumes attached there fault. Use:

```sh
systemd-run --wait --pipe --collect -p Type=exec -p Delegate=yes \
  /usr/bin/rke2 server --cluster-reset ...
```

Wait until no `containerd` or `kubelet` is left before each start.

**End etcd on the other servers before the reset.** Stopping `rke2-server`
ends containerd and the kubelet, not the containers, so etcd keeps running.
A snapshot restore derives the first server's member ID and the cluster ID
from that server's peer URL alone, so every restore of the same server comes
up with the same IDs. If the cluster was restored before, the other servers'
running etcd still knows that member and takes it back with its newer data
and membership, which undoes the restore. After `systemctl stop rke2-server`
on the other servers:

1. Run `pkill -x etcd` there, or `rke2-killall.sh` when the workloads may
   stop. `rke2-killall.sh` also ends the Longhorn engines.
2. Check that `pgrep -a -x etcd` prints nothing before the reset.
3. After the reset, check that the first server's etcd lists only its own
   member before you move any other server's database.

**Restart Longhorn's managers and Traefik afterwards.** They can keep acting
on data from before the restore: Longhorn's CSI plugin refuses to mount
("hasn't been attached yet"), and Traefik answers 503 from its old
EndpointSlices. The drill does this; by hand, run:

```sh
kubectl -n longhorn-system delete pod -l app=longhorn-manager
kubectl -n longhorn-system delete pod -l app=longhorn-global-manager
kubectl -n kube-system delete pod -l app.kubernetes.io/name=rke2-traefik
```

**Object state is older than the volumes and the database**
([The quiet window](#the-quiet-window)). Pods, Jobs and leases created after
the snapshot are gone from the API, and the kubelets stop their containers.
Pods deleted after it come back. Leader election leases go back in time;
every controller loses its lease while the API is down and elects again.

**The resource version goes back.** Clients that watched before the restore
hold newer resource versions than the restored etcd. The Kubernetes
documentation recommends restarting components that may rely on stale data.
RKE2 restarts its own control plane, and the other controllers relist when
their watches fail. The drill checks the result, not the mechanism: Flux
handles a fresh request, the platform database answers SQL, the volumes are
healthy.

**CloudNativePG may read an older status** (`currentPrimary`,
`targetPrimary`). With a quiet window it equals the running state. After a
restore with a failover in between, check `kubectl cnpg status platform -n
mainbus-db` before you trust it.

**Flux sees its inventories as at the snapshot.** With Git unchanged it
applies the same objects again. An object that Flux created after the
snapshot is no longer in its inventory, and is not pruned until the next
change of its Kustomization.

`mainbus drill --drill all` runs PITR first. Its cleanup waits until
Longhorn has removed the copy's volumes, engines and replicas, so the etcd
drill finds a quiet window.

### When the etcd drill stops

Find the step it stopped at. Nothing is tidied after a failure.

| Stopped at | State |
|---|---|
| [Before the stop](#before-the-stop) (health, snapshot, window) | Nothing restored, every server running |
| [Stopping a server](#stopping-a-server) | Some servers stopped, maybe their etcd ended |
| [The reset on the first server](#the-reset-on-the-first-server) | Every server stopped; the first server's database moved by RKE2 to `db/etcd-old-<timestamp>` if it got that far; the others untouched |
| [The member check after the reset](#the-member-check-after-the-reset) | The first server runs, but back in the old cluster with the data from after the snapshot; the others stopped, their databases untouched |
| [A rejoin](#a-rejoin) | The first server runs the restored cluster; one server's `db` is already in `db-before-drill-<id>` |
| [The checks after the restore](#the-checks-after-the-restore) | Every server runs the restored cluster |

#### Before the stop

Remove the namespace `mainbus-drill` and the snapshot if they are left:

- `kubectl delete namespace -l mainbus.hardstaq.com/drill=etcd-restore`;
- on the first server `rke2 etcd-snapshot ls`, then `rke2 etcd-snapshot
  delete <name>`.

#### Stopping a server

Run `systemctl start rke2-server` on each server. etcd keeps quorum with two.

- If the drill stopped because a `containerd` or `kubelet` was left, find out
  why (`pgrep -a -x 'containerd|kubelet'`, `systemd-cgls`) and end it before
  the start.
- If etcd would not end on another server, find out why (`pgrep -a -x etcd`)
  before you run the drill again.

#### The reset on the first server

> **Warning:** Never start the first server on an empty `db`: it has no
> `server:` and would found a new cluster.

Read the reset's output in the log first (`journalctl -u
mainbus-drill-cluster-reset` while the unit exists). If the unit still runs,
stop it with `systemctl stop mainbus-drill-cluster-reset`. No `containerd` or
`kubelet` may be left before any start. Then choose one:

- **Go on.** Run the reset again by hand (the snapshot file is still in
  `db/snapshots`) and continue with the rejoin steps.
- **Go back to before the drill.** On the first server move `db/etcd` aside
  and move `db/etcd-old-<timestamp>` back to `db/etcd`. Then start
  `rke2-server` on all three: the old cluster of three members, as it was at
  the stop.

#### The member check after the reset

The first server's etcd lists other members, so the restore did not take.

1. Find what kept etcd running on another server.
2. Run `systemctl start rke2-server` on the other servers. They are still
   members, and the cluster is as at the stop.
3. Once healthy, remove the marker namespace and the snapshot
   ([Before the stop](#before-the-stop)), and `db/etcd-old-<timestamp>` on
   the first server.

#### A rejoin

Run `systemctl start rke2-server` on that server again. Its old database
stays aside.

If RKE2 says "duplicate node name found", the first server's etcd still
lists that server's old member. Read the list with `etcdctl member list` in
its etcd container, as `files/etcd-members.sh` does. If it holds every old
member, the restore did not take. To bring that cluster back:

1. On the first server, run `etcdctl member remove <hex ID>` for the stopped
   server's old member.
2. Run `systemctl start rke2-server` on the servers whose `db` is untouched:
   they are still members.
3. On the server whose `db` was moved, remove the new `db` and start
   `rke2-server`, so it joins anew.

The cluster then holds the data from after the snapshot. Clean up as in
[Before the stop](#before-the-stop).

#### The checks after the restore

Read the failing check: the cluster may only need time. `mainbus drill
--drill health` runs the health checks again. `db-before-drill-<id>` and
`db/etcd-old-*` stay for a look; remove them by hand once done.
