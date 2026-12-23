# Architecture

MainBus is built in layers: Ansible creates the machines and the cluster,
and Flux runs everything on the cluster from Git.

## Layers

Each layer is built by the one below and does not reach past it.

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/architecture-layers-dark.svg" alt="MainBus six-layer architecture: Layers 0 to 2 (Provisioning, Machines, Cluster) managed imperatively by Ansible, Layer 3 (GitOps) hand-off via Flux, Layers 4 and 5 (Platform and Services) managed declaratively by GitOps.">
  <img class="diagram-light" src="images/architecture-layers-light.svg" alt="MainBus six-layer architecture: Layers 0 to 2 (Provisioning, Machines, Cluster) managed imperatively by Ansible, Layer 3 (GitOps) hand-off via Flux, Layers 4 and 5 (Platform and Services) managed declaratively by GitOps.">
</figure>

- **Layers 0 to 2 are imperative and run from outside the cluster.** Ansible
  creates the machines, configures the hosts and installs the cluster.
- **Layer 3 is the hand-off.** Ansible's last act is to install the GitOps
  engine and point it at the customer's repository. From then on the
  cluster converges on Git.
- **Layers 4 and 5 are declarative.** GitOps owns them, and almost every
  component lives there.

The rule that follows: anything that can be expressed as a Kubernetes
resource belongs to GitOps. Anything that has to exist before the cluster
does, or outside it (hosts, DNS records at the registrar, firewall rules on
hardware, backups of the cluster itself), belongs to Ansible.

### Why Ansible provisions too

Layer 0 is Ansible as well, not Terraform or OpenTofu, so there is one tool
for every layer below GitOps. A second tool would add state, plans and the
removal of undeclared resources, but MainBus creates only a handful of cloud
resources.

The consequence: Ansible keeps no state, shows no plan and does not remove
what is no longer declared. Every role that creates a resource therefore
also has a path that removes it (`state: absent`, the teardown roles of
`mainbus down`), and drift is checked in check mode.

### What stays with Ansible after the hand-off

