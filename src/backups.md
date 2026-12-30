# Backups and restore

This page describes what MainBus backs up, where the backups go, how they
are encrypted, and how to restore an environment from them.

Backups are one of three layers of protection, each against another loss:

| Layer | Protects against losing | How |
|---|---|---|
| Replication inside the cluster | a node | Longhorn's replicas, three PostgreSQL instances, three etcd members ([Replication](replication.md)) |
| Encrypted backups outside the cluster | the cluster, or data deleted or corrupted | this page |
| Git | the configuration | the cluster is rebuilt from the environment repository and the code |

## The picture

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/backups-architecture-dark.svg" alt="Backup architecture: Longhorn, Barman Cloud plugin and RKE2 etcd snapshots send backups over plain HTTP to the in-cluster rclone crypt backup-gateway, which writes ciphertext only over S3 to the external object store.">
  <img class="diagram-light" src="images/backups-architecture-light.svg" alt="Backup architecture: Longhorn, Barman Cloud plugin and RKE2 etcd snapshots send backups over plain HTTP to the in-cluster rclone crypt backup-gateway, which writes ciphertext only over S3 to the external object store.">
</figure>

Every backup goes through the backup gateway, which runs rclone's `serve
s3` and encrypts before anything leaves the cluster. If the gateway is
unavailable, the clients' backups fail and retry. Nothing already stored is
touched, because a failed upload never replaces an object. The choice of a
gateway is explained in [Components](components.md#backups).

## What is backed up

Only what cannot be rebuilt from Git is backed up. Times are UTC.

| What | How | When | Minimum kept on stage `prod` |
|---|---|---|---|
| The platform database (authentik, Forgejo's metadata, Vaultwarden's vault, wg-portal, Grafana) | Barman Cloud plugin: WAL archived continuously, base backup | base backup daily at 01:00, WAL as it is written | 7 days of point in time recovery (`retentionPolicy`, `backups.db_days`) |
| Forgejo's repositories, packages, LFS (`forgejo-data`) | Longhorn volume backup, incremental | daily 02:00; Sunday 03:00 | 7 daily, 4 weekly (`backups.volumes`) |
| Vaultwarden's `/data` (`vaultwarden-data`: attachments, `rsa_key.pem`) | the same | the same | the same |
| Customer application data: every volume of the default class `longhorn` | the same | the same | the same |
| etcd | RKE2 snapshots, compressed | daily 02:00; Sunday 03:00 copy | 7 on each node and 21 (7 days of 3 servers) in the store; 4 weekly (`backups.etcd`) |

The environment sets how long each is kept in the `backups` section of
`environment.yml` ([The backups section](environments.md#the-backups-section)).
On Hetzner Cloud every tier keeps at least the 14 days of the bucket's
Object Lock.

Longhorn backs up every volume of the default class `longhorn`, and none of
the class `longhorn-nobackup`
([Longhorn](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/longhorn/README.md)).

These are not backed up:

- the monitoring stack's metrics, alert state and logs, Mail Relay's queue
  and CDI's scratch space, all on `longhorn-nobackup`;
- the platform database's own volumes: the archive is the backup, and a
  Longhorn backup of a running PostgreSQL would not be consistent;
- KubeVirt's VM disks (`longhorn-migratable`);
- customer volumes that a customer puts on `longhorn-nobackup`;
- the platform itself, which comes back from Git.

What watches the backups, and what does not, is in
[Monitoring and logs](monitoring.md#what-is-watched-and-what-is-not). The
object store itself is not monitored: a failure there shows through failed
backups.

## What a restore gives back

| Data | Restored to | Can lose |
|---|---|---|
| The platform database (authentik, Forgejo's metadata, Vaultwarden's vault, wg-portal, Grafana) and customer databases | the end of the archive, or any chosen time within the retention (`backups.db_days`) | the last minutes not yet archived |
| File volumes: Forgejo's repositories, packages and LFS, Vaultwarden's `/data`, customer volumes | the last nightly backup | up to a day |
| etcd | the last snapshot | up to a day; the platform comes back from Git anyway |

**After a full restore the databases and the file volumes can be up to a
day apart.** A repository pushed after the last volume backup is gone while
its rows in Forgejo's database remain. Before a planned rebuild, `mainbus
backup` makes every backup current ([Before the cycle](#before-the-cycle)).

Vaultwarden's `rsa_key.pem` lives on its volume: a restore without it signs
every client out.

A restore is per database (to a point in time) and per volume. The operator
restores a single deleted file, repository or password into a side volume;
there is no self-service button for it
([Your data](customer-manual.md#your-data-backups-snapshots-and-databases)).

### How long it takes

MainBus sets no recovery time objective. The table gives reference
measurements on three nodes of 6 vCPU, with about 5 GB of Forgejo data and
3 GB of customer volumes:

| Phase | Time |
|---|---|
| First full backup of the volumes (`mainbus backup`) | about 50 minutes for 5 GB, at about 1.6 MB/s per volume; an incremental one about 4 minutes |
| `mainbus down` and `mainbus up` | 25 to 30 minutes |
| The platform database, three instances | 6 to 7 minutes |
| Forgejo's data | 2 to 3 minutes, at about 58 MB/s |
| Vaultwarden's data, a nearly empty volume | under a minute |
| Customer volumes | about a minute |
| The whole restore, steps 0 to 4 | about 12 minutes |

Rehearse a restore with your own data to know your own times.

## What is encrypted where

| Hop | Encrypted? |
|---|---|
| Client to gateway, inside the cluster | **No**: plain HTTP, signed with the gateway's key |
| Gateway to object store | Contents and names, by rclone crypt, before they leave the gateway (XSalsa20 and Poly1305 for contents, EME for names, with the password and salt in `backup-encryption`). The store's key signs every request |
| At rest in the object store | Only ciphertext: the store never sees a name or a byte in clear |
| The keys | In Git only as SOPS files encrypted to the environment's age key; Flux decrypts them into Secrets in the cluster. Never on the store |

**Client to gateway.** This traffic uses the pod network, or for etcd the
node's host network to a ClusterIP. It never leaves the cluster, but between
nodes it travels over Canal's VXLAN, where someone on the node network can
read it unless [pod traffic encryption](node-firewall.md#pod-traffic-encryption)
is on. The S3 signature authenticates; it does not encrypt.

**Gateway to object store.** The connection uses the scheme of
`backup_store.endpoint`: plain HTTP to the Garage VM on the libvirt network
in the local environment, HTTPS to a provider's object storage. The contents
are ciphertext either way. Garage's own RPC secret is generated on its VM
and never leaves it.

PostgreSQL's WAL and base backups are compressed (gzip), and Longhorn's
backups too (lz4), before the gateway encrypts them.

> **Warning:** The age key is also the backups' key. The crypt password and
> salt exist only in
> `clusters/<env>/secrets/backup/backup-encryption.sops.yaml`. Without
> `environments/<env>/.secrets/age.key` no backup can be read: keep copies of
> it as [Back up the key](secrets.md#back-up-the-key) says. Never rotate the
> crypt keys while backups made with them are wanted: rclone cannot read the
> old ones with new keys.

## The secrets

`mainbus secrets-init` generates these files in
`clusters/<env>/secrets/backup/` without printing them; commit and push
them. The Flux Kustomization `backup-secrets` applies them.

| File | Secret | What |
|---|---|---|
| `backup-store.sops.yaml` | `mainbus-backup/backup-store` | the object store's key. Generated in the local environment, where Garage imports it at `mainbus up`; typed in for a provider's object storage ([The store](#the-store)) |
| `backup-encryption.sops.yaml` | `mainbus-backup/backup-encryption` | rclone crypt's password and salt: the backups' key |
| `backup-gateway.sops.yaml` | `mainbus-backup/backup-gateway` | the key the gateway's clients sign with |
| `longhorn-backup.sops.yaml` | `longhorn-system/longhorn-backup` | the same key and the endpoint, for Longhorn's backup target |
| `backup-s3.sops.yaml` | `mainbus-db/backup-s3` | the same key, for the Barman Cloud plugin |
| `rke2-etcd-snapshot-s3.sops.yaml` | `kube-system/rke2-etcd-snapshot-s3` | the same key, the gateway's pinned address, bucket, folder and S3 retention, for RKE2 |
| `customer-backup-gateway.sops.yaml` | `mainbus-backup/customer-backup-gateway` | the key customer databases sign with on the customer gateway, never the platform gateway's ([Customer data](#customer-data)) |

Loki's key, `mainbus-monitoring/logs-store`, is separate: it lives in
`clusters/<env>/secrets/monitoring/logs-store.sops.yaml`, applied by
`monitoring-secrets`
([Logs](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-logs/README.md)).
On Hetzner Cloud it is the cluster project's key, typed in, and must not
reach the backup bucket. In the local environment it is a copy of
`backup-store`, which `mainbus secret-set` of `backup-store` rewrites.

## The store

The section `backup_store` of `environment.yml` names the object store:
`endpoint`, `bucket` and `region` (Flux variables `backup_store_endpoint`,
`backup_store_bucket`, `backup_store_region`). To change the target, change
these three and the Secret `backup-store`; nothing else changes.

The gateway lays out the bucket as `longhorn/`, `db/`, `etcd/` (`daily/`,
`weekly/`) and `releases/` ([The release of the backup](#the-release-of-the-backup)),
all with encrypted names. The bucket is named `mainbus<env>`
without hyphens, lowercase letters and digits only
([The backup bucket](naming.md#the-backup-bucket)): Hetzner's console
refuses a hyphen.

The same endpoint holds Loki's bucket, `logs.bucket` (`mainbus<env>logs`).
Loki writes to it directly, not through the gateway, and the gateway never
encrypts it: logs are no backup. On Hetzner Cloud that bucket is in the
cluster project with a key of its own, never in the backup project
([Buckets](hcloud.md#the-buckets)).

### On Hetzner Cloud

The store is Hetzner Object Storage in the backup project, in
`hcloud.backup_location`. Create the bucket by hand, with Object Lock on
stage `pre` and `prod` ([Object Lock](#object-lock)).

1. In the backup project's console, create the key (Object Storage, S3
   credentials).
2. Declare `backup/backup-store.sops.yaml` in the environment's
   `typed_secrets.yml` (Secret `mainbus-backup/backup-store`, keys
   `access-key-id` and `secret-access-key`), as
   `examples/environments/hcloud-sample` does.
3. Type the Access Key and the Secret Key at the two hidden prompts of:

   ```sh
   mainbus secret-set -e <env> --file clusters/<env>/secrets/backup/backup-store.sops.yaml
   ```

4. Commit and push the encrypted file.

`mainbus secrets-init` never generates a file declared in
`typed_secrets.yml`. On Hetzner Cloud it and the preflight of `mainbus up`
refuse while `backup-store` is not declared there, because the store answers
random keys with 403 InvalidAccessKeyId. An environment that already has a
generated `backup-store.sops.yaml` declares it, then replaces it with
`--force`.

### On AWS

`mainbus up` creates both buckets, and the keys are typed in as on Hetzner
Cloud ([Buckets](aws.md#the-buckets)).

### Object Lock

Object Lock in Compliance mode keeps every stored version until its retention
ends, whichever key asks to delete it. What MainBus requires depends on the
stage:

| Stage | The backup bucket | `mainbus up` | Daily check |
|---|---|---|---|
| `pre`, `prod` on Hetzner Cloud and AWS | must have Object Lock | sets the default retention to Compliance, `mainbus_backup_object_lock_days` (14) days, when it is anything else | the CronJob `mainbus-backup/backup-object-lock`, every 24 hours |
| `lab` on Hetzner Cloud and AWS | no lock | reads and writes no lock | suspended (`backup_object_lock_check_suspend`) |
| any stage on libvirt | Garage has no Object Lock | nothing | suspended |

**The preflight.** `mainbus up` refuses a bucket without Object Lock. Object
Lock cannot be added to an existing bucket: create a new one with it and
point `backup_store.bucket` at it. On AWS `mainbus up` creates the bucket
with Object Lock enabled. A key that may not read the lock, or a store that
fails to answer, is refused as such, never as a missing lock.

**The daily check** is read only and uses the backup store's own key
([Backup gateway](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/backup/README.md)):

- It reads the bucket's Object Lock configuration. It fails when the lock is
  missing, its default mode is not `COMPLIANCE`, or it keeps fewer than 14
  days.
- It reads the newest object of the first page of the bucket, when that is
  less than two days old. It fails when the object carries no
  `x-amz-object-lock-mode: COMPLIANCE`.

`MainBusBackupObjectLockMissing` (critical) fires when the last run failed
or none succeeded for 26 hours
([its runbook](alerts.md#mainbusbackupobjectlockmissing)).

### In the local environment

The store is Garage v2.6.0 on the VM `mainbus-backup-store`, 10.77.0.5, with
S3 on port 3900 (`libvirt.backup_store` in `environment.yml`). `mainbus up`
creates it with the playbook `15-backup-store.yml` and the roles
`backup_store_vm` and `backup_store_garage`.

> **Warning:** The store keeps one copy on one node. It survives the cluster,
> not the workstation's disk.

**Size.** 2 vCPU, 4 GiB, a 20 GiB root disk copied from the nodes' base
image and a 50 GiB data disk, in its own pool `mainbus-backup-store`. Garage
may use 45 GB (41.9 GiB) of the data disk.

**Address.** A DHCP reservation outside the DHCP range, by the VM's fixed
MAC. `libvirt_network` writes it into the network's definition and restarts
the network for a change only while no node runs. `backup_store_vm` adds it
to the running network when it is missing there (`virsh net-update --live`).

**Which environment it belongs to.** The domain's metadata carries the
environment's name in `<backup:installation>`:

- `mainbus up` starts a domain of the store's name only with that metadata.
- `mainbus up` refuses a second store when another domain carries the
  store's MAC, or a store's metadata naming this environment.
- Another environment's store under the same name prefix is not counted
  ([Environments side by side](environments.md#environments-side-by-side)).

**Down and purge.** `mainbus down` and `mainbus purge` leave the store
alone.

**Stop and start.** Every writer is in the cluster, so the store stops with
it and frees its CPU and memory:

- `mainbus stop` shuts the store down last, with an ACPI shutdown once every
  node is off. The last WAL and anything a node sends while it shuts down
  reach it first.
- `mainbus start` activates its pool and boots it before the nodes, so the
  archiver finds it when PostgreSQL wakes.
- `mainbus start` replaces a changed network definition only while the store
  is off, because a running VM loses its bridge when the network restarts.
  With a running store the network keeps the old definition, and the command
  says so.

| Symptom | What to do |
|---|---|
| The store does not power off within 300 s: `mainbus stop` fails and names it, with the nodes already off | Run `mainbus stop` again, or `virsh destroy` once Garage has stopped. The message says which |
| The store does not boot: `mainbus start` fails before the cluster is woken, so the platform never runs without its store | Fix the VM, then run `mainbus start` again: it carries on |
| Its pool was removed: `mainbus start` fails before any node boots ("Start the backup store's pool") | Restore the pool, then run `mainbus start` again |
| One of its volumes was removed, or no RAM is left: `mainbus start` fails once the nodes were booted | Fix the cause, then run `mainbus start` again |
| `mainbus up` reports that the network was started again under a running store (after `mainbus purge`, or after `mainbus down` with a new network definition) | `virsh --connect qemu:///system reboot mainbus-backup-store` |

