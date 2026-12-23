# Scope

MainBus gives a company everything it needs to run its software and its own
operations, on a dedicated platform whose configuration and keys it owns.

## What MainBus is

MainBus is an integrated set of open-source components,
provisioned and configured as code. The components are free. MainBus
chooses them, integrates them, tests them together, documents them and
upgrades them as one. The company can take the platform over or leave it.

Software runs in containers on Kubernetes and in virtual machines on the
same cluster. Virtual machines use KubeVirt, are optional per environment
([the VM component](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/vms/README.md))
and need hardware virtualisation on the nodes. On a cloud provider without
nested virtualisation, run them as the provider's own servers in the
customer's account.

## For whom

- Startups and SMEs with their own production systems and no dedicated
  platform team, or one that is overloaded.
- Companies leaving a hyperscaler for cost reasons, or leaving VMware after
  the licensing changes.
- Regulated companies (ISO 27001, NIS2, DORA, ENS) that need to show where
  their data is and who touches it.

## Where it runs

Only the lowest layer differs between targets. Everything above it is
identical, so there is no lock-in to a cloud and the same operational
knowledge applies everywhere.

| Target | Provider layer | Lowest layer |
|---|---|---|
| A Linux workstation with libvirt | [Local (libvirt)](local-environment.md) | Ansible creates the virtual machines |
| Rented cloud servers | [Hetzner Cloud](hcloud.md) | Ansible against the provider's API |
| Public cloud | [AWS](aws.md) | Ansible cloud collections for the resources |

Other targets, such as bare metal or another hosting provider, need a
provider layer of their own. [Providers](providers.md) compares the three.

Hetzner Cloud has no nested virtualisation, so the VM component is not
available there: customers run their VMs as Hetzner servers in their own
project.

## How it is delivered

The standard mode is **Run**: one dedicated installation per customer,
operated in the customer's own cloud account, which the customer pays the
provider for (bring your own cloud). Each customer has its own cluster, its
own repository and its own keys. Nothing is shared between customers.

The same design serves two other modes. Moving from one to another changes
who operates the installation, not how it is built.

| Mode | What the customer gets |
|---|---|
| **Run** | MainBus installed and operated, with a defined service level |
| **Build** | MainBus installed in their environment and handed over with documentation and training. They operate it |
| **Handover** | The code, documentation and support. They install and operate it themselves |

## What it is not

- **Not a replacement for upstream projects.** MainBus integrates and
  operates existing projects for Git hosting, identity, storage, databases,
  monitoring and passwords. Its own code sits around them: the `mainbus`
  CLI and the MainBus UI in Rust, and the Ansible automation.
- **Not a fork.** Upstream projects are used as released, never patched in
  place. Where one lacks something the platform needs, MainBus adds it
  outside: a separate component, a sidecar, a plugin through the official
  extension point, or a contribution upstream. For example, a sidecar
  registers Forgejo's sign-in source, so Forgejo starts while authentik is
  down ([Identity and access](identity.md#when-authentik-is-down)). For
  copyleft components this is also a
  [licence rule](licences.md#the-rule-that-follows).
- **Not a shared multi-tenant SaaS.** Every customer gets a dedicated
  installation.
- **Not workplace IT.** MainBus does not provide mailboxes, office suites
  or groupware, and does not manage laptops, Microsoft 365 or printers.
- **Not a web application firewall or DDoS protection.** Put a WAF in front
  of the installation (a CDN or a reverse proxy) if you need one. Protection
  against network floods is the hosting provider's
  ([Security model](security.md#exposure)).
- **Not application development.** MainBus does not write the customer's
  software. It provides the tools of its lifecycle: source control, CI
  pipelines, a registry and environments to run it in.

## What it adds to the components

A company could assemble the same open-source projects itself. MainBus adds:

- one command from a set of machines to a running platform;
- upgrades of the whole platform as one release;
- backups with a restore procedure and [restore drills](drills.md);
- documentation that lets the customer take the platform over.
