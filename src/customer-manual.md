# MainBus customer manual

This manual shows how to build and run applications on a MainBus
installation: what the platform does for them, what you do yourself, and how
to get help.

It is for three groups of people at a customer:

- developers (`customer-developers`);
- people who only look (`customer-viewers`);
- administrators (`customer-admins`).

The examples use the domain `example.com` and the namespace `c-shop`. Yours
are in your onboarding sheet.

## Getting help

**Open a ticket.** Tickets are issues in the repository
`mainbus-support/support` of your installation's Git service
(`https://git.example.com`). Choose a form: incident, request or question.
The MainBus UI and the sign-in page link to the repository.

Everyone with an account can open a ticket. The first sign-in to the Git
service creates your account there.

**Everyone at your company sees every ticket of your installation.** Do not
put passwords, keys or personal data in a ticket.

**When the installation is down,** or for someone without an account, write to
support@hardstaq.com. The sign-in page shows this address too.

**Hours.** Business days, 09:00 to 17:00 Central European Time (CET/CEST),
with an answer within one business day. Alerts and tickets outside those hours
wait for the next business day.

**What a ticket triggers.** The operator's administrators get a mail for each
new issue. A ticket has no response timer, and the label `priority/p1` pages
nobody. For something urgent outside the hours above, follow the agreement you
have with the operator.

### If the repository does not open

| What you see | What to do |
|---|---|
| "404 not found", and you are not signed in to the Git service | Sign in there, then open the link again |
| "404 not found" after you signed in | Your account is restricted, or an operator changed the repository's visibility. Write to support@hardstaq.com and name the account |
| "Account is suspended" on every page | Your account is deactivated. Write to support@hardstaq.com |

## Your namespaces

Your applications run in Kubernetes namespaces of your own, named `c-<name>`.
You create them in the MainBus UI (`https://ui.example.com`). The UI records
each one in a repository of the installation's Git service, and the platform
applies it from there.