**SSH key.** The store accepts only the environment's SSH key of its first
boot (`/root/.ssh/authorized_keys`, written once). So `mainbus purge` keeps
`id_ed25519` while this environment's store exists, and `mainbus up` stops
when the key is missing instead of making a new one the store would refuse.
If the key is lost, restore it from your copy, or put the new public key
into the store's `/root/.ssh/authorized_keys` by hand (`virsh --connect
qemu:///system console mainbus-backup-store`).

**Removing it** deletes every backup in it: `virsh --connect qemu:///system
destroy mainbus-backup-store`, `undefine`, then `vol-delete` its two volumes
from the pool `mainbus-backup-store`.

## Footprint

Approximate figures:

| | Image or binary | Memory | Requests in the cluster |
|---|---|---|---|
| Garage (VM) | 71 MB static binary (28 MB compressed image) | about 40 MiB resident after writing 600 MB | none (outside) |
| Gateway, rclone | 34 MB compressed image | about 40 MiB idle, 135 MiB during a 300 MB multipart upload | 20m CPU, 64Mi; limit 384Mi |
| etcd-weekly CronJob | the same image | short-lived | 10m, 32Mi |
| Barman Cloud plugin | chart 0.9.0 | see the requests | 10m, 64Mi; a sidecar per PostgreSQL instance 10m, 64Mi (limit 256Mi) |

