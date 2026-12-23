# Node firewall

Every node runs a host firewall that decides who reaches the node's own
ports: SSH, etcd, the API, the kubelet.

It is nftables with its own table, `inet mainbus`, and one chain on `input`
with policy drop. It does not filter traffic to pods, hostPorts, NodePorts or
LoadBalancer addresses: kube-proxy and Calico DNAT those in prerouting and
the kernel forwards them, so they never reach this chain. Canal's
NetworkPolicy decides that traffic.

| | |
|---|---|
| Role | `ansible/roles/node_firewall` |
| Runs in | `mainbus up` (`25-firewall.yml`, after the nodes are prepared, before RKE2) and `mainbus maintain` (its first play), one node at a time |
| Ruleset on the node | `/etc/mainbus/firewall.nft` (what boots), `/etc/mainbus/firewall.nft.new` (the last one rendered) |
| Loaded at boot by | `mainbus-firewall.service`, before the network and before `rke2-server.service` |
| RKE2 | Does not start without the table (drop-in `rke2-server.service.d/50-mainbus-firewall.conf`) |
| Setting | `firewall` in `environment.yml` ([Environments](environments.md#the-firewall-section)) |

## Why a table of its own

The table is created, replaced and deleted in one transaction, and never
touches another table. The alternatives would interfere with the cluster:

- **firewalld** owns the whole ruleset. A reload flushes what kube-proxy and
  Calico wrote unless both are told to cooperate.
- **SUSE's `nftables.service`** runs `flush ruleset` on start, reload and
  stop, which would remove kube-proxy's and Calico's rules from a running
  node.
- **The `forward` hook** would fight kube-proxy over Service traffic and
  repeat what Canal's NetworkPolicy decides for pods.

Limits:

- A new node's first boot is open until the first apply. Only `sshd`, with
  keys only, listens then.
- Traefik's hostPorts 80 and 443 stay open on every node address.
- On a provider with public node addresses, use the provider's firewall as
  well. MainBus configures it on Hetzner Cloud and AWS.
- A changed operator address locks SSH and the API out
  ([Locked out](#locked-out)).

## What is open, to whom

The sources:

- **nodes:** every node's inventory address (RKE2's `node-ip`) and
  `firewall.node_networks`.
- **pods:** the cluster's pod network (`network.pod_cidr`, by default RKE2's
  10.42.0.0/16). Here that means pods on the same node, because pods on
  other nodes arrive masqueraded as their node.
- **operators:** `firewall.operator_sources`.

| Port | Listener | Open to | Why |
|---|---|---|---|
| 22/tcp | sshd | operators | Ansible, break-glass |
| 6443/tcp | kube-apiserver | operators, nodes, pods | kubectl and Ansible (the API VIP is a local address of its holder, so the same rule covers it); the other servers; pods through the `kubernetes` Service |
| 9345/tcp | RKE2 supervisor | nodes | joining, certificates, the servers among themselves |
| 2379/tcp | etcd client | nodes | used when a server joins (RKE2's documented ports) |
| 2380/tcp | etcd peers | nodes | etcd |
| 2381/tcp | etcd metrics | nodes | Alloy scrapes it (`etcd-expose-metrics`) |
| 10249/tcp | kube-proxy metrics | nodes | Alloy |
| 10250/tcp | kubelet | nodes, pods | the API server (logs, exec), Alloy, metrics-server |
| 10257/tcp, 10259/tcp | controller manager, scheduler | nodes | Alloy (their metrics) |
| 12345/tcp | Alloy | nodes | Alloy's clustering between its instances |
| 8472/udp | flannel VXLAN | nodes | pod traffic between nodes (Canal). When [pod traffic is encrypted](#pod-traffic-encryption), 51820/udp (flannel WireGuard) instead |
| 2112/tcp | kube-vip metrics | nobody | nothing scrapes them |
| 8081/tcp | flannel health | nobody | the kubelet probes it over loopback |
| 9091/tcp | Felix metrics | nobody | nothing scrapes them |
| 127.0.0.1 only | containerd, kubelet health, kube-proxy health, cloud controller, etcd's local ports, Calico health | loopback | not reachable from outside anyway |

On Hetzner Cloud and AWS the operators reach the API through the provider's
load balancer, so 6443 on a node is open to the load balancer, the nodes and
the pods. There the nodes also accept VRRP (IP protocol 112) from each other,
which keepalived uses for the VPN address.

Always accepted: loopback (the node's own traffic to its own addresses),
established and related connections, ICMP errors and ping (rate limited),
ICMPv6 neighbour discovery and errors, DHCP replies. Everything else is
dropped; a sample is logged: `journalctl -k | grep mainbus-firewall`.

On a node, `nft list table inet mainbus` shows the rules with their reason as
a comment. The counter of the last rule shows how much was dropped.

### No NodePorts

A LoadBalancer Service would also listen on a NodePort on every node address,
which this firewall cannot close because the traffic is forwarded. Every
platform LoadBalancer Service (Traefik, wg-portal's UDP) therefore sets
`allocateLoadBalancerNodePorts: false`, and `mainbus test` fails one that
does not. kube-vip and kube-proxy need only the LoadBalancer address.

A Service keeps the NodePorts it had before the setting was `false`, until
they are removed from it. List the LoadBalancer Services first:

```sh
kubectl get svc -A -o json | jq -r '.items[] | select(.spec.type=="LoadBalancer")
  | "\(.metadata.namespace)/\(.metadata.name) \(.spec.allocateLoadBalancerNodePorts) \([.spec.ports[].nodePort])"'
# for each Service that shows false and still has node ports, one JSON patch
# per port (index i):
kubectl -n <ns> patch svc <name> --type=json -p '[{"op":"remove","path":"/spec/ports/0/nodePort"}]'
```

Neither Flux nor Helm puts them back: no manifest names a `nodePort`.

## Adding a port

1. Find who needs it and from where (another node, a pod on the same node,
   the operator). A port on a pod address needs nothing here.
2. Add it to `node_firewall_rules` in `ansible/roles/node_firewall/defaults/main.yml`,
   with the reason. It then applies to every installation.
3. Add it to `FW_LISTENING` in `tests/render/validate.py` with the same
   sources; `mainbus test` fails until both agree, and fails for a listening
   port that has no line at all.
4. `mainbus up` (or `mainbus maintain`) applies it, one node at a time.

A new ServiceMonitor for a host-network component also needs a line, and so
does a LoadBalancer or NodePort Service backed by a host-network pod.

## How a change is applied

On every run the role renders the ruleset to `firewall.nft.new` and checks it
with the node's own `nft -c`. If it differs from `firewall.nft`, or the table
is not loaded, the role:

1. arms a rollback: a transient timer `mainbus-firewall-rollback`, which
   removes the table 120 seconds later (`systemctl list-timers` shows it);
2. loads the new ruleset;
3. confirms it from outside: a new SSH connection, the API from the
   workstation on the node's address and the VIP (where it answered
   before), and on a running server every other node reaching 2380, 6443,
   9345 and 10250 here and VXLAN to every other node;
4. stops the timer and checks the table is still there;
5. only then copies it to `firewall.nft`, and restarts the unit to prove
   it loads the way it will at boot.

A failed check removes the table at once and stops the run; the node keeps
its previous `firewall.nft` for the next boot. A run that finds nothing
changed loads nothing.

## Locked out

Find your case. On Hetzner Cloud read
[Locked out on Hetzner Cloud](#locked-out-on-hetzner-cloud) as well.

### A run lost the node

Wait two minutes. The rollback timer removes the table 120 seconds after it
was loaded, and SSH and the API come back with no firewall on that node. Fix
the cause (usually `firewall.operator_sources`) and run `mainbus up` again.

### Your address changed

The old rules are confirmed and persistent, so nothing rolls back. In the
local environment this does not happen: the operator's source is the libvirt
gateway.

1. Reach the node from an address that is still allowed (another allowlisted
   machine). As root:

   ```
   nft delete table inet mainbus
   ```

   The node is open until the next boot or `mainbus up`.
2. Put the new address in `firewall.operator_sources` and run `mainbus up`,
   which writes the corrected ruleset everywhere.

Without an allowed address, use the provider's rescue system. The provider's
console does not help, because nodes have no root password and so no console
login.

1. Boot the rescue system, mount the node's current root snapshot and remove
   `/etc/mainbus/firewall.nft` there.
2. Boot the node. The unit skips (its `ConditionPathExists`), SSH is open,
   and RKE2 stays down.
3. Run `mainbus up`, which writes the file again.

### A node boots without the table

The file fails to load, for example after an nft update, or another program
flushed the ruleset after the unit.

RKE2 first tries to load the table itself (`journalctl -u rke2-server | grep
mainbus-firewall` says when it had to). If that fails too, RKE2 does not
start on that node, and `systemctl status rke2-server` shows the failed
`ExecStartPre`. SSH stays reachable from the operator if the old table
loaded, or from everywhere if none did.

`systemctl status mainbus-firewall` says why. `mainbus up` rewrites the file.

### Locked out on Hetzner Cloud

Two layers stand between the operator and a node's SSH:

| Layer | Written by | Needs SSH |
|---|---|---|
| Hetzner's Cloud Firewall `mainbus-<env>-nodes` (tcp 22 from `firewall.operator_sources` only) | `mainbus reserve`, over Hetzner's API with the cluster project's Write token ([mainbus reserve](hcloud.md#mainbus-reserve)) | No |
| The host firewall | `mainbus up` | Yes, through the Cloud Firewall |

So a changed `firewall.operator_sources` goes out in this order. `mainbus up`
alone is dropped by the Cloud Firewall:

```
mainbus reserve -e <env>   # the Cloud Firewall admits the new sources
mainbus up -e <env>        # then the host firewall on every node
```

**A run lost the node.** Wait two minutes, as above. The rollback removes the
host table, but the Cloud Firewall still has the sources of the last `mainbus
reserve`. Fix `firewall.operator_sources`, then run both commands.

**Your address changed.**

1. Put the new address in `firewall.operator_sources`, and keep there the
   address of any allowed machine you will reach the nodes from: the Cloud
   Firewall drops every source it does not list. Run `mainbus reserve
   -e <env>`.
2. From an address both layers allow, run `nft delete table inet mainbus` on
   each node, then `mainbus up -e <env>`.

**No address is allowed by both layers.** Use Hetzner's rescue system on
every node, one at a time, because `mainbus up` needs SSH to all of them:

1. Run `mainbus reserve -e <env>` first: the Cloud Firewall also filters the
   rescue system.
2. In the Hetzner console, on the server's Rescue tab, enable the rescue
   system with the project's SSH key `mainbus-<env>` (the environment's own,
   which `mainbus up` uses) and power cycle. Hetzner disables it again after
   that one boot.
3. Mount the node's current root snapshot, remove `/etc/mainbus/firewall.nft`
   and reboot. The node boots its own system with SSH open and RKE2 down.
4. After the last node, run `mainbus up -e <env>`, which writes the files
   again.

> **Warning:** The cluster stops once a second server is done, until `mainbus
> up` has run.

While `firewall.operator_sources` is open (`[0.0.0.0/0]`, the default on
[Hetzner Cloud](hcloud.md)), both layers admit every source and a changed
address does not lock you out.

## Compatibility with older nft versions {#old-nft-readers}

Other programs on the node read the whole ruleset, this table included, with
an nft of their own. Calico's Felix in calico-node does it on every
transaction. nft 1.1.0 and 1.1.1 crash on a set that nft 1.1.2 or later wrote
with `type ipv4_addr`.

So declare the sets with `typeof ip saddr` (`ip6 saddr`), which every nft
since 0.9.4 reads. `mainbus test` fails a set declared with `type`.

The symptom of the crash is a calico-node that is never Ready, with Felix
logging `Failed to run nft transaction error=signal: segmentation fault` for
`table=calico-arp`. To check a node, list the table with the nft inside
calico-node:

```
kubectl -n kube-system exec ds/rke2-canal -c calico-node -- nft list table inet mainbus
```

Exit status 139 is this crash.

## Turning it off

Set `firewall.enabled: false` in `environment.yml` and run `mainbus up`. The
role removes the RKE2 drop-in, the unit, the files and the table. Do this
only where the provider's firewall covers the nodes instead.

## Pod traffic encryption

`network.encrypt_pod_traffic: true` in `environment.yml` makes flannel,
Canal's pod network, carry pod traffic between nodes over WireGuard instead
of plain VXLAN. Everything between pods on different nodes is then encrypted:
Longhorn's replication, the hop to the backup gateway, Prometheus's and
Loki's traffic. Traffic between pods on one node never leaves it.

The database's streaming replication is TLS either way
([CloudNativePG's documentation](https://github.com/cloudnative-pg/cloudnative-pg/blob/main/docs/src/replication.md)).

| Provider | Setting |
|---|---|
| Local (libvirt) | Off by default |
| Hetzner Cloud | Must be `true`: the private Network between the servers is not encrypted |
| AWS | May be `false` on the instance families whose traffic the hardware encrypts, otherwise must be `true` |

`mainbus up` refuses a wrong value.

> **Warning:** Set it before the cluster's first start. Changing it on a
> running cluster is an outage: while the new backend rolls out node by node,
> pods on nodes with different backends cannot reach each other, and the
> firewall has already closed the old port.

The preflight reads the backend of the running cluster (the ConfigMap
`rke2-canal-config`) and refuses a run that would change it. For a planned
outage, run `bin/mainbus up <env> -e preflight_pod_network_change=true`, or
build a new environment and restore into it.

### What it changes

- **Canal's values.** The `rke2_server` role writes them to
  `/var/lib/rancher/rke2/server/manifests/mainbus-canal-config.yaml` before
  RKE2's first start, because the CNI is up before Flux. They set
  `flannel.backend: wireguard` on port 51820/udp
  (`mainbus_flannel_wireguard_port`) and `calico.vethuMTU: 1420`
  (`mainbus_pod_mtu`), from which the pods take their MTU. If you turn the
  option off again, the file stays and says vxlan.
- **The firewall** opens 51820/udp from the nodes and closes 8472/udp.
- **The MTU.** Pods get 1420 instead of 1450, which leaves room for
  wg-portal's 1280 (1420 - 80 = 1340). A provider network below 1500 lowers
  `mainbus_pod_mtu` by as much (`mainbus_node_network_mtu`). Hetzner's
  private Network has 1450, so pods get 1370 there.
- **Ports.** wg-portal does not clash with flannel's WireGuard: it has its
  own LoadBalancer address in the local environment, and on Hetzner Cloud the
  VPN's Floating IP uses port 51821. If you expose wg-portal on a `hostPort`
  51820, move `mainbus_flannel_wireguard_port` first.

### What it costs

Encryption takes CPU on both ends for every byte between nodes, Longhorn's
replication above all, because each write goes to the other replicas over the
pod network. Approximate figures from three nodes of 4 vCPU with 2 Longhorn
replicas:

| Test | VXLAN | WireGuard | Change |
|---|---|---|---|
| iperf3, pod to pod across nodes, 1 or 4 streams | 9.8 Gbit/s | 2.4 Gbit/s | -75 % |
| fio sequential write 1 MiB, iodepth 16, Longhorn | 330 MiB/s | 200 MiB/s | -40 % |
| fio random write 4 KiB, iodepth 32, Longhorn | 12k IOPS | 10k IOPS | -16 % |
| fio random read 4 KiB, iodepth 32, Longhorn | 16k IOPS | 13k IOPS | -17 % |

The nodes shared one host, so the figures show the CPU cost of WireGuard
alone. To measure your own nodes, run a `fio` write job in a pod on a
Longhorn volume and `iperf3` between pods on two nodes, with and without the
option, and watch the nodes' CPU.
