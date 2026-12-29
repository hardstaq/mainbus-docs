# Identity and access

This page says who may do what across the whole platform, how each tool signs
people in, and what to do when the sign-in is down.

authentik is the one directory. Every tool signs people in through it, and
every right a person has in a tool comes from the groups authentik puts in the
token.

- For the Kubernetes side in depth: [Cluster access](cluster-access.md).
- For the customer's view:
  [Customer manual](customer-manual.md#your-people-who-may-do-what).
- For authentik's own configuration:
  [platform/authentik](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/authentik/README.md).

## Why OIDC, not LDAP

With OIDC a tool never sees the password. It sends the browser to authentik,
authentik signs the person in, and the tool receives a signed ID token that it
checks against authentik's published keys. This has three effects:

- single sign-on, second factors and passkeys live in one place;
- the same flow works in a browser and on the command line (kubelogin, with
  PKCE);
- the Kubernetes API server supports it natively, which it does not for LDAP.

With LDAP every tool takes the password itself and binds to the directory with
it. Each tool is one more place where the credential is typed, there is no
single sign-on, and a second factor is not part of the protocol. Use LDAP for
devices that speak nothing else (a NAS, a printer), through authentik's LDAP
outpost.

> **Note:** OIDC signs people in; it does not deprovision them. A tool sees the
> claims only at sign-in or at a token refresh. No tool takes account changes by
> SCIM, and an account that Forgejo, Grafana or wg-portal created at the first
> sign-in stays after the person leaves authentik.

So follow the steps for a leaver in the
[Customer manual](customer-manual.md#when-somebody-leaves). For VPN peers there
is [the VPN leavers job](#the-vpn-leavers-job).

## Two layers: the operator's and the customer's

Every installation is administered by the operator, and each tool enforces it:

| | The operator layer | The customer layer |
|---|---|---|
| Holds | the operator's own user, authentik's administrators, the `mainbus-*` groups, the platform namespaces, dashboards and data sources, the tools' admin panels, the break-glass accounts | the `customer-*` groups and what the customer creates |
| Role in each tool | administrator | the highest role below administrator |

The operator layer's configuration (groups, roles, flows, brands, providers) is
declared in Git and applied by authentik's blueprints and by Flux, so a change
made by hand is set back. Users are never declared: the operator creates its own
user and memberships by hand
([The first administrator](onboarding.md#12-the-first-administrator)).

While the operator runs an installation, no person of the customer holds
cluster-admin, Grafana's Admin role, Forgejo site administrator, Vaultwarden's
`/admin` or authentik superuser. A customer who needs something the operator
layer refuses (a cluster-wide operator, a Grafana plugin, a CRD) asks the
operator, who adds it through GitOps.

## What each group means in every tool

A group in authentik becomes a role in each tool through the token's `groups`
claim.

| authentik group | Kubernetes | Grafana | Forgejo | wg-portal and Vaultwarden | MainBus UI |
|---|---|---|---|---|---|
| `mainbus-admins` (operator only) | `cluster-admin` | Admin | site administrator; Owners of the organisations `mainbus-support` and `mainbus-operator` | may sign in; wg-portal administrator | the namespaces page; never the backups pages |
| `mainbus-viewers` (operator only) | `view` everywhere | refused | an ordinary account | refused, unless also in another group | links only |
| `customer-admins` | `admin` in `c-*` | Viewer | an ordinary account | may sign in; wg-portal administrator (gives peers) | the namespaces page; the backups pages where allowed |
| `customer-developers` | `edit` in `c-*` (`view` in a read only namespace) | Viewer | an ordinary account | through `mainbus-vpn-users` | the backups pages where allowed |
| `customer-viewers` | `view` in `c-*` | Viewer | an ordinary account | through `mainbus-vpn-users` | links only |
| `mainbus-vpn-users` alone | nothing | refused | an ordinary account | may sign in (own peers, own vault) | links only |
| none of these | nothing | refused | an ordinary account | refused | links only |

Every authentik user gets a Forgejo account at the first sign-in, so that
everyone can open a ticket. Forgejo's limits per owner exist because of that
([The forgejo section](environments.md#the-forgejo-section)). A customer
administrator is not an owner of any Forgejo organisation the operator made: the
group-to-team map covers `mainbus-admins` only.

Grafana refuses a person whose groups map to no role; it does not make them a
Viewer.

The mappings are in the code:

| Tool | Setting | File |
|---|---|---|
| Grafana | `role_attribute_path`, `role_attribute_strict` | [platform/monitoring-metrics/helmrelease.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/monitoring-metrics/helmrelease.yaml) |
| Forgejo | `ADMIN_GROUP`, `GROUP_TEAM_MAP` | [platform/forgejo/helmrelease.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/forgejo/helmrelease.yaml) |
| wg-portal | `allowed_user_groups`, `admin_mapping` | [platform/wg-portal/config.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/wg-portal/config.yaml) |
| Vaultwarden | the access policy | [platform/authentik/blueprints/vaultwarden.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/authentik/blueprints/vaultwarden.yaml) |

> **Warning:** Whoever puts a user in `mainbus-admins` and gets that group into
> the token owns cluster-admin, Grafana's Admin role and Forgejo site
> administrator at once.

MainBus therefore protects the groups claim, not only the directory.

## Why customer administrators cannot become operators

A customer manages its own people, so its administrators hold delegated rights
in authentik. Those rights alone do not hold them back: a right to change users
lets an administrator add a user to any ordinary group through the user's own
page, and password reset, recovery and impersonation do not refuse a superuser
as their target.

MainBus limits what a mistake or an abuse can reach in four ways:

1. **The groups claim is filtered.** One profile scope mapping, shared by every
   OIDC application (Grafana, Forgejo, Headlamp, the Kubernetes API, wg-portal,
   Vaultwarden, the MainBus UI), puts a `mainbus-*` group other than
   `mainbus-vpn-users` into the token only for `akadmin` and the environment's
   `operator.usernames`
   ([claims.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/authentik/blueprints/claims.yaml)).
   An escalation inside authentik is therefore not an administrator downstream.
2. **The operator's user names exist first.** Create every name in
   `operator.usernames` before the first customer administrator. Otherwise a
   user that a customer administrator made can rename itself to a listed name
   without an account, and be taken for the operator
   ([The first administrator](onboarding.md#12-the-first-administrator)).
3. **Deleted groups come back.** The blueprints create the `mainbus-*` groups
   again at authentik's next discovery (every hour), but empty. Restore the
   memberships by hand.
4. **An alert fires.** A change of an operator object by anyone else fires
   `MainBusAuthentikInvariantChanged`
   ([authentik's invariant alerts](alerts.md#authentiks-invariant-alerts)).

These measures limit an escalation inside authentik; they do not rule one out.
Tell a customer who asks.

## Customer administrators in authentik

The group `customer-admins` holds the role `customer-admin`
([customer-admins.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/authentik/blueprints/customer-admins.yaml)):

| Scope | Rights |
|---|---|
| Global | `access_admin_interface`, `add_user`, `view_user`, `view_group`. A customer administrator sees every user and group, the operator's included, and cannot edit them |
| The users customer administrators create | `change_user`, `delete_user`, `reset_user_password`. The rights go to the role, so every customer administrator manages a user any of them created |
| `mainbus-vpn-users`, `customer-developers`, `customer-viewers` | add and remove members ([customer-groups.yaml](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/authentik/blueprints/customer-groups.yaml)) |

The role never holds:

- a global `add_group`, `change_user`, `delete_user`, `reset_user_password`,
  `impersonate`, `change_group` or `delete_group`, so it creates no group;
- a permission on roles, initial permissions, group membership, superuser rights
  or system settings.

**Impersonation is off for everyone**, superusers and the operator included. The
tenant settings Job sets it
([platform/authentik/support](https://github.com/hardstaq/mainbus/tree/v0.2.0/platform/authentik/support)).

### Limits to know

None of these makes anybody an operator in another tool, because of the
filtered claim:

- **A permission added by hand stays.** A blueprint only adds permissions to a
  role. One added by hand to `customer-admin` is not removed by the next apply
  and raises no alert. One removed from the blueprint stays on an installation
  that had it. `mainbus smoke` fails while the live role holds anything the
  blueprint does not list; run `scripts/authentik_customer_rights.py revoke` to
  remove it.
- **A customer administrator can appoint another** by putting a user it created
  in `customer-admins` through the user's own page. The invariant alert fires;
  take the appointment back. Appointing an administrator is the operator's.
- **Customer administrators manage each other** when one created the other.

## Service accounts of MainBus's own jobs

MainBus's own jobs use service accounts, without a password or a user interface.
Blueprints declare them with the least permission authentik offers:

| Account | Permissions | Used by |
|---|---|---|
| `mainbus-vpn-leavers` | `view_user`, `view_group` | the VPN leavers job, which reads the members of the VPN groups |
| `mainbus-tenant-settings` | `view_system_settings`, `edit_system_settings` | the tenant settings Job: footer links, impersonation off, base URL `https://auth.<domain>` |

authentik has no permission per field of the system settings, so
`mainbus-tenant-settings` may change every system setting: what users may change
about themselves, token defaults, event retention. It cannot create or change
users, groups, roles, tokens, flows or brands. Its token is in a platform Secret.

## How each tool signs in, and its break-glass

authentik runs inside the cluster, so the tools you need in an emergency have a
way in that does not depend on it.

| Tool | Sign-in | Break-glass when authentik is down |
|---|---|---|
| authentik | its own login | `akadmin` (bootstrap password); if lost, `ak create_recovery_key` run in the worker with cluster-admin prints a recovery link valid for minutes |
| Kubernetes API | kubelogin, or `mainbus kubeconfig` (device code) | the certificate kubeconfig, `system:masters` ([Cluster access](cluster-access.md#break-glass-the-certificate-kubeconfig)) |
| Headlamp | OIDC, confidential client with PKCE; calls the API with the person's own token | the certificate kubeconfig with `kubectl` |
| Grafana | OIDC with PKCE | the local `admin`, password in the Secret `mainbus-monitoring/grafana` |
| Forgejo | OIDC login source `MainBus`, registered by the `login-source` sidecar; an account is created at the first sign-in and never linked to an existing one by name or e-mail (`ACCOUNT_LINKING` disabled) | the local `mainbus-admin`, from the SOPS Secret `forgejo-admin` |
| wg-portal | OIDC, by group | the local `mainbus-admin` |
| Vaultwarden | single sign-on through authentik only (`SSO_ONLY`) | the `/admin` token page; signing in to vaults needs the master password sign-in turned back on ([platform/vaultwarden](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/vaultwarden/README.md)) |
| MainBus UI | OIDC with PKCE, confidential client | none needed: it holds no rights of its own; its support page works without sign-in |
| Platform database | no network superuser (`enableSuperuserAccess: false`) | `kubectl cnpg psql` with cluster-admin |

`mainbus credentials -e <env>` writes the administrator and break-glass logins of
Forgejo, authentik, Grafana and Vaultwarden's `/admin` to the environment's
`.secrets/credentials.md`. Sign in with each of them once after the installation,
so that you know they work before you need them.

## When authentik is down

| Tool | What happens |
|---|---|
| The cluster | Starts and runs. OIDC sign-ins to it stop |
| Forgejo | Starts and runs. The sidecar `login-source` registers the authentik login source when authentik is back |
| Vaultwarden | Runs. People who are signed in stay signed in. Nobody signs in anew until authentik is back, or the operator turns the master password sign-in on again |
| Other signed-in sessions | Keep working until their tokens need a refresh |

**The cluster.** kube-apiserver polls the issuer's discovery document every 10
seconds and rejects tokens until it answers, while `/readyz` and `/livez` do not
wait for it. The same holds for a fresh cluster before Flux has deployed
authentik.

A malformed authentication configuration file does stop the API server at start.
MainBus therefore checks the file offline and rolls it out one server at a time
([platform/cluster-access](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/cluster-access/README.md)).

**Forgejo.** A startup probe lets the server start after one bounded attempt to
reach authentik, and the sidecar retries without stopping the pod.

## Second factors

authentik supports TOTP and WebAuthn (passkeys), and every tool that signs in
through authentik inherits them. The operator adds a factor to its own account
([The first administrator](onboarding.md#12-the-first-administrator)).

**No policy makes a second factor mandatory.** For a customer's people it is each
person's choice, unless the customer and the operator agree a policy at
onboarding.

## Federation with a customer's directory

The standard configuration has no upstream directory: people sign in with
accounts created in authentik.

authentik can sign people in through an upstream (Entra ID, Google) and sync
users from AD or LDAP. If a customer asks for it, agree which directory is the
source of truth, declare the source in the blueprints, and rehearse it on a
non-production installation with the customer's tenant first.

## Enrolment

There is no self-service sign-up:

1. An administrator creates the person, and their VPN peer.
2. The administrator sends a recovery link (the stage `default-recovery-email`,
   through the Mail Relay).
3. The person connects to the VPN and sets the first password from that mail.

authentik is reachable only through the VPN, so **the link opens only with the
VPN connected**.

## The VPN leavers job

wg-portal does not sync users from authentik. An hourly CronJob does it instead
([platform/vpn-leavers](https://github.com/hardstaq/mainbus/blob/v0.2.0/platform/vpn-leavers/README.md)).
It reads the members of `mainbus-vpn-users`, `mainbus-admins` and
`customer-admins`, then:

- disables, never deletes, every peer whose user is in none of them or is
  deactivated;
- gives an enabled member's peer without an expiry one 90 days ahead.

It never touches the operator's peer or peers without a user, and stops without a
change when authentik answers with no member at all.

> **Note:** The job starts in dry run: it logs what it would change and changes
> nothing. Read its log, then turn the dry run off. Until then, disable a
> leaver's peer by hand in the VPN portal.