The gateway has no RBAC and no service account token. The plugin's chart
brings its own ClusterRole for CloudNativePG's resources.

## Operating

Run these from the code checkout, with the environment's break-glass
kubeconfig (`eval "$(bin/mainbus env <env>)"`):

```sh
# The gateway, and what it holds (decrypted, as its clients see it):
kubectl -n mainbus-backup get deploy,pods
kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway lsd gateway:
kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway lsd gateway:db
kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway lsl gateway:etcd/weekly
# The platform database: archiving and base backups
kubectl cnpg status platform -n mainbus-db
kubectl -n mainbus-db get backups,scheduledbackups,objectstores
kubectl -n flux-system get kustomization db-backup   # Ready once backup is
# Longhorn
kubectl -n longhorn-system get backuptargets,recurringjobs
kubectl -n longhorn-system get backupvolumes,backups
# etcd: RKE2's snapshots, local and in the store
ssh root@<node> rke2 etcd-snapshot list
# The cluster's id, and so the platform database's server name (platform-<id>)
kubectl -n flux-system get configmap mainbus-environment -o jsonpath='{.data.backup_cluster_id}'
# Garage itself, on its VM (libvirt): the host of backup_store in environment.yml,
# the bucket backup_store.bucket
ssh root@<backup store VM> garage -c /etc/garage.toml status
ssh root@<backup store VM> garage -c /etc/garage.toml bucket info <bucket>
```

`gateway` is a small wrapper in the gateway's pod (`configmap-tools.yaml`)
that talks to the gateway as its clients do.

### Alerts

These warnings go to the operator ([Alerts](alerts.md)):

| Alert | Fires when |
|---|---|
| `MainBusDatabaseArchivingStalled` | the primary has archived no WAL for over 15 minutes while WAL waits |
| `MainBusDatabaseArchiveFailing` | the primary's last archive attempt failed, and none has succeeded since |
| `MainBusDatabaseBackupTooOld` | there is no base backup for 26 hours |
| `MainBusDatabaseWALVolumeFillingUp` | a WAL volume has under 40% free |
| `MainBusBackupGatewayDown` | the gateway is down |

The object store's own metrics are not scraped. With the store down and the
gateway running, the archiving alerts fire. They read these metrics, which
you can query in Grafana's Explore or in Prometheus:

```
# Seconds since the primary archived a segment (normally under 300,
# archive_timeout), WAL waiting, the last failure against the last success:
cnpg_pg_stat_archiver_seconds_since_last_archival{namespace="mainbus-db"}
cnpg_collector_pg_wal_archive_status{namespace="mainbus-db", value="ready"}
cnpg_pg_stat_archiver_last_failed_time - cnpg_pg_stat_archiver_last_archived_time
# The newest base backup (the plugin's; cnpg_collector_last_available_backup_timestamp
# is the in-tree Barman's and stays 0):
time() - barman_cloud_cloudnative_pg_io_last_available_backup_timestamp{namespace="mainbus-db"}
```

### When the store is unreachable

WAL waits in `archive_status` on the WAL volume. Nothing is lost while the
volume has room, and the archiver catches up by itself once the store
answers.

`barman-cloud-wal-archive` has no timeout against the gateway: an attempt
can hang for about 9 minutes before it fails. Only then do `failed_count`
go up and `ContinuousArchiving` turn False. So an outage of 10 minutes fires
no alert; the archiving alerts fire for one of about 20 minutes and more,
and clear within a few minutes of the store's return.

### Remove old archives

Each cluster archives the platform database under its own server name, and
each volume's backups are kept per volume. A rebuilt environment leaves the
old ones behind, and nothing prunes them once their cluster is gone. Once
you no longer want a restore from them, delete:

- the old database archive: `kubectl -n mainbus-backup exec
  deploy/backup-gateway -- gateway purge gateway:db/platform-<old id>`, and
  its release records, `gateway:releases/platform-<old id>`;
- the old backup volumes, in Longhorn's UI or with `kubectl -n
  longhorn-system delete backupvolume <name>`.

## Restore

The full restore cycle rebuilds the cluster and puts the data back:

1. Make the backups current: `mainbus backup -e <env>`
   ([Before the cycle](#before-the-cycle)).
2. `mainbus down -e <env>`, then `mainbus up -e <env>`.
3. `mainbus restore -e <env>`.
4. Restore the operator's VPN peer, with the commands that `mainbus restore`
   prints at its end.
5. Restore the customer databases
   ([After a rebuild: the order](#after-a-rebuild-the-order)).

The backup store, the age key and the SOPS files in the environment
repository carry over, so the new gateway reads the old backups. Everything
in the cluster is lost.

`mainbus up` alone brings back an empty platform (fresh databases, empty
volumes) that already backs itself up under the new cluster's id. The
restore then replaces the platform database, Forgejo's and Vaultwarden's
data with the backups, in that order.

> **Note:** `mainbus backup` and `mainbus restore` run on libvirt and Hetzner
> Cloud. On AWS both are refused, exit 2 with nothing changed: follow the
> steps by hand below, and rehearse them on a non-production installation
> first.

### Before the cycle

Make the backups current on the cluster that still holds the data. The
volumes are backed up at 02:00 only: a cluster that was not running then
(`mainbus stop` overnight, an installation younger than a day) has no backup
of what was written since. The restore would then take an older cluster's
backup instead, because `backup-restore.py backups` lists the newest backup
of each claim from any cluster.

```sh
mainbus backup -e <env>
mainbus -n backup -e <env>    # what it would do, nothing changed
```

`mainbus backup -e <env>` does the following:

- It records the release the cluster runs in the backup store, unless it is
  there already, and labels every volume backup with it
  ([The release of the backup](#the-release-of-the-backup)).
- It snapshots, then backs up every volume of the group `backup` bound to a
  claim, labelled with its claim. It skips a volume whose claim is gone
  (Longhorn's `lastPVCRefAt` set).
- It waits up to two hours for every Backup to be `Completed` and read back
  with its claim.
- It switches the WAL and waits until it is archived. It requires a completed
  base backup of the platform database: without one the archived WAL
  restores nothing.
- It prints a table per claim, with each backup's snapshot time, and the WAL
  segment. Its last lines give the time it ended, for `--target-time`, and
  the server name of this cluster's archive, for `--from`.

It refuses when no volume of the group is bound to Forgejo's or
Vaultwarden's claim. A bound claim of the class `longhorn` whose volume is
not in the group counts as not done. It exits non zero when anything is not
done.

It does not touch customer databases: do
[Before the cycle: customer databases](#before-the-cycle-customer-databases)
by hand.

You can run it again. New names carry the UTC minute
(`before-<minute>-<volume>`, cut to 63 characters with a hash, because
Longhorn cannot delete a Snapshot with a longer name), and a name taken
already is an error. A Backup still running from an earlier run is waited
on, not made again, and its claim is not done, because its snapshot is the
earlier run's: the next run backs it up again. The `before-` snapshots stay
in the cluster; the cycle removes them with it.

This is what it runs, by hand and with shorter names:

```sh
# Every volume of the group backup: a snapshot, then a backup of it, labelled
# with its claim as Longhorn's own API and RecurringJobs label theirs. Without
# KubernetesStatus, backup-restore.py backups cannot tell whose it is once the
# cluster is gone (it names such a backup on stderr).
kubectl -n longhorn-system get volumes.longhorn.io -l recurring-job-group.longhorn.io/backup=enabled -o json \
  | python3 -c '
