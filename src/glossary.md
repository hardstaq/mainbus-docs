# Glossary

The terms these pages use with a meaning of their own. For product names see
[Components](components.md), for hostnames and group names
[Naming](naming.md).

**age recipient.** The public half of an age key. A SOPS file is encrypted
to every recipient its repository's `.sops.yaml` lists; whoever holds a
matching private key reads it ([Secrets](secrets.md)).

**Break-glass.** A way in that does not depend on the usual sign-in: the
certificate kubeconfig for the cluster, the tools' local administrator
accounts while authentik is down
([Identity and access](identity.md#how-each-tool-signs-in-and-its-break-glass)).

**Certified release.** A plain `vX.Y.Z` whose release file has `status:
certified`: it passed the install and restore checks. Stage `prod` runs only
such a tag ([Versions](releasing.md#versions)).

**Customer layer, operator layer.** The operator layer is the operator's
user and groups, the platform namespaces, dashboards and admin accounts,
declared in Git. The customer layer is the `customer-*` groups and what the
customer creates, always below administrator
([Identity and access](identity.md#two-layers-the-operators-and-the-customers)).

**Customer namespace.** A namespace `c-<name>` of the customer's, created
through the MainBus UI and applied from Git, with a quota, a LimitRange and
the customer's priority ([Customer manual](customer-manual.md#your-namespaces)).

**Customer network boundary.** The ClusterNetworkPolicy
`mainbus-customer-boundary`. It keeps customer pods away from the platform,
except for DNS, Traefik's entrypoints and the customer backup gateway
([Security model](security.md#the-customer-boundary-from-the-operators-side)).

**customer-objects.** The Git repository `mainbus-operator/customer-objects`
in the installation's Forgejo. It records the customer namespaces, and Flux
applies them from it. It is not object storage.

**Environment.** One cluster and everything MainBus manages on it, with its
data in the customer's environment repository
([Environments](environments.md)).

**Exposure.** Whether a component is reached through the VPN only (`vpn`,
the default) or also from the internet (`public`): `exposure.<component>`
in `environment.yml` ([Environments](environments.md#the-exposure-section)).

**Generated secret, typed secret.** `mainbus secrets-init` makes a generated
secret from one list in the code. The operator types in a typed secret, such
as a provider's credential ([Secrets](secrets.md#generated-secrets)).

**Groups claim filter.** The profile scope every OIDC application uses. It
puts a `mainbus-*` group other than `mainbus-vpn-users` into a token only
for `akadmin` and the environment's `operator.usernames`
([Identity and access](identity.md#why-customer-administrators-cannot-become-operators)).

**`int.<domain>`.** The subzone reserved for the customer's VPN-only
applications. No platform hostname is under it
([Naming](naming.md#reserved-names)).

**Invariant alert.** `MainBusAuthentikInvariantChanged`: someone other than
the operator changed an operator object in authentik
([Alerts](alerts.md#authentiks-invariant-alerts)).

**Lease `mainbus-run`.** The Lease `flux-system/mainbus-run` that a changing
command holds in the cluster, next to the host lock on the workstation, so
two machines never change one environment at once
([Local environment](local-environment.md#one-run-at-a-time)).

**`mainbus-environment`.** The ConfigMap in `flux-system` that carries the
environment's values to Flux as variables. `mainbus up` refreshes it
([Architecture](architecture.md#how-gitops-is-wired)).

**`<component>-monitoring` Kustomization.** The Flux Kustomization that
applies a component's ServiceMonitor or PodMonitor after both the component
and the monitoring stack, so nothing else waits for monitoring
([Architecture](architecture.md#how-gitops-is-wired)).

**PIV, PIN, PUK.** PIV is the YubiKey applet the operator's cloud tokens are
encrypted to. The PIN unlocks it, and the PUK unblocks a blocked PIN
([Hetzner Cloud](hcloud.md#the-token-ceremony)).

**Preflight.** The checks that `mainbus up`, `rebuild`, `maintain` and
`start` run before they change anything. They stop with one message that
lists every problem
([Local environment](local-environment.md#preflight)).

**Release file.** `releases/vX.Y.Z.yaml`: every pinned version and digest
of one release ([Releases and versions](releasing.md)).

**Run, Build, Handover.** The three ways MainBus is delivered: operated for
the customer (Run), installed and handed over (Build), or the code,
documentation and support (Handover)
([Scope](scope.md#how-it-is-delivered)).

**Service budget.** The rule that the number of services is a budget, like
RAM: a new component must justify the maintenance it adds
([Architecture](architecture.md#cross-cutting-rules)).

**Stage.** `lab`, `pre` or `prod` in `environment.yml`. A missing stage is
`prod`, with its stricter rules ([Environments](environments.md#stage-prod)).

**Structured authentication.** The Kubernetes API server's configuration
file for its OIDC issuers, which it reloads without a restart
([Cluster access](cluster-access.md#how-the-api-server-reaches-authentik)).

**Suite.** One directory of `mainbus test`'s offline tests, run alone with
`mainbus test --suite <name>`.

**`traefik-vpn`.** The ClusterIP Service, at `.44` of the service range,
that is the only way to Traefik's `vpn` entrypoint
([Architecture](architecture.md#reaching-a-tool)).

**VIP.** The virtual address of the Kubernetes API (`api.<domain>`). In the
local environment kube-vip holds it on one server at a time; on a cloud
provider the provider's load balancer takes that role
([Hetzner Cloud](hcloud.md), [AWS](aws.md)).