Your administrators are `admin` in each namespace; developers and viewers have
less ([Your people](#your-people-who-may-do-what)). You deploy what you like
within a quota (CPU, memory, storage) that the operator sets with you.

Your applications are reached through Ingresses. The platform refuses a
Service of type LoadBalancer or NodePort, and one that sets `externalIPs`. The
[customer namespaces reference](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/customer-namespaces/README.md)
lists everything the platform refuses, and why.

### Priority under pressure

Every pod in your namespaces gets the PriorityClass `mainbus-customer`
(priority -1000, below the platform's 0). A pod that names another class is
refused.

When a node runs short of resources, a platform pod that needs room may
preempt yours. Your pods never preempt anything: one that does not fit waits
in Pending until there is room. Plan your quota so that your applications fit
with a node down
([Applications during maintenance](#applications-during-maintenance)).

## Your people: who may do what

Every person at your company has an account in the installation's sign-in
service (authentik) and belongs to **groups**. The groups decide what the
person may do in every tool.

| Group | For whom | Kubernetes (your `c-*` namespaces) | Grafana | Password manager and VPN |
|---|---|---|---|---|
| `mainbus-vpn-users` | **Everybody**, the base group: engineers and office staff | nothing | refused, alone | admitted, own VPN peers |
| `customer-admins` | Your one or two administrators | `admin` | Viewer | admitted, may also manage peers |
| `customer-developers` | Whoever builds and deploys | `edit`: deploy, read Secrets, open a shell; in a namespace made "read only", `view` | Viewer | through `mainbus-vpn-users` |
| `customer-viewers` | Product, QA, support, an auditor | `view`: look, no Secrets, no shell | Viewer | through `mainbus-vpn-users` |

Put everybody in `mainbus-vpn-users`, and each engineer in **one more** group,
`customer-developers` or `customer-viewers`.

All three customer groups see the names of all namespaces (`kubectl get ns`,
the Headlamp selector), the platform's included, and nothing inside the
platform's.

`mainbus-viewers` and `mainbus-admins` belong to the operator. Putting a
person of yours in them gives nothing: they take effect only for the
operator's own user names.

### What each role can do

**A developer can,** in every `c-*` namespace where developers can deploy (the
default):

- create and change Deployments, Services, Ingresses, ConfigMaps, Secrets and
  volumes within the quota;
- read logs, open a shell, forward ports and roll back;
- apply Flux objects that name the namespace's ServiceAccount.

**A developer cannot** create a namespace, change the quota or limits, create
RoleBindings (so grant access), or touch a platform namespace.

**A viewer can** read workloads, events, Services, ConfigMaps and Flux objects
in every `c-*` namespace, and look at Grafana. A viewer cannot read Secrets,
open a shell or change anything.

### Read only namespaces

The form that creates a namespace in the MainBus UI has a choice "Developers":
**can deploy** or **read only**. In a read only namespace developers hold
`view`, without Secrets. Use it for production.

It protects against accidents, not against a hostile colleague:

- everyone in your company reads every namespace's logs
  ([Looking at logs](#looking-at-logs));
- your namespaces reach each other on the network;
- a developer's Ingress in another namespace may name the production host.

To change the choice for an existing namespace, ask the operator: it is a
change to `team-access.yaml` in the namespace's directory of the Git
repository.

### Secrets and ServiceAccounts

**Developers read the Secrets of every ordinary namespace.** `edit` includes
reading Secrets, running a pod as any ServiceAccount of the namespace, and
creating that ServiceAccount's tokens.

- **In one namespace.** Where a deployer account (like `flux-deployer` in
  [GitOps with Flux](#gitops-with-flux-in-your-namespaces)) is bound to
  `admin`, whoever may write in that namespace reaches `admin` through it.
  Bind it to `edit` unless it must create RoleBindings.
- **Across namespaces.** A binding may name the ServiceAccounts of another
  namespace (`system:serviceaccounts:c-<other>`), and a developer of
  `c-<other>` runs pods as those accounts. In a read only namespace, bind such
  a group to `view` at most, or its developers reach the Secrets.

### Add people

**Who adds people.** Your administrators, in authentik (Directory, Users and
Groups):

1. Create the person. authentik has no sign-up page.
2. Tick `mainbus-vpn-users` on the user's page.
3. For an engineer, add the person to `customer-developers` or
   `customer-viewers` on the group's page (Users, Add existing user). If "Add
   existing user" is missing, ask the operator to add the person.
4. Make the person's VPN peer
   ([The VPN on your devices](#the-vpn-on-your-devices)).
5. Send the recovery link. The person sets the first password from that mail.
   **The link opens only with the VPN connected**, so hand over the peer
   first.

Tell the operator before you add your first person: a change of group members
can raise one of the operator's alerts, which the operator then adjusts.

**What administrators may change.** They create people, change and deactivate
the people they created, and see every person and group. They add and remove
members of exactly three groups: `mainbus-vpn-users`, `customer-developers`
and `customer-viewers`. They cannot rename or delete these groups, and **they
cannot create a group**: the operator creates one when you need it
([Contractors and restricted applications](#contractors-and-restricted-applications)).

**Keep to these three groups.** authentik cannot stop an administrator from
ticking other groups on a person's own page. Do not do it:

| Group | What happens |
|---|---|
| `mainbus-admins`, `mainbus-viewers` | It gives that person nothing, and the operator's alert fires |
| `customer-admins` | The operator is alerted and takes the appointment back. Ask for a further administrator with a ticket |
| `authentik Read-only`, `authentik Agent-Users` | authentik's own groups. A person in the first can read every event of the installation, including mails with recovery links |

Adding a person to `mainbus-vpn-users` opens the password manager and the VPN
portal for that person; removing one closes both for new sign-ins. A VPN peer
the person already has keeps working until it is disabled
([When somebody leaves](#when-somebody-leaves)). Add and remove only your own
people. authentik's Events record who did it; no alert is raised.

The operator creates your first administrator.

### Contractors and restricted applications

For a contractor, or an application that not everybody may see, leave the
person out of `customer-developers` and `customer-viewers`, then:

1. **Ask the operator** with a ticket to create a group. Give its name, which
   starts with `customer-` (for example `customer-lab-dev`), and say whether
   your administrators or the operator fill it.
2. An administrator binds the group in the one namespace:

   ```sh
   kubectl -n c-lab create rolebinding lab-dev --clusterrole=edit --group=oidc:customer-lab-dev
   ```

3. Keep a note of the binding: it is not in Git.

The person gets no Grafana, so does not read the logs of the other teams.

A binding may not name `system:authenticated`, `system:unauthenticated`,
`system:serviceaccounts`, any other `system:` group or user (except
`system:serviceaccounts:c-<name>`), or a group of the operator
(`oidc:mainbus-*`, `mainbus-vpn-users` included). The platform refuses it.

For a namespace that no developer may enter, ask the operator: it keeps the
viewers and drops the developers there.

> **Warning:** Keep databases out of a contractor's namespace. The Secret
> `db-backup` holds one key for the database archives of all your namespaces.
> Whoever can read it in any namespace (a contractor with `edit`, a developer
> in an ordinary namespace) can read, overwrite and delete all of them,
> sensitive ones included ([PostgreSQL databases](#postgresql-databases)).

### Second factors

The sign-in service supports a second factor: codes from an authenticator app,
or a passkey. It then protects every tool behind the sign-in.

A second factor is optional unless you agree a policy with the operator at
onboarding. Recommend it to everyone and require it of your administrators. A
person adds one in authentik's user settings (MFA devices).

### Organisations in the Git service

Your administrators own the organisations they create themselves. The
operator's administrators own the organisations the operator made, the support
organisation among them.

### When somebody leaves

Deactivate the person in authentik. Then:

| Where | What happens | When |
|---|---|---|
| authentik | no new sign-in to any tool | at once |
| Kubernetes | the person's token stops working | within 24 hours with kubelogin or `mainbus kubeconfig`, within an hour in the cluster UI |
| Grafana, the Git service | a new sign-in fails; the groups are read only at sign-in | an open session lasts until it expires |
| MainBus UI | its session ends | within 12 hours |
| VPN peer | your administrator disables it in the VPN portal | the same day |
| Password manager | the operator disables the account | the same day, on your request ([The password manager](#the-password-manager-sign-in-with-the-platforms-sign-in)) |
| Git service account | stays, without sign-in | its access tokens keep working until removed |

The operator can also switch on a job that disables a leaver's VPN peer within
the hour. Ask whether it is active on your installation.

Your administrators always clean up by hand: the ServiceAccount tokens the
person made, Secrets they knew (change them), access tokens in the Git
service, and RoleBindings made for them.

## kubectl: get a kubeconfig with mainbus kubeconfig

The `mainbus` command gives you a kubeconfig with your own identity. You sign
in from any browser on any device, a phone too, so it also works on a server
you reach over SSH.

**What you need on that machine:**

- the `mainbus` program and `curl`. The operator sends you the program, a
  single Linux file, together with the address of the API server and the
  fingerprint of its certificate;
- the VPN. The command reads the installation's values from
  `https://ui.example.com` and signs you in at `https://auth.example.com`,
  never anywhere else;
- the platform's root certificate, installed in the machine's trusted
  certificates or named with `--ca mainbus-ca.crt`, which trusts that file
  only.

**Get the kubeconfig:**

1. Run the command with your installation's domain. The **Command line** page
   of the MainBus UI shows it filled in:

   ```sh
   mainbus kubeconfig --domain example.com
   ```

2. Compare the two lines it shows first, the API server
   (`API server https://...:6443`) and the fingerprint of its certificate
   (`its CA SHA256 AB:CD:...`), with the values from your operator. If either
   differs, or you see more lines than these two, do not sign in: press Ctrl-C
   and tell your operator.
3. Open the address it shows, on any device, enter the code and sign in.
4. Approve on the page that asks whether you are authorizing a device or
   command line to act as you. It asks every time.
5. The command writes `mainbus-<installation>.kubeconfig` in the current
   directory, readable by you only. Check who Kubernetes takes you for:
   `KUBECONFIG=./mainbus-<installation>.kubeconfig kubectl auth whoami`.

The token is valid for **24 hours** and is not renewed. Run the command again
then, with `--force` to replace the file. It never changes your default
kubeconfig.

> **Warning:** Approve only a sign-in you started yourself, on your own
> device. If anyone sends you such a link, in a ticket, a chat or an e-mail,
> do not approve it: whoever started it would get your token.

**Treat the file like a password.** Whoever has it acts as you in Kubernetes
until the token expires, and signing out does not end it. Keep it private,
delete it when done, and never paste the token into a chat or a ticket.

You may do what your groups allowed when you ran the command. After a change
to your groups, run it again. `kubectl auth can-i --list --namespace c-shop`
lists your rights.

If the command says it cannot read the installation, check the VPN and the
root certificate. If it says the UI has no such page, open a ticket.

## Git: over HTTPS only

Clone, pull and push over HTTPS, with your Git service user name and an access
token as the password:

```sh
git clone https://git.example.com/<owner>/<repo>.git
```

Create the token in the Git service: **Settings**, **Applications**,
**Generate new token**, with the `repository` scope (read, or read and write
to push). Your sign-in password does not work for Git. When you leave, or a
token leaks, delete the token in the same place.

Git over SSH is not offered. Git reaches the Git service the way its web pages
do: through the VPN, unless your installation makes it public.

**Large uploads on a slow link.** The ingress ends a request that has not
arrived whole within 60 seconds. A large push or LFS object over a slow
connection can be cut; the client retries. The same holds for large
attachments in the password manager.

## CI: Forgejo Actions jobs on `runs-on: mainbus`

The Git service runs your workflows (`.forgejo/workflows/*.yml`) on runners
inside the installation. Each job gets a pod of its own, deleted after it, so
no files of one job are left for the next. Jobs share only the cache of
`actions/cache`.

Try your first workflow on a test repository before you move a release
pipeline to it.

### Turn CI on for an organisation

An owner of the organisation adds the account `mainbus-ci` to the
organisation's **Owners** team: Organisation, Teams, Owners, Add member, and
type `mainbus-ci` in full, because the search does not offer it.

The Git service lets only an organisation's owners list its waiting jobs and
register its runners. With any other team the organisation is skipped. The
account uses only the organisation scope of the API, never your code.

Remove the account from the team to turn CI off. Workflows of personal
repositories are not served.

### Write a job

This workflow checks out the code, then builds and pushes an image:

```yaml
on:
  push:
    branches: [main]
jobs:
  build:
    runs-on: mainbus
    steps:
      - uses: actions/checkout@v4
      - run: node --version && git --version
      - name: Build and push the image
        env:
          REGISTRY_TOKEN: ${{ secrets.REGISTRY_TOKEN }}
        run: |
          mkdir -p ~/.docker
          printf '{"auths":{"git.<domain>":{"auth":"%s"}}}' \
            "$(printf 'ci-bot:%s' "$REGISTRY_TOKEN" | base64 -w0)" > ~/.docker/config.json
          buildctl build --frontend dockerfile.v0 --local context=. --local dockerfile=. \
            --output type=image,name=git.<domain>/<org>/app:${{ github.sha }},push=true
```

### What a job can do

- Run steps in `bash` or `sh`, with git, Node.js 24 (JavaScript actions such
  as `actions/checkout` and `actions/cache`), npm, curl and tar.
- Build images from your Dockerfiles, unchanged, with `buildctl` (BuildKit,
  rootless, beside the job; `BUILDKIT_HOST` is set), and push them to your
  organisation's registry.
- Reach the internet (third-party actions, package registries, base images)
  and your public applications.
- Use `actions/cache`. While your organisation is the only one with CI on the
  installation, entries are kept per repository on a shared cache server.
  With more than one organisation, each job gets an empty cache of its own and
  nothing is reused between jobs.
- Run for up to 3 hours. By default two jobs of the installation run at a time
  and the rest wait. Each has about 1 CPU and 2 GiB of memory (5 GiB at most),
  4 GiB of disk for the job and 12 GiB for builds.

**Pushing images** needs an access token with `write:package` of an account
you create for CI (here `ci-bot`), kept as an organisation secret. The job's
automatic token cannot push packages.

**Reusing layers** between jobs needs BuildKit's cache in your registry:
`--export-cache type=registry,ref=git.<domain>/<org>/app:cache --import-cache
...`.

### What a job cannot do

- Use Docker: no `docker` command, no `services:`, no `container:`, no
  `docker://` actions. Nothing privileged.
- Reach the installation's other services or your namespaces' pods through the
  cluster's own network. Use their names on the ingress, as from outside. The
  nodes' own addresses and the private networks they route to are closed too.
- Send mail directly. Use your mail provider's API.
- Trust the installation's certificates inside a Dockerfile's `RUN` steps,
  unless the Dockerfile adds them. The job itself trusts them.
- Keep anything after it ends: the pod and its files are deleted.

### Who can see what

Anyone who can push to a repository of the organisation can run code in a job,
with the organisation's and repository's Actions secrets that the workflow
names. Every job of the installation runs in the same namespace, separated
from the others only by being its own pod.

A job can read and replace the shared cache's entries of every repository of
the organisation. That includes a pull request's job and the entries of the
default branch. Do not restore a cache into a build you publish unless every
job that could write it is trusted. Another organisation's jobs never get the
shared cache.

### Registry space

Images count against your organisation's quota. Push on the default branch and
tags only, and set a cleanup rule for old packages in the organisation's
settings.

## The password manager: sign in with the platform's sign-in

The password manager (Vaultwarden) is at `https://pass.example.com`, through
the VPN. You sign in through authentik, with your authentik password and your
second factor, as for the Git service and the dashboards.

**Who can use it:** the people your administrator has put in
`mainbus-vpn-users`, and the customer administrators. Everyone else is refused
at authentik.

### Sign in for the first time

1. Open the address, or a Bitwarden app with that server URL set before you
   sign in.
2. Enter your e-mail address and choose "Sign in with MainBus".
3. Sign in at authentik and return. Your account is created; there is no
   invitation.
4. Choose a **master password**. It encrypts your vault, and nobody can
   recover it for you: choose a long one and keep it safe.

From then on you sign in with authentik, and open the vault on a device with
your master password.

### Use the apps

Use the Bitwarden browser extension, desktop app, phone app or command line
(`bw login --sso`), version 2026.10.1 or later (desktop: 2026.10.2). Older apps
cannot use an account created on MainBus 0.2.1 or later. Each device needs the
server URL above, the VPN on, and the platform's root certificate, which your
operator sends you. A phone may need the certificate trusted separately. Check
the apps your company uses before you roll them out.

Use Bitwarden's own apps. The server refuses a sign-in without the header
`Bitwarden-Client-Version` (`version_header_missing`), which a script or another
client may not send.

### API keys

> **Warning:** A personal **API key** (web vault, Account settings, Security,
> View API key; `bw login --apikey`) signs in without authentik and without
> your second factor. Keep it as safe as your master password, or do not
> create one.

The password manager has no setting that switches API keys off, and an
administrator does not see who has one. Disabling the account is the only way
to stop a key.

### If you leave or lose a device

Your administrator deactivates you in authentik, and **the same day** the
operator disables your password manager account. The second step is the one
that ends your access: an API key keeps working until the account is disabled.
The company changes the passwords you could see.

### If the sign-in service is down

You cannot sign in or add a new device until it is back. An app that is signed
in stays signed in, and its vault still unlocks with your master password. In a
long outage the operator can turn the master password sign-in back on for a
time.

### For customer administrators

- **Do not switch on "users can change their email"** for a group, a user or
  the brand in authentik (the attribute
  `goauthentik.io/user/can-change-email`). The password manager then does not
  create or link accounts for those people, and VPN accounts, which are
  identified by e-mail address, could be taken over.
- **When someone leaves,** ask the operator to disable the password manager
  account the same day you deactivate the person. If the person owned an
  organisation, ask for the organisation's API key to be rotated.
- **The policy "Account recovery administration"** of an organisation can be
  switched on only while its policy "Single organization" is on, and has to be
  switched off before that one.
- **Accounts from before single sign-on:** tell your operator before single
  sign-on is turned on. The old sign-in stops, and each account is linked to
  its authentik user at the first single sign-on, in a short window the
  operator opens. Vaults and master passwords do not change. See the
  [password manager reference](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/vaultwarden/README.md).

## Dashboards: as code only

Grafana (`https://grafana.example.com`) keeps every dashboard as code, in Git.
You cannot save dashboards, folders or alert rules in the browser. Your own
dashboards live in your Git, like your applications.

### Add a dashboard

1. Build or change it in Grafana, then choose **Export** and **Export as
   JSON**.
2. Set its `uid` to `<namespace>-<name>`.
3. Put the JSON in a ConfigMap in one of your namespaces, and commit it with
   your application.

Grafana shows the dashboard within about a minute, in the folder named after
the namespace (`c-shop`) or in the subfolder you name. Deleting the ConfigMap
removes the dashboard.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: dashboard-orders
  namespace: c-shop
  labels:
    mainbus.hardstaq.com/dashboard: "true"
  annotations:
    grafana_folder: Orders            # optional: c-shop / Orders
data:
  orders.json: |
    {
      "uid": "c-shop-orders",
      "title": "Orders",
      "editable": false,
      "panels": [
        {
          "type": "timeseries",
          "title": "CPU used by c-shop",
          "gridPos": {"x": 0, "y": 0, "w": 12, "h": 8},
          "datasource": {"type": "prometheus", "uid": "prometheus"},
          "targets": [{"expr": "sum(rate(container_cpu_usage_seconds_total{namespace=\"c-shop\", container!=\"\"}[5m]))"}]
        },
        {
          "type": "logs",
          "title": "Errors in c-shop",
          "gridPos": {"x": 12, "y": 0, "w": 12, "h": 8},
          "datasource": {"type": "loki", "uid": "loki"},
          "targets": [{"expr": "{namespace=\"c-shop\"} |= \"error\""}]
        }
      ]
    }
```

### Rules for the ConfigMap

The platform refuses a dashboard ConfigMap that breaks one of these rules, and
says which one:

- it has the label `mainbus.hardstaq.com/dashboard: "true"`;
- it holds one dashboard JSON per key, and each key ends in `.json`;
- every `uid` in the JSON starts with the namespace's name and a hyphen
  (`c-shop-orders` in `c-shop`). The uids of the data sources stay as they are
  (`prometheus`, `loki`, `alertmanager`), and so does a variable
  (`$datasource`);
- the optional annotation `grafana_folder` holds one folder name: letters,
  digits, spaces, dots, underscores and hyphens, no slash.

One ConfigMap holds at most 1 MiB.

**Keep uids unique across your own namespaces.** Grafana gives each dashboard
one uid across everyone's dashboards. The prefix keeps yours apart from the
platform's, but `c-shop` may still use `c-shop-2-orders`. Two dashboards with
one uid stop Grafana updating every customer dashboard until one of them is
changed.

### Your role in Grafana

Everybody in `customer-admins`, `customer-developers` and `customer-viewers`
is a Viewer. You see the platform's dashboards and your own. A person who is
only in `mainbus-vpn-users` has no Grafana: the sign-in is refused.

**Explore** (the compass in the menu) is open to every Viewer, for ad hoc
queries over metrics and logs. An edit of a panel stays in your browser and
cannot be saved. Grafana has deprecated the setting behind Explore, so a
future release may be without it; the dashboards, Application logs and
`kubectl logs` do not depend on it.

### Looking at logs

The dashboard **Application logs** (folder MainBus) shows logs without a query
language:

1. Choose a **Scope**: your applications (`c-*`), the default, or the
   platform's own namespaces.
2. Choose the namespace, container and pod from the lists.
3. Type a word in **Search** and read the lines. A graph above them shows the
   lines per level.

For a query of your own, use Explore with Loki.

> **Warning:** Everybody with Grafana reads every namespace's logs, production
> included. A namespace's access in Kubernetes does not apply to Grafana. Tell
> your people, and keep passwords, tokens and personal data out of your
> applications' log lines.

MainBus's collector removes known patterns of its own components' credentials
from the logs. It removes nothing that your application prints. Leave anybody
who must not read every team's logs out of `customer-developers` and
`customer-viewers`
([Contractors and restricted applications](#contractors-and-restricted-applications)).

### Metrics of your applications

Your pods' CPU, memory and network, and their log lines, are collected for
you. Your application's own `/metrics` are not scraped
([What is not included](#what-is-not-included)).

## Applications during maintenance

Once a month, on a day agreed with you in writing, the operator updates the
nodes. Only **one node at a time** goes down; the others keep running. Before
a node goes down, its workloads move:

| Workload | What happens |
|---|---|
| Deployment with one replica | Restarted on another node. With the default rolling update and no ReadWriteOnce volume, the new pod is ready before the old one stops; otherwise it is down for its restart |
| StatefulSet with one replica, or a Deployment on a ReadWriteOnce volume | Down for its restart |
| Two or more replicas | Moved one pod at a time, within its PodDisruptionBudget |
| Pod without a controller (no Deployment, StatefulSet, Job or the like) | **Stops the maintenance.** Avoid them |
| `emptyDir` volume | **Deleted** with its pod. Keep nothing there you need afterwards |
| Virtual machine | Plan for downtime (below) |

Every pod stops the normal way: its `preStop` hook runs, then SIGTERM, within
its `terminationGracePeriodSeconds`.

**Virtual machines.** A VM on a `longhorn-migratable` disk moves to another
node while running where that is possible; others are shut down and started
again elsewhere. Plan for downtime in both cases, and make sure the guest shuts
down cleanly on an ACPI request.

### Stay up while a node is down

- Run two or more replicas, spread over nodes (`topologySpreadConstraints` on
  `kubernetes.io/hostname`, or anti-affinity).
- Give the workload a PodDisruptionBudget that **allows one disruption**
  (`maxUnavailable: 1`, or `minAvailable` below the replica count).
- Use `preStop` for an orderly stop (finish requests, close connections), and
  keep `terminationGracePeriodSeconds` well below 15 minutes.

### What blocks maintenance

Two things hold a node for 15 minutes and then stop the maintenance:

- a PodDisruptionBudget that allows no disruption (`minAvailable: 1` on one
  replica, or `maxUnavailable: 0`);
- a grace period longer than 15 minutes.

The node then stays out of service until the operator sorts it out with you.

### The platform's own tools

Sign-in, Grafana and the cluster UI run two replicas each and stay up. The Git
service, the password manager and the VPN portal run one copy each and restart
once, for one to three minutes, when their node's turn comes. Running VPN
tunnels come back on their own.

## The VPN on your devices

Every tool is reached through the VPN. Your administrator gives each person a
peer in the VPN portal (`https://vpn.example.com`): a file, a QR code for the
WireGuard apps, or a mail.

- **Split tunnel.** The peer routes only the installation's internal range
  (`10.43.0.0/16` unless your installation uses another) through the VPN. The
  rest of your traffic goes its usual way.
- **DNS.** The peer names the VPN's own resolver, which answers your
  installation's names and passes every other name on. The WireGuard apps on
  macOS, iOS and Android send every query to it while the tunnel is up. If
  the installation does not answer, turn the tunnel off to get your names
  back. On Linux, limit it to your domain as shown
  [below](#the-vpn-on-a-linux-computer).
- **MTU 1280,** small enough for any path, a router with PPPoE included.
- **Isolation.** From the tunnel only DNS and HTTPS (and HTTP for the
  redirect) reach the installation. Another person's device, or any other
  address, is not reachable, whatever the file says.
- **Phones.** Set the tunnel to connect on demand or always, or the password
  manager's apps cannot sync.

### The VPN on a Linux computer

> **Never run a plain `wg-quick up` on the file as you received it.** It sends
> every DNS query of your computer through the VPN, not only those for your
> installation. While the installation does not answer, no name resolves at
> all, on any site.

Before you start:

- **Check that the computer uses systemd-resolved.** `resolvectl status` must
  show `resolv.conf mode: stub` (or `static`). Both ways below need it.
  Without it, every DNS query goes to the VPN first while the tunnel is up,
  also with NetworkManager, so turn the tunnel on only while you need it.
- **Check the file's name.** Linux allows at most 15 characters before
  `.conf`, and the portal can give 16. Rename a longer one first.

Run the commands in the file's directory. `<name>` is the file's name without
`.conf`.

**With NetworkManager** (recommended), import the file once and limit it to
your domain:

```sh
nmcli connection import type wireguard file <name>.conf
nmcli connection modify <name> ipv4.dns-search '~example.com'
nmcli connection down <name>     # the import may have brought it up
nmcli connection up <name>
```

**With wg-quick** and systemd-resolved, add this line to the file, under
`[Interface]`, before the first `wg-quick up`. Write your own domain and keep
the `DNS` line:

```ini
PostUp = resolvectl domain %i '~example.com'; resolvectl default-route %i false
```

Then `sudo wg-quick up ./<name>.conf`. Keep the `./`: without it, wg-quick
takes a short file name for the name of an interface.

Use that file on Linux only. The WireGuard apps for macOS, iOS and Android
refuse a file with a `PostUp` line.

**Check:** `resolvectl domain <name>` shows `~example.com` and no `~.`.

**If your computer no longer resolves names,** bring the tunnel down:

```sh
nmcli connection down <name>        # imported into NetworkManager
sudo wg-quick down ./<name>.conf    # started with wg-quick
```

With systemd-resolved, `sudo resolvectl revert <name>` also gives your names
back and leaves the tunnel up, but the installation's names then no longer
resolve through it.

## Network: what reaches what

| From | To | |
|---|---|---|
| Your namespaces | Each other | Open. A pod in `c-shop` reaches a Service in `c-billing` by its name (`api.c-billing.svc`) |
| Your pods | The platform | Closed, except DNS, the public ingress, the VPN's ingress, and the customer backup gateway for your database archives |
| The platform | Your pods | Open for the ingress controller (your Ingresses), monitoring and the certificate solver |

The platform's internal services (storage, monitoring, the platform database,
the platform's backup gateway, the sign-in service's internal ports) are not
reachable from your pods. If you need one, ask through a ticket. Logs need no
network path: they are read from the nodes' files.

> **Note:** Secondary network interfaces of virtual machines (Multus) bypass
> every NetworkPolicy. MainBus offers virtual machines the pod network only.

### Restrict traffic inside your namespaces

Use standard Kubernetes NetworkPolicies. In this example, only this namespace
and the ingress controller may reach the pods of `c-shop`:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: own-namespace-and-ingress
  namespace: c-shop
spec:
  podSelector: {}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector: {}                     # pods of c-shop
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
          podSelector:
            matchLabels:
              app.kubernetes.io/name: rke2-traefik   # the ingress controller
```

Leave the ingress controller in, or your Ingresses stop answering.

### Call the sign-in service and VPN-only names from a pod

An application of yours may call the sign-in service by its name from inside
the cluster, `https://auth.<domain>`, for example to sign its users in with
OpenID Connect (discovery, token, keys, userinfo).

The same path reaches every name served through the VPN entrypoint: the
MainBus tools, each with its own sign-in, and VPN-only applications under
`int.<domain>`, yours and other customers'. Two things follow:

- **Keep a sign-in on every VPN-only application.** It is what protects the
  application from other pods and from VPN users. A NetworkPolicy cannot tell
  those calls apart, because they arrive from the ingress controller.
- **The tools' local emergency logins for the operator are reachable too.**
  They ask for a password alone, without authentik's second factor.
  [Security](security.md#the-customer-boundary-from-the-operators-side) says
  how the operator protects them.

If your namespace closes its own egress, allow the ingress controller's pods
on their named ports: `vpn` (8444) for `auth.<domain>` and other VPN-only
names, `websecure` (8443) for public names. A policy is judged after the
Service picked a pod, so a rule for port 443 leaves the sign-in calls hanging
with no clear error.

```yaml
egress:
  - to:
      - namespaceSelector:
          matchLabels:
            kubernetes.io/metadata.name: kube-system
        podSelector:
          matchLabels:
            app.kubernetes.io/name: rke2-traefik
    ports:
      - {protocol: TCP, port: vpn}
      - {protocol: TCP, port: websecure}
```

### Trust the sign-in service's certificate

The installation's own CA signs the certificate of the sign-in service, and no
container image trusts that CA. Take it from a certificate of your own:

1. Any Certificate from the ClusterIssuer `mainbus-ca` in your namespace (an
   Ingress's certificate is one) has the CA in the key `ca.crt` of its Secret.
2. Mount that key and add it to what your application trusts: the OIDC
   library's CA option, or your image's CA bundle.

A setting that replaces the system's CAs with this one file also stops
trusting public sites. The operator can give you the CA certificate itself; it
is public.

## VPN-only applications: names under `int.<domain>`

Every MainBus tool is reached through the VPN. Your own applications choose
per Ingress, with the annotation
`traefik.ingress.kubernetes.io/router.entrypoints`:

| Value | Reached from |
|---|---|
| `websecure` | the internet |
| `vpn` | the VPN only |
| left out | both |

Give an application for the VPN only a name under the reserved subzone
**`int.<domain>`**, for example `intranet.int.example.com`, with
`router.entrypoints: vpn`. Connected to the VPN, every name under
`int.<domain>` resolves to the VPN's ingress, with nothing else to set up. The
platform refuses a name under `int.<domain>` on any other entrypoint.

Pods inside the cluster can call such an application by its `int.` name or by
its Service name. Other customers' pods can call the `int.` name too, so keep
the application's own sign-in on.

**Other names.** A VPN-only application can also keep a name of your own
domain, if your company's DNS points it at the VPN's ingress address for VPN
users. The operator gives you the address. Do not use a VPN-only name under
`<domain>` outside `int.<domain>`: public DNS either does not know it or sends
the browser to the public ingress, which answers 404.

## Certificates of your own

Names under `<domain>` can use the platform's CA
(`cert-manager.io/cluster-issuer: mainbus-ca`), trusted by devices that
installed it.

For public names, or certificates every browser trusts, bring your own issuer
into your namespace: Let's Encrypt or another ACME CA with your own account
(HTTP-01 for public names, DNS-01 for VPN-only names and wildcards), or a CA of
your own. Try a new issuer on a name that is not in use, before you move an
application to it.

Recipes, and what is refused, are in the
[customer namespaces reference](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/customer-namespaces/README.md#your-own-certificates).

## GitOps with Flux in your namespaces

The installation runs Flux, and you may use it in your own namespaces:
GitRepositories, OCIRepositories, HelmRepositories, Kustomizations,
HelmReleases, Alerts and Receivers, and the Flux Operator's ResourceSets.

The platform refuses an object that breaks one of two rules:

- **Every Kustomization, HelmRelease and ResourceSet names
  `spec.serviceAccountName`**, a ServiceAccount in the same namespace. Flux
  applies your manifests as that account, so it can do only what you granted
  it.
- **Everything it refers to is in the same namespace:** its source, its chart,
  its dependencies, and the objects an Alert or a Receiver watches. No
  `spec.kubeConfig`.

A namespace `c-shop` deploying from a repository of its own:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata: {name: flux-deployer, namespace: c-shop}
---
# edit in this namespace only: enough to deploy, and not the admin of whoever
# writes in the namespace (use admin only if the deployer must create
# RoleBindings).
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: flux-deployer, namespace: c-shop}
roleRef: {apiGroup: rbac.authorization.k8s.io, kind: ClusterRole, name: edit}
subjects:
  - {kind: ServiceAccount, name: flux-deployer, namespace: c-shop}
---
apiVersion: source.toolkit.fluxcd.io/v1
kind: GitRepository
metadata: {name: shop, namespace: c-shop}
spec:
  interval: 5m
  url: https://github.com/acme/shop.git
  ref: {branch: main}
  secretRef: {name: shop-git}   # username and an access token
---
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata: {name: shop, namespace: c-shop}
spec:
  interval: 10m
  path: ./deploy
  prune: true
  serviceAccountName: flux-deployer
  sourceRef: {kind: GitRepository, name: shop}
```

To deploy into your other namespaces, grant the account roles there with a
RoleBinding. It can never be given more than you hold, so Flux never changes
anything outside your namespaces.

**Use a Git service outside the installation for the source.** Flux cannot
read repositories of the installation's own Git service: inside the cluster
`https://git.example.com` leads to the VPN entrypoint, which does not admit
Flux's controllers. If you need this, ask through a ticket.

## Your data: backups, snapshots and databases

The platform can be rebuilt from Git; your data cannot. The platform protects
it in three ways, and you keep a fourth:

| What | Protects | Who does it |
|---|---|---|
| [Nightly backups](#nightly-backups) | Volumes of the class `longhorn` | The platform |
| [Snapshots](#snapshots-of-your-volumes) | Any volume, at the moment you choose | You |
| [Database archives](#postgresql-databases) | PostgreSQL, to any second within the retention | The platform, once you declare the database |
| [Git](#your-kubernetes-objects-keep-them-in-git) | Your Kubernetes objects | You |

The limits below (10 snapshots, 30 days, one key) are defaults. Restore each
application's data once before you rely on it, and again after you change how
the application stores data.

### Nightly backups

The platform backs up every volume your applications claim with the class
`longhorn` (the default), at 02:00 every day and at 03:00 on Sunday (UTC). The
backups are encrypted with a key that the operator holds, and stored in
another location. How long they are kept is
the installation's setting, for example 7 daily and 4 weekly.

**What is not in the nightly backup:**

- **A claim on `longhorn-nobackup`:** your choice, for data you can rebuild.
- **The disks of virtual machines** (`longhorn-migratable`). Take snapshots of
  them yourself.
- **A claim that no pod holds at 02:00,** for example of an application scaled
  to zero or a job that runs at another hour. It is skipped until a night it is
  in use. Take a snapshot after writing to it.

**To restore a nightly backup,** open a ticket with the namespace, the claim
and the day. The operator makes the backup appear as a VolumeSnapshot in your
namespace, and you restore it like any other snapshot. The nightly backup
itself stays.

### Snapshots of your volumes

A **VolumeSnapshot** copies a claim of your namespace out of the cluster into
the backup store at the moment you ask. Its class is `longhorn-offsite`, the
only one and the default. Take one before an upgrade or a migration, and
restore it into a new claim when you need it back:

```yaml
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata: {name: data-before-upgrade, namespace: c-shop}
spec:
  volumeSnapshotClassName: longhorn-offsite
  source: {persistentVolumeClaimName: data}
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: data-restored, namespace: c-shop}
spec:
  storageClassName: longhorn
  accessModes: [ReadWriteOnce]
  resources: {requests: {storage: 10Gi}}
  dataSource: {apiGroup: snapshot.storage.k8s.io, kind: VolumeSnapshot, name: data-before-upgrade}
```

`kubectl -n c-shop get volumesnapshot` shows `READYTOUSE` true once the copy is
in the store.

- **Speed.** The first snapshot of a claim uploads all its data; the ones after
  it send the blocks that changed. As a reference, uploads run at
  about 1.6 MB/s per volume, so the first snapshot of a 10 GB claim takes close
  to two hours. Restores run at about 60 MB/s.
- **Consistency.** A snapshot of a running application is like pulling the
  power: a database recovers from it as from a crash. Scale the application to
  zero for a clean copy, or use a database of the platform, whose backups need
  no stop.
- **Cost.** A snapshot uses space in the backup store until you delete it, and
  no space on the cluster's disks. Deleting the VolumeSnapshot deletes its copy
  in the store.
- **How many.** At most 10 VolumeSnapshots per namespace (the quota's
  `count/volumesnapshots.snapshot.storage.k8s.io`). Delete old ones, or ask
  for a different number.
- **The restored claim** is a new claim, counted in your quota's
  `requests.storage` and at least as large as the snapshot's `RESTORESIZE`.
  Point your application at it, or copy files out of it.
- **Your namespace only.** A snapshot names a claim of its own namespace, and a
  claim restores only from a snapshot of its own namespace. The platform
  refuses any other class.
- **Who.** Your administrators and developers create and delete snapshots;
  viewers see them.
- **Virtual machines.** A VolumeSnapshot of a VM disk's claim, or KubeVirt's
  VirtualMachineSnapshot, uses the same class. Restore one to a test VM before
  you rely on it.
- **After the installation is rebuilt** your VolumeSnapshot objects are gone.
  Their copies stay in the store, and the operator makes them appear again on
  request.

### PostgreSQL databases

You may run PostgreSQL databases with CloudNativePG in your namespaces. Each
database is a `Cluster` you write. The platform archives its changes (WAL)
continuously and takes a full copy (a base backup) every night, encrypted, into
the backup store.

You can bring a database back to any second within its retention, up to its last
archived WAL segment, yourself. A segment is archived when it is full or after
at most 5 minutes (CloudNativePG's default `archive_timeout`). So losing the
whole installation loses the last few minutes of writes, and more if archiving
was failing. Before a planned rebuild the operator archives the current segment
of every database.

#### Set up a database

**1. The key.** The archive goes through the platform's customer backup
gateway, which needs a key. The operator gives it to one of your administrators
once, as an item in your installation's password manager. Keep it in your
repository as a Secret named `db-backup`, encrypted with SOPS
([Your Kubernetes objects](#your-kubernetes-objects-keep-them-in-git)), in
every namespace with a database:

```yaml
apiVersion: v1
kind: Secret
metadata: {name: db-backup, namespace: c-shop}
type: Opaque
stringData: {ACCESS_KEY_ID: "<from the operator>", ACCESS_SECRET_KEY: "<from the operator>"}
```

> **Warning:** It is one key for all your namespaces. Whoever can read
> `db-backup` in one of them can read, overwrite and delete the database
> archives of all of them.

Use the gateway for database archives only. Anything else written through it
lands in the store the platform's own backups use.

**2. Where the archive goes,** one per namespace:

```yaml
apiVersion: barmancloud.cnpg.io/v1
kind: ObjectStore
metadata: {name: db-backup, namespace: c-shop}
spec:
  retentionPolicy: 7d
  configuration:
    destinationPath: s3://c-shop/
    endpointURL: http://customer-backup-gateway.mainbus-backup.svc:8080
    s3Credentials:
      accessKeyId: {name: db-backup, key: ACCESS_KEY_ID}
      secretAccessKey: {name: db-backup, key: ACCESS_SECRET_KEY}
    wal: {compression: gzip}
    data: {compression: gzip}
  instanceSidecarConfiguration:
    resources: {requests: {cpu: 10m, memory: 64Mi}, limits: {memory: 256Mi}}
```

**3. The database:**

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata: {name: shop-db, namespace: c-shop}
spec:
  instances: 2
  storage: {size: 4Gi, storageClass: longhorn-nobackup}
  resources: {requests: {cpu: 100m, memory: 512Mi}, limits: {memory: 512Mi}}
  plugins:
    - name: barman-cloud.cloudnative-pg.io
      isWALArchiver: true
      parameters: {barmanObjectName: db-backup}
```

**4. The nightly base backup:**

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: ScheduledBackup
metadata: {name: shop-db-daily, namespace: c-shop}
spec:
  cluster: {name: shop-db}
  schedule: "0 30 0 * * *"
  immediate: true
  backupOwnerReference: self
  method: plugin
  pluginConfiguration: {name: barman-cloud.cloudnative-pg.io}
```

**5. Connect.** CloudNativePG writes the Secret `shop-db-app` (keys
`username`, `password`, `uri` and others) and the Service `shop-db-rw` (the
primary, port 5432) in the same namespace. Your application reads the Secret
and connects to `shop-db-rw:5432`.

If your namespace closes its own egress, allow the database's pods to the
customer backup gateway's pods on their named port `s3` (8080): namespace
`mainbus-backup`, label `app.kubernetes.io/name: customer-backup-gateway`.

#### What the platform requires

The platform refuses anything else, with a message saying why:

- Every Cluster archives: the plugin `barman-cloud.cloudnative-pg.io` with
  `isWALArchiver: true` and a `barmanObjectName`.
- A Cluster has two instances or more, or `enablePDB: false` on a single one. A
  single instance with its default disruption budget would block every node's
  maintenance.
- No `spec.backup.barmanObjectStore`: use the plugin.
- An ObjectStore names only the Secret `db-backup`. On the customer backup
  gateway its `destinationPath` is `s3://<its namespace>/` or a path under it.
- An ObjectStore sets `retentionPolicy` in days, weeks or months (`7d`, `2w`,
  `1m`), at most 30 days. `7d` is the recommended value.

An ObjectStore with an S3 provider of your own, outside the installation, is
allowed. The encryption and retention are then yours, not the platform's.

#### Recommendations

- Put the storage on `longhorn-nobackup`. The archive is the backup; a nightly
  copy of a running database's volume would not be consistent.
- Schedule base backups at 00:30, as above: before the platform's own at 01:00
  and the volumes' at 02:00.
- Set `imageName` to a PostgreSQL image of your choice. Without it, a new
  Cluster gets the platform's default major version: 19 from MainBus 0.2.1
  on, 18 before. An existing Cluster keeps its version, but one that is deleted
  and applied again is a new one, so write the image it runs into its manifest.

#### Recover to a point in time

Create a new Cluster that recovers from the archive up to a moment, beside the
running one:

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata: {name: shop-db-pitr, namespace: c-shop}
spec:
  instances: 1
  enablePDB: false
  storage: {size: 4Gi, storageClass: longhorn-nobackup}
  bootstrap:
    recovery:
      source: shop-db
      recoveryTarget: {targetTime: "2026-12-09T10:15:00Z"}
  externalClusters:
    - name: shop-db
      plugin:
        name: barman-cloud.cloudnative-pg.io
        parameters: {barmanObjectName: db-backup, serverName: shop-db}
  plugins:
    - name: barman-cloud.cloudnative-pg.io
      isWALArchiver: true
      parameters: {barmanObjectName: db-backup, serverName: shop-db-pitr}
```

Set `imageName` in the recovery Cluster to an image of the source's major
version. An archive written by PostgreSQL 18 does not start on 19.

1. Choose a time in UTC within the retention, after the oldest base backup
   kept.
2. Once the Cluster is ready, read from `shop-db-pitr-rw`. Copy out what you
   need or point your application at it.
3. Delete the Cluster you no longer want.

Its `serverName` differs from the source's, so the two never write into the
same archive. A second attempt needs another `serverName` (`shop-db-pitr-2`):
the first attempt's archive stays in the store, and a Cluster refuses to
archive into a non-empty one.

A recovery Cluster you keep for more than a day needs a ScheduledBackup of its
own, or the platform reports it as a database without a base backup.

**To have the operator do it,** open a ticket with the namespace, the Cluster
and the time. The operator applies the same recovery Cluster in your namespace.

#### Sizes, upgrades and rights

**Quota.** A database's pods and claims count in your namespace's quota like
any other. `shop-db` above takes 2 x 512Mi of memory and 2 x 4Gi of
`requests.storage`, plus 10m CPU and 64Mi for the archiving sidecar of each
instance. The archive and the base backups are in the backup store, not in your
quota.

**Upgrades.** An update of CloudNativePG or of its backup plugin in a platform
release restarts your instances one at a time, the primary last. By default the
primary restarts in place, and the database is away meanwhile. With two or more
instances and `primaryUpdateMethod: switchover` in the Cluster, a replica takes
over instead.

**Who.** Your administrators and developers create and change databases;
viewers see them.

#### After the installation is rebuilt

Your database archives are still in the store. A Cluster that comes back from
your Git as a new, empty database finds the old archive under its name and
refuses to archive; the platform warns the operator.

So the operator and you recover each database from its archive first. Use a
recovery Cluster as above whose `source` is the old database and whose
`serverName` is new (for example `shop-db-2`), with the `imageName` of the old
database's major version, and point your application at it.

### Your Kubernetes objects: keep them in Git

Everything you apply by hand lives only inside the cluster and does not come
back when the installation is rebuilt: Secrets, ServiceAccounts, RoleBindings,
your Flux objects. Everything in your Git comes back. The platform does not
back up Kubernetes objects.

Deploy with Flux
([GitOps with Flux in your namespaces](#gitops-with-flux-in-your-namespaces))
and encrypt your Secrets in your repository with [SOPS](https://getsops.io), to
an age key that only you hold:

1. In your repository, add a `.sops.yaml` that encrypts `data` and `stringData`
   to your age recipient. Commit every Secret encrypted, `db-backup` among
   them.
2. In each namespace, create a Secret `sops-age` with your age key (a key
   ending in `.agekey`), and name it in your Kustomization:

   ```yaml
     decryption:
       provider: sops
       secretRef: {name: sops-age}
   ```

3. Keep a **bootstrap kit** outside the cluster, with the age key in your
   password manager: the Secret `sops-age`, the Git credentials, the
   ServiceAccount and its RoleBinding, the GitRepository and the Kustomization.

After a rebuild you apply the kit again, and your Flux brings back the rest,
`db-backup` included.

### Seeing your backups

Grafana's folder MainBus has a dashboard **Customer backups**. Choose a
namespace to see:

- per claim, its last nightly backup, its age and size;
- per database, whether archiving works, the last base backup and the earliest
  time you can recover to;
- your VolumeSnapshots, ready or failing, with their sizes.

Alerts go to the operator, who tells you: a volume without a backup for more
than 26 hours, a database not archiving or without a base backup for 26 hours,
a failing snapshot.

### In the MainBus UI

The MainBus UI (`https://ui.example.com`) has a **Backups** page per customer
namespace, for members of `customer-admins` and `customer-developers` who may
create snapshots or databases there. It shows the namespace's claims with their
last nightly backup, its VolumeSnapshots, its databases with the window you can
recover to, and the quota left.

It makes four things, always something new, never over what exists:

- a snapshot of a claim now;
- a new claim from a snapshot;
- a new database, with the ObjectStore `db-backup` if the namespace has none;
- a new database recovered to a point in time.

Each is shown first as YAML with the cluster's own verdict (a dry run), then
created. The page acts with your own rights, as kubectl and Headlamp do, so
RBAC, the rules above and your quota apply.

A database recovered from the archive of a deleted one gets the platform's
default major version of PostgreSQL. If the deleted one ran another, 18 for
example, take the YAML of the preview, add an `imageName` of that version and
apply it with kubectl.

It never makes the Secret `db-backup`: without it, the database form says whom
to ask. It deletes nothing; delete with kubectl or Headlamp, or in your Git.

### Taking your data out

- **Databases:** run `pg_dump` against `<cluster>-rw`.
- **Volumes:** restore a snapshot into a claim and copy the files out.

## What the operator can see

The operator administers your installation. Its access is full and always on,
not granted on demand, and you cannot switch it off.

Its account is named clearly, and what it does appears in every tool's logs
like anyone else's. Who changed what is in Git, in the sign-in service's events
and in the tools' logs. MainBus configures no audit log for the Kubernetes API
([Cluster access](cluster-access.md#api-audit-logging)).

## What is not included

The platform does not include the following. Use the alternative, or ask
through a ticket.

| Not included | Use instead |
|---|---|
| Object storage (S3) for your applications | An S3 provider of your own, over the internet. The platform offers volumes, not buckets |
| Single sign-on with your own directory (Microsoft Entra ID, Google, AD or LDAP) in the standard configuration | Accounts your administrators create in authentik. authentik supports such directories; ask the operator |
| Scraping of your applications' own `/metrics` | The CPU, memory, network and log data collected for every pod |
| Alert rules of your own (PrometheusRule), and alerts sent to you | Your own monitoring outside the installation, and the dashboards in Grafana |
| Mail through the platform's relay | Your own mail provider, over the internet |
| A secret store for applications | Kubernetes Secrets in your namespaces. The password manager is for people; nothing hands its entries to pods |
| An encryption key for the backups that you hold | Your own copies of the data, encrypted with your key ([Taking your data out](#taking-your-data-out)) |
| One export of all your data | A dump per database and a copy per volume ([Taking your data out](#taking-your-data-out)) |
| An API to create namespaces from your pipelines | The MainBus UI |
| Automated deletion of a namespace | A ticket: the operator deletes it by hand |
| Hooks of your own during maintenance | `preStop` hooks and PodDisruptionBudgets ([Applications during maintenance](#applications-during-maintenance)) |

**The S3 addresses you may see inside the cluster** are the backup store's
gateways. The platform's is closed to your pods; the customer backup gateway
takes your database archives only. The repository `customer-objects` is the Git
repository that records your namespaces, not object storage.

**Which alerts reach whom.** Alerts you and the operator share (quota nearly
full, a volume filling up, a failing backup) reach the operator. An alert about
your own workloads alone, such as a crash looping container or a certificate of
yours about to expire, is not sent to anybody: watch your workloads in Grafana.