import json, sys
for v in json.load(sys.stdin)["items"]:
    n, ks = v["metadata"]["name"], json.dumps(v["status"]["kubernetesStatus"], separators=(",", ":"))
    print(json.dumps({"apiVersion": "longhorn.io/v1beta2", "kind": "Snapshot",
        "metadata": {"name": f"before-{n}", "namespace": "longhorn-system",
                     "labels": {"mainbus.hardstaq.com/before-cycle": "true"}},
        "spec": {"volume": n, "createSnapshot": True}}))
    print(json.dumps({"apiVersion": "longhorn.io/v1beta2", "kind": "Backup",
        "metadata": {"name": f"before-{n}", "namespace": "longhorn-system",
                     "labels": {"backup-volume": n, "backup-target": "default"}},
        "spec": {"snapshotName": f"before-{n}", "backupMode": "incremental",
                 "labels": {"longhorn.io/volume-access-mode": "rwo", "KubernetesStatus": ks}}}))' > before.jsonl
grep '"Snapshot"' before.jsonl | kubectl apply -f -
# Longhorn refuses a Backup of a snapshot it has not made yet ("snapshot <nil> is invalid"):
kubectl -n longhorn-system wait snapshots.longhorn.io -l mainbus.hardstaq.com/before-cycle=true \
    --for=jsonpath='{.status.readyToUse}'=true --timeout=5m
grep '"Backup"' before.jsonl | kubectl apply -f -
kubectl -n longhorn-system get backups.longhorn.io -o custom-columns=NAME:.metadata.name,STATE:.status.state,PROGRESS:.status.progress
kubectl -n longhorn-system get backups.longhorn.io -o json | python3 scripts/backup-restore.py backups   # every claim, created now
# The platform database: close the current WAL segment, and see it archived
PRIMARY=$(kubectl -n mainbus-db get cluster platform -o jsonpath='{.status.currentPrimary}')
kubectl -n mainbus-db exec "$PRIMARY" -c postgres -- psql -Atc 'select pg_walfile_name(pg_switch_wal())'
kubectl -n mainbus-db exec "$PRIMARY" -c postgres -- psql -Atc 'select last_archived_wal, last_archived_time from pg_stat_archiver'
```

Go on to `mainbus down` only once:

- every Backup is `Completed`, and the listing shows each claim with a
  backup made now;
- every customer CloudNativePG database has archived its current WAL segment
  too ([Before the cycle: customer databases](#before-the-cycle-customer-databases)).

A PostgreSQL that a customer runs some other way in its namespace is backed
up only as its Longhorn volume: a snapshot of the data directory and its WAL
taken together, which PostgreSQL recovers from as from a crash, with no
archive and no point in time. For a clean copy, stop that database first
(scale it to zero) where the customer agrees.

### Run mainbus restore

```sh
mainbus restore -e <env>      # or with --from platform-<old id>
mainbus restore -e <env> --target-time 2026-11-03T10:15:00Z   # the state of that time
mainbus -n restore -e <env>   # checks and prints, changes nothing
```

`mainbus restore -e <env>` runs steps 0 to 4 of
[Restore by hand](#restore-by-hand), the checks of step 5 that need no
person, and the restart of wg-portal. It first shows what it will restore,
then asks for the environment's name and a code. `mainbus -n restore -e
<env>` checks and prints, and changes nothing.

Customer databases are not part of it: they come back from their archives
afterwards ([After a rebuild: the order](#after-a-rebuild-the-order)).

| Option | What it does |
|---|---|
| `--from platform-<old id>` | The old server name to restore from. Without it, the command takes the only older archive with a base backup, and refuses when there is more than one: the newest base backup can be of an installation taken down unrestored, an empty database. `mainbus backup` prints the server name of the cluster it backed up |
| `--target-time <time>` | The state of that time instead of the newest one ([To a point in time](#to-a-point-in-time)) |
| `--backup-release vX.Y.Z` | The release that made the backups, when the store has no record of it ([The release of the backup](#the-release-of-the-backup)) |
| `--upgrade-from vX.Y.Z` | Allows backups of that older release, when the upgrade from it is a tested path |
| `--force` | Skips the preview and the question, but never on stage `prod` |
| `--prod` | Required on stage `prod`, and on any stage but `lab` and `pre` |

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | A change or a wait failed. The environment may be changed midway: run it again |
| 2 | Refused with nothing changed: a check, the lock or the Lease held elsewhere, stage `prod` without `--prod`, the name or the code not typed, or a preview that did not pass |
| 129, 130 or 143 | Ended by a signal |

`mainbus backup` uses the same exit codes.

#### What it checks first

It holds the environment's lock, and each step checks its precondition and
refuses with nothing changed:

- **The environment.** The cluster's `mainbus_environment` (in
  `flux-system/mainbus-environment`) is the environment named.
- **The preview.** What it would restore (the old server, the backup of any
  claim) is what it showed before the question.
- **Flux.** Every Flux Kustomization is Ready, `customer-backup` included,
  so the customer gateway's Secret must exist (`mainbus secrets-init`).
  `backup` missing, not Ready or suspended is refused.
- **The archive.** The gateway lists the old server name, and its base
  backup is of this release's PostgreSQL major. PostgreSQL cannot replay the
  WAL of another major.
- **The release.** The cluster can take a backup of that release
  ([The release of the backup](#the-release-of-the-backup)).
- **The fresh database.** Step 1 deletes only the empty database `mainbus
  up` made, never a live one. It refuses a `Cluster platform` more than 6
  hours old, or not on PostgreSQL's first timeline (`status.timelineID`; a
  restored or failed over database is on a later one). It also refuses when
  there is no `Cluster platform` and no record that step 1 deleted it.
- **The fresh claims.** Steps 2 and 3 replace only a claim made in the last
  6 hours. A customer claim that already exists, bound to another volume, is
  refused, never deleted.

#### To a point in time

`--target-time` takes a time in RFC 3339 with its zone, like
`2026-11-03T10:15:00Z`. The database is recovered to that time, and each
volume comes from its newest backup made before it. The files are as old as
that backup: up to a day, unless `mainbus backup` ran just before.

- The command names every claim that has no backup before that time. It does
  not restore those. For Forgejo's or Vaultwarden's claim it refuses.
- It refuses a time before the end of the oldest base backup, and one after
  the new cluster started.
- The old cluster must have written to the database after that time.
  Otherwise the recovery reaches the end of the archive first, PostgreSQL
  stops, and `Cluster platform` never becomes Ready. Start again with
  `--target-time latest` or an earlier time
  ([Run it again after a failure](#run-it-again-after-a-failure)). Without
  the option it would take the same time again.
- It waits up to 10 minutes for Longhorn to read every backup. It then warns
  about each one still not read, by name, because that one could be newer
  than the one it takes.

#### The release of the backup

An older release cannot read what a newer one has migrated. So every backup
carries the MainBus release that made it:

- The backup gateway records the release in the store when it starts, once
  per release: `releases/platform-<id>/<UTC time>-<release>.json`. `mainbus
  backup` writes the same record if it is missing.
- Each Longhorn backup has the label `mainbus.hardstaq.com/release`. Only the
  labels of the claims it restores count.

Before it changes anything, `mainbus restore` compares the release the old
cluster ran, at `--target-time` or at the end, with the release of the new
cluster:

| The backup is of | What it does |
|---|---|
| the same release | Goes on |
| an older release | Refuses. The safe way is to run `mainbus down`, bring the cluster up at the backup's release, restore there, then [upgrade](releasing.md#upgrade-an-environment). With `--upgrade-from vX.Y.Z` it goes on, and the applications migrate the data when they start. That needs a release file that records the upgrade from `vX.Y.Z` as tested; a draft release only warns |
| a newer release | Always refuses. Bring the cluster up at that release, or restore to a time before its upgrade |
| an unknown release: no record | Refuses until you say which it was |

Releases v0.2.0 and v0.2.1 wrote no record. Their backups can still be
restored: look up in the history of `environment.yml` which release the
installation ran, then pass it.

```sh
mainbus restore -e <env> --backup-release v0.2.2   # it ran this cluster's release, v0.2.2
mainbus restore -e <env> --upgrade-from v0.2.1     # it ran an older one
```

To see the records:

```sh
kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway lsf gateway:releases/platform-<old id>
```

#### Which volume backups it takes

Step 0 waits until Longhorn has read the backup store: the backup target and
every backup volume synced, the newest backup of each listed and read. A
Backup that Longhorn has not read has no state, and the listing leaves it
out, so an older one would be taken.

It leaves out:

- the Longhorn backups made since the cluster started (the creation of the
  namespace `kube-system`): those are of its own fresh, empty volumes;
- a Backup without a state that cannot change the choice, which it names. An
  example is a backup that the old cluster left in progress;
- a customer claim whose newest backup is older than the old server's oldest
  base backup, which it names: the claim or its customer was gone before the
  old cluster.

It warns when the backup of `forgejo-data` or `vaultwarden-data` is older
than the old server's newest base backup, or was made more than 2 hours
before the cluster started: the database, recovered to the end of the
archive, will be ahead of it.

#### Run it again after a failure

After a failure, run the same command again: it skips the steps done. It
keeps its record in the ConfigMap `mainbus-db/mainbus-restore`: the old
server, the target time if there is one, the uid of the fresh `Cluster
platform` it deletes and the uid of the one it applies.

- It deletes only a fresh Cluster, or the one the ConfigMap names as fresh.
- It never applies the recovery over a `Cluster platform` that exists, and
  takes only the one the ConfigMap names for the restored database.
- Without `--from`, it restores from the old server the ConfigMap names, and
  without `--target-time` to the time it names. That time counts only for
  that old server, not for another `--from`.
- A customer claim waits up to 10 minutes for its namespace and the
  namespace's quota. If they do not come, the claim is named as not restored.
- Step 1 is done once that Cluster exists and the Backup
  `platform-after-restore` exists and has not failed (a failed one is made
  again). A claim is done once it is bound to its restored volume.

To start the recovery again (from another `--from`, to another
`--target-time`, or after a recovery that never became Ready):

1. Suspend the Flux Kustomization `db`.
2. Delete `Cluster platform` and, if step 1 had finished, the Backup
   `platform-after-restore`.
3. Run `mainbus restore` again. It purges `gateway:db/platform-<NEW>` again,
   with what the restored database archived since. After a run with
   `--target-time`, `--target-time latest` asks for the newest state.

#### How it differs from the steps by hand

- It applies the Backup `platform-after-restore` before it resumes the Flux
  Kustomization `db`, so that a second run sees step 1 done.
- Before it applies the recovery it checks that `db` is still suspended and
  that there is no `Cluster platform`. Afterwards it waits until the Cluster
  is Ready on a timeline later than 1, as a database recovered from an
  archive is, and step 5 checks it again.
- When an object is suspended already by another field manager, it also
  applies `spec.suspend` server side under `mainbus-restore`, because a patch
  to the value a field has already takes no ownership of it.

### Restore by hand

Run these steps from the code checkout with the break-glass kubeconfig. Set
up the shell first:

```sh
ENV=<env>                         # the environment, named once
eval "$(bin/mainbus env $ENV)"    # KUBECONFIG, and the release's pinned tools first on PATH
gw() { kubectl -n mainbus-backup exec deploy/backup-gateway -- gateway "$@"; }
# A manager of its own, which Flux leaves alone (kubectl's own it takes over and drops)
suspend() { kubectl -n "$1" patch "$2" --type merge --field-manager=mainbus-restore -p '{"spec":{"suspend":true}}'; }
resume()  { kubectl -n "$1" patch "$2" --type merge --field-manager=mainbus-restore -p '{"spec":{"suspend":false}}'; }
T=                                # a point in time in UTC (2026-11-03T10:15:00Z); empty: the newest state
# The newest completed backup of each claim, made before T
claims() {
  kubectl -n longhorn-system get backups.longhorn.io -o json \
    | python3 scripts/backup-restore.py backups ${T:+--before "$T"}
}
```

With `T` set, the database and the volumes come back as they were at that
time: steps 1 to 4 use it. On stderr the listing names each backup that
Longhorn has not read from the store yet, and each claim with no backup before
`T`. Compare it with the table that `mainbus backup` printed, and wait until
every backup of that table is there.

The checkouts of v0.2.0 and v0.2.1 have no `--before`, and leave out a backup
not read yet without a message. There, replace the last line of `claims`:

```sh
    | jq --arg t "${T:-9999}" '.items |= map(select((.status.backupCreatedAt // "") < $t))' \
    | python3 scripts/backup-restore.py backups
