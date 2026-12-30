# Alerts

Every alert MainBus raises: where it goes, what it means, and what to do
when it fires.

Metric alerts and authentik's security events all go through Alertmanager,
and every MainBus alert carries two labels:

| Label | Value | Meaning |
|---|---|---|
| `severity` | `critical` | something the customer works with is down, or a security invariant broke |
| | `warning` | needs the operator, but not immediately |
| | `info` | recorded only |
| `audience` | `operator` | the operator fixes it |
| | `customer` | the customer's own application or namespace; the customer fixes it |
| | `both` | a customer limit: the customer fixes it, and the operator should know, to plan capacity |

The rules are in
[platform/monitoring-alerts/rules.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-alerts/rules.yaml).
To find out what an alert means, go to the [catalog](#catalog); each entry
links to its runbook.

## Routing

| Alert | Receiver | Where it ends |
|---|---|---|
| `severity` `critical` or `warning`, with `audience` `operator`, `both` or none | `operator` | The environment's receiver: a webhook or a Discord channel ([Receivers](#receivers)) |
| `audience` `customer` | `null` | Recorded in Alertmanager and Grafana, not sent |
| `severity` `info`, or no severity | `null` | Recorded in Alertmanager and Grafana, not sent |
| `Watchdog` (always firing) | `null` | Not sent |

Notifications go to the operator only. An alert with `audience` `customer`
carries its label, so you can find it in Grafana and pass it on.

Alerts are grouped by `alertname`, `namespace` and `mainbus_environment`
(the installation, see [Customer environment](#customer-environment)):

- A group waits 30 seconds before its first notification (`group_wait`),
  5 minutes between changes (`group_interval`) and repeats every 12 hours
  (`repeat_interval`).
- A critical alert silences the warning and info of the same alert in the
  same namespace.
- A notification is sent when an alert is resolved, too.

Alertmanager's configuration is `alertmanager.config` in
[platform/monitoring-metrics/helmrelease.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/helmrelease.yaml).
Its SMTP settings point at the Mail Relay, so a mail receiver needs only a
receiver with `email_configs`.

> **Note:** Nothing inside an installation can report that its own
> Prometheus or Alertmanager has stopped. Monitor the installation's public
> addresses from outside as well.

## Receivers

Each environment chooses one receiver in the `alerting` section of its
`environment.yml`. The section has exactly one of two keys; `mainbus up`
refuses both, neither, or another key.

| Key | How it is sent | Its Secret | Its egress |
|---|---|---|---|
| `webhook` (`url`, `cidr` or `cidrs`, `port`) | `webhook_configs` to the URL, with `Authorization: Bearer <token>` | `alertmanager-webhook`, key `token`, generated for every environment | the webhook's networks on its port |
| `discord: {}` | Alertmanager's `discord_configs`, with the URL read from a file at every notification | `alertmanager-discord`, key `webhook_url`, which you type in | Cloudflare's ranges on TCP 443 |

To set up a webhook, follow
[Customer environment](#customer-environment); for Discord, follow
[Discord](#discord).

The key's name reaches Flux as `alerting_receiver`. The Kustomizations
`monitoring-metrics` and `monitoring-alerts` select the Component of that
name, which adds the integration, the one Secret Alertmanager mounts and the
egress rule:

- webhook:
  [monitoring-metrics/webhook](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/webhook/kustomization.yaml)
  and [monitoring-alerts/webhook](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-alerts/webhook/kustomization.yaml)
- Discord:
  [monitoring-metrics/discord](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/discord/kustomization.yaml)
  and [monitoring-alerts/discord](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-alerts/discord/kustomization.yaml)

`monitoring-secrets` waits for the Secret `alertmanager-${alerting_receiver}`,
so Alertmanager never mounts a Secret that is missing. The variables
`alerting_webhook_url`, `alerting_webhook_port` and `alerting_webhook_peers`
exist only with a webhook.

## Discord

Alertmanager posts one embed per notification, red while firing and green
once resolved. The title is `[FIRING:2] <environment>: <alertname>`. The
message lists each alert's status, severity, name, namespace, summary and
runbook, then a link to the installation's Grafana. Alertmanager cuts the
title at 256 characters and the message at 4096.

To switch an environment to Discord:

1. **Create the channel's webhook.** In Discord, open the channel's
   settings, Integrations, Webhooks, New Webhook, Copy Webhook URL. The URL
   carries the token: paste it only into the next step.
2. **Store the secret.** Declare it in the environment repository's
   `environments/<env>/inventory/group_vars/hypervisor/typed_secrets.yml`.
   The samples have the entry commented: file
   `monitoring/alertmanager-discord.sops.yaml`, name `alertmanager-discord`,
   namespace `mainbus-monitoring`, key `webhook_url`. Then type the URL at
   the hidden prompt of this command, and commit and push the file
   ([Adding a secret](secrets.md#adding-a-secret)):

   ```sh
   mainbus secret-set -e <env> --file clusters/<env>/secrets/monitoring/alertmanager-discord.sops.yaml
   ```
3. **Change `environment.yml`.** Under `alerting:`, put `discord: {}` in
   place of the `webhook` section.
4. **Apply it.** Run `mainbus up -e <env>` (or the `40-flux.yml` playbook),
   which publishes `alerting_receiver: discord` and drops the three webhook
   variables. Then push the environment repository.

Check the result, read-only:

```sh
kubectl -n mainbus-monitoring get secret alertmanager-discord
kubectl -n flux-system get kustomization monitoring-metrics -o jsonpath='{.spec.components}'
kubectl -n mainbus-monitoring logs alertmanager-monitoring-alertmanager-0 -c alertmanager | grep -i discord
```

A failed post shows in
`alertmanager_notifications_failed_total{integration="discord"}` with its
`reason`.

## Catalog

MainBus's own alerts. "Down" means that no pod is ready, as
kube-state-metrics reports it from the readiness probes.

| Alert | Severity | Audience | Fires when |
|---|---|---|---|
| [`MainBusAuthentikDown`](#mainbusauthentikdown) | critical | operator | no ready `authentik-server` pod for 5 min |
| [`MainBusAuthentikDegraded`](#mainbusauthentikdegraded) | warning | operator | 3 or more `authentik-server` restarts in 15 min, or fewer ready servers than asked through 5 min; for 5 min |
| [`MainBusAuthentikInterrupted`](#mainbusauthentikinterrupted) | warning | operator | any check in the last 15 min found no ready `authentik-server` pod; fires at once and stays 15 min |
| [`MainBusAuthentikSignInSlow`](#mainbusauthentiksigninslow) | warning | operator | more than 5% of authentik's requests take over 0.3 s at Traefik (a sign-in about 3 s or more), over 5 min, with at least 50 requests; for 10 min |
| [`MainBusAuthentikWorkerDown`](#mainbusauthentikworkerdown) | warning | operator | no ready `authentik-worker` pod for 10 min |
| [`MainBusForgejoDown`](#mainbusforgejodown) | critical | operator | no ready Forgejo pod for 5 min |
| [`MainBusForgejoVolumeFillingUp`](#mainbusforgejovolumefillingup) | critical | operator | Forgejo's volume `forgejo-data` has under 20% free for 10 min |
| [`MainBusVaultwardenDown`](#mainbusvaultwardendown) | critical | operator | no ready Vaultwarden pod for 5 min |
| [`MainBusGrafanaDown`](#mainbusgrafanadown) | critical | operator | no ready Grafana pod for 5 min |
| [`MainBusVPNDown`](#mainbusvpndown) | critical | operator | no ready `wg-portal` pod for 5 min, or ready less than half of that time, or the Deployment is gone |
| [`MainBusVPNDNSDown`](#mainbusvpndnsdown) | critical | operator | no ready VPN resolver pod for 5 min |
| [`MainBusVPNDNSUpstreamFailing`](#mainbusvpndnsupstreamfailing) | warning | operator | over 20% of the VPN resolver's answers SERVFAIL for 10 min |
| [`MainBusKubernetesAPIDown`](#mainbuskubernetesapidown) | critical | operator | no API server answers its scrape for 5 min |
| [`MainBusCoreChecksBlind`](#mainbuscorechecksblind) | warning | operator | the metrics the Down alerts read have been missing for 10 min |
| [`MainBusDatabaseArchivingStalled`](#mainbusdatabasearchivingstalled) | warning | operator | the platform database's primary has archived no WAL for over 15 min while WAL waits, for 5 min |
| [`MainBusDatabaseArchiveFailing`](#mainbusdatabasearchivefailing) | warning | operator | the primary's last WAL archive attempt failed and none succeeded since, for 5 min |
| [`MainBusDatabaseBackupTooOld`](#mainbusdatabasebackuptooold) | warning | operator | the platform database's newest base backup is over 26 h old (or none, with the cluster over 26 h old), for 10 min |
| [`MainBusDatabaseWALVolumeFillingUp`](#mainbusdatabasewalvolumefillingup) | warning | operator | a WAL volume of the platform database has under 40% free for 10 min |
| [`MainBusDatabaseNoPrimary`](#mainbusdatabasenoprimary) | critical | operator | the read-write Service of the platform database has had no ready endpoint for 1 min |
| [`MainBusDatabasePrimaryReadOnly`](#mainbusdatabaseprimaryreadonly) | critical | operator | the pod behind the ready endpoint of the platform database's read-write Service has reported being in recovery (read only) for 2 min |
| [`MainBusDatabaseFailoverSlow`](#mainbusdatabasefailoverslow) | warning | operator | the Cluster's phase has been "Failing over" or "Switchover in progress" for 3 min |
| [`MainBusDatabaseInstanceNotReady`](#mainbusdatabaseinstancenotready) | warning | operator | fewer ready instances than the Cluster asks for, for 5 min, no node cordoned |
| [`MainBusDatabasePodStuckTerminating`](#mainbusdatabasepodstuckterminating) | warning | operator | a platform database pod has been terminating for 5 min |
| [`MainBusDatabaseReplicationDegraded`](#mainbusdatabasereplicationdegraded) | warning | operator | the primary streams to fewer replicas than the Cluster's other instances, for 5 min, no node cordoned |
| [`MainBusDatabaseReplicationLagging`](#mainbusdatabasereplicationlagging) | warning | operator | a replica has replayed nothing for over 300 s while behind, for 5 min |
| [`MainBusDatabaseMetricsMissing`](#mainbusdatabasemetricsmissing) | warning | operator | a ready database instance exported its database metrics on fewer than half of its scrapes of the last 5 min, for 5 min |
| [`MainBusBackupGatewayDown`](#mainbusbackupgatewaydown) | warning | operator | no ready backup gateway pod for 10 min |
| [`MainBusBackupObjectLockMissing`](#mainbusbackupobjectlockmissing) | critical | operator | on Hetzner Cloud and AWS, stages `pre` and `prod`, the daily check of the backup bucket's Object Lock (CronJob `backup-object-lock`) has not succeeded an hour after its schedule, or for 26 h, for 5 min |
| [`MainBusIngressDown`](#mainbusingressdown) | critical | operator | no ready Traefik pod on any node for 5 min |
| [`MainBusIngressErrorsHigh`](#mainbusingresserrorshigh) | warning | operator | a platform service answers over 5% of its requests with a 5xx (at least ten in 5 min) for 10 min |
| [`MainBusIngressNoAvailableServer`](#mainbusingressnoavailableserver) | warning | operator | Traefik answered 20 or more 503 "no available server" of its own in 5 min (the entrypoints' 503s less the backends'), for 1 min |
| [`MainBusIngressBackendUnavailable`](#mainbusingressbackendunavailable) | warning | operator | a platform Ingress host's Service has had no ready endpoint for 2 min |
| [`MainBusCustomerQuotaNearlyFull`](#mainbuscustomerquotanearlyfull) | warning | both | a customer namespace uses over 90% of a quota for 15 min |
| [`MainBusCustomerVolumeFillingUp`](#mainbuscustomervolumefillingup) | warning | both | a volume in a customer namespace has under 10% free for 15 min |
| [`MainBusCustomerPodCrashLooping`](#mainbuscustomerpodcrashlooping) | warning | customer | a container in a customer namespace has been crash looping for 15 min |
| [`MainBusCustomerCertificateExpiringSoon`](#mainbuscustomercertificateexpiringsoon) | warning | customer | the certificate chain Traefik serves for a customer Ingress host expires in under 14 days, for 1 h |
| [`MainBusCustomerCertificateRenewalOverdue`](#mainbuscustomercertificaterenewaloverdue) | warning | customer | a customer Certificate of its own Issuer is past its renewal time and more than halfway from it to its expiry, for 1 h |
| [`MainBusPlatformCACustomerCertificateOverdue`](#mainbusplatformcacustomercertificateoverdue) | warning | operator | a customer Certificate of `mainbus-ca` is past its renewal time and more than halfway from it to its expiry, for 1 h |
| [`MainBusCustomerVolumeBackupTooOld`](#mainbuscustomervolumebackuptooold) | warning | operator | an attached volume of a `c-*` claim in the nightly backups has had no backup for 26 h (or none, attached or not, and it is over 26 h old), for 10 min |
| [`MainBusCustomerDatabaseArchiveFailing`](#mainbuscustomerdatabasearchivefailing) | warning | both | a customer database's `ContinuousArchiving` condition has been False for 30 min |
| [`MainBusCustomerDatabaseBackupTooOld`](#mainbuscustomerdatabasebackuptooold) | warning | both | a customer database's newest completed base backup is over 26 h old (or none, with the Cluster over 26 h old), for 10 min |
| [`MainBusCustomerVolumeSnapshotFailing`](#mainbuscustomervolumesnapshotfailing) | warning | both | a VolumeSnapshot in a customer namespace has had an error and not been ready for 30 min |
| [`MainBusCustomerBackupGatewayDown`](#mainbuscustomerbackupgatewaydown) | warning | operator | no ready customer backup gateway pod for 10 min |
| [`MainBusMetricsRetentionCutBySize`](#mainbusmetricsretentioncutbysize) | warning | operator | Prometheus deleted data at its size limit in the last hour, before its time retention |
| [`MainBusLogsStoreWriteFailing`](#mainbuslogsstorewritefailing) | warning | operator | Loki's chunk flushes or uploads to its object store have failed in every 10 min for 15 min |
| [`MainBusLonghornVolumeDegraded`](#mainbuslonghornvolumedegraded) | warning | operator | a Longhorn volume has been degraded (fewer healthy replicas than asked) for 30 min |
| [`MainBusLonghornVolumeFaulted`](#mainbuslonghornvolumefaulted) | critical | operator | a Longhorn volume has had no healthy replica for 2 min |
| [`MainBusLonghornDiskFillingUp`](#mainbuslonghorndiskfillingup) | warning | operator | a node's Longhorn data disk (`/var/lib/longhorn`) has under 25% really free for 15 min |
| [`MainBusCertificateNotReady`](#mainbuscertificatenotready) | warning | operator | a platform Certificate (outside `c-*`) has not been Ready for 15 min |
| [`MainBusCertificateExpiringSoon`](#mainbuscertificateexpiringsoon) | warning | operator | a platform Certificate expires in under 14 days |
| [`MainBusRKE2CertificateExpiringSoon`](#mainbusrke2certificateexpiringsoon) | warning | operator | a certificate RKE2 serves on a node (API server, supervisor, kubelet, controller manager, scheduler, etcd) expires in under 30 days, for 1 h |
| [`MainBusIngressCertificateExpiringSoon`](#mainbusingresscertificateexpiringsoon) | warning | operator | the certificate chain Traefik serves for a platform Ingress host (the leaf or the platform CA's intermediate) expires in under 21 days, for 1 h |
| [`MainBusIngressCertificateExpiryImminent`](#mainbusingresscertificateexpiryimminent) | critical | operator | the same chain expires in under 7 days, for 1 h |
| [`MainBusCertificateChecksBlind`](#mainbuscertificatechecksblind) | warning | operator | a certificate probe of Alloy has read no certificate for 30 min, or a probe job has no target |
| [`MainBusCNPGOperatorDown`](#mainbuscnpgoperatordown) | warning | operator | no ready CloudNativePG operator pod for 10 min |
| [`MainBusFluxNotReady`](#mainbusfluxnotready) | warning | operator | a Flux object (outside `c-*`) has not been Ready for 20 min, other than waiting for a dependency |
| [`MainBusFluxSuspended`](#mainbusfluxsuspended) | warning | operator | a Flux object (outside `c-*`) has been suspended for 24 h |
| [`MainBusNodeMaintenanceOverdue`](#mainbusnodemaintenanceoverdue) | warning | operator | a node has not rebooted for 40 days |
| [`MainBusNodeCordonedTooLong`](#mainbusnodecordonedtoolong) | warning | operator | a node has been cordoned for 1 h, which mutes the database, DaemonSet and per-node alerts |
| [`MainBusNodeNotReady`](#mainbusnodenotready) | warning | operator | a node nobody cordoned has not been Ready for 5 min |
| [`MainBusPlatformContainerOOMKilled`](#mainbusplatformcontaineroomkilled) | warning | operator | a container in a `mainbus-*` namespace restarted in the last 10 min, its last termination `OOMKilled` |
| [`MainBusPlatformWorkloadDegraded`](#mainbusplatformworkloaddegraded) | warning | operator | a Deployment, StatefulSet or DaemonSet outside `c-*` had fewer ready pods than it asks for during more than 5 of the last 15 min |
| [`MainBusPlatformContainerNotReady`](#mainbusplatformcontainernotready) | warning | operator | a container outside `c-*`, running or waiting, of a pod over 15 min old and on an uncordoned node, has not been ready for 5 min |
| [`MainBusAuthentikPoolerQueueing`](#mainbusauthentikpoolerqueueing) | warning | operator | authentik's Pooler has had clients waiting at every check for 2 min |
| [`MainBusVPNAddressReconcileFailing`](#mainbusvpnaddressreconcilefailing) | warning | operator | on Hetzner Cloud and AWS, the VPN address's reconcile on keepalived's MASTER has failed for 2 min |
| [`MainBusVPNAddressUnheld`](#mainbusvpnaddressunheld) | critical | operator | on Hetzner Cloud and AWS, no server has held the VPN address for 2 min |
| [`MainBusVPNAddressServerNotReady`](#mainbusvpnaddressservernotready) | warning | operator | on Hetzner Cloud and AWS, a server nobody cordoned has not been able to take the VPN address for 5 min: its keepalived is in FAULT or stopped |
| [`MainBusVPNMetricsMissing`](#mainbusvpnmetricsmissing) | warning | operator | no wg-portal metrics target has answered for 10 min while its pod is ready |
| [`MainBusVPNNoPeers`](#mainbusvpnnopeers) | critical | operator | a ready wg-portal pod exports no peer for 15 min (a Deployment over an hour old): `wg0` is missing or disabled |
| [`MainBusVPNNoHandshakes`](#mainbusvpnnohandshakes) | warning | operator | peers exist and none has completed a WireGuard handshake in 3 days (a Deployment at least 3 days old), for 1 h |
| [`MainBusAuthentikInvariantChanged`](#mainbusauthentikinvariantchanged) | critical | operator | someone other than the operator changed an operator object in authentik; from an event, not a metric |

### The Kubernetes rule set

The rules of kube-prometheus-stack (about 150) are active as well. They
carry no `audience` and go to the operator. Their runbooks are at
[runbooks.prometheus-operator.dev](https://runbooks.prometheus-operator.dev).
They cover the limits a customer can push against: node pressure, node disk
space, and the volumes of Loki and Prometheus.

MainBus changes three things in that rule set:

- Customer namespaces (`c-*`) are left out of its application and volume
  rules. MainBus's customer alerts replace them.
- `KubeAPIDown` and the three `KubeQuota*` alerts are off, replaced by
  `MainBusKubernetesAPIDown` and `MainBusCustomerQuotaNearlyFull`.
- The four kubelet certificate alerts
  (`KubeletClientCertificateExpiration`, `KubeletServerCertificateExpiration`
  and their `*RenewalErrors`) are off. They read the kubelet's certificate
  manager, which RKE2 does not use. `MainBusRKE2CertificateExpiringSoon`
  replaces them.

### Alerts that cover every component

Not every component has a Down alert of its own. Three alerts cover every
namespace except `c-*`, and fire sooner than the 10 to 15 minutes of the
Kubernetes rule set:

| Alert | Covers |
|---|---|
| `MainBusPlatformWorkloadDegraded` | any Deployment, StatefulSet or DaemonSet short of ready pods for more than 5 of the last 15 minutes, including an outage that comes and goes |
| `MainBusPlatformContainerNotReady` | any container, also in pods that no workload owns, such as the database's instances and the static pods |
| `MainBusIngressBackendUnavailable` | any platform host whose Service has no ready endpoint |

[platform/monitoring-coverage.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-coverage.yaml)
names, per component, the alerts that watch it.

### Where the alerts read from

| Alerts | Metrics | Source |
|---|---|---|
| `MainBusLonghornVolume*` | `kube_longhorn_volume_robustness`, each Longhorn Volume's `status.robustness` | kube-state-metrics, custom resource state |
| `MainBusLonghornDiskFillingUp` | `node_filesystem_avail_bytes`, `node_filesystem_size_bytes` of `/var/lib/longhorn` | Alloy's unix exporter, `job="node-exporter"` |
| `MainBusCertificateNotReady`, `MainBusCertificateExpiringSoon`, `MainBusCustomerCertificateRenewalOverdue`, `MainBusPlatformCACustomerCertificateOverdue` | `certmanager_certificate_ready_status`, `certmanager_certificate_expiration_timestamp_seconds`, `certmanager_certificate_renewal_timestamp_seconds` | ServiceMonitor `cert-manager/cert-manager` |
| `MainBusRKE2CertificateExpiringSoon`, `MainBusIngressCertificate*`, `MainBusCustomerCertificateExpiringSoon`, `MainBusCertificateChecksBlind` | `probe_ssl_earliest_cert_expiry`, `probe_success` of the jobs `certificates/rke2` (labels `instance`, `component`) and `certificates/ingress` (labels `host`, `namespace`) | Alloy's blackbox exporter, TLS handshakes |
| `MainBusCNPGOperatorDown` | the operator's ready pods | kube-state-metrics |
| `MainBusFlux*` | `flux_resource_info`, every Flux object's Ready condition and suspension | ServiceMonitor `flux-system/flux-operator` |
| `MainBusNodeMaintenanceOverdue` | `node_boot_time_seconds` | Alloy's unix exporter, `job="node-exporter"` |
| `MainBusNodeNotReady`, `MainBusNodeCordonedTooLong` | `kube_node_status_condition`, `kube_node_spec_unschedulable` | kube-state-metrics |
| `MainBusVPNDown` | `kube_deployment_status_replicas_available` of `mainbus-vpn/wg-portal` | kube-state-metrics |
| `MainBusVPNMetricsMissing`, `MainBusVPNNoPeers`, `MainBusVPNNoHandshakes` | `up`, `wireguard_peer_up`, `wireguard_peer_last_handshake_seconds`, with the labels `name`, `user` and `addresses` dropped | PodMonitor `mainbus-vpn/wg-portal`, port 8787 |
| `MainBusVPNAddress*` | `mainbus_vpn_address_held`, `mainbus_vpn_address_reconcile_ok`, `mainbus_vpn_address_ready`, which each server writes to `/run/mainbus-vpn-address.prom` | Alloy's unix exporter, `textfile` |
| `MainBusForgejoVolumeFillingUp` | `kubelet_volume_stats_*` | the kubelet's ServiceMonitor |
| `MainBusMetricsRetentionCutBySize` | `prometheus_tsdb_size_retentions_total` | Prometheus's ServiceMonitor |
| `MainBusLogsStoreWriteFailing` | `loki_ingester_chunks_flush_failures_total`, `loki_s3_request_duration_seconds_count` (`operation="S3.PutObject"`, by `status_code`) | Loki's ServiceMonitor |
| `MainBusBackupObjectLockMissing` | `kube_cronjob_*` of the CronJob `mainbus-backup/backup-object-lock` | kube-state-metrics |
| `MainBusIngressErrorsHigh`, `MainBusIngressNoAvailableServer` | `traefik_entrypoint_requests_total`, `traefik_service_requests_total` | PodMonitor `kube-system/traefik` |
| `MainBusIngressBackendUnavailable` | `kube_ingress_path`, `kube_endpointslice_endpoints` | kube-state-metrics |
| `MainBusAuthentikPoolerQueueing` | `cnpg_pgbouncer_pools_cl_waiting` | PodMonitor `mainbus-db/platform-pooler-authentik` |
| `MainBusDatabaseNoPrimary`, `MainBusDatabaseFailoverSlow`, `MainBusDatabaseInstanceNotReady`, `MainBusDatabasePodStuckTerminating` | `kube_cnpg_cluster_*`, `kube_endpointslice_endpoints` of the `-rw` Service, `kube_pod_deletion_timestamp` | kube-state-metrics |
| `MainBusDatabasePrimaryReadOnly`, `MainBusDatabaseReplication*`, `MainBusDatabaseMetricsMissing` | `cnpg_pg_replication_in_recovery`, `cnpg_pg_replication_streaming_replicas`, `cnpg_pg_replication_lag`, `up` | PodMonitor `mainbus-db/platform`, with kube-state-metrics |
| `MainBusPlatformWorkloadDegraded`, `MainBusPlatformContainerNotReady`, `MainBusPlatformContainerOOMKilled` | `kube_deployment_*`, `kube_statefulset_*`, `kube_daemonset_status_*`, `kube_pod_container_status_*`, `kube_pod_start_time`, `kube_pod_info` | kube-state-metrics |

### Backup alerts

The backup alerts read CloudNativePG's exporter on every database instance
and kube-state-metrics. They are warnings: nothing the customer works with
is down, but what a restore would lose grows, and a stalled archive fills
the WAL volume until PostgreSQL stops.

The object store itself is not scraped. When it stops behind a running
gateway, you see it through the archiving alerts, with a delay:

- An archive attempt can hang for about 9 minutes before it counts as a
  failure, so an outage of about 10 minutes may raise no alert.
- `MainBusDatabaseArchiveFailing` follows after about 15 minutes, and
  `MainBusDatabaseArchivingStalled` about 20 minutes after the last archived
  segment.
- `MainBusBackupGatewayDown` does not fire: the gateway's readiness probe
  does not reach the store behind it.

`KubePersistentVolumeFillingUp` covers the platform database's volumes too,
at 3% free, or at 15% and filling within four days.
`MainBusDatabaseWALVolumeFillingUp` warns earlier.

How the backups work: [Backups and restore](backups.md).

### Certificate alerts

Certificates are watched from three sources: cert-manager's metrics (the
Certificate objects), TLS handshakes (what a port serves) and the API
server's metric (the client certificates presented to it).

| Certificates | Alert | Read from |
|---|---|---|
| Platform Certificates (outside `c-*`) | `MainBusCertificateExpiringSoon` (14 days), `MainBusCertificateNotReady` | cert-manager's metrics |
| Customer Certificates (`c-*`) | `MainBusPlatformCACustomerCertificateOverdue` (issued by `mainbus-ca`), `MainBusCustomerCertificateRenewalOverdue` (issued by the customer's own Issuer) | cert-manager's metrics |
| What Traefik serves for every platform host: the leaf and the platform CA's intermediate | `MainBusIngressCertificateExpiringSoon` (21 days), `MainBusIngressCertificateExpiryImminent` (7 days) | a TLS handshake per host |
| What Traefik serves for every customer host with TLS, whoever issued it | `MainBusCustomerCertificateExpiringSoon` (14 days) | a TLS handshake per host |
| RKE2's serving certificates on every node: API server (6443), supervisor (9345), kubelet (10250), controller manager (10257), scheduler (10259), etcd (2379) | `MainBusRKE2CertificateExpiringSoon` (30 days) | a TLS handshake per port and node |
| RKE2's other certificates: etcd's peer certificate and the internal client certificates | `MainBusRKE2CertificateExpiringSoon`, because RKE2 makes and renews them together with the serving certificates | the serving certificates' dates |
| Client certificates presented to the API server | `KubeClientCertificateExpiration` | `apiserver_client_certificate_expiration_seconds` |
| The probes themselves | `MainBusCertificateChecksBlind` | `probe_success` |

Alloy makes the handshakes and reads the earliest expiry date of the chain a
port sends. Each Ingress host is probed through `traefik-vpn` with the host
as the TLS name, so the date is what this installation's Traefik serves, not
what a public resolver points at. The probes are described in
[Alloy's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-collector/README.md).

The certificate alerts do not cover these cases:

- **A host whose Secret Traefik cannot load.** Traefik serves its default
  certificate, which reads as healthy. `probe_ssl_last_chain_info` names the
  subject of the certificate served.
- **An Ingress without a `tls` section, and wildcard hosts.** They are not
  probed.
- **Certificates that components make and rotate for themselves:** the
  webhooks of KubeVirt, CDI and Longhorn, and Traefik's default certificate.
- **The platform CA's intermediate more than 21 days ahead.** `mainbus up`
  renews it with 90 days left and `mainbus smoke` checks it. The check by
  hand is in [the platform CA's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ca/README.md).
- **A customer certificate that names a platform host.** `mainbus smoke`
  opens every platform host with only the platform CA trusted, and fails when
  Traefik serves another certificate.

## Upstream rules

KubeVirt and CDI write their own PrometheusRules, about 40 alerts for
KubeVirt (`VirtAPIDown`, `VirtHandlerDown`, `LowKVMNodesCount`,
`VMCannotBeEvicted`, `GuestFilesystemAlmostOutOfSpace` and others) and a few
for CDI (`CDIOperatorDown`, `CDINoDefaultStorageClass` and others). They
exist only where the VM component is on
([its README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/vms/README.md)).

Each alert's `runbook_url` links its upstream runbook
(`https://kubevirt.io/monitoring/runbooks/<alert>.html`).

- **They go to the operator.** They carry `severity` and no `audience`, and
  that includes alerts about VMs in customer namespaces
  (`GuestFilesystemAlmostOutOfSpace`, `VMNonRecoverableOSPanic`,
  `VirtualMachineStuckInUnhealthyState`). Pass on the ones the customer has
  to fix. `VMCannotBeEvicted` is always the operator's, because it blocks a
  drain.
- **After a KubeVirt upgrade, restart or migrate the VMs.**
  `OutdatedVirtualMachineInstanceWorkloads` (warning) fires 24 hours after an
  upgrade while any VM still runs on the old `virt-launcher`.
- **Missing data fires.** Both rule sets count their components' `up` with
  `or vector(0)`, so a scrape that fails shows as an alert:
  `CDIOperatorDown` for CDI; `LowVirtOperatorCount`, `LowVirtAPICount` and
  the other `Low*Count` and `NoReady*` alerts for KubeVirt. KubeVirt's
  `Virt*Down` alerts read the pods' phase from kube-state-metrics and fire
  only when the pods are down.
- **They change with each KubeVirt or CDI release.** Read the monitoring
  changes in the release notes when you change either version.

The monitoring stack's chart (kube-prometheus-stack) also brings rules, on every
installation: for Kubernetes, the nodes and the stack itself, such as
`KubeJobFailed`, `KubePersistentVolumeFillingUp` and
`PrometheusOperatorResourceError` (a Prometheus or an Alertmanager that is not
healthy for over five minutes). They go to the operator too and have no section
on this page. Their `runbook_url` links the upstream runbook, which does not
exist yet for every one of them.

## authentik's invariant alerts

`MainBusAuthentikInvariantChanged` fires when someone other than the
operator changes an operator object in authentik. The customer admins'
rights do not allow such a change, so treat the alert as a security incident
until it is explained.

The blueprint
[authentik-alerts.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/authentik/blueprints/authentik-alerts.yaml)
sets it up:

1. authentik records every create, update and delete made through its API or
   UI as an event, with the object, the acting user and the request.
   Blueprints apply outside any request and make no such event.
2. The notification rule `mainbus-authentik-invariant-changed` judges every
   event with the policy of the same name.
3. The transport `mainbus-alertmanager` posts one alert per event to
   Alertmanager. The alert carries the labels `actor`, `action`,
   `object_kind`, `object`, `event` (the event's ID) and the installation's
   two labels. It resolves by itself after an hour, which says nothing about
   the cause.

### What raises the alert

A change by anyone but the operator's usernames (`akadmin` and
`operator.usernames` of `environment.yml`) to one of these:

- **any group, whatever its name:** created, deleted, renamed, given other
  attributes, parents or members. A customer admin creates no group and
  holds `change_group` on none. The name does not matter because a group with
  `mainbus-admins` or `customer-admins` as its parent makes its members
  members of them.
- **a privileged user:** the operator, a superuser, a member (through parents
  too) of a `mainbus-*` group other than `mainbus-vpn-users`, a holder of a
  role other than `customer-admin`, or a customer admin other than the actor.
- **a user that no longer exists** when the event is read: its creation and
  its changes fire, its deletion does not.
- **a brand, a flow, a blueprint or a role.**

One change of a group is exempt, because it is the customer admins' work:
adding or removing a member of `mainbus-vpn-users`, or of a `customer-*`
group other than `customer-admins`, through the group's `add_user` or
`remove_user` request, by a holder of the role `customer-admin` who is not a
superuser. Read who was added or removed in authentik's Events. The rights
are in
[customer-groups.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/authentik/blueprints/customer-groups.yaml).

Two ordinary actions raise it as well:

- A customer admin creates an API token. authentik then makes a role of its
  own for that user (`ak-managed-role--user-<pk>`), and the role event fires
  once per token.
- A customer admin edits another customer admin. Appointing customer admins
  is the operator's task, so every such edit is reported.

### What the rule does not see

- **Permissions added to a role.** authentik records no event for them.
  `mainbus smoke` checks the live permissions of the role `customer-admin`.
- **The deletion of a user.** The user can no longer be looked up. The
  operator's own user, deleted, shows at its next sign-in.
- **A membership added and removed again, with the user kept.** The event of
  a user's change does not say what changed, so the policy judges the user as
  it stands when authentik's worker reads the event. A customer admin who
  gives a user a privileged group and takes it away in a window shorter than
  the worker's latency raises no alert, and `mainbus smoke` finds nothing.
  The latency is a few seconds on an idle worker, up to 20 s under load, and
  minutes when many edits queue up, which a customer admin can cause. The
  events stay in authentik's Events: review them when you suspect misuse.
- **Attempts that the API refuses.**
- **Anything while the worker is down.** `MainBusAuthentikWorkerDown` fires.

> **Note:** Every name in `operator.usernames` must exist in authentik before
> you appoint the first customer admin. Otherwise a customer admin can rename
> a user of its own to an operator's name. The alert fires once, on the
> rename, and `mainbus smoke` fails until you delete that user.

At the first customer onboarding, check in authentik's Events that a person
added from the user's page is recorded as the group's `add_user` request. If
it is not, every such change raises this alert.

To check the setup, open authentik's Admin interface:

- Events, Notification Rules shows `mainbus-authentik-invariant-changed`.
- Events, Notification Transports shows `mainbus-alertmanager`.
- System, Blueprints shows `MainBus - authentik invariant alerts` as
  successful.

Repeat this check after an authentik upgrade.

## Network path

| Hop | Allowed by |
|---|---|
| Prometheus, authentik's worker and Grafana to Alertmanager, TCP 9093 | the ClusterNetworkPolicy `mainbus-alertmanager-ingress` ([policy.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/network/policy.yaml)) |
| Alertmanager to the receiver | the NetworkPolicy `mainbus-alertmanager-egress` ([networkpolicy.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-alerts/networkpolicy.yaml)) |
| Node to the receiver | no filter: the node firewall filters incoming traffic only ([Node firewall](node-firewall.md)), and a pod's traffic to an outside address leaves with the node's address |
| Workstation (local environment) | ufw, if active, drops it: `scripts/prepare-workstation.sh` allows TCP 9095 in, on `virbr-mainbus` only |

**Into Alertmanager.** The policy admits the pods above, the other
Alertmanager and the Prometheus Operator. It denies every other pod of every
namespace, customer pods and Flux's among them, so none of them can add a
silence that hides an alert. A new caller of Alertmanager's API needs a rule
there. Alloy scrapes the metrics from the nodes' host network, which a policy
of pods does not judge.

**Out of Alertmanager.** The policy admits CoreDNS, the Mail Relay on 587,
the other Alertmanager on 9094 and the environment's receiver: the networks
of `alerting.webhook.cidrs` (or `cidr`) on `alerting.webhook.port`, or
Cloudflare's IPv4 and IPv6 ranges on TCP 443 for Discord.

After the first installation, and after you change either policy, check that
alerts arrive, with the commands under
[The local environment's receiver](#the-local-environments-receiver).

## The local environment's receiver

The local environment sends its alerts to a webhook receiver of your choice
on the workstation, listening on the libvirt gateway `10.77.0.1:9095`. Any
program that accepts Alertmanager's webhook payload with a bearer token will
do. The address is `alerting.webhook` in
`environments/local/inventory/environment.yml` of `mainbus-env-local`, the
local environment's repository.

1. **Create the token** with `mainbus secrets-init -e local`. Commit and push
   the new
   `clusters/local/secrets/monitoring/alertmanager-webhook.sops.yaml` in
   `mainbus-env-local`; `monitoring-secrets` waits for it.
2. **Write the token to a file** with `mainbus credentials -e local`. It goes
   to `alertmanager-webhook.token` in the environment's secrets directory
   (`bin/mainbus locate local --field secrets_dir`), with mode 0600, and is
   not printed. Run it again after a rotation.
3. **Start the receiver** on `10.77.0.1:9095`, at the path of
   `alerting.webhook.url`, checking the token of that file. It can bind only
   while the environment's network is up, so have it retry.
4. **Open ufw,** if it is active, with `sudo scripts/prepare-workstation.sh`,
   or with this rule alone:
   `ufw allow in on virbr-mainbus to any port 9095 proto tcp`.
5. **Refresh the Flux variables** with `mainbus up -e local` (or the
   `40-flux.yml` playbook) before you push.

Check the result, read-only:

```sh
kubectl -n mainbus-monitoring get prometheusrule mainbus-alerts
kubectl -n mainbus-monitoring get networkpolicy mainbus-alertmanager-egress
kubectl -n mainbus-monitoring exec alertmanager-monitoring-alertmanager-0 -c alertmanager -- \
  amtool --alertmanager.url=http://localhost:9093 alert query        # what fires now
kubectl -n mainbus-monitoring logs alertmanager-monitoring-alertmanager-0 -c alertmanager | grep -i notify
```

## Customer environment

Every installation has its own Alertmanager, and its alerts name the
installation. One receiver can therefore serve several environments, and the
operator always sees which one an alert comes from.

| Where | What it holds |
|---|---|
| Labels `mainbus_environment`, `mainbus_stage` | The environment's name (its directory under `environments/` in the environment repository) and its stage. authentik's invariant alerts carry them too |
| `groupLabels` of the webhook payload | `alertname`, `namespace`, `mainbus_environment`: one notification never mixes two installations |
| `externalURL` of the webhook payload | `https://grafana.<domain>`, the installation's Grafana, which shows its alerts and silences (through the VPN) |

The two labels exist on alerts only. Stored series, dashboards and queries do
not carry them.

### Set up a webhook for an environment

Set the values in the environment's `environment.yml`
([The `alerting` section](environments.md#the-alerting-section)):

1. **`alerting.webhook.url`:** the receiver's URL for this environment. The
   sample environments carry a documentation address: replace it, or no alert
   leaves the installation.
2. **`alerting.webhook.cidrs`:** every address the URL can resolve to, as a
   list of networks (`cidr` takes one). Alertmanager's egress allows these and
   nothing else. An empty list is refused.
3. **`alerting.webhook.port`:** the URL's port.
4. **The token:** `mainbus secrets-init -e <env>` generates the Secret
   `alertmanager-webhook`; commit and push it. `mainbus credentials -e <env>`
   writes the token, without printing it, to the environment's
   `.secrets/alertmanager-webhook.token`. Give the receiver that file, or its
   hash.
5. **Apply:** run `mainbus up -e <env>` to refresh the Flux variables, then
   push.

### Choose where the receiver runs

- An installation in a cloud needs a receiver it can reach: one on a
  workstation's libvirt network is out of its reach. [Discord](#discord)
  needs no receiver of your own.
- Put the receiver outside every installation it serves, on a fixed public
  address, with HTTPS. A receiver behind a CDN needs every range of the CDN
  in `cidrs`, and those change without notice.
- For a receiver shared by several environments, use one path and one token
  per environment (for example `/alertmanager/<env>`), and refuse a payload
  whose `mainbus_environment` is not the path's.

## Runbooks

Run the commands against the environment the alert names in its label
`mainbus_environment`. From the code checkout, set that environment's
break-glass kubeconfig and tools for your shell first:

```sh
eval "$(bin/mainbus use <env>)"
```

Every `mainbus` command that changes the environment takes `-e <env>`.

### MainBusAuthentikDown

No `authentik-server` pod is ready. Nobody can sign in, and Grafana, Forgejo,
Headlamp and the VPN refuse new sessions.

1. Look at the pods and the server's logs:
   `kubectl -n mainbus-authentik get pods,events`.
2. Check the platform database, which authentik waits for:
   `kubectl -n mainbus-db get cluster platform`.
3. For a crash loop after an upgrade, check the HelmRelease:
   `flux get hr -n mainbus-authentik`.
4. To work meanwhile, use the break-glass logins that do not need authentik
   ([authentik's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/authentik/README.md)).

### MainBusAuthentikDegraded

authentik's server containers restarted 3 or more times in 15 minutes, or
fewer servers are ready than the Deployment asks for. Sign-ins fail in bursts,
or all land on one pod. `MainBusAuthentikDown` stays silent while pods restart
in turn, because one of them is ready again within 5 minutes.

1. Find out why the pods restart: `kubectl -n mainbus-authentik get pods -o
   wide` and `kubectl -n mainbus-authentik describe pod <server pod>`, the
   last state's exit code and the events. `OOMKilled` is the memory limit.
   "failed liveness probe" with exit code 137 and no `OOMKilled` is a hung
   process.
2. Check the load: the CPU of the server pods and the nodes (Grafana, or
   `kubectl top pods -n mainbus-authentik`) and Traefik's request rate to
   authentik. A sign-in storm, or a client that retries without backoff, shows
   as a rising request rate with 502 and 503 answers.
3. If a pod has not come back after a node loss, check `kubectl get nodes`
   and the pod's events. Each server needs a node of its own, so a pod waits
   when no such node is left.
4. Check the database: `kubectl -n mainbus-db get cluster platform` and the
   Pooler `platform-pooler-authentik`. The server logs `sqlx::pool::acquire`
   warnings while it waits for connections.

### MainBusAuthentikInterrupted

At least one check in the last 15 minutes found no ready `authentik-server`
pod. For that moment nobody could sign in, and Traefik answered 503 for
`auth.<domain>`. The alert covers outages too short for
`MainBusAuthentikDown`. It stays for 15 minutes after the last such check and
then resolves by itself, so the outage is usually over when you read it. An
outage that lasts fires `MainBusAuthentikDown` as well.

1. See when it happened and for how long: Grafana, dashboard "authentik under
   load", row Top, around the alert's start.
2. If both pods were unready at once with no restart, busy pods failed their
   readiness probe: `kubectl -n mainbus-authentik get events --field-selector
   reason=Unhealthy` shows "Readiness probe failed ... context deadline
   exceeded". Check the load as in `MainBusAuthentikDegraded`, step 2, and
   `MainBusAuthentikPoolerQueueing`.
3. If the pods restarted, follow `MainBusAuthentikDegraded`.
4. If a node was lost, check that the servers run on different nodes:
   `kubectl -n mainbus-authentik get pods -o wide`.

### MainBusAuthentikSignInSlow

Sign-ins work but are slow: for 10 minutes, more than 5% of the requests
Traefik passes to authentik took longer than 0.3 s. A sign-in is about 10
requests one after the other, so it then takes about 3 s or more. Short peaks,
such as a Monday morning, and quiet hours with under 50 requests in 5 minutes
do not fire it; sustained heavy load does.

The rule reads Traefik's numbers, which include the time a request queues in
authentik. It needs Traefik's default latency buckets.

1. Find where the time goes: Grafana, dashboard "authentik under load", rows
   Requests (which view is slow), Inside the server (requests waiting for a
   web worker) and Pods (the server's CPU, the node's CPU).
2. Check what else runs on the server's node: `kubectl -n mainbus-authentik
   get pods -o wide`, then in Grafana's Explore

   ```
   sum by (namespace) (rate(container_cpu_usage_seconds_total{container!="", node="<node>"}[2m]))
   ```

   A server next to the platform database's primary or a busy customer
   database competes with it for CPU. A switchover or failover can put the
   primary next to a server. To place the servers again, one at a time, run
   `kubectl -n mainbus-authentik rollout restart deploy/authentik-server`.
3. Check the database path: `MainBusAuthentikPoolerQueueing`, and the
   primary's CPU in the row Database from Django.
4. If the load lasts, the installation is too small for it: run
   `mainbus sizing` for more server pods or larger nodes.

### MainBusAuthentikWorkerDown

The worker applies blueprints, sends authentik's mail and evaluates its
notification rules. While it is down, `MainBusAuthentikInvariantChanged`
cannot fire and a change to a blueprint's object is not reverted. Sign-in
still works.

1. Look at the pods and the worker's logs:
   `kubectl -n mainbus-authentik get pods,events`.
2. Check the same causes as for the server: the database, a failed upgrade,
   memory.

### MainBusForgejoDown

No Forgejo pod is ready. Git, the support tickets, the image registry and the
creation of customer namespaces stop.

1. Look at the pod and its logs:
   `kubectl -n mainbus-forgejo get pods,events`.
2. If authentik is down, fix it first: a Forgejo pod that starts waits for
   authentik.
3. Check the platform database, then the volume (Longhorn).

### MainBusForgejoVolumeFillingUp

Forgejo's only volume, `mainbus-forgejo/forgejo-data`, has under 20% free. It
holds every repository, LFS object and package, MainBus's own image and the
logs of Actions. When it is full, pushes, uploads and the MainBus UI's commits
fail, and `mainbus up` cannot push the image. `MainBusForgejoDown` does not
fire then: Forgejo reports healthy with a full disk.

1. Find what grows: `kubectl -n mainbus-forgejo exec deploy/forgejo -- du -xh
   -d 2 /data`, and Forgejo's site administration, which lists the
   repositories by size.
2. If one customer fills it, compare their use with their quota (site
   administration, or `GET /api/v1/admin/users/<owner>/quota`). The quota is
   per owner and soft: many owners together, or one with many organisations,
   can still fill the volume ([Forgejo's
   README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/forgejo/README.md)).
3. Before you grow the volume, check that Longhorn has room for the new size
   times `storage.replicas`, above the 15% it keeps free, and that the backup
   store has room for larger backups.
4. Grow it through Git: raise `forgejo.volume_gib` in `environment.yml`
   ([The `forgejo` section](environments.md#the-forgejo-section)), run
   `mainbus up -e <env>`, then commit and push the environment repository.
   Longhorn expands the volume online, without a restart.
5. Check the new capacity: `kubectl -n mainbus-forgejo get pvc forgejo-data`.

### MainBusVaultwardenDown

No Vaultwarden pod is ready, so nobody reaches their passwords. Vaultwarden
runs one replica, and every rollout takes about 40 s; the alert waits 5
minutes.

1. Look at the pod and its logs:
   `kubectl -n mainbus-vaultwarden get pods,events`.
2. Check the platform database and the volume.

### MainBusGrafanaDown

Neither Grafana pod is ready: no dashboards and no logs, for the operator and
the customer. Alerts still flow, because Prometheus and Alertmanager are
separate pods.

1. Look at the pods: `kubectl -n mainbus-monitoring get pods,events`.
   - `OOMKilled`: the memory limit
     ([sizing](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/README.md)).
   - Readiness failing: the probe asks the database through `/api/health`.
   - Pending: each pod needs a node of its own.
2. Check the platform database. Both pods are unready together while it is
   down or switching over, or when the role `grafana` is at its connection
   limit. The logs of `wait-for-database` show a database that is not up.
3. After an upgrade, or with a new database, give the migrations about 200
   seconds.

### MainBusVPNDown

No `wg-portal` pod has been ready for 5 minutes. No client can connect, and
connected clients lose their tunnel. Every tool behind the VPN (Grafana,
Forgejo, Headlamp, authentik's admin interface, Vaultwarden) is out of reach
for people, although the tools still run.

> **Note:** The links in the notification need the VPN, which is down. Use the
> break-glass path: `kubectl` through the API VIP, with
> `eval "$(bin/mainbus use <env>)"`.

A normal rollout leaves a gap of about a minute and does not fire the alert.
The rule reads the average of 5 minutes, so it catches a pod that keeps
crashing after it became ready, and it fires when the Deployment is missing
altogether.

1. Look at the pod: `kubectl -n mainbus-vpn get deploy,pod,svc,events` and
   `kubectl -n mainbus-vpn describe pod -l app.kubernetes.io/name=wg-portal`.
   - Pending: a node is down, or lacks the `wireguard` kernel module.
   - `Init:0/2`: the platform database does not answer; `wait-for-database`
     logs it. See `MainBusDatabaseNoPrimary`.
   - The `firewall` init container fails, or the pod crash loops: step 2.
   - No Deployment: step 4.
2. Read the logs: `kubectl -n mainbus-vpn logs deploy/wg-portal`, also with
   `-c firewall` and `--previous`. Look for a database or secret error, or a
   setting it rejects after a change of `config.yaml`. A restart count that
   climbs while the pod is ready in between points to memory
   (`kubectl top pod`).
3. Check the node (`MainBusNodeNotReady`). A pod on a node that is down is
   replaced only after the node's grace period.
4. Check Flux: `flux get kustomizations wg-portal`. A variable missing from
   the ConfigMap `mainbus-environment` or a Secret not applied stops it.

If the pod is ready but nobody can connect, see
[`MainBusVPNNoPeers`](#mainbusvpnnopeers).

### MainBusVPNDNSDown

No pod of the VPN clients' resolver (`mainbus-vpn-dns/vpn-dns`) is ready.
Connected clients cannot resolve the tools' names. The WireGuard apps for
phones, macOS and Windows send it every query, so those devices resolve no
name at all.

1. Look at the pods and their logs:
   `kubectl -n mainbus-vpn-dns get pods,events`. A Corefile error names its
   line.
2. Ask it from a VPN client: `dig @<the DNS address in its file>
   auth.<domain>`.
3. Check Flux: `flux get kustomizations vpn-dns`. A variable missing from the
   ConfigMap `mainbus-environment` stops the build.

### MainBusVPNDNSUpstreamFailing

More than 20% of the VPN resolver's answers have been SERVFAIL for 10 minutes.
The resolver answers the platform's names itself and forwards all others to
the nodes' resolvers, which do not answer. VPN clients that send it every
query (phones, macOS, Windows) resolve no public name while the tunnel is up.
The cluster's CoreDNS uses the same resolvers, so pods are likely affected.

1. Read the pods' logs, which name the upstream and the error:
   `kubectl -n mainbus-vpn-dns logs deploy/vpn-dns`.
2. On a node, read `/etc/resolv.conf` and query each nameserver in it.
3. In Grafana, compare `coredns_forward_responses_total` and
   `coredns_forward_requests_total` by `to` to see which upstream fails.

### MainBusKubernetesAPIDown

No API server has answered its scrape for 5 minutes. Either the control plane
is down, and `kubectl`, Headlamp, Flux and every controller stop, or Alloy
cannot reach it.

1. From the workstation, run `kubectl get --raw /readyz` through the VIP and
   against each node's address ([Cluster access](cluster-access.md)).
2. If the API answers, check Alloy and its logs: `kubectl -n
   mainbus-monitoring get pods -l app.kubernetes.io/name=alloy`.
3. If it does not, check the nodes, `systemctl status rke2-server` and etcd
   ([Node maintenance](maintenance.md)).

### MainBusCoreChecksBlind

The metrics behind the Down alerts (kube-state-metrics, through Alloy) have
been missing for 10 minutes. A component could be down without an alert.

1. Check `kube-state-metrics` and Alloy:
   `kubectl -n mainbus-monitoring get pods`.
2. Look for remote write errors to Prometheus in Alloy's logs.

### MainBusDatabaseArchivingStalled

The platform database's primary has archived no WAL segment for over 15
minutes while segments wait. Normally it archives at least every 5 minutes.
Point in time recovery ends at the last archived segment, and the waiting WAL
fills the WAL volume (`MainBusDatabaseWALVolumeFillingUp`).

1. Read `ContinuousArchiving` and the archiver's last failure:
   `kubectl cnpg status platform -n mainbus-db`. The condition turns False
   only once an attempt fails, which can take about 9 minutes when the store
   does not answer.
2. Check the backup gateway: `kubectl -n mainbus-backup get pods` and
   `kubectl -n mainbus-backup logs deploy/backup-gateway`. A gateway whose
   store is gone accepts the connection and hangs.
3. Check the store.
   - Cloud provider: its status page.
   - Local environment: `ssh root@10.77.0.5 garage -c /etc/garage.toml
     status`, and `virsh --connect qemu:///system list --all` for the VM
     `mainbus-backup-store`.
4. Read the plugin's log on the primary: `kubectl -n mainbus-db logs
   <primary> -c plugin-barman-cloud`.

Once the store answers, the archiver catches up by itself. Check that
`cnpg_collector_pg_wal_archive_status{value="ready"}` returns to 0, and take a
base backup after a long outage ([Backups and restore](backups.md)).

### MainBusDatabaseArchiveFailing

The primary's last attempt to archive a WAL segment failed, and none has
succeeded since.

1. Read the plugin's log on the primary: `kubectl -n mainbus-db logs
   <primary> -c plugin-barman-cloud`.
2. `SignatureDoesNotMatch` or `AccessDenied` means a wrong or rotated key:
   compare the Secrets `mainbus-db/backup-s3` and
   `mainbus-backup/backup-gateway`.
3. For any other error, follow `MainBusDatabaseArchivingStalled`: the causes
   are the same.

### MainBusDatabaseBackupTooOld

The platform database's newest base backup is over 26 hours old, or there has
never been one. The ScheduledBackup `platform-daily` runs at 01:00. A restore
replays WAL from the last base backup, so the older it is, the longer a
restore takes.

1. Read the last Backups with their phase and error:
   `kubectl -n mainbus-db get backups,scheduledbackups`.
2. Fix the archiving first if it fails (`MainBusDatabaseArchivingStalled`). A
   failed Backup is not retried before the next 01:00: take one by hand, like
   the Backup `platform-after-restore` in
   [Restore](backups.md#restore), under another name.
3. If the ScheduledBackup is missing, check what applies it:
   `kubectl -n flux-system get kustomization db-backup`.

### MainBusDatabaseWALVolumeFillingUp

A WAL volume of the platform database (`platform-<n>-wal`) has under 40% free;
about a third is in use normally. When it is full, PostgreSQL stops, and with
it authentik, Forgejo, Vaultwarden and the VPN.

1. Check for a stalled archive: `kubectl cnpg status platform -n mainbus-db`
   and `MainBusDatabaseArchivingStalled`.
2. Otherwise look at the replication slots in the same output: a slot holds
   WAL for a replica that is behind or gone.
3. For more room, raise `walStorage.size` in
   [platform/db/cluster.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/cluster.yaml), through Git.
   Longhorn expands the volume online.

### MainBusDatabaseNoPrimary

For 1 minute the read-write Service of the platform database (`platform-rw`)
has had no ready endpoint: nothing can write. authentik fails every sign-in,
and with it Grafana, Forgejo, Headlamp and the VPN's logins. The rule sees
what the clients see, so it also catches a primary that hangs. A normal
switchover or failover takes 15 to 45 seconds and does not fire it.

1. Check whether the primary is back: `kubectl -n mainbus-db get endpointslice
   -l kubernetes.io/service-name=platform-rw -o wide`. If there is a ready
   endpoint, check that its pod is out of recovery with `kubectl cnpg status
   platform -n mainbus-db`. If it is in recovery, follow
   [`MainBusDatabasePrimaryReadOnly`](#mainbusdatabaseprimaryreadonly).
2. Read the phase, the current and target primary, and the events
   (`FailingOver`, `FailoverTarget`): `kubectl cnpg status platform -n
   mainbus-db` and `kubectl -n mainbus-db get pods,events`.
3. Read the operator's log:

   ```sh
   kubectl -n cnpg-system logs deploy/cloudnative-pg --since=15m | grep -i -E 'primary|failover|wal receiver'
   ```

   "Waiting for all WAL receivers to be down to elect a new primary" means
   that the old primary hangs and still holds its replicas' connections.
4. Check the old primary's node and memory: the dashboard Database
   (CloudNativePG), or `kubectl top pod -n mainbus-db`. An instance at its
   memory limit can hang, also during its shutdown.
5. If the old primary hangs and the failover waits, delete its pod:
   `kubectl -n mainbus-db delete pod <old primary>`. This ends its connections
   and lets CloudNativePG promote a replica.

   > **Warning:** The failover loses what the replica has not received. Read
   > its lag in `kubectl cnpg status` before you delete the pod.

### MainBusDatabasePrimaryReadOnly

The read-write Service of the platform database (`platform-rw`) has a ready
endpoint, but the pod behind it has been in recovery for 2 minutes. It is read
only, so nothing can write, with the same effects as
`MainBusDatabaseNoPrimary`. It happens when a demoted primary is still in the
Service, or when a failover is stuck.

1. Compare the pod the alert names with the current and target primary:
   `kubectl cnpg status platform -n mainbus-db`.
2. Compare the pod labelled primary with the pod in the endpoint:

   ```sh
   kubectl -n mainbus-db get pods -L cnpg.io/instanceRole
   kubectl -n mainbus-db get endpointslice -l kubernetes.io/service-name=platform-rw -o yaml
   ```

   If they differ, the operator has not moved the Service: read its log
   (`MainBusDatabaseNoPrimary`, step 3).
3. If the pod is labelled primary but is in recovery, no instance has been
   promoted: read the operator's log and the Cluster's events (`FailingOver`,
   `FailoverTarget`).

   > **Warning:** Do not delete the pod before you have read the replication
   > lag in step 1. Promoting another replica loses what it has not replayed.

### MainBusDatabaseFailoverSlow

The Cluster has been in the phase "Failing over" or "Switchover in progress"
for 3 minutes. Promoting a replica takes seconds once the old primary is gone.
While the old primary hangs, CloudNativePG waits for every replica's WAL
receiver to stop, so as not to lose what the old primary sent.

1. Follow `MainBusDatabaseNoPrimary`, steps 2, 3 and 5.
2. For a switchover that does not finish (`mainbus maintain`,
   `kubectl cnpg promote`), check that the target is ready, and read its logs.

### MainBusDatabaseInstanceNotReady

Fewer instances of the platform database are ready than the Cluster asks for,
for 5 minutes. One more failure may leave it without a primary, or without a
replica to fail over to. The alert is silent while a node is cordoned.

1. Find the instance and its state: `kubectl cnpg status platform -n
   mainbus-db` and `kubectl -n mainbus-db get pods -o wide`, then its events:
   Pending (scheduling, its volume), not ready (its logs), or gone.
2. Check its volumes, `platform-<n>` and `platform-<n>-wal`, for
   `MainBusLonghornVolumeDegraded` or `MainBusLonghornVolumeFaulted`.
3. If the instance cannot rejoin (a diverged timeline), CloudNativePG
   recreates it from the primary once its PVC is deleted. Read
   [the platform database's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/README.md) first.

### MainBusDatabasePodStuckTerminating

A pod of the platform database has been terminating for 5 minutes; a normal
deletion takes about 20 seconds. CloudNativePG can keep a deleted former
primary for its whole `stopDelay` of 30 minutes, although PostgreSQL has
stopped cleanly. Until the pod is gone, the cluster runs with one instance
fewer. The alert also fires for a pod on a lost node.

1. Check the pod's node: `kubectl -n mainbus-db get pod <pod> -o wide` and
   `kubectl get nodes -o wide`. If the node is NotReady, follow
   `MainBusNodeNotReady` and do not delete the pod: the steps below cannot
   reach it.
2. Check that there is a new primary and that the other instances are ready:
   `kubectl -n mainbus-db get pods -L cnpg.io/instanceRole` and
   `kubectl -n mainbus-db get cluster platform`.
3. Check whether PostgreSQL has stopped:
   `kubectl -n mainbus-db exec <pod> -c postgres -- ps -eo pid,ppid,stat,cmd`.
   It has when the only processes are `/controller/manager` as PID 1 and
   `[postgres] <defunct>`.
4. Confirm it in the log, which shows "shut down", then "This is the former
   primary instance", then an error after 30 seconds:

   ```sh
   kubectl -n mainbus-db logs <pod> -c postgres \
     | grep -E 'Database cluster state|former primary|failed waiting for all runnables'
   ```
5. Wait: the kubelet ends the pod 30 minutes after the delete, and a
   replacement follows. To end it sooner, only when step 3 shows that
   PostgreSQL has stopped, run
   `kubectl -n mainbus-db delete pod <pod> --grace-period=1`.

   > **Warning:** Never use `--force`. Rehearse the early delete on a
   > non-production installation before you use it.

### MainBusDatabaseReplicationDegraded

The primary streams to fewer replicas than the Cluster has, for 5 minutes: one
replica is down or no longer follows. A failover has fewer candidates, and
synchronous writes, if configured, wait. The alert is silent without a primary
(`MainBusDatabaseNoPrimary`) and while a node is cordoned.

1. Read the streaming replicas and the replication slots:
   `kubectl cnpg status platform -n mainbus-db`.
2. Read the logs of the replica that does not stream: `could not connect to
   the primary server`, or a WAL segment already removed.
3. If the replica is not ready either, follow
   `MainBusDatabaseInstanceNotReady`.

### MainBusDatabaseReplicationLagging

A replica has been behind its primary for 5 minutes and has replayed nothing
for over 300 seconds. A failover to it would lose what it has not replayed.

1. Read the lag per replica, in bytes and time:
   `kubectl cnpg status platform -n mainbus-db`.
2. Check the replica's node: CPU, disk (`NodeDiskIOSaturation`) and the state
   of its Longhorn volume.
3. Look in the replica's logs for a long query that holds replay back
   (`hot_standby_feedback`, `max_standby_streaming_delay`).

### MainBusDatabaseMetricsMissing

A ready database instance has exported its database metrics on fewer than half
of its scrapes, for 5 minutes. The backup and replication alerts and the
dashboards cannot see that instance. `MainBusDatabaseNoPrimary` does not
depend on these metrics.

1. Check that the instance is scraped at all: the target `mainbus-db/platform`
   in Prometheus (`up`).
2. From a node, read its metrics several times:

   ```sh
   curl -s http://<podIP>:9187/metrics | grep -c '^cnpg_pg_'
   ```

   A count of 0 on some runs and not on others means that the instance
   answers with part of its metrics.
3. Read the instance's log: `kubectl -n mainbus-db logs <pod> -c postgres |
   grep -i -E 'collector|metrics|error'`.
4. Check for `MainBusDatabasePodStuckTerminating`. While a former primary
   hangs, CloudNativePG updates the Cluster several times a second, and a
   scrape in between comes back short. It ends with the cause.

### MainBusBackupGatewayDown

No pod of the backup gateway (`mainbus-backup/backup-gateway`) is ready.
Longhorn's volume backups, the platform database's WAL and base backups and
the etcd snapshots cannot leave the cluster. The alert does not see the object
store behind the gateway.

1. Look at the pods and their logs:
   `kubectl -n mainbus-backup get pods,events`.
2. Check its Secrets (`backup-store`, `backup-encryption`, `backup-gateway`):
   `kubectl -n flux-system get kustomization backup-secrets backup`.

### MainBusBackupObjectLockMissing

On Hetzner Cloud and AWS, stages `pre` and `prod`, the CronJob
`mainbus-backup/backup-object-lock` checks the backup bucket every day at
06:30 UTC: the bucket has Object Lock, its default retention is `COMPLIANCE`
for at least 14 days (`mainbus_backup_object_lock_days`), and a recent object
carries the lock. The alert fires when the newest run failed, or when none has
succeeded for 26 hours.

Without the lock, one stolen key of the backup project can delete every
backup.

1. Read what the last run said. Each `FAIL:` line names the reason:

   ```sh
   kubectl -n mainbus-backup get jobs -l app.kubernetes.io/name=backup-object-lock
   kubectl -n mainbus-backup logs job/<the newest>
   ```
2. `no Object Lock configuration` or `has no Object Lock`: the bucket was
   created without it.
   - Hetzner Cloud: this cannot be changed. Create a new bucket with Object
     Lock in the backup project, set `backup_store.bucket` to it and run
     `mainbus up` ([Buckets](hcloud.md#the-buckets)). The old bucket keeps
     the old backups until their retention ends.
   - AWS: turn it on in the S3 console (Properties, Object Lock), with
     versioning on, then run `mainbus up` ([Buckets](aws.md#the-buckets)).
3. `not COMPLIANCE` or `fewer than 14`: the default retention was changed. Run
   `mainbus up`, which sets it back.
4. `is not locked in COMPLIANCE mode`: the object was written while the
   default retention was not set. Check step 3, then run the CronJob again
   after the next backup.
5. HTTP 403, `SignatureDoesNotMatch` or no answer: check the key
   `backup-store` and the store itself
   ([The store](backups.md#the-store)). With a wrong key,
   `MainBusDatabaseArchiveFailing` fires too.
6. After the fix, run the check once by hand and read its log. The alert
   clears when it succeeds:

   ```sh
   kubectl -n mainbus-backup create job --from=cronjob/backup-object-lock backup-object-lock-manual
   ```

The CronJob is suspended on stage `lab` and on libvirt, where the alert never
fires.

### MainBusIngressDown

No Traefik pod (`kube-system/rke2-traefik`) is ready on any node. No tool and
no customer application answers, through the public address or the VPN. Alerts
still reach the operator, because Alertmanager does not send through Traefik.
One node's missing pod does not fire this alert: the pods on the other nodes
serve its traffic.

1. Look at the pods, their events and logs: `kubectl -n kube-system get pods
   -l app.kubernetes.io/name=rke2-traefik -o wide`.
2. Check for a failed change of its values: `kubectl -n kube-system get
   helmchartconfig rke2-traefik`, the install Job (`kubectl -n kube-system get
   jobs | grep traefik`), and the last change to
   [platform/traefik/helmchartconfig.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/traefik/helmchartconfig.yaml).
3. Check the nodes: `kubectl get nodes`, then
   [Node maintenance](maintenance.md).

### MainBusIngressErrorsHigh

A platform service has answered more than 5% of its requests with a server
error for 10 minutes. The label `service` names the backend as
`<namespace>-<service>-<port>@kubernetes`. Customer applications never fire
this alert.

1. Look at the backend's pods and logs: `kubectl -n <namespace> get
   pods,events`. A 502 or 504 means that Traefik cannot reach them (a pod
   restarting, a NetworkPolicy); a 500 comes from the application.
2. Check what it depends on: the platform database, and authentik for a tool
   that signs in through it.
3. If every platform service fails at once, read Traefik's logs.

### MainBusIngressNoAvailableServer

Traefik answered at least 20 requests in 5 minutes with its own 503 "no
available server": the Service behind a host had no ready endpoint. The alert
cannot name the host, and it counts platform tools and customer applications
alike. For a platform host, `MainBusIngressBackendUnavailable` names it.

During `mainbus maintain` a tool with one replica (Forgejo, Vaultwarden,
wg-portal) moves and answers 503 for about 10 to 45 seconds, so this alert may
fire in the maintenance window and resolve 5 minutes later.

1. Find the backend that had no ready pod. In Grafana's Explore:

   ```
   min_over_time(kube_deployment_status_replicas_available{namespace=~"mainbus-.+|c-.+"}[15m]) == 0
   ```

   and `kubectl get endpointslices -A` for a slice without ready endpoints.
2. For a platform tool, read its pods' events and logs. Its own Down alert
   fires after 5 minutes; for authentik, see `MainBusAuthentikInterrupted`.
3. A customer application with no ready pod is the customer's to fix.
4. If every backend fails at once, check Traefik's logs and the nodes
   (`kubectl get nodes`).

### MainBusIngressBackendUnavailable

The Service behind a platform host has had no ready endpoint for 2 minutes.
Traefik answers every request to that host with 503 "no available server". A
tool that moves during `mainbus maintain` takes up to about 45 seconds and
does not fire it.

1. See which pods are behind the Service and why they are not ready:
   `kubectl -n <namespace> get pods,endpointslices,events`.
2. Check the component's own alerts: its Down alert,
   `MainBusPlatformContainerNotReady`.
3. After a change, check that the Service's selector still matches the pods'
   labels: `kubectl -n <namespace> get svc <service> -o yaml`.

### MainBusCustomerQuotaNearlyFull

A customer namespace uses over 90% of one of its quotas. Its next pod or
volume will be refused.

1. See which quota: `kubectl -n <namespace> describe resourcequota`.
2. The customer frees resources or asks for more.
3. The operator raises the quota within the plan's ceiling
   (`customer_namespaces` in `environment.yml`, see
   [Environments](environments.md)), or offers a larger plan.

### MainBusCustomerVolumeFillingUp

A volume in a customer namespace has under 10% free.

1. Find the claim: `kubectl -n <namespace> get pvc`.
2. The customer deletes data or asks for a larger volume.
3. Before the operator grows it, check that Longhorn has room
   (`MainBusLonghornDiskFillingUp`).

### MainBusCustomerPodCrashLooping

A container of the customer's application has been crash looping for 15
minutes. It is the customer's to fix. The alert is recorded in Grafana and not
sent.

1. See the last state and the exit code:
   `kubectl -n <namespace> describe pod <pod>`.
2. Read the container's logs in Grafana, or with `kubectl -n <namespace> logs
   <pod> --previous`.

### MainBusCustomerCertificateExpiringSoon

The certificate chain Traefik serves for a customer's host expires in under 14
days, whoever issued it. The alert is recorded in Grafana and not sent.

- **A certificate of the customer's own Issuer:** cert-manager cannot renew
  it. The customer reads the Certificate's conditions in its namespace.
- **A TLS Secret written by hand:** nothing renews it. The customer replaces
  it ([customer namespaces README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/customer-namespaces/README.md)).
- **A certificate of `mainbus-ca`:** the operator follows
  `MainBusPlatformCACustomerCertificateOverdue`, which fires first.
- **`MainBusIngressCertificateExpiringSoon` fires at the same time:** the
  platform CA's intermediate is the cause. The operator runs `mainbus up`,
  which renews it.

With certificates that live less than 14 days, such as Let's Encrypt's 6-day
profile, this alert is always active and means nothing.

### MainBusCustomerCertificateRenewalOverdue

A Certificate of the customer's own Issuer is past its renewal time, more than
halfway from it to its expiry: cert-manager keeps failing to renew it. A
90-day certificate renewed at 30 days left fires at 15. It is the customer's
to fix. The alert is recorded in Grafana and not sent.

1. Read the Certificate's conditions and its last CertificateRequest:
   `kubectl -n <namespace> describe certificate <name>`.
2. Check its Issuer: an ACME account, or a DNS or HTTP challenge that no
   longer passes.

### MainBusPlatformCACustomerCertificateOverdue

A customer's Certificate of the ClusterIssuer `mainbus-ca` is past its renewal
time, more than halfway from it to its expiry. Issuing it is the platform's
task: cert-manager or the CA cannot sign it.

1. Read the Certificate's conditions and its last CertificateRequest:
   `kubectl -n <namespace> describe certificate <name>`. If it was refused
   because of the Certificate itself, such as a name the policy does not
   admit, tell the customer.
2. Read cert-manager's logs and the issuer's Ready condition:
   `kubectl describe clusterissuer mainbus-ca`.
3. If the platform's own Certificates fail too, the CA is the cause
   ([the platform CA's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ca/README.md)).

### MainBusCustomerVolumeBackupTooOld

The volume of a customer's claim (class `longhorn`) has had no backup for over
26 hours while attached, or is over 26 hours old and has never had one. The
nightly backups run at 02:00, and at 03:00 on Sundays. A restore of that claim
would lose everything written since its last backup. The dashboard Customer
backups lists every claim.

The alert covers customer claims only. Check the backups of Forgejo's and
Vaultwarden's volumes yourself
([What to check yourself](monitoring.md#what-to-check-yourself)).

A volume that is detached at 02:00, because its application is scaled to zero
or a short daily job uses it, is skipped that night. With an older backup, it
fires once it has been attached for 10 minutes.

For the operator:

1. Read the volume's last backup:

   ```sh
   kubectl -n longhorn-system get volumes.longhorn.io <volume> \
     -o jsonpath='{.status.lastBackup} {.status.lastBackupAt}{"\n"}'
   ```
2. Look for a Backup in state `Error`, then read its `status.error`:

   ```sh
   kubectl -n longhorn-system get backups.longhorn.io \
     -o custom-columns=NAME:.metadata.name,VOLUME:.status.volumeName,STATE:.status.state,CREATED:.status.backupCreatedAt \
     | grep <volume>
   ```
3. Check the way out: `MainBusBackupGatewayDown`, the backup target
   (`kubectl -n longhorn-system get backuptargets.longhorn.io`) and
   `backup-daily` in the longhorn-manager logs.
4. A failed night is not retried before the next 02:00. After the fix, back
   the volume up by hand, in Longhorn's UI or with a VolumeSnapshot of the
   claim (class `longhorn-offsite`).

The customer has nothing to do, and can take a VolumeSnapshot for a copy now
([Customer manual](customer-manual.md#your-data-backups-snapshots-and-databases)).

### MainBusCustomerDatabaseArchiveFailing

A customer database (a CloudNativePG Cluster in a `c-*` namespace) has failed
to archive its WAL for 30 minutes. Point in time recovery ends at the last
archived WAL, and the waiting WAL fills the database's volume until the
database stops.

For the operator:

1. Read the reason, then the log of the container `plugin-barman-cloud` in the
   primary:

   ```sh
   kubectl -n <namespace> get cluster <cluster> \
     -o jsonpath='{.status.conditions[?(@.type=="ContinuousArchiving")].message}{"\n"}'
   ```
2. Check the way out: `MainBusCustomerBackupGatewayDown`,
   `MainBusBackupGatewayDown` and the store behind both.
3. On a rebuilt installation, a Cluster that came back from Git refuses to
   archive into an archive that is not empty. Follow
   [Customer data](backups.md#customer-data).

For the customer: check the ObjectStore and the Secret `db-backup` it names
(the key, `endpointURL`, `destinationPath`). When the operator replaces the
key, update it in your repository.

### MainBusCustomerDatabaseBackupTooOld

A customer database's newest completed base backup is over 26 hours old, or
there has never been one. Without a recent base backup a recovery takes
longer; without any, the archive alone cannot restore the database.

For the operator: read the phase and error of the last Backups with
`kubectl -n <namespace> get backups,scheduledbackups`, then follow
`MainBusCustomerDatabaseArchiveFailing`, whose causes stop base backups too.

For the customer:

- A Cluster needs a ScheduledBackup of its own, daily at 00:30 for example
  ([Customer manual](customer-manual.md#your-data-backups-snapshots-and-databases)).
  A recovery Cluster kept for more than a day needs one too, or should be
  deleted.
- A failed Backup is not retried before its next schedule. After the fix, make
  one by hand: a Backup with `method: plugin`.

### MainBusCustomerVolumeSnapshotFailing

A VolumeSnapshot in a customer namespace has had an error and has not been
ready for 30 minutes. With the class `longhorn-offsite` a snapshot is a backup
to the backup store, so the causes are the same as for a backup.

For the operator:

1. Read the error and the events:
   `kubectl -n <namespace> describe volumesnapshot <name>`, then its
   VolumeSnapshotContent.
2. Check the Longhorn backup it made (`kubectl -n longhorn-system get
   backups.longhorn.io`) and the backup gateway, as in
   `MainBusCustomerVolumeBackupTooOld`.

For the customer: check that the source claim exists and is bound in the same
namespace. Once the cause is fixed, delete the failed snapshot and take
another. A snapshot refused as Forbidden is over the quota and does not fire
this alert.

### MainBusCustomerBackupGatewayDown

No pod of the customer backup gateway
(`mainbus-backup/customer-backup-gateway`) is ready. Customer databases cannot
archive WAL or take base backups. The platform's backups use another gateway
and are not affected.

1. Look at the pods and a pod's logs: `kubectl -n mainbus-backup get
   pods,events -l app.kubernetes.io/name=customer-backup-gateway`. It refuses
   to start with an empty key.
2. Check its Secrets (`customer-backup-gateway`, `backup-store`,
   `backup-encryption`): `kubectl -n flux-system get kustomization
   backup-secrets customer-backup`.
3. If the Secret `customer-backup-gateway` is missing after an upgrade, run
   `mainbus secrets-init -e <env>`, then commit and push it.

### MainBusMetricsRetentionCutBySize

Prometheus reached its size limit (80% of `metrics.volume_gib`, see
[The `metrics` section](environments.md#the-metrics-section)) and deleted its
oldest data before `metrics.retention`. Nothing is down, but the dashboards'
longest ranges come back short.

1. See how much it holds in Grafana: compare
   `prometheus_tsdb_retention_limit_bytes` with
   `prometheus_tsdb_storage_blocks_bytes` plus
   `prometheus_tsdb_wal_storage_size_bytes`. The days it still has are
   `(time() - prometheus_tsdb_lowest_timestamp_seconds) / 86400`.
2. Find why it grew: `prometheus_tsdb_head_series` and
   `rate(prometheus_tsdb_head_samples_appended_total[1h])` over the last
   weeks. A jump after a new component is real growth. A jump from one target
   (`topk(10, count by (job) ({__name__=~".+"}))`) can be a label that should
   not be there.
3. Drop the series that should not be there, or grow the volume through Git,
   the claim first and the limit second
   ([the metrics README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-metrics/README.md)).

### MainBusLogsStoreWriteFailing

Loki has failed to write to its object store (`logs.bucket` at
`backup_store.endpoint`) for 15 minutes. Nothing is lost yet: Loki keeps the
logs in memory and on its volume, and retries. But both fill up, and a Loki
that restarts now does not start until the store answers, while Alloy drops
what it cannot push.

1. See what the store answers. In Loki's log:

   ```sh
   kubectl -n mainbus-monitoring logs loki-0 -c loki | grep -E 'failed to flush|S3'
   ```

   and in Grafana:

   ```
   sum by (status_code) (rate(loki_s3_request_duration_seconds_count{operation="S3.PutObject"}[5m]))
   ```
2. **500 with `request send failed`:** the store does not answer. The backups
   may fail with it (`MainBusDatabaseArchivingStalled`).
   - Hetzner Cloud: check the status page for Object Storage in
     `backup_store.region`. AWS: check S3's in `aws.backup_region`.
   - Local environment: check that the backup store VM runs (`virsh list`,
     and `systemctl status garage` on it).
3. **403:** the store refuses Loki's key. Store the right key, then commit and
   push it:
   - Hetzner Cloud and AWS: `logs-store` is a key you typed in, the cluster
     project's or the IAM user `mainbus-<env>-logs-store`'s.

     ```sh
     mainbus secret-set -e <env> --file clusters/<env>/secrets/monitoring/logs-store.sops.yaml --force
     ```
   - Local environment: it is a copy of `backup-store`, which `mainbus
     secret-set` of `clusters/<env>/secrets/backup/backup-store.sops.yaml`
     rewrites too.

   Then restart Loki, which reads the key only when it starts:

   ```sh
   flux -n flux-system reconcile kustomization monitoring-secrets --with-source
   kubectl -n mainbus-monitoring rollout restart statefulset loki
   kubectl -n mainbus-monitoring rollout status statefulset loki --timeout=10m
   ```
4. **404 `NoSuchBucket`:** the bucket is missing, or has another name than
   `logs.bucket`. Run `mainbus up`, which creates it (Buckets on
   [Hetzner Cloud](hcloud.md#the-buckets) and [AWS](aws.md#the-buckets)).

Once writes succeed again, the waiting logs go out on their own and the alert
clears. More about the store:
[Loki's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/monitoring-logs/README.md).

### MainBusLonghornVolumeDegraded

A Longhorn volume has had fewer healthy replicas than `storage.replicas` for
30 minutes. It still serves its workload; losing one more replica may fault
it. While a node reboots in `mainbus maintain` this is normal for a few
minutes: Longhorn waits 10 minutes for the node before it rebuilds the replica
elsewhere.

1. Read the volume's state and its replicas:

   ```sh
   kubectl -n longhorn-system get volumes.longhorn.io <volume> \
     -o jsonpath='{.status.robustness} {.status.state}{"\n"}'
   kubectl -n longhorn-system get replicas.longhorn.io -l longhornvolume=<volume> -o wide
   ```
2. If a node is down or cordoned (`kubectl get nodes`), fix the node first.
   Longhorn rebuilds when it returns or, after the wait, on another node.
3. Check that a node has room for a replica:
   `kubectl -n longhorn-system get nodes.longhorn.io`. Longhorn keeps 15% of
   each data disk free and refuses new replicas below that.
4. If a rebuild keeps failing, read the longhorn-manager logs on the node of
   the new replica.

### MainBusLonghornVolumeFaulted

A Longhorn volume has no healthy replica: its workload cannot read or write
it. The labels name the claim; if a platform component uses it, that component
is down too.

1. Read the volume's state as for `MainBusLonghornVolumeDegraded`, and its
   conditions: `kubectl -n longhorn-system describe volumes.longhorn.io
   <volume>`.
2. Bring back the nodes that hold its replicas. By default Longhorn salvages a
   faulted volume from its last healthy replicas by itself.
3. Otherwise restore it:
   - Class `longhorn`: from its backup ([Backups and restore](backups.md)).
   - Class `longhorn-nobackup`: monitoring and the Mail Relay's queue are
     rebuilt empty; the platform database is restored from its own backup
     ([its README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/README.md)).

### MainBusLonghornDiskFillingUp

A node's Longhorn data disk (`/var/lib/longhorn`) has under 25% free. Longhorn
promises volumes up to twice the size of the disk, so a volume can still have
room while the disk does not. Under about 10% free, Longhorn places no new
replica there, and a rebuild after a lost node has nowhere to go. When the
disk is full, every replica on it fails.

1. See the disk as Longhorn does, in bytes (total, free, promised):

   ```sh
   kubectl -n longhorn-system get nodes.longhorn.io <node> \
     -o jsonpath='{range .status.diskStatus.*}{.storageMaximum} {.storageAvailable} {.storageScheduled}{"\n"}{end}'
   ```
2. Find the largest replicas, on the node:
   `du -sh /var/lib/longhorn/replicas/* | sort -h | tail`. With its snapshots
   a replica can be larger than its claim.
3. Make room: delete old snapshots and claims nobody uses, or add nodes, or
   give new nodes larger data Volumes (`hcloud.volumes.data_gb`, see
   [Nodes](hcloud.md#the-nodes)). Lowering
   `storageOverProvisioningPercentage` stops new promises but frees nothing.

### MainBusCertificateNotReady

A platform Certificate has not been Ready for 15 minutes: cert-manager cannot
issue or renew it. A certificate that is still valid keeps working. A new one,
for a new component or hostname, does not exist yet, so that host has no TLS.

1. Read the reason in the Certificate and its latest CertificateRequest:
   `kubectl -n <namespace> describe certificate <name>`.
2. Check that the issuer `mainbus-ca` is Ready (`kubectl get clusterissuer`)
   and that the platform CA's intermediate is valid
   ([the platform CA's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ca/README.md)).
3. Check cert-manager: `kubectl -n cert-manager get pods` and the controller's
   logs.

### MainBusCertificateExpiringSoon

A platform Certificate expires in under 14 days. cert-manager renews it at a
third of its lifetime (30 days for the default 90), so the renewal has been
failing for over two weeks. When it expires, the component's HTTPS fails.

1. Find the reason as for `MainBusCertificateNotReady`.
2. After the fix, renew right away: `cmctl renew -n <namespace> <name>`, or
   delete its Secret so that cert-manager issues a new one.

### MainBusRKE2CertificateExpiringSoon

A certificate that RKE2 serves on a node expires in under 30 days. The label
`instance` is the node; `component` is `kube-apiserver`, `supervisor`,
`kubelet`, `kube-controller-manager`, `kube-scheduler` or `etcd`.

RKE2 makes a node's certificates for one year and renews those with 120 days
or fewer left, but only when it starts. So RKE2 has not started on this node
for at least 90 days, and `MainBusNodeMaintenanceOverdue` has been firing.
When the certificates expire, the other nodes refuse this one.

1. List the node's certificates, on the node:
   `rke2 certificate check --output table`.
2. See when RKE2 last started, on the node:
   `systemctl show rke2-server -p ActiveEnterTimestamp`.
3. Run `mainbus maintain -e <env>`. It reboots a node, and so renews the
   certificates, only when it installs something. For a node that it does not
   reboot, restart RKE2 in the maintenance window, one server at a time:
   `systemctl restart rke2-server` on the node. Wait until the node is Ready
   and etcd is healthy before the next one. The running pods stay.
4. Repeat step 1. The alert clears within 2 minutes.
5. If the certificates have already expired, stop RKE2 and run
   `rke2 certificate rotate`, one server at a time, as RKE2's documentation
   describes.

### MainBusIngressCertificateExpiringSoon

The certificate chain Traefik serves for a platform host expires in under 21
days. Either cert-manager has failed to renew the host's certificate for over
a week, or the platform CA's intermediate is running out, which only
`mainbus up` renews. When either expires, the tool's HTTPS fails for every
client, and the API server's sign-in through authentik with it.

1. Find which certificate it is. From a node, run the first command and pass
   each certificate it prints to the second:

   ```sh
   openssl s_client -connect <traefik-vpn address>:443 -servername <host> -showcerts </dev/null
   openssl x509 -noout -subject -enddate
   ```
2. **The intermediate:** run `mainbus up -e <env>`, which renews it and
   re-issues every certificate of `mainbus-ca`
   ([the platform CA's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/mainbus-ca/README.md)).
3. **The host's certificate:** follow `MainBusCertificateNotReady`.
4. **The Secret holds a fresh certificate but Traefik serves an old one:**
   compare the Secret's `tls.crt` with step 1, then restart Traefik:
   `kubectl -n kube-system rollout restart ds rke2-traefik`.
5. **The certificate is not the platform's:** a customer's Secret names the
   platform's host. See
   [the customer namespaces README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/customer-namespaces/README.md).

### MainBusIngressCertificateExpiryImminent

The certificate chain Traefik serves for a platform host expires in under 7
days; `MainBusIngressCertificateExpiringSoon` has been firing for two weeks.
If the platform CA's intermediate is the cause, every platform host fails at
once when it expires. Act now:

1. Find which certificate it is, with step 1 of
   `MainBusIngressCertificateExpiringSoon`.
2. For the intermediate, run `mainbus up -e <env>`. It needs the root key from
   the workstation.
3. For the host's certificate, follow `MainBusCertificateNotReady`.

### MainBusCertificateChecksBlind

A certificate probe has read no certificate for 30 minutes, or one of the two
probe jobs has no target. The expiry alerts that read it cannot fire. The
labels name the probe: `certificates/rke2` with the node and the component, or
`certificates/ingress` with the host.

1. See which probes fail, in Grafana's Explore:
   `probe_success{job=~"certificates/.+"}` and
   `probe_ssl_earliest_cert_expiry`.
2. One RKE2 component on one node: check that it runs there
   (`kubectl get pods -n kube-system -o wide`, `journalctl -u rke2-server` on
   the node). Every component of a node: check that node's Alloy pod.
3. Ingress hosts: check Traefik on the probing node (`MainBusIngressDown`) and
   that cluster DNS resolves `traefik-vpn.kube-system.svc`.
4. A whole job: check the `alloy` pods' logs for a refused configuration, and
   Alloy's remote write (`MainBusCoreChecksBlind` fires as well).

### MainBusCNPGOperatorDown

The CloudNativePG operator has had no ready pod for 10 minutes. The databases
keep serving, but nothing manages them: no failover when the primary's node is
lost, no scheduled base backup, no change to a Cluster or a role.

1. Look at the pod and its logs: `kubectl -n cnpg-system get pods,events`.
2. After a node loss, a Pending pod needs a node with room. The operator runs
   one replica.
3. For a crash after an upgrade, check the HelmRelease:
   `flux get hr -n cnpg-system`.

### MainBusFluxNotReady

A Flux object (a Kustomization, a HelmRelease, a source) has not been Ready
for 20 minutes, for a reason other than waiting for a dependency. What Git
says is not applied there, and whatever depends on it waits.

1. Read the message, which names the cause:
   `flux get all -A --status-selector ready=false`, or Headlamp's Flux plugin.
2. Kustomization: `flux events --for Kustomization/<name> -n flux-system`.
   HelmRelease: `flux get hr -n <namespace>` and the chart's pods.
3. Source: check the GitRepository's deploy key, or that the chart repository
   can be reached (`flux get sources all -A`).
4. After the fix: `flux reconcile kustomization <name> --with-source`.

### MainBusFluxSuspended

A Flux object has been suspended for a day. Nothing in Git reaches it, a
release's upgrades included. The usual cause is a restore, which suspends
objects on purpose ([Backups and restore](backups.md)) and left one suspended.

1. Find it in the alert's labels, or in the SUSPENDED column of
   `flux get all -A | grep -w True`.
2. If the work is done, resume it: `flux resume kustomization <name>`, or
   `flux resume helmrelease <name> -n <namespace>`.

### MainBusNodeMaintenanceOverdue

A node has run for 40 days without a reboot, so it has missed a monthly
maintenance window. Nodes never update or reboot by themselves. Its security
updates wait, it runs the kernel of its last boot, and RKE2 has not renewed
its certificates.

1. Run `mainbus maintain -e <env>` ([Node maintenance](maintenance.md)), in
   the window, or sooner for a security fix.
2. `mainbus maintain` reboots a node only when it installed something. If a
   node keeps its uptime, check that `transactional-update` found nothing and
   that the node's RKE2 is the release's version.
3. If `mainbus maintain` stops at a node, see
   [When a run stopped](maintenance.md#when-a-run-stopped).

### MainBusNodeCordonedTooLong

A node has been cordoned for an hour. `mainbus maintain` cordons a node for
about 10 minutes, so this is usually a run that failed and left the node
cordoned on purpose, or a cordon by hand that was never undone.

> **Warning:** While any node is cordoned, these alerts are silent for the
> whole cluster: `MainBusDatabaseInstanceNotReady`,
> `MainBusDatabaseReplicationDegraded` and the DaemonSet part of
> `MainBusPlatformWorkloadDegraded`. For the cordoned node,
> `MainBusNodeNotReady` and `MainBusPlatformContainerNotReady` are silent too.

1. Find the node (`kubectl get nodes`, `SchedulingDisabled`) and, for a failed
   run, its output ([When a run stopped](maintenance.md#when-a-run-stopped)).
2. Check by hand what the silent alerts watch:

   ```sh
   kubectl -n mainbus-db get cluster          # ready instances
   kubectl get ds -A                          # ready against desired
   kubectl get pods -A -o wide --field-selector spec.nodeName=<node>
   ```
3. Finish or undo the work: run `mainbus maintain` again, or `kubectl uncordon
   <node>` once the node is healthy.

### MainBusNodeNotReady

A node that nobody cordoned has not been Ready for 5 minutes. One etcd member
is gone, the Longhorn volumes on it are degraded, and its pods move to other
nodes after 60 seconds (`rke2_server_pod_eviction_seconds`); tools with one
replica and a volume take longest. With three nodes, the cluster cannot lose
another one.

1. Read the node's conditions and its last heartbeat:
   `kubectl get nodes -o wide` and `kubectl describe node <node>`.
2. If you can reach it, read `journalctl -u rke2-server` (or `rke2-agent`) on
   the node, and check its disk and memory.
3. If you cannot, and it is not back within 5 minutes of its network or power,
   reset it: the provider's console, or `virsh reset` in the local
   environment. A node cut off from the network can hang until it is reset
   ([A node cut off from the network](maintenance.md#a-node-cut-off-from-the-network)).
   CloudNativePG has already failed over, and the old primary rejoins as a
   replica.
4. If it does not come back, rebuild it:
   `mainbus rebuild -e <env> --node <node>`
   ([Rebuild a node](maintenance.md#rebuild-a-node)).

### MainBusPlatformContainerOOMKilled

A container of the platform reached its memory limit, was killed and
restarted. What it served failed until it was back; a tool with one replica
(Forgejo, Vaultwarden) was unreachable. The alert fires at once and resolves
10 minutes after the restart.

1. Read the last state, the limit and the restart count: `kubectl -n
   <namespace> describe pod <pod>`. Several restarts in a row are a loop, and
   `KubePodCrashLooping` follows.
2. Compare the pod's memory with its request and limit in Grafana. A steady
   climb is a leak or a cache; a spike is a burst of work, such as Forgejo's
   `git` processes during a large push or clone.
3. Raise the limit, and the request with it, in the component's values through
   Git, or limit the work in front of it. The component's README records its
   sizing.

A container can sit near its limit without risk, because the working set
includes page cache that the kernel frees first.

### MainBusPlatformWorkloadDegraded

A Deployment, StatefulSet or DaemonSet of the platform had fewer ready pods
than it asks for during more than 5 of the last 15 minutes. The rule counts a
share of the window, so it also catches an outage that comes and goes. It
clears about 10 minutes after the outage ends. DaemonSets count only while no
node is cordoned.

1. Look at the pods, their logs and the replica counts: `kubectl -n
   <namespace> get pods,events` and `kubectl -n <namespace> describe <kind>
   <name>`.
2. If a pod restarts, check its memory first
   (`MainBusPlatformContainerOOMKilled`).
3. For a rollout that does not finish: `kubectl -n <namespace> rollout status
   <kind>/<name>`, and the HelmRelease (`flux get hr -A`).
4. If a DaemonSet is short on one node, check that node
   (`MainBusNodeNotReady`, `kubectl describe node`).

### MainBusPlatformContainerNotReady

A container of the platform has been running, or waiting to run, without being
ready for 5 minutes. The alert also covers pods that no workload owns: the
platform database's instances and the control plane's static pods. Pods younger
than 15 minutes and pods on a cordoned node do not count.

1. Read the readiness probe's failures, the last state and the restarts:
   `kubectl -n <namespace> describe pod <pod>`.
2. Read the container's logs, with `--previous` after a restart.
3. Check its node for memory or disk pressure.

### MainBusAuthentikPoolerQueueing

authentik's database pooler (`mainbus-db/platform-pooler-authentik`) has had
clients waiting for a connection for 2 minutes. The pool was full the whole
time. Every database call of a sign-in waits, and fails after 30 seconds
(`query_wait_timeout`).

A full pool is often a symptom of a CPU at its limit, not the cause. Each
Pooler pod has 10 server connections (`default_pool_size` and
`max_db_connections` in
[pooler-authentik.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/pooler-authentik.yaml)). A larger pool
alone moves the queue to the database.

1. Find the limit in Grafana, dashboard "authentik under load", rows Pooler
   and Pods. If the server connections are at the line `max_db_connections`
   and the server pods' CPU is flat at their worker line, it is authentik's
   CPU. If the platform database's CPU is high, it is PostgreSQL.
2. Check the load: a sign-in storm, or a client that retries without backoff
   (Traefik's request rate to authentik).
3. If you need more web workers, size the pool, `max_connections` and the
   role's limit together, in Git
   ([the platform database's README](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/db/README.md)).

`maxwait` on the dashboard can read 0 while clients wait: it counts only
clients that have already sent a query. The alert cannot fire while
`cnpg_pgbouncer_up` is 0, because the exporter then cannot read the pools.

### MainBusVPNAddressReconcileFailing

On Hetzner Cloud and AWS, the VPN's public address (a Floating IP or an
Elastic IP) moves between the servers with an API call. keepalived elects a
MASTER, and its service `mainbus-vpn-address` assigns the address to itself
when the provider names another holder. Those runs have failed for 2 minutes:
if the server that holds the address fails now, the VPN stays on it. How the
address moves is described for
[Hetzner Cloud](hcloud.md#the-vpn-address-on-the-servers) and
[AWS](aws.md#the-vpn-address-on-the-nodes).

1. On the server the alert names, read the reason:
   `journalctl -u mainbus-vpn-address -n 20`.
2. No token file: run `mainbus up -e <env>`, which writes it.
3. An answer from Hetzner Cloud:
   - `429`: the project's 3600 requests an hour are spent, by all its tokens
     together. Find the loop (a `mainbus` run, a script) and stop it; the next
     run retries.
   - `401` or `403`: the failover token is revoked or expired. Store a new
     one, then run `mainbus up -e <env>`, which writes it to every server
     ([API tokens](hcloud.md#the-tokens)):

     ```sh
     mainbus hcloud-token-set -e <env> --project cluster --kind failover --force
     ```
   - `5xx` or no answer: check status.hetzner.com. Meanwhile, move the address
     by hand with the operator's token:
     `mainbus failover -e <env> --to <node>`.
4. "not the VPN address of provider.yml": the Floating IP named
   `mainbus-<env>-vpn` is not the one `mainbus reserve` recorded. Nothing
   moves until they agree; `mainbus drift -e <env>` says which differs.

On AWS, see also
[Status, drift and failover](aws.md#status-drift-and-failover).

### MainBusVPNAddressUnheld

On Hetzner Cloud and AWS, no server has reported for 2 minutes that the
provider routes the VPN address to it. The VPN is likely unreachable. The
causes are: no keepalived MASTER at all, a MASTER whose reconcile fails
(`MainBusVPNAddressReconcileFailing` fires too), or a holder whose node is down
with no other server taking over.

1. On each server, run `systemctl status keepalived` and
   `cat /run/mainbus/vrrp-state` (MASTER, BACKUP, FAULT or STOP). FAULT means
   that its etcd check fails: etcd has no leader or no quorum. Check it with
   `/etc/mainbus/keepalived/etcd-health http://<node-ip>:2381/health`.
2. If keepalived is stopped, for example by a `mainbus maintain` that did not
   finish ([When a run stopped](maintenance.md#when-a-run-stopped)), start it:
   `systemctl start keepalived`.
3. To move the address now, whatever keepalived says, use the operator's
   token: `mainbus failover -e <env> --to <node>`.

### MainBusVPNAddressServerNotReady

On Hetzner Cloud and AWS, keepalived on this server has been neither MASTER
nor BACKUP for 5 minutes. The VPN still works if another server holds the
address, but there is one server less to take over. A cordoned server is left
out: `mainbus maintain` stops keepalived there before the drain.

1. On the server the alert names, read the state and the reason:

   ```sh
   systemctl status keepalived
   cat /run/mainbus/vrrp-state
   journalctl -b -u keepalived
   ```
2. `FAULT`: the check of the local etcd member fails. Run
   `/etc/mainbus/keepalived/etcd-health http://<node-ip>:2381/health; echo $?`.
   If it does not print 0, repair etcd on this server first
   (`journalctl -u rke2-server`).
3. No state file, or a check that passes by hand while the state is `FAULT`:
   SELinux may not let keepalived run its scripts. Run
   `mainbus up -e <env>`, which gives them their type again.
4. keepalived is stopped, for example by a `mainbus maintain` that did not
   finish ([When a run stopped](maintenance.md#when-a-run-stopped)): start it
   with `systemctl start keepalived`.

`/run/mainbus/vrrp-state` then says MASTER or BACKUP within seconds, and the
alert ends.

### MainBusVPNMetricsMissing

wg-portal has a ready pod, but its metrics have not answered for 10 minutes.
The tunnel may be fine: only the numbers about it are gone. Meanwhile
`MainBusVPNNoPeers` and `MainBusVPNNoHandshakes` cannot fire.

1. Check that the PodMonitor exists and that Flux applied it:
   `kubectl -n mainbus-vpn get podmonitor wg-portal` and
   `flux get kustomizations wg-portal-monitoring`.
2. Check that wg-portal serves its metrics:
   `kubectl -n mainbus-vpn logs deploy/wg-portal | grep metrics` shows
   "started metrics service" with `address=:8787`.
3. Check the network path, from a node or a pod of a platform namespace:
   `curl -s <pod ip>:8787/metrics | head`. The NetworkPolicy
   `mainbus-wg-portal-isolation` admits TCP 8787.
4. Check Alloy: `up{job="alloy"}` and its logs. `MainBusCoreChecksBlind` says
   whether more than this target is missing.

### MainBusVPNNoPeers

A `wg-portal` pod is ready, but it has exported no peer for 15 minutes. Every
installation has at least the operator's peer, so the interface `wg0` is
missing, down or empty, and nobody can connect. `MainBusVPNDown` is silent,
because the pod is ready.

> **Note:** A restart does not fix this. When wg-portal cannot create `wg0`,
> it records the interface as disabled in its database, and starts with it
> disabled from then on.

Its UI is behind the VPN, so use the break-glass path, as for
`MainBusVPNDown`. Run the commands from the code checkout. Rehearse steps 3
and 4 on a non-production installation before you need them.

1. Find out why `wg0` could not be created: `kubectl -n mainbus-vpn logs
   deploy/wg-portal`, also with `--previous`. Look for a node without the
   `wireguard` module, a missing `NET_ADMIN`, an address in use, a database
   error, or `restoring interface state` with `disabled=true`. Fix the cause
   first, or the failure repeats.
2. Confirm that the interface is missing or has no peers:
   `kubectl -n mainbus-vpn exec deploy/wg-portal -c wg-portal -- wg show`.
3. Check whether wg-portal has it disabled. The full answer holds private
   keys, so print only the two fields:

   ```sh
   api() { kubectl -n mainbus-vpn exec -i deploy/wg-portal -c wg-portal -- \
       bash -c "$(cat ansible/roles/vpn_operator_peer/files/api.sh)" api "$@"; }
   api GET /interface/by-id/wg0 </dev/null | sed '$d' | jq '{Disabled, DisabledReason}'
   ```
4. Enable it again. wg-portal then creates `wg0` and restores the peers from
   its database. The last line of the answer is the HTTP status, 200:

   ```sh
   api GET /interface/by-id/wg0 </dev/null | sed '$d' \
     | jq '.Disabled = false | .DisabledReason = ""' | api PUT /interface/by-id/wg0
   ```
5. Run `wg show` again: it lists the interface, its port and its peers. Then
   connect a client with `mainbus vpn-up -e <env>`. The alert resolves one
   scrape later.

If the API refuses, `mainbus up -e <env>` recreates a missing `wg0` and
restores its settings, but does not clear the disabled flag.

> **Warning:** The last resort is to delete the interface through the API and
> let `mainbus up` create it again. The server then has a new key, so every
> client file must be issued again.

The alert also fires when all peers were deleted by hand: create a peer.

### MainBusVPNNoHandshakes

Peers exist, but none has completed a WireGuard handshake for 3 days. A
connected client repeats its handshake about every 2 minutes, so either nobody
has used the VPN, or something between the clients and the pod is broken. The
alert names no peer, because the metrics are stored without the peers' names.

1. Connect the operator's own peer: `mainbus vpn-up -e <env>`. If it works,
   nobody was connected, on a holiday for example. The alert clears; silence
   it if the installation is not in use.
2. See the interface, its port and the latest handshake of each peer:
   `kubectl -n mainbus-vpn exec deploy/wg-portal -c wg-portal -- wg show`. An
   interface with another key than the peers expect refuses them. A missing
   interface is `MainBusVPNNoPeers`.
3. Check that the VPN address reaches the pod.
   - Hetzner Cloud and AWS: `MainBusVPNAddressUnheld`,
     `MainBusVPNAddressReconcileFailing`,
     `MainBusVPNAddressServerNotReady`, and `externalIPs` of the Service
     `wg-portal-wireguard`.
   - Local environment: kube-vip's announcement.
4. Check that the provider's firewall and the nodes' firewall admit the VPN's
   UDP port: 51821 on Hetzner Cloud and AWS, 51820 in the local environment.

### MainBusAuthentikInvariantChanged

Someone other than the operator changed an operator object in authentik. The
labels say who (`actor`), what (`object_kind`, `object`) and how (`action`).
Treat it as a security incident until it is explained. What the rule matches,
and what it cannot see:
[authentik's invariant alerts](#authentiks-invariant-alerts).

1. **Read what the actor did.** In authentik's Admin interface, Events, filter
   by the `actor`. The alert's label `event` is the event's ID.
2. **A `mainbus-*` group or `authentik Admins` changed:** check its members and
   remove anyone who is not the operator. Blueprints restore deleted groups and
   what they declare, but not members.
3. **A group of any other name was created or changed:** customer admins hold
   no right to do that, so find out what the group gives. List every group that
   Git does not declare, with its parents, its privileged ancestors, its
   members and the roles with rights on it:

   ```sh
   { echo "MODE = 'show'"; cat scripts/authentik_customer_rights.py; } \
     | kubectl -n mainbus-authentik exec -i deploy/authentik-worker -- ak shell 2>&1 | grep '^RIGHTS '
   ```

   A group with `mainbus-vpn-users`, `mainbus-admins`, `mainbus-viewers` or
   `customer-admins` among its ancestors makes its members members of them.
   Clear its parents or delete the group, then remove the surplus rights: the
   same command with `MODE = 'revoke'`.
4. **The operator's user changed:** check its groups, sign-in methods and
   tokens.
5. **A customer's user changed** (`object_kind` `authentik_core.user`): open
   the user's page, Groups and Roles.
   - In `mainbus-admins`, `mainbus-viewers`, `authentik Read-only` or
     `authentik Agent-Users`, or with any role but `customer-admin`: take it
     out or delete the user, then read in Events what it read.
     `authentik Read-only` reads every event, mails with recovery links
     included. If an operator's recovery or invitation link was sent while the
     user held the role, treat that account as exposed.
   - In `customer-admins` and not appointed by the operator: ask the customer.
     If it was meant, take the user out and appoint it as the operator.
   - With an operator's name: delete the user and create the real account.
6. **A brand, flow, blueprint or role changed:** the blueprints revert what
   they declare within the hour. Undo anything else by hand.
7. **Find out how it was possible.** Run `mainbus smoke`. It fails on a user
   with a privileged group or role (`RIGHTS FAIL the user ...`) and on every
   right of the role `customer-admin` that the blueprint does not give. A
   permission added by hand is not reverted: remove it with `MODE = 'revoke'`.
   It does not list customer admins, so check those yourself. Then read
   authentik's security advisories for the running version.

A member change of `mainbus-vpn-users` by a customer admin, or of a
`customer-*` group other than `customer-admins`, does not fire when it goes
through the group's `add_user` or `remove_user` request: filling those groups
is the customer admins' task. They can therefore also remove a person from
`mainbus-vpn-users` without an alert. That cuts the person's access to the
password manager and, where the VPN leavers job runs without `-dry-run`, their
VPN peer.

The alert resolves by itself after an hour. That says nothing about the cause.
