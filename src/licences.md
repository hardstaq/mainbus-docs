# Licences

The licence of MainBus, the licence of every component it installs, and
what each one asks when an installation changes hands.

## MainBus's own licences

- **The code** ([hardstaq/mainbus](https://github.com/hardstaq/mainbus)) is
  licensed under the GNU Affero General Public License version 3
  (AGPL-3.0), with no additional permissions or terms under its section 7.
  Copyright (c) 2026 Virgil-Cristian Todea (Hardstaq). The full text is the
  repository's
  [LICENSE](https://github.com/hardstaq/mainbus/blob/v0.2.0/LICENSE).
- **Contributions** to the code are accepted under a contributor licence
  agreement ([CLA](https://github.com/hardstaq/cla)); the code repository's
  contributing guide says how.
- **This documentation** ([hardstaq/mainbus-docs](https://github.com/hardstaq/mainbus-docs))
  is licensed under Creative Commons Attribution 4.0 International
  (CC BY 4.0). You may share and adapt it, also commercially, as long as you
  give appropriate credit, link the licence and say if you changed it.
- **Third-party files keep their own licences.** The vendored KubeVirt and
  CDI operator manifests
  (`platform/vms/operators/kubevirt/kubevirt-operator.yaml`,
  `platform/vms/operators/cdi/cdi-operator.yaml`) stay Apache-2.0, the
  dashboards adapted from upstream projects keep theirs (Apache-2.0, and
  CC BY-SA 4.0 for `authentik.json`), as listed in the code's LICENSE.
- **No rights to the names or logos.** Neither licence grants any right to
  use the names Hardstaq or MainBus, or their logos, beyond what is needed
  to describe where the code or the text comes from.

Every dependency that MainBus's own binaries link is compatible with the
AGPL-3.0: the permissive Rust crates (MIT, Apache-2.0, ISC, BSD-3-Clause and
similar; `ring` 0.17.14 is Apache-2.0 AND ISC) and the Rust standard
library. MainBus's two Python files that import GPL-3.0-or-later Ansible code
are compatible too: section 13 of the GPL-3.0 and of the AGPL-3.0 each allow
combining with the other.

## Licences of the components

The tables below cover release v0.2.0: every component that runs in a
customer installation or is delivered to one, and what its licence asks of
MainBus. They list each program's own licence. The packages and libraries
inside third-party images, base layers included, carry their own licences,
which this page does not list in full. The licence text a
program ships is authoritative.

This page is technical information, not legal advice.

## Summary

- **Commercial use.** Every component in v0.2.0 permits commercial use the
  way MainBus uses it: unmodified upstream images and charts, configured by
  Helm values, manifests and API calls.
- **MainBus's own code.** No dependency forces a licence on it. The Rust
  services link only permissive crates, and the CLI links only the Rust
  standard library. Manifests, values, blueprints, playbooks and dashboards
  are configuration or data for programs that run separately. For playbooks
  this is common practice, not an official statement about ansible-core.
- **Conditions.** Notices must travel with MainBus's own image, a source offer
  goes with an installation that is handed over, authentik's Enterprise code
  stays unused, and trademark rules apply.

"Conveying" below means handing copies of a program to someone else: a
Hetzner project or a disk image passing to the customer at exit, a handover
of an installation, a mirror of an image. This page treats operating a
program for the customer in the operator's own project as not conveying it,
which is the common reading of these licences.

## What runs in an installation

Versions are those pinned in the release file. The host packages come with
the node image.

### Node OS and Kubernetes

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| openSUSE Leap Micro, with the Linux kernel | 6.2 Build12.9 | Collective work GPL-2.0; kernel GPL-2.0-only WITH Linux-syscall-note; packages GPL, LGPL, MIT, BSD and others | Node image, unmodified, written to the node disk | GPL source offer when the image or the Hetzner project passes to the customer; openSUSE trademark rules; no proprietary kernel modules |
| Host packages of the node image: open-iscsi, nfs-utils, nftables, keepalived, jq, curl, OpenSSH, transactional-update, zypper, combustion | with the node image | open-iscsi GPL-2.0-or-later (its files also name GPL-2.0, GPL-3.0 and, for its library, LGPL-3.0); nfs-utils GPL-2.0-or-later; nftables GPL-2.0-only; keepalived GPL-2.0-or-later; transactional-update and zypper GPL-2.0-or-later; combustion GPL-2.0; jq MIT; curl curl licence; OpenSSH BSD, ISC, MIT-style | Unmodified distribution packages, called as separate programs by Ansible and Longhorn | Same source offer as the node OS |
| RKE2 and what it bundles: Kubernetes, containerd, runc, etcd, helm-controller, klipper-helm, metrics-server, snapshot controller, CoreDNS, Multus with whereabouts and the CNI plugins | v1.36.8+rke2r1 (Kubernetes v1.36.8, CoreDNS v1.14.7, Multus v4.3.2) | Apache-2.0 | Unmodified; configured by values (`HelmChartConfig`) | Licence text and NOTICE with copies |
| Traefik (RKE2's ingress) | v3.8.1 | MIT | Unmodified, configured by `HelmChartConfig` | MIT notice. No Traefik Hub feature is used |
| Canal: Calico and flannel | Calico v3.33.1, flannel v0.28.11 | Apache-2.0; Calico's BPF programs Apache-2.0 OR GPL-2.0-or-later | CNI and network policy, unmodified | Apache-2.0 notices; take the Apache-2.0 option for the BPF programs. No Calico Enterprise feature is used |
| kube-vip | v1.3.3 | Apache-2.0 | Control-plane VIP and LoadBalancer services | Apache-2.0 notices |

### Platform components

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| Flux controllers (source, kustomize, helm, notification) | v2.10.2 | Apache-2.0 | Unmodified images from ghcr.io | Apache-2.0 notices |
| Flux Operator | v0.65.0 | AGPL-3.0 | Installed from the upstream release `install.yaml` (checked by digest), not vendored | Copyleft: see [below](#the-copyleft-components) |
| cert-manager | v1.21.4 | Apache-2.0 | Unmodified | Apache-2.0 notices |
| Longhorn, with the CSI sidecars it bundles | v1.13.1 | Apache-2.0; NFS-Ganesha LGPL-3.0 and tgt GPL-2.0 inside its images | Unmodified images from upstream; replicated block storage | Apache-2.0 notices; GPL and LGPL source offer for tgt and NFS-Ganesha when images are conveyed or mirrored |
| CloudNativePG operator | v1.30.3 | Apache-2.0 | Unmodified | Apache-2.0 notices |
| PostgreSQL 18.7 image | 18.7-standard-trixie (by digest) | PostgreSQL licence; Debian packages mixed | Platform database, unmodified | Notice with copies |
| PgBouncer | 1.26.2 (by digest) | ISC | Connection pool for authentik | ISC notice |
| Barman Cloud plugin, with Barman in its sidecar | plugin v0.16.0, Barman 3.20.1 | Plugin Apache-2.0; Barman GPL-3.0 | WAL archiving and base backups to the backup store; Barman runs as a command in the sidecar | Copyleft: see [below](#the-copyleft-components) |
| rclone | 1.76.1 (by digest) | MIT | Client-side encryption of backups (`rclone serve s3` over a crypt remote) | MIT notice |
| curl container image | 8.24.0 (by digest) | curl licence (MIT-style) | Daily Object Lock check of the backup bucket | Notice |

### Monitoring

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| kube-prometheus-stack chart | 96.9.5 | Apache-2.0 | Unmodified chart with values | Apache-2.0 notices |
| Prometheus Operator, Prometheus, Alertmanager, kube-state-metrics | v0.96.0, v3.17.0, v0.35.1, v2.21.0 | Apache-2.0 | Unmodified images | Apache-2.0 notices |
| k8s-sidecar (kiwigrid) | 2.18.1 | MIT | Loads dashboards and rules into Grafana | MIT notice |
| Grafana (OSS image) | 13.3.4 | AGPL-3.0-only (some packages Apache-2.0); chart Apache-2.0 | Unmodified image; MainBus's dashboards are data it loads | Copyleft and trademark: see [below](#the-copyleft-components). No Grafana Enterprise image |
| Loki | 3.7.11 | AGPL-3.0-only (some folders Apache-2.0); chart Apache-2.0 | Unmodified image, single binary, object store on S3 | Copyleft: see [below](#the-copyleft-components). Keep the chart's enterprise settings off |
| Grafana Alloy | v1.22.1 | Apache-2.0 (the binary links the AGPL Loki module) | Log and metric collector, unmodified | Apache-2.0 notices; same source pointer as Loki |
| nginx (nginx-unprivileged image) | 1.31.11 (by digest) | nginx BSD-2-Clause; image build files Apache-2.0 | Filter between Grafana and its data sources, unmodified image | Notices; GPL source offer (Alpine aports) when the image is conveyed |
| Vendored dashboards `nodes.json`, `db.json`, `etcd.json` | grafana.com 1860 rev 46, 20417 rev 4, etcd mixin | Apache-2.0 | Adapted for MainBus; the other dashboards are generated by MainBus's own scripts | Apache-2.0 text, attribution and a note that they were changed |
| Vendored dashboard `authentik.json` | authentik 2026.8.4 | CC-BY-SA-4.0 | Adapted for MainBus | ShareAlike: this one file stays CC BY-SA 4.0 ([below](#the-copyleft-components)) |

### Identity

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| authentik server and worker image | 2026.11.1 (by digest) | MIT for the core; `authentik/enterprise/` under the proprietary authentik Enterprise licence; `website/` CC BY-SA 4.0; since 2026.11 the bundled DB-IP Lite City and ASN databases under `/geoip`, CC BY 4.0 ("IP geolocation by DB-IP", attribution owed where their data is shown) | Unmodified image, configured by blueprints and an API job | No licence key and no Enterprise feature; never mirror or rebuild the image (it would copy the Enterprise directory). This is MainBus's reading of the licence, not a statement by its vendor |
| authentik Helm chart | 2026.11.1 | GPL-3.0 | Fetched by Flux from upstream, not copied into the repository | Copyleft: see [below](#the-copyleft-components) |

### Storage and database, passwords and Git

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| Forgejo (rootless image) and forgejo-helm | v15.0.15, chart 17.3.5 | GPL-3.0-or-later (a minority of files MIT); chart MIT | Unmodified image; Git hosting, Actions, registry | Copyleft: see [below](#the-copyleft-components) |
| Vaultwarden, with its bundled web vault | 1.38.0 (by digest) | AGPL-3.0 (server); web vault GPL-3.0 | Unmodified image | Copyleft and trademark: see [below](#the-copyleft-components) |

Longhorn, CloudNativePG, PostgreSQL, PgBouncer, Barman and rclone are in the
platform table above.

### Access and mail

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| wg-portal, with wireguard-tools, iptables, nftables, bash and busybox in its Alpine image | v2.4.0 (by digest) | MIT; the tools GPL-2.0 and GPL-3.0 | VPN portal, unmodified | MIT notice; GPL source offer (Alpine aports) when the image is conveyed. WireGuard is a registered mark: not in a product name, no logo, acknowledgment where the word is used |
| Headlamp | v0.47.0 | Apache-2.0 | Cluster UI, unmodified | Apache-2.0 notices |
| Headlamp Flux plugin | v0.7.0 | Apache-2.0 (its LICENSE file; its README says MIT) | Plugin image, unmodified | Apache-2.0 notices |
| Headlamp KubeVirt plugin (community, stianfro) | 0.1.0, image built from commit 37ea741 | Apache-2.0 at the release tag | Plugin image, in every installation | Apache-2.0 notices. The pinned image predates the project's LICENSE file by one commit; its `main.js` is identical to the release archive's |
| KubeVirt and CDI | v1.10.0, v1.67.0 | Apache-2.0; GPL-2.0 and LGPL-2.1 code (QEMU, libvirt, qemu-img) inside the images | Operator YAML vendored unchanged in `platform/vms/operators/`; images pulled from upstream | Apache-2.0 notice next to the two YAML files; GPL and LGPL source offer when images are conveyed |
| Mail relay: boky/docker-postfix with Postfix | 5.2.1 (Postfix 3.10.13, by digest) | MIT (image and chart); Postfix EPL-2.0 OR IPL-1.0 | Outbound mail relay, unmodified | Notices; GPL source offer for Debian base packages when conveyed |

### MainBus's own images and the base layers

MainBus's own image (the MainBus UI, the VPN leavers job and the CI runner
spawner) and the CI job image (`mainbus-operator/ci-job`: Forgejo Runner,
Node.js 24, git and `buildctl`, alongside rootless BuildKit in `mainbus-ci`)
are where MainBus itself distributes third-party code, into every
installation's registry.

| Component | Version | Licence (SPDX) | How MainBus uses it | Conditions |
|---|---|---|---|---|
| Rust crates linked into the three binaries, all permissive: MIT OR Apache-2.0 (64 of the 77 third-party crates), MIT, ISC, BSD-3-Clause, Unlicense OR MIT, Apache-2.0 OR ISC OR MIT, (MIT OR Apache-2.0) AND Unicode-3.0 | pinned by `rust/Cargo.lock` | As listed, from the crates' metadata; `ring` 0.17.14 is Apache-2.0 AND ISC | Statically linked | Copyright notices and licence texts must accompany the binaries |
| CI job image components (Forgejo Runner, Node.js 24, git, `buildctl`) and rootless BuildKit | pinned in `releases/` and `platform/ci-runners/` | GPL-3.0-or-later (Forgejo Runner), MIT (Node.js), GPL-2.0 (git), Apache-2.0 (BuildKit) | Unmodified binaries in `mainbus-operator/ci-job` and rootless BuildKit container | Notices and GPL source offer for Forgejo Runner and git when conveyed |
| Rust standard library and musl | Rust 1.100.1 | MIT OR Apache-2.0; musl MIT | Statically linked | Same notices |
| gcr.io/distroless/static-debian13 base | nonroot (by digest) | Build files Apache-2.0; content Debian packages (ca-certificates GPL-2+ and MPL-2.0, tzdata public domain, base-files GPL-2+) | Final image layer | Leave the layer untouched so its copyright files stay |
| Base layers of the upstream images above (Alpine, Debian) | as pulled | Each package has its own licence | Not modified | Obligations arise on conveying an image, not on running it |

The MainBus CLI links no third-party crate. Helm values, post-renderers,
kustomize overlays, alert rules and the MainBus UI stylesheet are MainBus's
own work.

### On the operator side, not delivered

Ansible (ansible-core 2.22.1 and five collections, all GPL-3.0-or-later), its
Python dependencies, ansible-lint, yamllint, sops, age, kubectl, Helm,
BuildKit, libvirt and QEMU run on the operator's workstation. They are not
conveyed to a customer, so they carry no distribution duty.

Docker Desktop, if used instead of Docker Engine, is free only below 250
employees and 10 million USD revenue.

## The copyleft components

Three groups carry a copyleft licence. In every case MainBus runs the
upstream program unmodified, as a separate process, configured through values,
manifests and its API.

**AGPL-3.0: Grafana, Loki, Vaultwarden, Flux Operator, and Garage in the
local environment only** (Alloy links an AGPL Loki module). The network
clause, section 13, obliges whoever modifies the program to offer the source
to its network users. MainBus modifies none of them, so hosting them for a
customer carries no source duty. Garage runs only on the backup VM of a
libvirt installation; Hetzner Cloud and AWS installations use the provider's
object storage.

**GPL: Forgejo and Forgejo Runner (GPL-3.0-or-later), the node OS and its
packages (GPL-2.0), Barman (GPL-3.0), the authentik Helm chart (GPL-3.0),
tgt and the GPL tools in the Alpine and Debian layers, and on the operator
side Ansible and its collections.** The GPL has no network clause: running a program, even for
others as a service, needs nothing. Its duties start when copies are
conveyed.

**CC BY-SA 4.0: the vendored authentik dashboard
`platform/monitoring-metrics/dashboards/authentik.json`.** It needs
attribution, the licence link and a statement of changes, and the adapted
file must stay CC BY-SA 4.0. The rest of the repository is a collection,
not an adaptation, so ShareAlike does not spread.

### When an installation is handed over

Handing over the Hetzner project, a disk image or a mirror conveys the
binaries to the customer. Then:

- The licence texts must be there.
- For GPL-2.0 binaries, give a written source offer valid three years
  (GPL-2.0 section 3b). Passing on an offer received (section 3c) is for
  non-commercial distribution only.
- For the other GPL and AGPL programs, give a pointer to the exact tag. The
  release file pins every version and image digest, so the exact build can
  be fetched again.
- A customer who receives a GPL or AGPL binary holds the full rights of that
  licence, and no contract term may restrict them.

### The customer's code and data

The copyleft covers the program and works derived from it. A
customer's applications, Git repositories, passwords and logs are data and
separate programs. MainBus's own dashboards, rules and values are data
loaded by these programs, not derivative code.

Trademark rules are separate from copyright: Grafana, Bitwarden, WireGuard,
openSUSE and others set limits on names and logos.

## The rule that follows

**Copyleft components are never patched or rebuilt.** This covers Grafana,
Loki, Vaultwarden, Flux Operator, Garage, Forgejo and Barman. A patch to an
AGPL program would have to be published to all its network users, a patch to
a GPL one to whoever receives it. If a patch is ever unavoidable, it is
published and goes upstream ([Scope](scope.md#what-it-is-not)).

**Where an upstream lacks something,** MainBus adds it outside: a sidecar, a
plugin through the official extension point, configuration. A sidecar that
runs the same unmodified image's CLI with MainBus's own script is
configuration, not a modified Forgejo. Custom Forgejo templates or changes
to the Vaultwarden web vault would be modifications of GPL code, to be
offered under the GPL to the people who receive the installation. Keep any
such files in a separate directory marked GPL.

**Branding is configuration, not modification.** It uses the documented
extension points of the unmodified programs, with files MainBus wrote or the
brand kit supplied:

| Program | Extension point |
|---|---|
| Vaultwarden | A user stylesheet, `user.vaultwarden.scss.hbs` in its templates folder, with MainBus's own CSS in a file of its own |
| Forgejo | Image files in its custom directory, `public/assets/img`, which it reads before its own |
| Headlamp | A plugin (`registerAppLogo`), read by Headlamp's own plugin loader |
| authentik | Its brand settings (open source, `authentik/brands`), set by a blueprint |

- None of them copies or changes a line of the program, its templates, its
  translations or its web vault, and none replaces a file of the image. The
  mounts are directories of ConfigMaps next to the program's own files.
- Without the mounts the stock program runs. authentik keeps its brand
  settings, so reset them if you remove its mount, or its logo is a broken
  image.
- "Powered by authentik", "Powered by Forgejo" and Vaultwarden's footer stay
  visible. Grafana gets no other logo, because its name and logo are
  trademarks.

**No enterprise or paid feature is used.** authentik's image contains the
proprietary `authentik/enterprise/` directory, which must stay unused: no
licence key, no Enterprise feature promised to a customer, and the image
never mirrored or rebuilt, since that would copy the directory. The same
holds for the Grafana Enterprise image, Loki's enterprise settings, Calico
Enterprise, Rancher Prime and Traefik Hub.

**No mirror of a third-party image** without first adding its licence texts
and source offers. This includes a pull-through cache.