```

The helpers patch under the field manager `mainbus-restore`. Flux takes over
the fields of every manager whose name starts with `kubectl` and drops what
its manifests do not set. A plain `kubectl patch` that suspends `db` lasts
only until the parent Kustomization's next reconcile, which may fall inside
step 1 and put the fresh database back.

**0. Check.** Every Flux Kustomization is Ready (`kubectl -n flux-system get
kustomizations`), the gateway runs, and the old backups are visible:

```sh
NEW=$(kubectl -n flux-system get configmap mainbus-environment -o jsonpath='{.data.backup_cluster_id}')
gw lsd gateway:db                 # platform-<old id> and platform-$NEW
gw lsl gateway:db/platform-<old id>/base | tail   # its base backups
kubectl -n longhorn-system get backupvolumes   # synced from the store within 5 minutes
```

Set `OLD=platform-<old id>`, the server name of the cluster to restore. With
more than one older name, take the one of the cluster that held the data
(the last line of `mainbus backup` names it), not the one whose base backups
are the newest: an installation taken down unrestored leaves an archive
whose newest base backup is of an empty database.

> **Warning:** Do not go on while `kubectl -n flux-system get kustomization
> backup` is not Ready or `gw lsd gateway:db` does not list the old server
> name. Flux does not order this for you: `db` does not depend on `backup`,
> so that an outage of the backup target does not hold GitOps
> ([Platform database](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/README.md)).

`db-backup` stays as it is during the restore. Its ScheduledBackup took its
immediate backup when the cluster started, which is why step 1 ends with a
one-off Backup.

**1. The platform database.** Stop Flux from putting the fresh cluster back,
remove it, and clear what it archived. The restored cluster archives under
the same name, and CloudNativePG refuses an archive that is not empty:

```sh
suspend flux-system kustomization/db
kubectl -n mainbus-db delete cluster platform --wait
kubectl -n mainbus-db wait pod,pvc -l cnpg.io/cluster=platform --for=delete --timeout=35m
kubectl -n mainbus-db delete backups.postgresql.cnpg.io --all
gw purge "gateway:db/platform-$NEW"
kubectl -n mainbus-backup rollout restart deployment backup-gateway
kubectl -n mainbus-backup rollout status deployment backup-gateway
```

The wait is for the old instances: a former primary can stay Terminating for
up to 30 minutes, and until it is gone it could still archive.

The restart covers the gateway's two replicas. `gw` purges through the
replica it runs in, and the other one can list what it saw for up to
rclone's directory cache time (5 minutes by default). CloudNativePG would
then refuse the archive (`WAL archive check failed for server platform-<new
id>: Expected empty archive`) until the listing expires.

Create the database again from the archive. Flux's field manager makes Flux,
once resumed, drop the recovery stanza again (CloudNativePG reads
`bootstrap` only once). The sizes are the environment's Flux variables
(`db_volume`, `db_memory`, ...), which the script reads from the same
ConfigMap that Flux substitutes from:

```sh
kubectl -n flux-system get configmap mainbus-environment -o json \
  | python3 scripts/backup-restore.py db --from "$OLD" --cluster-id "$NEW" --flux-values - \
      ${T:+--target-time "$T"} \
  | kubectl apply --server-side --field-manager=kustomize-controller -f -
