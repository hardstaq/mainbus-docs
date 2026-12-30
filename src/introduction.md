# MainBus

MainBus is an integrated open-source platform on Kubernetes, provisioned
and operated as code, on hardware or cloud servers that your company owns.

It brings Git hosting and CI, single sign-on, a password manager,
monitoring and alerting, backups, a VPN and virtual machines as one
installation. Every installation is dedicated to one company, with its own
cluster, its own repository and its own keys. These pages describe release
[v0.2.2](https://github.com/hardstaq/mainbus/tree/v0.2.2).

## Choose a starting point

| I want to... | Read |
|---|---|
| Understand what MainBus covers and how it is built | [Scope](scope.md), [Architecture](architecture.md), [Components](components.md) |
| Look up a hostname, a group or a bucket name | [Naming](naming.md) |
| Check availability, security and licences | [Replication](replication.md), [Security model](security.md), [Licences](licences.md) |
| Set up a workstation and an environment | [A new workstation](new-workstation.md), [Environments](environments.md) |
| Choose where to install | [Providers](providers.md): [Local (libvirt)](local-environment.md), [Hetzner Cloud](hcloud.md), [AWS](aws.md) |
| Bring a customer onto MainBus | [Onboarding a customer](onboarding.md), [Verifying an installation](verify-installation.md) |
| Manage users, sign-in and cluster access | [Identity and access](identity.md), [Cluster access](cluster-access.md) |
| Manage secrets, keys and the node firewall | [Secrets](secrets.md), [What the operator keeps](operator-records.md), [Keeping secrets off the cluster](operator-secrets.md), [Node firewall](node-firewall.md) |
| Back up, restore and rehearse a recovery | [Backups and restore](backups.md), [Release drills](drills.md) |
| Update and maintain the nodes | [Node maintenance](maintenance.md) |
| Watch the platform and act on an alert | [Monitoring and logs](monitoring.md), [Alerts](alerts.md) |
| Publish or pin a release | [Releases and versions](releasing.md) |
| Build and run applications on an installation | [Customer manual](customer-manual.md) |
| Look up a term | [Glossary](glossary.md) |
| Read these pages with an AI agent | [llms.txt](llms.txt) |

## Contributing

Send questions about these pages and corrections to [hardstaq/mainbus-docs](https://github.com/hardstaq/mainbus-docs).
Report issues with the platform in [hardstaq/mainbus](https://github.com/hardstaq/mainbus).
Report a security vulnerability in private, never in a public issue: see [SECURITY.md](https://github.com/hardstaq/mainbus/blob/v0.2.2/SECURITY.md).

## Licence

The documentation is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), the code under the AGPL-3.0.
[Licences](licences.md) has the details, and the licence of every component.
