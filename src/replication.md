# Replication

How many copies of each component an installation runs, what happens when one of them or a whole server fails, and what capacity the copies need.

## High availability and self-healing {#high-availability-and-self-healing}

Two words describe how a component survives a failure ([Naming](naming.md)):

| Word | Meaning | Components |
|---|---|---|
| **High availability (HA)** | Several pods: one can fail while the others keep serving | Identity (authentik), the platform database (three instances), the Cluster UI (Headlamp), the MainBus UI, dashboards and metrics (Grafana, Prometheus, Alertmanager), the Mail Relay, the backup gateway, the ingress (Traefik), cluster DNS and the VPN resolver |
| **Self-healing** | One pod: after a failure it is restarted or moved to another node without anyone acting, with a short interruption | Git hosting, CI and the registry (Forgejo), the password manager (Vaultwarden), the VPN (wg-portal), logs (Loki) |

A self-healing component is not highly available: it is unavailable while its pod restarts or moves.

### The platform database {#the-platform-database}

The platform database runs three PostgreSQL instances, one per node, with automatic failover.

- **Replication is asynchronous.** A failover can lose the last transactions the primary had acknowledged.
- **Failover time.** When the primary's node fails, expect about two minutes until a new primary accepts writes ([Platform database](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/db/README.md), "Node loss and failover").
- **Storage.** Longhorn keeps `storage.replicas` copies of each instance's volumes. With three replicas that is nine copies of the data, so plan disk space for them.

### When a server fails {#when-a-server-dies}