kubectl -n mainbus-db wait cluster/platform --for=condition=Ready --timeout=30m
resume flux-system kustomization/db
```

Rehearse a recovery to a point in time on a non-production installation
first. The [release drill `pitr`](drills.md#pitr-the-platform-database-to-a-point-in-time)
recovers to a point in time into a new cluster, next to the platform
database.

Then take a base backup of the restored cluster, so its own archive is
restorable before 01:00:

```sh
kubectl apply -f - <<'EOF'
apiVersion: postgresql.cnpg.io/v1
kind: Backup
metadata:
  name: platform-after-restore
  namespace: mainbus-db
spec:
  cluster:
    name: platform
  method: plugin
  pluginConfiguration:
    name: barman-cloud.cloudnative-pg.io
EOF
```

The database roles and passwords come back with the data and match the
Secrets in Git, so every client reconnects by itself. authentik and Grafana
keep what they read from the fresh database until they restart:

- authentik caches its install_id, from which it hashes every OIDC subject.
  Workers started before the restore sign people into Vaultwarden as
  somebody new, and Vaultwarden refuses them ("existing SSO user with same
  email").
- Grafana keeps its search index, so the dashboards of the restored database
  are not found.

Restart both. The steps below restart Forgejo, Vaultwarden and wg-portal:

```sh
kubectl -n mainbus-authentik rollout restart deployment authentik-server authentik-worker
kubectl -n mainbus-monitoring rollout restart deployment grafana
kubectl -n mainbus-authentik rollout status deployment authentik-server
kubectl -n mainbus-authentik rollout status deployment authentik-worker
kubectl -n mainbus-monitoring rollout status deployment grafana
```

**The operator's VPN peer.** `mainbus up` created a peer and the server's
keys in the fresh wg-portal and wrote the client file for them. The restore
replaced wg-portal's database with the old one, whose interface keys and
peer are the old installation's. The running `wg0` keeps the fresh keys
until wg-portal restarts, so the tunnel works for a while and then stops.
`mainbus up` does not repair it by itself: it finds the operator's peer by
its name and leaves an existing client file alone. So, once step 1 is done:

```sh
kubectl -n mainbus-vpn rollout restart deployment wg-portal
kubectl -n mainbus-vpn rollout status deployment wg-portal
mainbus vpn-down -e $ENV
C=$(bin/mainbus locate $ENV --field wg_conf); mv "$C" "$C.before-restore"
mainbus up -e $ENV           # fetches the restored peer's client file
mainbus vpn-import -e $ENV && mainbus vpn-up -e $ENV
rm "$C.before-restore"     # once the tunnel works
```

The `mainbus up` takes about 3 minutes and can wait until the end of step 4.
Nothing before it needs the VPN: the restore runs on the break-glass
kubeconfig.

**2. Forgejo's data.** Stop Forgejo, find the newest backup of
`forgejo-data`, and replace the empty claim with a volume restored from it:

```sh
suspend flux-system kustomization/forgejo
suspend mainbus-forgejo helmrelease/forgejo
kubectl -n mainbus-forgejo scale deployment forgejo --replicas=0
claims
#   CLAIM                         BACKUP        CREATED  SIZE         URL
#   mainbus-forgejo/forgejo-data  backup-...    ...      10737418240  s3://longhorn@us-east-1/?backup=...&volume=...
kubectl -n mainbus-forgejo delete pvc forgejo-data --wait
python3 scripts/backup-restore.py volume --pvc mainbus-forgejo/forgejo-data \
    --url '<URL>' --size <SIZE> --replicas 2 --helm-release forgejo \
    | kubectl apply --server-side --field-manager=mainbus-restore -f -
kubectl -n longhorn-system wait volumes.longhorn.io/mainbus-forgejo-forgejo-data-restored \
    --for=jsonpath='{.status.restoreInitiated}'=true --timeout=5m
kubectl -n longhorn-system wait volumes.longhorn.io/mainbus-forgejo-forgejo-data-restored \
    --for=jsonpath='{.status.restoreRequired}'=false --timeout=30m
resume mainbus-forgejo helmrelease/forgejo
resume flux-system kustomization/forgejo
kubectl -n mainbus-forgejo scale deployment forgejo --replicas=1
kubectl -n mainbus-forgejo rollout status deployment forgejo
kubectl -n mainbus-ci rollout restart deployment runner-spawner   # a new Forgejo token
```

`--replicas` is the environment's `storage.replicas`. The new claim keeps
the chart's ownership, so the next Helm upgrade adopts it. The restored
volume is bound to its claim directly, not made by the class, so the script
labels it into the group `backup` itself.

Do not shorten these commands:

- **Server side, under the manager `mainbus-restore`.** Flux's apply takes
  over the fields of kubectl's own managers and drops what Git does not
  have. It would then try to remove `volumeName` from the claim and fail
  with `spec: Forbidden: spec is immutable`. A manager of its own keeps
  `spec.volumeName` out of Flux's hands. The chart's PVC does not set it
  either, so Helm leaves it too.
- **Two waits.** `restoreRequired` is false until Longhorn starts the
  restore, about 20 s after the apply, so waiting on it alone returns at
  once. Longhorn sets `restoreInitiated` and `restoreRequired` true together
  and never clears `restoreInitiated`, so the first wait cannot miss a fast
  restore.
- **The CI spawner.** Its token was made in the database that step 1 replaced.
  It fails with 401 until a new pod makes another.
- **The scale back.** The HelmRelease has no drift detection. Resumed with
  nothing changed in Git, Helm does not upgrade and the Deployment stays at
  zero. `replicaCount` is 1 in the chart's values, so the scale only puts
  back what Git says. Vaultwarden needs no scale: Flux applies its
  Deployment, `replicas` included.

**3. Vaultwarden's data.** The same, without Helm:

```sh
suspend flux-system kustomization/vaultwarden
kubectl -n mainbus-vaultwarden scale deployment vaultwarden --replicas=0
kubectl -n mainbus-vaultwarden delete pvc vaultwarden-data --wait
python3 scripts/backup-restore.py volume --pvc mainbus-vaultwarden/vaultwarden-data \
    --url '<URL>' --size <SIZE> --replicas 2 \
    | kubectl apply --server-side --field-manager=mainbus-restore -f -
kubectl -n longhorn-system wait volumes.longhorn.io/mainbus-vaultwarden-vaultwarden-b3d2dd61 \
    --for=jsonpath='{.status.restoreInitiated}'=true --timeout=5m
kubectl -n longhorn-system wait volumes.longhorn.io/mainbus-vaultwarden-vaultwarden-b3d2dd61 \
    --for=jsonpath='{.status.restoreRequired}'=false --timeout=30m
resume flux-system kustomization/vaultwarden
```

**4. Customer volumes** (class `longhorn`): the same per claim, once the
customer's namespace exists again and before its workload starts (scale it
to zero first).

The namespaces come back by themselves once Forgejo has its data again. They
are in `mainbus-operator/customer-objects`, which the Flux Kustomization
`customer-objects` applies within a few minutes of Forgejo answering, each
with its quota, LimitRange and `customer-admins` RoleBinding.

> **Warning:** What the customer applied through the API instead of through
> Git does not come back: Secrets, ServiceAccounts, RoleBindings of its own,
> and the customer's own Flux objects (a GitRepository, a Kustomization) that
> deploy its applications. They lived only in etcd, and the cycle rebuilds
> the cluster rather than restoring etcd. Tell the customer before a rebuild.

The customer's application stays away until the customer applies those
objects again. With new Secrets, an application whose database password is
in its own Secret no longer matches the restored database.

Restore every claim of every customer namespace, with nothing running there
yet. First check that each namespace has its quota (`kubectl get resourcequota
-A --field-selector metadata.name=customer-quota`): without it MainBus's
policy refuses the claim.

```sh
claims | grep '^c-' | while read -r claim backup created size url; do
      python3 scripts/backup-restore.py volume --pvc "$claim" --url "$url" --size "$size" --replicas 2 \
        | kubectl apply --server-side --field-manager=mainbus-restore -f -
    done
