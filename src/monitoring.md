# Monitoring and logs

How an installation watches itself: what collects the metrics and logs, where
they are stored, and what is watched. For what to do when something fires, see
[Alerts](alerts.md).

## The stack at a glance

Everything runs in the namespace `mainbus-monitoring`.

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/monitoring-stack-dark.svg" alt="Monitoring and logs stack in mainbus-monitoring: Alloy DaemonSet collects metrics, certificate probes and redacted logs, remote-writing metrics to two Prometheus replicas (with Alertmanager forwarding to webhook or Discord) and logs to Loki (backed by the logs bucket), both queried by Grafana.">
  <img class="diagram-light" src="images/monitoring-stack-light.svg" alt="Monitoring and logs stack in mainbus-monitoring: Alloy DaemonSet collects metrics, certificate probes and redacted logs, remote-writing metrics to two Prometheus replicas (with Alertmanager forwarding to webhook or Discord) and logs to Loki (backed by the logs bucket), both queried by Grafana.">
</figure>

| Component | What it does |
|---|---|
| Alloy | The only agent: runs on every node and collects metrics, logs and certificate dates ([README](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-collector/README.md)) |
| Prometheus | Stores the metrics in two replicas. It scrapes nothing itself: Alloy writes to each replica ([README](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-metrics/README.md)) |
| Loki | Stores the logs in the logs bucket |
| Alertmanager | Sends the alerts to the operator's webhook or Discord channel |
| Grafana | Shows metrics, logs and alerts |

The platform does not depend on the stack. Each component's monitor is applied
by a Kustomization of its own, `<component>-monitoring`, so a broken stack
stops only the monitoring
([Architecture](architecture.md#how-gitops-is-wired)).

Set the retention and the volume sizes per environment:
[The `metrics` section](environments.md#the-metrics-section) and
[The `logs` section](environments.md#the-logs-section).

## Dashboards

Grafana has about 25 dashboards for the platform's components. They are code,
in `platform/monitoring-metrics/dashboards/`.

Customers are Grafana Viewers. Their own dashboards come as ConfigMaps in
their namespaces
([Customer manual](customer-manual.md#dashboards-as-code-only)).

Who can read which logs, and what limits it, is in
[Security model](security.md#who-reads-the-logs).

## What is watched {#what-is-watched-and-what-is-not}

[platform/monitoring-coverage.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-coverage.yaml)
is the register of the monitoring. It has one entry per platform component and
one for each part outside the platform's manifests: the nodes, the control
plane, kube-vip, the node firewall, the CNI, Flux and the backup store. Each
entry names the dashboards, how the metrics arrive, the alerts that watch the
part, and what is not covered.

Some parts are watched indirectly, because they have no metrics of their own
or their metrics port stays closed:

| Part | Watched through |
|---|---|
| Longhorn | the state of its volumes (kube-state-metrics) and the nodes' disks. Its metrics port is also its unauthenticated API, so it stays closed |
| Vaultwarden | its readiness, Traefik's metrics and its logs. It has no metrics of its own |
| Mail Relay | its readiness and its logs |
| Headlamp, CNI | their readiness |
| Barman Cloud plugin | the archiving metrics of the database instances |
| kube-vip | its containers' readiness |
| Customer backup gateway | its readiness, and the age of the customers' backups |
| VPN leavers job | `KubeJobFailed` when a run fails |
| Backup store | failed backups. MainBus reads no metrics of the store itself |

## What to check yourself

These cases raise no alert. Include them in your regular checks, or watch them
from outside the installation:

| Case | How to watch it |
|---|---|
| Prometheus or Alertmanager stops | monitor the installation from outside: nothing inside it can report this |
| The VPN or API address is no longer announced by kube-vip | probe the address from outside the cluster |
| The backup store's disk fills up (local environment) | check the free space on the store's VM. A full disk shows only as failed backups |
| A backup of Forgejo's or Vaultwarden's volume fails or is missing | check the volumes' last backup in Longhorn. Only customer volumes have an alert on the age of their backup |
| The backup gateway reports transfer errors | the dashboard for the backup gateway. A failed database backup raises its own alert, and a failed weekly etcd copy raises `KubeJobFailed` |
| The platform database approaches `max_connections` or a role's limit | the platform database's dashboard |
| The exporter of authentik's Pooler cannot read its pools | `cnpg_pgbouncer_up` in Grafana. While it is 0, `MainBusAuthentikPoolerQueueing` cannot fire |
| The MainBus UI reports errors in its own metrics | the MainBus UI's dashboard |
| The VPN leavers job no longer runs | check the last successful run of the CronJob `mainbus-vpn/vpn-leavers` |
| A customer certificate names a platform host | `mainbus smoke` |
| The node firewall drops packets | the nodes' journal, where a sample is logged |
| A pattern in the logs | search in Grafana. Loki evaluates no alerting rules |

wg-portal's metrics name every peer and its owner's e-mail address. Those
labels are dropped before storage, but platform pods can read the port itself.

## Logs

Loki receives:

- the logs of every pod in every namespace;
- the nodes' journal: `rke2-server`, `containerd`, the kernel and `sshd`.

Alloy redacts credentials in them before they leave the node.

Loki does not receive:

- **Kubernetes events.** Read them with `kubectl get events` or in Headlamp
  while they last.
- **The Ansible logs of `mainbus` commands.** They stay on the workstation
  ([Local environment](local-environment.md#run-logs)).

Loki keeps logs for `logs.retention`, at least 7 days on stage `prod`. Deleting
single logs is not possible, and queries are limited
([The `logs` section](environments.md#the-logs-section)).