1. **The cluster keeps running.** Two of three servers keep etcd's quorum, and PostgreSQL fails over to another instance.
2. **Pods leave the lost node after 60 seconds**, not after Kubernetes' default of 300 (`rke2_server_pod_eviction_seconds`). The CloudNativePG operator and its backup plugin leave it 10 seconds after it is NotReady, so a database failover does not wait for them.
3. **Self-healing components start on another node**, with a short interruption. Their volumes need a Longhorn copy there, which `storage.replicas` of 2 or more provides.
4. **You replace the node** with `mainbus rebuild --node <node>`, which works when the node is unreachable ([Rebuild a node](maintenance.md#rebuild-a-node)). The command is not available on AWS.

> **Warning:** With `storage.replicas: 1`, the value for AWS, a component whose volume is on the lost node waits until that node returns. If the instance has to be replaced, restore its volumes from the off-site backup ([Backups and restore](backups.md#restore)).

If two of the three servers are lost, etcd has no quorum and the Kubernetes API is unavailable until one of them is back.

## Tools

| Component | Replicas | Storage | How it runs |
|---|---|---|---|
| authentik server | 2 | None (the platform database) | Stateless: sessions, cache and tasks are in PostgreSQL |
| authentik worker | 2 | None (the platform database) | Stateless, as the server |
| Forgejo | 1 | `forgejo-data`, ReadWriteOnce | Repositories, LFS objects, packages and the queue are on one volume ([below](#components-with-one-replica)) |
| Vaultwarden | 1 | `vaultwarden-data`, ReadWriteOnce; the vault is in the platform database | Live sync is held in the process's memory ([below](#components-with-one-replica)) |
| wg-portal | 1 | None (the platform database) | The WireGuard interface lives in the pod ([below](#components-with-one-replica)) |
| Headlamp | 2 | None | A sticky cookie keeps a browser on one replica, which holds in its memory what renews the session. When that pod restarts, people may have to sign in again within the hour |
| MainBus UI | 2 | None | Signed cookies: any replica serves any request |
| Grafana | 2 | None (the platform database) | Sessions are in the shared database; the replicas' alerting instances find each other through `grafana-headless` |

## Shared services

| Component | Replicas | Storage | How it runs |
|---|---|---|---|
| Platform database (PostgreSQL) | 3 | Data and WAL volumes per instance | Required anti-affinity; a planned drain switches the primary over first, and the tools reconnect to the new one |
| Traefik | One per node | None | DaemonSet |
| kube-vip | One per server | None | Static pod; leader election for the API address and the LoadBalancer addresses |
| CoreDNS | 2 | None | The chart's autoscaler keeps two replicas while more than one node is schedulable |
| VPN resolver | 2 | None | Any replica answers |
| Mail Relay (Postfix) | 2 | A 1 GiB queue volume per pod | Senders reach any pod. Mail queued on a pod whose node is down waits for that pod |
| Backup gateway (rclone) | 2 | None | `sessionAffinity: ClientIP`: the parts of a multipart upload must reach the same replica |
| Customer backup gateway (rclone) | 2 | None | As the backup gateway, for the archives of customer databases |
| Prometheus | 2 | A `metrics.volume_gib` volume per replica | Alloy writes to each replica, and each holds its own data. A replica has a gap for the time it was down beyond what Alloy buffers |
| Alertmanager | 2 | A 1 GiB volume per replica | The replicas form a gossip cluster on port 9094; Prometheus sends to both |
| Loki | 1 | A volume for the WAL and caches; chunks and index are in the object store | Logs cannot be queried while its pod restarts |
| Alloy | One per node | None | DaemonSet |
| kube-state-metrics | 1 | None | A second replica would double every series. An outage is a gap in object metrics |

## Operators and controllers

None of these serves users. While one is down, reconciliation pauses. A second replica of a controller with leader election is a standby.

| Component | Replicas | Notes |
|---|---|---|
| cert-manager controller | 2 | Leader election |
| cert-manager cainjector | 2 | Leader election |
| cert-manager webhook | 3 | While it is down, writes to cert-manager resources fail, Flux applies included |
| CloudNativePG operator | 1 | Moves off a lost node after 10 seconds |
| Barman Cloud plugin | 1 | Only the leader serves, so a second pod behind the same Service would refuse requests. Moves off a lost node after 10 seconds |
| Flux controllers and the Flux Operator | 1 each | Leader election |
| prometheus-operator | 1 | An outage pauses the reconciliation of Prometheus and Alertmanager |
| Longhorn | Manager: one per node; global manager: 2; CSI sidecars: 3 each; UI: 2; driver deployer: 1 | The global manager has a leader and a standby; without it nothing deletes the pods of a lost node. The global manager, the CSI sidecars and the instance managers have PodDisruptionBudgets |
| metrics-server, snapshot-controller, CoreDNS autoscaler | 1 each | RKE2's add-ons |
| Canal, Multus | One per node | DaemonSets |
| KubeVirt: virt-api, virt-controller, virt-exportproxy | `virtualization.infra_replicas`, 2 by default | Only with [the VM component](environments.md#the-vm-component) |
| KubeVirt: virt-operator | 2 | Only with the VM component |
| CDI: apiserver, deployment, operator, uploadproxy | 1 each | Only with the VM component |
| VPN leavers | CronJob | Hourly; the next run covers a missed one |

## Components with one replica

Each of these is self-healing. `mainbus maintain` and `mainbus rebuild` move them, one at a time, before they drain a node, so planned work costs only their restart ([Single replicas move before the drain](maintenance.md#single-replicas-move-before-the-drain)).

- **Forgejo.** Several replicas need a shared filesystem for the repositories and an external cache and queue ([helm-gitea, HA setup](https://gitea.com/gitea/helm-gitea/src/branch/main/docs/ha-setup.md)). A ReadWriteMany volume on Longhorn is served by one NFS pod ([Longhorn, RWX volumes](https://longhorn.io/docs/1.13.1/nodes-and-volumes/volumes/rwx-volumes/)), so the single point of failure would only move.
- **Vaultwarden.** Notifications between a person's devices go through the memory of one process. With two replicas, a change saved through one would not reach a client connected to the other until that client syncs.
- **wg-portal.** One pod holds the WireGuard interface, its server key and its endpoint, and wg-portal has no mode for several instances.
- **Loki.** It runs as a single instance, with its data in the object store.

## How the replicas are spread {#how-the-replicas-are-spread}

The components in this table have a PodDisruptionBudget, and their replicas run on different nodes.

| Component | Replicas | PodDisruptionBudget | Spreading |
|---|---|---|---|
| authentik server | 2 | Chart `server.pdb`, `minAvailable: 1` | Topology spread |
| authentik worker | 2 | Chart `worker.pdb` | Topology spread |
| MainBus UI | 2 | `platform/mainbus-ui/pdb.yaml` | Topology spread |
| Headlamp | 2 | Chart `podDisruptionBudget` | Topology spread; Traefik's sticky cookie `headlamp_affinity` on the Service |
| Grafana | 2 | Chart `podDisruptionBudget` | Topology spread |
| cert-manager controller, cainjector | 2 each | Chart | Topology spread |
| cert-manager webhook | 3 | Chart | Topology spread |
| Prometheus | 2 | Chart | `podAntiAffinity: hard` |
| Alertmanager | 2 | Chart `alertmanager.podDisruptionBudget` | `podAntiAffinity: hard` |
| Longhorn global manager | 2 | Chart `longhornGlobalManager.podDisruptionBudget`, `minAvailable: 1` | Topology spread |
| Mail Relay | 2 | `platform/mail-relay/pdb.yaml` | Required anti-affinity |
| Backup gateways | 2 each | `platform/backup` | Topology spread by hostname; `sessionAffinity: ClientIP` |
| VPN resolver | 2 | `platform/vpn-dns/pdb.yaml` | Topology spread |
| CoreDNS | 2 | `podDisruptionBudget` in `platform/traefik/coredns-helmchartconfig.yaml` | The chart's required anti-affinity |

The topology spread has the same settings everywhere:

- `maxSkew: 1` by `kubernetes.io/hostname`, with `whenUnsatisfiable: DoNotSchedule`.
- `matchLabelKeys: [pod-template-hash]`: only pods of the same revision count, so a rolling update does not wait for a free node.
- `nodeTaintsPolicy: Honor`: a cordoned or failed node does not count, so the spread is computed over the nodes that can take a pod.

The StatefulSets (Prometheus, Alertmanager, Mail Relay) use required anti-affinity and update one pod at a time.

## Capacity with one node down {#capacity-with-one-node-down}

Size the nodes so that two of three hold the requests of the whole installation. Otherwise some pods stay Pending while a node is drained or lost.

1. Read what each workload requests in [Sizing](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/sizing.md). An environment changes these values in its [`sizing` section](environments.md#the-sizing-section).
2. Compare the total with the Allocatable of two nodes: their capacity less what [the `kubelet` section](environments.md#the-kubelet-section) reserves. The section has the figures for two node sizes.
3. Run `mainbus sizing` for a recommendation from the number of people and the load you expect.

Each extra replica adds its workload's requests once more, and a stateful one also adds a volume, which takes its size times `storage.replicas` on the nodes' disks.