kubectl -n longhorn-system get volumes.longhorn.io -o name | grep -- '^volume.longhorn.io/c-.*-restored$' \
  | while read -r v; do
      kubectl -n longhorn-system wait "$v" --for=jsonpath='{.status.restoreInitiated}'=true --timeout=5m
      kubectl -n longhorn-system wait "$v" --for=jsonpath='{.status.restoreRequired}'=false --timeout=30m
    done
```

The restored Volume and PV are named `<namespace>-<claim>-restored`, because
both are cluster wide and customers' applications bring the same claim
names. Longhorn renames a Volume with a name longer than 40 characters and
then never finds it, so the script cuts a longer name and ends it in a hash
of namespace and claim (`mainbus-vaultwarden-vaultwarden-b3d2dd61`). The
`grep` above misses a customer claim with such a name: wait for it by its
name.

The claims take the namespace's quota like any other (`requests.storage`). A
customer's workload that later applies the same claim from its own Git
leaves `spec.volumeName` alone, because the field is `mainbus-restore`'s, as
for Forgejo above.

**5. Check.**

- Sign in through authentik with an account that existed before.
- Open a repository in Forgejo and an attachment in Vaultwarden.
- `kubectl cnpg status platform -n mainbus-db` shows archiving working under
  `platform-$NEW`.
- Read a customer volume with no workload yet from a one-off Pod in its
  namespace that mounts the claim **read-write**. The nodes run SELinux, and
  the restored files carry the categories of the old cluster's pod. The
  runtime relabels a read-write mount to the Pod's own categories; a
  read-only mount is not relabelled, and the Pod is refused every file
  (`Permission denied`). Reading changes nothing else.

`scripts/backup-restore.py` only prints manifests; it changes nothing by
itself.

### Without a cluster

The store holds only ciphertext. To read it from the workstation you need
the crypt keys and an rclone with the same configuration. The keys stay in
the shell's memory, never on disk. Run this from the code checkout, with the
store's endpoint, region and bucket from the environment's `environment.yml`
(`backup_store.endpoint`, `.region`, `.bucket`):

```sh
ENV=<env>
SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)
DATA=$(bin/mainbus locate $ENV --field data_root)
dec() { SOPS_AGE_KEY_FILE=$SECRETS/age.key $(scripts/tools-bin.sh $ENV)/sops decrypt \
        --extract "[\"stringData\"][\"$2\"]" "$DATA/clusters/$ENV/secrets/backup/$1.sops.yaml"; }
export RCLONE_CONFIG_STORE_TYPE=s3 RCLONE_CONFIG_STORE_PROVIDER=Other \
  RCLONE_CONFIG_STORE_ENDPOINT=<backup_store.endpoint> RCLONE_CONFIG_STORE_REGION=<backup_store.region> \
  RCLONE_CONFIG_STORE_ACCESS_KEY_ID="$(dec backup-store access-key-id)" \
  RCLONE_CONFIG_STORE_SECRET_ACCESS_KEY="$(dec backup-store secret-access-key)" \
  RCLONE_CONFIG_BACKUP_TYPE=crypt RCLONE_CONFIG_BACKUP_REMOTE=store:<backup_store.bucket>
export RCLONE_CONFIG_BACKUP_PASSWORD="$(dec backup-encryption password | rclone obscure -)"
export RCLONE_CONFIG_BACKUP_PASSWORD2="$(dec backup-encryption salt | rclone obscure -)"
rclone lsf backup:etcd/daily                  # etcd snapshots, decrypted names
rclone copy backup:etcd/daily/<snapshot> .    # decrypted
```

rclone is not one of the pinned workstation tools; use the release's
version (`backup.rclone.version` in the release file).

An etcd snapshot restores into RKE2 with the server token of the cluster
that took it (`$SECRETS/rke2-token`): `rke2 server --cluster-reset
--cluster-reset-restore-path=<file>` on the first server, as RKE2's
documentation describes. Use it for a cluster broken in place, and read
[the risks of an etcd restore](drills.md#risks-of-an-etcd-restore) first. The
full restore cycle rebuilds the cluster from Git instead.

## Customer data

This section covers what the platform keeps of the customer's own data
beyond the nightly volume backups, and the operator's part in restoring it.
What the customer does itself is in the customer manual,
[Your data](customer-manual.md#your-data-backups-snapshots-and-databases).

Rehearse the restores of this section on a non-production installation
before a customer depends on them.

### The customer backup gateway

Customer databases archive through a second rclone gateway,
`customer-backup-gateway` in `mainbus-backup` (Flux Kustomization
`customer-backup`, `platform/backup/customer/`). It has the platform
gateway's image and crypt keys, and a key of its own.

It serves only `customer/` of the bucket, as
`customer/<namespace>/<server name>/` (`wals/`, `base/`), with encrypted
names in the store. A customer database's archive is encrypted like the
platform's, and its key reaches nothing of the platform's. Customer pods
reach it through the boundary's exception `customer-backup-gateway` (port
`s3`); the platform gateway stays closed to them.

Two limits apply:

- The gateway's process holds the store's key for the whole bucket and the
  crypt keys, although it serves only `customer/`.
- Customer archives share the bucket's space with the platform's backups.

Its key is the Secret `mainbus-backup/customer-backup-gateway`
(`access-key-id`, `secret-access-key`), which `mainbus secrets-init`
generates into
`clusters/<env>/secrets/backup/customer-backup-gateway.sops.yaml` and
`backup-secrets` applies with the others.

If that file is missing, the gateway's pods wait for the Secret,
`customer-backup` is not Ready, and `mainbus smoke` and `mainbus start`
report it. `MainBusCustomerBackupGatewayDown` fires, and
`MainBusFluxNotReady` after 20 minutes. No other component waits for it. Run
`mainbus secrets-init -e <env>` (it writes only the missing files), commit
and push the file.

Read what it holds through the platform gateway, whose root includes
`customer/`, with `gw` of [Restore by hand](#restore-by-hand):

```sh
kubectl -n mainbus-backup get deploy customer-backup-gateway
gw lsd gateway:customer                    # one directory per customer namespace with a database
gw lsd gateway:customer/c-shop             # its server names
gw lsl gateway:customer/c-shop/shop-db/base | tail
kubectl get clusters.postgresql.cnpg.io,objectstores.barmancloud.cnpg.io -A | grep '^c-'
kubectl get volumesnapshots -A
```

### Handing the key over

There is one key per installation. Give it once to a customer administrator,
as an item in the installation's password manager shared with the customer's
administrators, never in a ticket or a mail. Read the two values with `dec`
of [Without a cluster](#without-a-cluster) straight into the item (through
the clipboard, never into a file):

```sh
dec customer-backup-gateway access-key-id | wl-copy      # the item's ACCESS_KEY_ID (or xclip -selection clipboard, pbcopy)
dec customer-backup-gateway secret-access-key | wl-copy  # the item's ACCESS_SECRET_KEY
```

The customer keeps them in its own repository as the Secret `db-backup`,
SOPS-encrypted, in every namespace with a database.

> **Warning:** Tell the customer what the key reaches: whoever reads
> `db-backup` in one namespace reads, overwrites and deletes the database
> archives of every customer namespace, a contractor's or one no developer
> may enter included.

When a customer asks the operator to apply it instead, do it one namespace
at a time, with the values never on a command line or on disk:

```sh
kubectl -n c-shop create secret generic db-backup \
  --from-file=ACCESS_KEY_ID=<(printf '%s' "$(dec customer-backup-gateway access-key-id)") \
  --from-file=ACCESS_SECRET_KEY=<(printf '%s' "$(dec customer-backup-gateway secret-access-key)")