A few things live on the nodes or need the workstation. Each is a step of
`mainbus up` ([Local environment](local-environment.md#how-up-works)).

| What | Why not GitOps | Playbook |
|---|---|---|
| The [node firewall](node-firewall.md) | On the nodes, before RKE2 starts | `25-firewall.yml` |
| The API server's trust of authentik: its authentication configuration and the nodes' `/etc/hosts` block ([Cluster access](cluster-access.md)) | Files on the nodes, read by a process on the host network | `45-cluster-access.yml` |
| The platform CA's intermediate ([Security model](security.md#the-platform-ca)) | Signed with a root that never enters the cluster | `42-mainbus-ca.yml` |
| The operator's VPN interface and peer | Created through wg-portal's API; the client file goes to the workstation | `46-vpn-operator.yml` |
| MainBus's own image | Built on the workstation and pushed into the installation's registry | `47-mainbus-image.yml` |

## One installation

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/architecture-installation-dark.svg" alt="One MainBus installation: operator workstation reaching three Leap Micro RKE2 nodes over SSH 22 and API 6443; public ingress and WireGuard VPN entrypoints; Traefik VPN entrypoint (.44) and vpn-dns (.53) serving authentik, Forgejo, Headlamp, Grafana, Vaultwarden, wg-portal and MainBus UI; CloudNativePG, Longhorn, Monitoring, Mail Relay, CI runners, customer namespaces and rclone crypt backup gateway writing ciphertext to the external backup store.">
  <img class="diagram-light" src="images/architecture-installation-light.svg" alt="One MainBus installation: operator workstation reaching three Leap Micro RKE2 nodes over SSH 22 and API 6443; public ingress and WireGuard VPN entrypoints; Traefik VPN entrypoint (.44) and vpn-dns (.53) serving authentik, Forgejo, Headlamp, Grafana, Vaultwarden, wg-portal and MainBus UI; CloudNativePG, Longhorn, Monitoring, Mail Relay, CI runners, customer namespaces and rclone crypt backup gateway writing ciphertext to the external backup store.">
</figure>

The picture shows the [local environment](local-environment.md). The
addresses differ per provider:

| Provider | Ingress | VPN |
|---|---|---|
| Local (libvirt) | An address kube-vip announces | An address kube-vip announces |
| [Hetzner Cloud](hcloud.md#the-vpn-address-on-the-servers) | Hetzner Load Balancer | A Floating IP that keepalived moves between the servers |
| [AWS](aws.md#the-vpn-address-on-the-nodes) | Network Load Balancer | An Elastic IP that the nodes move |

The hostnames are the same everywhere; only the domain differs
([Naming](naming.md#hostnames)).

## Reaching a tool

Every platform tool is behind the mandatory VPN. The path of a request:

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/architecture-request-path-dark.svg" alt="Path of a request through the VPN: laptop WireGuard split tunnel to wg-portal pod over UDP, DNS resolution via vpn-dns (.53) to traefik-vpn (.44), Traefik vpn entrypoint (8444), Ingress, Service and pod.">
  <img class="diagram-light" src="images/architecture-request-path-light.svg" alt="Path of a request through the VPN: laptop WireGuard split tunnel to wg-portal pod over UDP, DNS resolution via vpn-dns (.53) to traefik-vpn (.44), Traefik vpn entrypoint (8444), Ingress, Service and pod.">
</figure>

- **A resolver of its own.** VPN clients ask `vpn-dns`, a CoreDNS Deployment
  separate from the cluster's CoreDNS that every pod depends on. It also
  forwards names outside the platform, because the WireGuard apps on macOS,
  iOS and Android send every query to the tunnel's DNS server
  ([the vpn-dns component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/vpn-dns/README.md)).
  Every address derives from `network.service_cidr` and `vpn.peer_cidr`.
- **Who reaches the `vpn` entrypoint:** wg-portal (every VPN client, as its
  pod), authentik's in-cluster OIDC clients, customer namespaces (for OIDC,
  [Security model](security.md#the-customer-boundary-from-the-operators-side))
  and the nodes, whose API servers fetch authentik's keys
  ([Cluster access](cluster-access.md#how-the-api-server-reaches-authentik)).
- **Per component,** `exposure.<component>` in `environment.yml` is `vpn`
  (the default) or `public`. authentik is always `vpn`
  ([Environments](environments.md#the-exposure-section)).
- **What never depends on the VPN:** Flux and cert-manager (both outbound),
  the admission webhooks and the API VIP.

When the VPN is down, customers reach no tool, and the critical alert
[`MainBusVPNDown`](alerts.md#mainbusvpndown) fires. The operator's way in is
`kubectl` with the certificate kubeconfig through the API VIP, which stays
reachable from `firewall.operator_sources`
([Cluster access](cluster-access.md#break-glass-the-certificate-kubeconfig)).

## Install with one command

One command takes a set of machines to a running platform:

```
mainbus up -e <environment>
```

It provisions the nodes, hardens them, installs the cluster and hands off to
Flux. Flux then brings up storage, PostgreSQL, identity, Git hosting and CI,
the registry, the password manager, monitoring, backups, the VPN and the
MainBus UI, with no manual step in between.

## Environments

An environment is one cluster plus everything GitOps manages on it. Each
customer has one or more, and never shares one with another customer.

An environment's data is not in the code repository. Each customer has one
environment repository, `mainbus-env-<name>`, holding all of its
environments, for example `mainbus-env-local` for the example environment
`local`. What differs between environments is written once there:

```
environments/<env>/inventory/environment.yml   the only configuration file: release, stage, domain,
                                               addresses, hosts, the provider's section, the code's ref
environments/<env>/inventory/group_vars/hypervisor/typed_secrets.yml
                                               the secrets the operator types in (the generated
                                               ones are one list in the code, secrets.md)
environments/<env>/.secrets/                   keys and kubeconfig on the workstation, gitignored
clusters/<env>/                                platform.yaml (the code as a second Flux source,
                                               and its provider's layout) and the encrypted secrets
.sops.yaml                                     that repository's rules only
```

Everything else (`ansible/`, `platform/`, `layouts/`, `releases/`) is shared
code that reads those values. Each cluster reads the code at the ref its
`environment.yml` names, which `mainbus up` publishes.

The tools find an environment by name through a registry of the
repositories' checkouts (`bin/mainbus repo add`, `bin/mainbus locate <env>`),
and every change names it (`mainbus up -e <env>`). Stage `lab` may follow a
code branch. Stages `pre` and `prod` pin a release tag, and `prod` that of a
certified release. [Environments](environments.md) has the details.

### How GitOps is wired

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/architecture-gitops-dark.svg" alt="GitOps wiring: environment.yml populates ConfigMap flux-system/mainbus-environment via mainbus up, which substitutes into clusters/<env>/platform.yaml, layouts/<provider>/*.yaml, platform/<component>/ and SOPS-encrypted secrets decrypted with sops-age.">
  <img class="diagram-light" src="images/architecture-gitops-light.svg" alt="GitOps wiring: environment.yml populates ConfigMap flux-system/mainbus-environment via mainbus up, which substitutes into clusters/<env>/platform.yaml, layouts/<provider>/*.yaml, platform/<component>/ and SOPS-encrypted secrets decrypted with sops-age.">
</figure>

- **Strict substitution.** A `${var}` without a value fails the
  Kustomization. A new or changed value in `environment.yml` reaches Flux
  only when `mainbus up` refreshes the ConfigMap. Before that, a new key
  fails every Kustomization that uses it, and a changed value keeps its old
  value ([Environments](environments.md#how-the-shared-code-reads-it)).
- **Flux reads what is pushed,** not a checkout: the environment repository
  at its branch, and the code at the ref `environment.yml` names
  ([Environments](environments.md#two-sources)).
- **Nothing outside the monitoring stack waits for it.** A Kustomization of
  its own, `<component>-monitoring`, applies a component's scrape objects
  (ServiceMonitor, PodMonitor) after both the component and
  `monitoring-metrics`, and nothing depends on it. A monitoring stack that
  does not become Ready blocks only the scraping, never an installation or a
  restore. `mainbus test` refuses a Kustomization outside the stack that
  depends on it, directly or through another.

## Repository layout

The code repository:

```
mainbus/
  ansible/            Playbooks and roles for layers 0 to 3
  bin/mainbus         Entry point that invokes the compiled Rust CLI
  cli/                The mainbus CLI, in Rust (commands, locking, provider runs, kubeconfig)
  layouts/            The Flux wiring per provider, applied by each environment's platform.yaml
  platform/<dir>/     Manifests and Helm values per component, shared by every environment
  examples/           An environment repository of samples: mainbus test's fixture, the template
  releases/           One bill of materials per release
  rust/               MainBus's own in-cluster programs (UI, VPN leavers, CI runner spawner)
  scripts/            Workstation, resolver, check, release and backup helpers
  tests/              Offline test suites (mainbus test) and live verification scripts
```

It holds no `environments/`, no `clusters/` and no `.sops.yaml`: code and
data change at different speeds and have different readers. Each environment
lives in its customer's environment repository
([Environments](environments.md#environment-repositories)).

## Cross-cutting rules

- **The number of services is a budget, like RAM.** Every service is an
  upgrade cycle, a source of CVEs, a thing to monitor and a thing that can
  break at night. A new component must justify the maintenance it adds, so
  an existing one is used where it covers the need. Forgejo covers Git
  hosting, CI and the registry; Grafana Alloy collects metrics and logs;
  CloudNativePG runs one shared platform database cluster. There is one
  object store, one ingress controller (Traefik, which RKE2 ships) and one
  platform CA (`mainbus-ca`, with its root outside the cluster).
- **Standard protocols.** Components reach each other, and authentik in
  particular, through OIDC, SAML, LDAP, ACME and similar standards, never
  through one product's private API, so any piece can be replaced
  ([why OIDC and not LDAP for people](identity.md#why-oidc-not-ldap)).
- **What MainBus uses, the customer gets.** The Git hosting, CI, registry,
  databases, backups and monitoring that run MainBus are the customer's
  tools too. MainBus's own image lives in the installation's Forgejo
  registry, and the support repository is on the same Forgejo the
  customer's people use. In return, the customer gets MainBus's choices
  (Forgejo, Grafana's stack), set up the way the platform needs them.
- **Easy to adopt.** One sign-in for every tool, every tool linked from the
  MainBus UI, standard clients (`git`, `kubectl`, any OCI client) and
  documentation in the customer's repository.
- **Everything is code, in Git.** No setting exists only in a UI.
- **Idempotent.** Running `mainbus up` twice changes nothing the second
  time.
- **Pinned.** One release file per MainBus release pins every upstream
  version. A customer environment references a certified release, and
  upgrading the platform means moving that reference.
- **Certified releases.** A release is certified after the offline test
  suites (`mainbus test`), the smoke checks on an installation (`mainbus
  smoke`) and the restore drills (`mainbus drill`). Stage `prod` runs only a
  certified release ([Releases and versions](releasing.md)).
- **Recoverable.** The restore drills recover the platform database to a
  point in time and restore an etcd snapshot
  ([Release drills](drills.md)).
- **The customer can leave.** Nothing ties a running environment to its
  vendor: no licence server, documentation in the customer's repository and
  no phone-home to MainBus. The upstream components' own reporting is
  switched off where they have a setting; the exceptions are in
  [Security model](security.md#no-phone-home).