```

That copy lives in etcd only: apply it again after a rebuild.

To rotate the key, put a new value in the SOPS file (`mainbus secret-edit`),
restart the gateway, and have the customer update every `db-backup`. Until
then its databases stop archiving.

### Restore requests

#### A database to a point in time

The customer can do it alone, with the recovery Cluster of the customer
manual. On request, apply the same Cluster in the customer's namespace, with
the customer's time and a new `serverName` (`shop-db-pitr` here), so it never
writes into the source's archive:

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata: {name: shop-db-pitr, namespace: c-shop}
spec:
  instances: 1
  enablePDB: false
  storage: {size: 4Gi, storageClass: longhorn-nobackup}
  bootstrap:
    recovery:
      source: shop-db
      recoveryTarget: {targetTime: "2026-12-09T10:15:00Z"}
  externalClusters:
    - name: shop-db
      plugin:
        name: barman-cloud.cloudnative-pg.io
        parameters: {barmanObjectName: db-backup, serverName: shop-db}
  plugins:
    - name: barman-cloud.cloudnative-pg.io
      isWALArchiver: true
      parameters: {barmanObjectName: db-backup, serverName: shop-db-pitr}
```

Set `imageName` in the recovery Cluster to an image of the source's major
version. Without it the Cluster gets the platform's default, 19 from MainBus
0.2.1 on, and an archive written by PostgreSQL 18 does not start on 19.

It reads the customer's ObjectStore `db-backup` and Secret `db-backup` in
that namespace, and counts in its quota. Tell the customer its name; the
customer deletes it when done.

#### A nightly volume backup

Expose the backup as a VolumeSnapshot in the customer's namespace. The
customer restores it into a new claim with a `dataSource`, as the customer
manual shows.

1. Find the backup, by claim and day. The command lists every completed
   backup, oldest first per claim (`backup-restore.py backups` shows only the
   newest of each claim). A backup without the claim's label (`-`) is found
   by its Longhorn volume, the claim's `spec.volumeName` while the claim
   exists (`kubectl -n c-shop get pvc data -o
   jsonpath='{.spec.volumeName}'`):

   ```sh
   kubectl -n longhorn-system get backups.longhorn.io -o json | python3 -c '
   import json, sys
   for b in json.load(sys.stdin)["items"]:
       st = b.get("status") or {}
       if st.get("state") != "Completed":
           continue
       k = json.loads((st.get("labels") or {}).get("KubernetesStatus") or "{}")
       claim = "%s/%s" % (k["namespace"], k["pvcName"]) if k.get("pvcName") and k.get("namespace") else "-"
       print(claim, st.get("backupCreatedAt", ""), st.get("volumeName", ""), b["metadata"]["name"])' \
     | sort | grep -e '^c-shop/data ' -e ' <longhorn volume> '
   #   c-shop/data  2026-12-06T02:00:12Z  <longhorn volume>  <backup name>
   #   c-shop/data  2026-12-07T02:00:09Z  <longhorn volume>  <backup name>
   ```

2. Bind a content to a snapshot of the customer's namespace. The handle is
   `bak://<longhorn volume>/<backup name>`, the format of Longhorn's CSI
   driver:

   ```yaml
   apiVersion: snapshot.storage.k8s.io/v1
   kind: VolumeSnapshotContent
   metadata: {name: c-shop-data-20261208}
   spec:
     deletionPolicy: Retain
     driver: driver.longhorn.io
     volumeSnapshotClassName: longhorn-offsite
     source: {snapshotHandle: "bak://<longhorn volume>/<backup name>"}
     volumeSnapshotRef: {namespace: c-shop, name: data-nightly-20261208}
   ---
   apiVersion: snapshot.storage.k8s.io/v1
   kind: VolumeSnapshot
   metadata: {name: data-nightly-20261208, namespace: c-shop}
   spec:
     volumeSnapshotClassName: longhorn-offsite
     source: {volumeSnapshotContentName: c-shop-data-20261208}
   ```

3. Check that the VolumeSnapshot is `readyToUse`, and tell the customer its
   name.
4. Once the customer has restored, delete the content (`kubectl delete
   volumesnapshotcontent c-shop-data-20261208`).

With `deletionPolicy: Retain`, the customer deleting its VolumeSnapshot never
deletes the nightly backup. The backup stays, and the RecurringJobs'
retention prunes it as before.

The same steps expose a customer's own snapshot backup after a rebuild, when
its VolumeSnapshot object is gone.

### Before the cycle: customer databases

After a rebuild a customer database comes back from its archive alone: a
volume on `longhorn-nobackup`, which the customer manual recommends for
databases, is in no backup. `mainbus down` does not stop PostgreSQL cleanly,
so the segment it is writing is never archived: up to 5 minutes of commits
(`archive_timeout`), more if archiving lags.

Together with [Before the cycle](#before-the-cycle), on the cluster that
still holds the data, close the current segment of every customer database
and see it archived:

```sh
kubectl get clusters.postgresql.cnpg.io -A --no-headers \
    -o custom-columns=NS:.metadata.namespace,PRIMARY:.status.currentPrimary | grep '^c-' > customer-db.txt
while read -r NS PRIMARY; do     # close the segment
  echo "$NS/$PRIMARY $(kubectl -n "$NS" exec "$PRIMARY" -c postgres -- psql -Atc 'select pg_walfile_name(pg_switch_wal())' </dev/null)"
done < customer-db.txt
while read -r NS PRIMARY; do     # a minute later: the last archived segment, and the last failure
  echo "$NS/$PRIMARY $(kubectl -n "$NS" exec "$PRIMARY" -c postgres -- psql -Atc 'select last_archived_wal, last_archived_time, last_failed_wal, last_failed_time from pg_stat_archiver' </dev/null)"
done < customer-db.txt
```

Go on to `mainbus down` only once each database's `last_archived_wal` is the
segment its switch printed, or a later one. A database that does not get
there (`MainBusCustomerDatabaseArchiveFailing`, a failure newer than the last
success) loses what it has not archived: fix it first, or tell the customer
before the cycle.

### After a rebuild: the order

Do the full [restore](#restore) cycle first (steps 0 to 4: the platform, then
the customer namespaces and volumes), with the customer databases' segments
closed before `mainbus down`. Then, per customer namespace, before the
customer applies its bootstrap kit again:

1. **Databases first.** The customer changes each Cluster in its Git before
   the kit goes back: `bootstrap.recovery` from an `externalClusters` entry
   naming the old server (`serverName: shop-db`), and a new server name in
   its own plugin parameters (`serverName: shop-db-2`), as in
   [A database to a point in time](#a-database-to-a-point-in-time). It keeps
   the Cluster's name, so the application still connects to `shop-db-rw`, and
   sets `imageName` to the major version that wrote the archive.
   `db-backup` must be back with the kit (in the customer's Git), or applied
   by the operator first ([Handing the key over](#handing-the-key-over)).
2. **Then the kit.** The customer applies its bootstrap kit (the Secret
   `sops-age`, the Git credentials, the GitRepository and the
   Kustomization). Its Flux brings back the rest.
3. **Check.** Each customer Cluster is ready and archives under its new name
   (`kubectl -n c-shop get cluster`, the dashboard "Customer backups"), and
   its first base backup is completed.
4. **Snapshots.** The customer's VolumeSnapshot objects are gone. Their
   backups are still in the store with the nightly ones, and
   [the same request](#a-nightly-volume-backup) exposes any of them.

> **Warning:** A Cluster that comes back from the customer's Git with
> `initdb` and its old server name starts empty, finds a non-empty archive
> and does not archive. `MainBusCustomerDatabaseArchiveFailing` fires.

Nothing prunes the old server's archive (`customer/c-shop/shop-db/`) once no
Cluster writes it. Delete it with the customer's agreement once the new one
has a base backup: `gw purge gateway:customer/c-shop/shop-db`, then restart
both gateways as in step 1 of [Restore by hand](#restore-by-hand). Do the
same for a deleted customer namespace's archives.
