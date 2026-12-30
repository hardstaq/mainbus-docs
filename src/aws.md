# AWS

Install and operate MainBus on AWS: three EC2 instances in one EU
Availability Zone behind a Network Load Balancer, with backups in S3 in
another country.

Release testing for AWS runs against an emulator, so create a non-production
installation in your account first.

Start with [First installation](#the-first-mainbus-up). The sections after it
are the reference for the account, the configuration, the credentials, the
buckets and each `mainbus` command. `aws1` is the example environment in
commands and paths; replace it with the name of yours.

## First installation {#the-first-mainbus-up}

You need:

- a workstation prepared as in [A new workstation](new-workstation.md), with
  `mkfs.ext4` from e2fsprogs 1.43 or later;
- two YubiKeys;
- an AWS account of its own for the installation, prepared with the
  [checklist for a new account](#new-account-checklist);
- an environment repository made from `examples/environments/aws-sample`
  ([Environments](environments.md#creating-an-environment-repository)).

1. **Configure the environment.** Fill in `environment.yml`
   ([Configure the environment](#the-environment-aws1)).
2. **Create the IAM users.** Render the bootstrap stack, deploy it by hand
   and create the access keys
   ([Account and bootstrap](#the-account-and-the-bootstrap)):

   ```sh
   mainbus aws-bootstrap -e aws1
   ```

3. **Store the access keys** on your YubiKeys
   ([Store the keys on hardware keys](#the-key-ceremony)). `mainbus tools`
   installs the pinned sops that this needs:

   ```sh
   mainbus tools -e aws1
   mainbus aws-operator-recipients -e aws1
   mainbus aws-key-set -e aws1 --kind cluster_write
   mainbus aws-key-set -e aws1 --kind backup_write
   mainbus aws-key-set -e aws1 --kind cluster_read
   mainbus aws-key-set -e aws1 --kind cluster_failover
   ```

4. **Check the keys and their rights:**

   ```sh
   mainbus aws-smoke -e aws1
   ```

5. **Reserve the network and the addresses.** This creates the
   CloudFormation stack and writes `provider.yml`:

   ```sh
   mainbus reserve -e aws1
   ```

6. **Set the VPN endpoint.** Copy the VPN's Elastic IP from `provider.yml`
   into `environment.yml` as `vpn.endpoint: <that address>:51821`. Commit
   both files.
7. **Build the node image:**

   ```sh
   mainbus node-image -e aws1
   ```

8. **Create the secrets.** Type the mail relay's login and the access keys of
   the two S3 users ([Buckets](#the-buckets)):

   ```sh
   mainbus secrets-init -e aws1
   mainbus secret-set -e aws1 --file clusters/aws1/secrets/mail-relay/mail-relay-upstream.sops.yaml
   mainbus secret-set -e aws1 --file clusters/aws1/secrets/backup/backup-store.sops.yaml
   mainbus secret-set -e aws1 --file clusters/aws1/secrets/monitoring/logs-store.sops.yaml
   ```

   Try the access keys and the mail login at their services
   ([Check the typed credentials](secrets.md#check-the-typed-credentials)):

   ```sh
   mainbus secret-check -e aws1
   ```

   [Back up the age key](secrets.md#back-up-the-key) at once and add both
   deploy keys.
9. **Check, commit and push** the environment repository. Flux reads what is
   pushed:

   ```sh
   mainbus check --repo <mainbus-env-aws1> --all
   ```

10. **Install,** then check the keys again. The bucket checks of
    `aws-smoke` need the buckets that `mainbus up` creates:

    ```sh
    mainbus up -e aws1
    mainbus aws-smoke -e aws1
    ```

`mainbus reserve`, `mainbus node-image`, `mainbus secret-check`, `mainbus up`
and `mainbus aws-smoke` each ask for one YubiKey PIN and one touch.

Every step is safe to run again. `mainbus reserve` changes nothing when the
stack is current, `mainbus node-image` keeps the AMI it finds, and
`mainbus up` resumes where an earlier run stopped.

## Checklist for a new account {#new-account-checklist}

Before the first installation:

- **Root user.** MFA with hardware FIDO2 keys, no access key, and a
  recovery that does not depend on the same keys. Use an administrator login
  with MFA for the console.
- **Block Public Access** for S3 is on for the whole account.
- **Quotas** in `aws.region` (Service Quotas): at least 24 vCPUs for
  On-Demand Standard instances, and 5 Elastic IPs. An installation uses
  exactly 5, the default quota; new accounts can start with fewer vCPUs.
- **Instance type.** `aws.instance_type` is offered in `aws.zone_id`.
- **Load balancing role.** Look in IAM, **Roles**, for
  `AWSServiceRoleForElasticLoadBalancing`. The answer decides the parameter
  `ElbServiceLinkedRole` of the bootstrap stack.
- **Policies.** After you deploy the bootstrap stack, check its policies
  in the IAM Policy Simulator, above all the deny statements that depend on
  tags. Then run `mainbus aws-smoke`.
- **Price.** Calculate it for your account with the
  [AWS Pricing Calculator](https://calculator.aws/).

After the first `mainbus up`, before you put workloads on it:

- `mainbus aws-smoke` passes with the buckets in place.
- `mainbus failover` moves the VPN address and clients reconnect.
- An ordinary pod cannot reach the instance metadata service at
  `169.254.169.254`.
- The instance type encrypts the traffic between nodes. In AWS CloudShell, in
  `aws.region`, this prints `true`:

  ```sh
  aws ec2 describe-instance-types --instance-types c6a.2xlarge \
    --query 'InstanceTypes[0].NetworkInfo.EncryptionInTransitSupported'
  ```

- A [restore](backups.md#restore) from the backup bucket works. Rehearse
  it on a non-production installation.

**An existing backup bucket.** `mainbus up` creates the backup bucket with
Object Lock on stage `pre` and `prod`, and refuses an existing one without
it. Turn Object Lock on in the S3 console (**Properties**, **Object Lock**)
with versioning on, or delete the empty bucket and run `mainbus up` again.

## Configure the environment {#the-environment-aws1}

The provider's settings are the `aws` section of
`environments/<env>/inventory/environment.yml`.
`examples/environments/aws-sample` has every key.

| Key | What |
|---|---|
| `account_id` | The account's id, 12 digits, in quotes: YAML drops a leading zero otherwise |
| `region` | Where the nodes run, an EU region: `eu-central-1` (Frankfurt), `eu-central-2`, `eu-west-1`, `eu-west-2`, `eu-west-3`, `eu-north-1`, `eu-south-1` or `eu-south-2` |
| `zone_id` | The one Availability Zone, by its **AZ ID** such as `euc1-az2`. A zone name such as `eu-central-1b` can mean another zone in another account |
| `backup_region` | The region of both buckets, in another country than `region`, for example `eu-west-1` (Ireland). Equal to `backup_store.region` |
| `instance_type`, `nodes` | The type and number of the nodes, for example three `c6a.2xlarge` (8 vCPU, 16 GiB). x86_64 only |
| `network` | `cidr`: the VPC. `nodes`: the nodes' subnet. `loadbalancer`: a subnet for the load balancer alone. `vpn_private_ip`: the VPN's floating address in the nodes' subnet, never a node's |
| `volumes` | Optional: `root_gb` 40, `data_gb` 100, `images_gb` 40, `data_iops` 3000, `data_throughput` 125, for each node's gp3 volumes. Applies to new nodes; the volumes of a running node are never changed |
| `budget` | Optional: `monthly_usd` and `email`, an AWS Budgets alert at 80 % of the amount and at a forecast above it |

Every key without "Optional" is required. `mainbus check` and the preflight
of `mainbus up` check them.

AWS keeps the first four addresses and the last one of every subnet. Do not
use them for a node or the VPN.

> **Note:** One Availability Zone means that an outage of the zone is an
> outage of the installation. The backups are in another country.

The rest of the file is the same on every provider
([Environments](environments.md#the-configuration-file)), with these
requirements on AWS:

- each node has its fixed private address in the host variable
  `mainbus_node_ip`, for example 10.0.1.11 to 10.0.1.13;
- `backup_store.endpoint` is `https://s3.<backup_region>.amazonaws.com`,
  `backup_store.bucket` is `mainbus<env>` without hyphens and `logs.bucket`
  is `mainbus<env>logs`;
- `vpn.endpoint` is the VPN's Elastic IP on port 51821;
- `firewall.node_networks` is exactly the nodes' subnet;
- `firewall.operator_sources` lists who may reach SSH and the Kubernetes API:
  at most 40 single addresses, each a `/32`, or exactly `[0.0.0.0/0]`, which
  admits every address. Name single addresses if yours are static;
- `network.encrypt_pod_traffic` may be `false` only on an instance family
  whose traffic AWS encrypts in transit, such as c6a, c6i, m6a or m7i;
- there is no `virtualization` section.

**The environment's name has at most 18 characters**, because AWS limits the
names of target groups. The names of all objects are in
[Naming](naming.md).

## Account and bootstrap {#the-account-and-the-bootstrap}

One account holds the cluster and its backups. Everything IAM is in a
CloudFormation stack that you deploy by hand, so no MainBus key can widen its
own rights: none of them has an `iam:` write action.

1. Create the account, its root MFA and an administrator login
   ([checklist](#new-account-checklist)). Set `aws.account_id`.
2. Render the template. This needs no credential and calls nothing on AWS:

   ```sh
   mainbus aws-bootstrap -e aws1
   ```

3. Review `environments/aws1/aws/bootstrap.yaml` in the environment
   repository and commit it.
4. Deploy it in the CloudFormation console: region `aws.region`, stack name
   `mainbus-aws1-iam`, and the acknowledgement for named IAM resources. Set
   the parameter `ElbServiceLinkedRole`:
   - `create` (the default) for a new account;
   - `exists` if IAM already lists `AWSServiceRoleForElasticLoadBalancing`.
     A second one cannot be created.
5. In the IAM console, create one access key per user ("Application running
   outside AWS").

The stack holds:

- six IAM users, `mainbus-aws1-<kind>`, with their policies;
- the nodes' role and instance profile, `mainbus-aws1-node`;
- the service-linked role of Elastic Load Balancing. It stays when the stack
  is deleted;
- the budget alert, if `aws.budget` is set.

After a change of the policies, run `mainbus aws-bootstrap` again and update
the stack by hand.

### What each user may do

| User | May | May not |
|---|---|---|
| `cluster-read` | Read EC2, load balancing, CloudTrail, quotas, CloudFormation and the buckets' configuration; prepare a change set, for `mainbus drift` | Write anything or execute a change set |
| `cluster-write` | Manage the stack, the instances and the images in `aws.region`, pass the nodes' role to EC2, create and configure the logs bucket | Touch the backup bucket, objects tagged for another environment, or IAM; destroy, stop, detach or tag untagged objects |
| `cluster-failover` | Move the environment's Elastic IPs and private addresses | Anything else |
| `backup-write` | Create and configure the backup bucket, including its lifecycle | Delete the bucket or a version, or change a retention or legal hold |
| `backup-store` | Read and write objects of the backup bucket. A delete only writes a delete marker | Delete a version or configure the bucket |
| `logs-store` | Read, write and delete objects of the logs bucket | Anything else |

The policies tell environments apart by the tag `mainbus/env`. Every object
of MainBus carries it from its creation.

`cluster-write` can still add to and reconfigure an **untagged** object in
`aws.region`: it can add a security group rule or a route, associate an
address, change attributes, register targets or start an instance. Use an
account that holds only MainBus.

## Access keys {#the-keys}

The four operator keys are stored in
`environments/<env>/secrets/aws.sops.yaml`, one per kind:

| Kind | IAM user | Used by |
|---|---|---|
| `cluster_read` | `mainbus-<env>-cluster-read` | `mainbus status`, `drift`, `aws-smoke` |
| `cluster_write` | `mainbus-<env>-cluster-write` | `mainbus reserve`, `node-image`, `up`, `down`, `purge`, `aws-smoke` |
| `cluster_failover` | `mainbus-<env>-cluster-failover` | `mainbus failover`, `aws-smoke` |
| `backup_write` | `mainbus-<env>-backup-write` | `mainbus up`, `aws-smoke` |

The file is **encrypted only to the operator's YubiKeys**, never to the
environment's age key. The cluster holds that age key and Flux fetches the
whole repository, so the cluster could decrypt anything encrypted to it.
`mainbus aws-key-set` and `mainbus check` refuse a rule that names an
environment's recipient.

```sh
mainbus aws-key-set -e aws1 --kind cluster_write
mainbus aws-key-set -e aws1 --kind cluster_write --force   # a rotated key
```

The command asks for the Access key ID and the Secret access key at two
hidden prompts, or reads two lines from stdin, for example from a password
manager. It checks their form and refuses temporary keys (`ASIA`). The pair
goes to sops through a pipe and is never an argument, a file in clear or part
of the output; only the lengths are shown.

**Rotate a key.** Access keys of IAM users never expire. An IAM user can have
two keys, so rotate without a gap:

1. Create the user's second key in the IAM console.
2. Store it with `mainbus aws-key-set ... --force`.
3. Run `mainbus aws-smoke`.
4. Deactivate and delete the old key in the console.

Deactivate a leaked key in the console at once.

## Store the keys on hardware keys {#the-key-ceremony}

The keys are kept like the tokens on Hetzner Cloud: two YubiKeys, each with
its own `age-plugin-yubikey` identity, either of which decrypts. No private
key exists in a file.

1. **Prepare the workstation and create the identities.** Follow steps 1 to 3
   of [Hetzner Cloud](hcloud.md#the-token-ceremony). If your YubiKeys already
   have identities from a Hetzner Cloud installation, use those.
2. **Write the recipients** into `.sops.yaml`, once per installation and when
   a YubiKey is added or removed. This needs no YubiKey. From the code
   checkout:

   ```sh
   ENV=aws1
   DATA=$(bin/mainbus locate $ENV --field data_root)   # its environment repository
   mainbus aws-operator-recipients -e $ENV
   git -C "$DATA" add .sops.yaml && git -C "$DATA" commit   # public keys only
   ```

   The command reads the public `Recipient:` (or `public key:`) lines of the
   operator's identities file: `~/.config/mainbus/identities/<repository>.txt`
   if it exists, where `<repository>` is the directory name of the environment
   repository's checkout, else `~/.config/mainbus/operator-identities.txt`.
   `bin/mainbus locate $ENV --field identities` prints the one in use, and
   `--operator-identities FILE` names another. It writes them over the placeholder
   `PLACEHOLDER_OPERATOR_RECIPIENT_<env>` in the rule
   `^environments/<env>/secrets/aws\.sops\.yaml$`. It refuses a recipient that
   belongs to an environment, and replaces recipients only with `--force`.
3. **Store each key** with `mainbus aws-key-set`, once per kind, not once per
   YubiKey. The first key creates the file and needs no YubiKey. Every later
   one needs the PIN and a touch of whichever YubiKey is plugged in. The run
   ends with "ok: ... encrypted only to 2 operator recipient(s)": commit the
   file.

Every run of a command that takes a key then asks for the PIN and one touch.

### Adding, removing or losing a YubiKey

Follow [Adding a YubiKey](hcloud.md#adding-a-yubikey),
[Removing a YubiKey](hcloud.md#removing-a-yubikey-lost-broken-or-retired) or
[Losing every YubiKey](hcloud.md#losing-every-yubikey) with
`mainbus aws-operator-recipients`, `mainbus aws-key-set` and the file
`environments/<env>/secrets/aws.sops.yaml`.

For a lost or stolen YubiKey, give the file a new data key (`sops rotate -i`),
**deactivate the four access keys in the IAM console** and store new ones with
`mainbus aws-key-set ... --force`. Deactivating is what makes the old copies
in Git useless.

### Security limits

The repository holds only ciphertext and public keys. A copy of it, the
laptop's disk or the cluster cannot decrypt an operator key. Plan for these
limits:

- **During a run** the keys are in the memory of `bin/mainbus` and in the
  environment of its `ansible-playbook` child, where any process of the same
  user can read them. A touch is cached for 15 seconds. Review changes to the
  checkout before you run a command with cloud credentials.
- **`mainbus up` holds two keys**, `cluster_write` and `backup_write`. A
  compromised run reaches the cluster and the backup bucket's configuration.
- **`backup_write` can weaken the backups.** It may change the bucket's
  lifecycle, so that S3 expires versions, its default retention, so that new
  versions are locked for less time, and its policy, so that another AWS
  account gets access. On stage `pre` and `prod`, Object Lock
  keeps every version already locked until its 14 days end. On stage `lab` there is no
  Object Lock.
- **One account holds the cluster and its backups.** Whoever controls the
  root user, or a suspension of the account, reaches both. Keep the root MFA
  and its recovery safe.
- **The keys work from any address**, and they are not bound to an MFA
  session.
- **The nodes' role** is available to root on a node and to pods on the host
  network. It can move the environment's Elastic IPs and private addresses
  between the nodes, and nothing else. Ordinary pods are kept from the
  instance metadata service by its hop limit of 1. Customer pods cannot use
  the host network.
- **The cluster holds two long-lived keys**, `backup-store` and `logs-store`,
  each limited to the objects of its bucket.

## How a run gets the keys

`bin/mainbus` reads the provider from the environment: an `aws` section is
AWS. An environment with sections of two providers is refused. Each command
gets only the keys it needs:

| Command | Keys | Playbook | Takes the lock |
|---|---|---|---|
| `reserve` | `cluster_write` | `05-aws-reserve.yml` | yes |
| `node-image` | `cluster_write` | `07-aws-node-image.yml` | yes |
| `up` | `cluster_write`, `backup_write` | `up.yml` | yes |
| `down`, `purge` | `cluster_write` | `aws-down.yml` | yes |
| `status` | `cluster_read` | `aws-status.yml` | no |
| `drift` | `cluster_read` | `aws-drift.yml` | no |
| `failover` | `cluster_failover` | `aws-failover.yml` | yes |
| `aws-smoke` | all four | `aws-smoke.yml` | no |
| `aws-bootstrap` | none, no call to AWS | `aws-bootstrap.yml` | no |
| `maintain`, `drill` | none | as on the other providers | yes |

Not available on AWS:

| Command | Use instead |
|---|---|
| `backup`, `restore` | The steps by hand in [Backups and restore](backups.md). Rehearse them on a non-production installation first |
| `rebuild` | `mainbus down` and `mainbus up`, then a restore by hand. This deletes every node with its data, so check the backups first |
| `stop`, `start` | `mainbus down` and `mainbus up`, which keep the addresses but not the data |
| `purge --logs-bucket` | Empty and delete the logs bucket in the S3 console |
| `test-full` | The full cycle runs on the [local environment](local-environment.md) only |

Such a command is refused before any change.

Before it takes the lock or asks a question, `bin/mainbus` checks that the key
file holds every kind the command needs, and names the `mainbus aws-key-set`
that stores a missing one. It then decrypts the file **once**, right before
the playbook, so a run costs one PIN and one touch.

- The playbook gets `MAINBUS_AWS_<KIND>_ACCESS_KEY_ID` and
  `MAINBUS_AWS_<KIND>_SECRET_ACCESS_KEY` for those kinds, in its environment
  only. They are never an argument, a file or part of the output, also with
  `-vvv`.
- Every `AWS_*` and `MAINBUS_AWS_*` variable of your shell is removed. No
  profile, configuration, endpoint or credential of the AWS CLI is used.
- Requests go over HTTPS to the region's AWS endpoints only, without a proxy
  or redirects.

The commands need neither the AWS CLI nor an AWS SDK. `mainbus deps` installs
the pinned Ansible collections that the shared steps use.

## Buckets {#the-buckets}

Both buckets are in `aws.backup_region`. `mainbus up` creates and configures
them (`16-aws-buckets.yml`).

| | The backup bucket | The logs bucket |
|---|---|---|
| Name | `backup_store.bucket`, `mainbus<env>` ([Naming](naming.md#the-backup-bucket)), for example `mainbusaws1` | `logs.bucket`, `mainbus<env>logs`, for example `mainbusaws1logs` |
| Configured with | `backup_write` | `cluster_write` |
| Written by | the backup gateway, with the Secret `backup-store` | Loki, with the Secret `logs-store` |
| Versioning | on | off: Loki deletes expired logs itself |
| Object Lock | stage `pre` and `prod`: Compliance, 14 days (`mainbus_backup_object_lock_days`). Stage `lab`: none | none |
| Lifecycle | old versions expire after 15 days, incomplete uploads after 2 | incomplete uploads expire after 2 days |
| Access | no public access, encrypted at rest (SSE-S3), TLS only. The policy denies deleting the bucket or a version | no public access, encrypted at rest (SSE-S3), TLS only |
| Deleted by | nothing in MainBus | nothing in MainBus: you, in the S3 console |

Bucket names are global. Every request names `aws.account_id` as the expected
owner, so a bucket of the same name in another account fails the request
instead of receiving your backups.

**Store the two bucket keys.** Create an access key for each of the IAM users
`mainbus-<env>-backup-store` and `mainbus-<env>-logs-store`, then type them
at the hidden prompts:

```sh
mainbus secret-set -e aws1 --file clusters/aws1/secrets/backup/backup-store.sops.yaml
mainbus secret-set -e aws1 --file clusters/aws1/secrets/monitoring/logs-store.sops.yaml
```

They are encrypted to the environment's age key, because the cluster reads
them. The preflight of `mainbus up` asks AWS whose key each one is and refuses
any other than its own user's.

## mainbus aws-smoke

```sh
mainbus aws-smoke -e aws1
```

Checks the four keys without creating anything, so it costs nothing. For each
kind it checks:

- that the key belongs to the IAM user `mainbus-<env>-<kind>` in
  `aws.account_id`;
- with EC2 DryRun, that the policy allows what the kind needs and refuses
  what it must not do;
- that the kind reaches exactly its own bucket.

It prints one line per kind and fails, naming the check, when AWS answers
anything the policy does not predict. Checks of buckets that do not exist
are listed as "not proven" and do not fail the run.

Run it after you store the keys, after the first `mainbus up`, and after
every policy change or key rotation.

## mainbus reserve

```sh
mainbus reserve -e <env>
```

Creates or updates one CloudFormation stack, `mainbus-<env>`, in
`aws.region`. It holds everything that keeps its identity when the instances
change:

| Object | What |
|---|---|
| Network | The VPC with the nodes' subnet and the load balancer's, in `aws.zone_id`, an internet gateway and a route. The nodes have public addresses, so there is no NAT gateway |
| Security group `mainbus-<env>-ingress`, on the load balancer | 80 and 443 from anywhere; 6443 from `firewall.operator_sources` and the nodes' own Elastic IPs |
| Security group `mainbus-<env>-nodes`, on the nodes | 22 from `firewall.operator_sources`; UDP 51821 from anywhere; 80, 443 and 6443 from the load balancer; everything between the nodes |
| Each node's network interface and Elastic IP | `mainbus-<env>-<node>`, with the fixed private address `mainbus_node_ip` |
| The VPN's Elastic IP | `mainbus-<env>-vpn`. The nodes associate it ([The VPN address on the nodes](#the-vpn-address-on-the-nodes)) |
| Network Load Balancer | `mainbus-<env>`, with its own Elastic IP. TCP 80 and 443 with PROXY protocol v2; TCP 6443 without it, with an HTTPS health check of `/readyz` |
| Placement group | `spread`: no two nodes on the same hardware |

The run then writes `environments/<env>/inventory/provider.yml` from the
stack's outputs: the addresses and the ids that later commands need. Commit
the file and never edit it; `mainbus up` and `mainbus drift` refuse a file
that differs from the stack. A second run changes nothing.

**Updates** go through a change set. The run refuses one that would replace
an address, a network interface, the load balancer, the VPC or a subnet,
because the installation would get new addresses. To allow it for one run, add
`-e aws_reserve_allow_replace=true`.

The stack has termination protection.

**A failed stack** is refused with its fix. If the first creation failed or
rolled back, run `mainbus purge`, then `mainbus reserve` again. The purge
removes `.secrets` except the age key and the root CA. For any other failed
state use the CloudFormation console.

## mainbus node-image

```sh
mainbus node-image -e <env>
```

Uploads the nodes' operating system as an AMI, once per installation and OS
release. It needs no temporary instance.

1. It keeps an available AMI of this environment and release, or waits for
   one that is being registered.
2. Otherwise it downloads the release's image and checks its pinned sha256
   before any upload.
3. It uploads the image as an EBS snapshot, without its empty blocks, and
   registers the AMI: x86_64, gp3 root volume, IMDSv2 only.
4. It deletes the AMIs and snapshots it replaces once the new one is
   available.

To build again although a usable AMI exists, add
`-e aws_image_rebuild=true`. The upload is about 3 GB and takes as long as
your connection needs.

## Nodes {#the-nodes}

`mainbus up` creates the nodes one at a time (`10-aws-nodes.yml`). For each
node it does one of three things:

| Action | When | What the run does |
|---|---|---|
| create | no instance of the node exists | Launches the instance with its network interface, placement group and instance profile, then the first boot |
| resume | the instance is still tagged `mainbus/first-boot=pending` | Continues the first boot where an earlier run stopped |
| keep | any other instance | Restores tags and metadata options and starts it if it is stopped. A changed `instance_type` is a warning only |

Each instance has encrypted gp3 volumes for the system, the data and the
container images, IMDSv2 with a hop limit of 1, termination protection and
EC2's automatic recovery.

> **Warning:** The volumes are deleted with the instance. See
> [Storage](#storage).

**What it refuses, before any change:** an instance of the node's name that is
not the environment's, a network interface in use by another instance, a
missing object of `mainbus reserve`, a `provider.yml` that differs from the
stack, a missing AMI, an instance type that the zone does not offer, and a
`root_gb` smaller than the AMI's disk.

**The first boot.** The instance starts with a small seed volume, from which
Combustion sets the hostname and root's SSH key. Over SSH the run then checks
the marker `/etc/mainbus-firstboot` and formats the data volume (ext4, label
`longhorn`) and the images volume (XFS, label `rke2-images`), only if they are
empty. Last, it deletes the seed volume and removes the pending tag.

## mainbus up

```sh
mainbus up -e <env>
```

Installs the cluster and the platform, or brings a running installation to
the state of its configuration. The provider decides only how the nodes and
the buckets are made:

| Step | libvirt | Hetzner Cloud | AWS |
|---|---|---|---|
| `preflight.yml` | every group | every group, and `hcloud` | every group, and `aws` |
| `00-hypervisor.yml` | pinned tools, secrets, network, pool, base image | pinned tools, secrets | pinned tools, secrets |
| `10-vms.yml`, `10-hcloud-nodes.yml`, `10-aws-nodes.yml` | the VMs | the servers and Volumes | the instances ([Nodes](#the-nodes)) |
| `15-backup-store.yml` | the backup store VM | skipped | skipped |
| `16-object-store.yml`, `16-aws-buckets.yml` | skipped | the logs bucket, the backup bucket's retention | both buckets ([Buckets](#the-buckets)) |
| `20-nodes.yml` to `47-mainbus-image.yml` | shared | shared | shared |

**The preflight** only reads, and reports every problem in one message with
its fix:

- both keys are valid and belong to their own IAM users;
- the stack is complete, and `provider.yml` and `vpn.endpoint` match it;
- the AMI exists and the zone offers the instance type;
- the vCPU and Elastic IP quotas are sufficient;
- the instances can be launched (DryRun);
- `mkfs.ext4` on the workstation supports `-d`;
- the buckets have the right owner, region and Object Lock, and each bucket
  key is its own user's.

It asks AWS only when `environment.yml` and `provider.yml` are correct.

## The VPN address on the nodes

The VPN has an address of its own, apart from the load balancer: the Elastic
IP `mainbus-<env>-vpn`, associated with the floating private address
`aws.network.vpn_private_ip`. Both follow a healthy node.

`mainbus up` configures on every node:

- `mainbus-addresses.service`, which puts the floating private address on
  `lo` at every boot, before RKE2;
- keepalived, over the nodes' subnet, with a check of the local etcd member's
  `/health`;
- `mainbus-vpn-address`, every 15 seconds and at once when the node becomes
  MASTER. If the node does not hold the VPN's address, it assigns the
  floating address to its own interface and associates the Elastic IP.

The nodes use the temporary credentials of their instance profile. No key
file is on a node.

`mainbus maintain` stops keepalived before it drains a node, so the address
moves first. At the end of the node's turn it checks that the node can take
the address again.

To see the state on a node:

```sh
cat /run/mainbus/vrrp-state
journalctl -u mainbus-vpn-address
cat /run/mainbus-vpn-address.prom
```

The ingress and the Kubernetes API need nothing on the nodes: the load
balancer stops sending to a node that fails its health check.

## Storage

Longhorn keeps **one replica** of each volume, on the node's gp3 data volume
(`storage.replicas: 1`). EBS already replicates every volume inside its zone.

> **Warning:** An instance that has to be replaced loses its data. Its
> Longhorn volumes come back only from the off-site [backup](backups.md),
> without the changes since the last one.

- **A failed host.** EC2's automatic recovery brings the same instance back
  with its volumes. Its workloads wait until then.
- **A terminated or retired instance, or a failed data volume.** Every
  Longhorn volume with its only replica there is lost. Restore it from the
  backup.
- **Maintenance.** `mainbus maintain` moves a node's replicas to the other
  nodes before it drains the node. Expect 1 to 2 minutes for 5 to 15 GiB.
- **Performance.** All Longhorn volumes of a node share its 3,000 IOPS and
  125 MiB/s. Raise them for new nodes with `aws.volumes.data_iops` and
  `aws.volumes.data_throughput`.
- **EBS snapshots.** Do not use snapshots of the data volumes as backups:
  they are not consistent for Longhorn.

## Status, drift and failover {#status-drift-and-failover}

```sh
mainbus status -e aws1
mainbus drift -e aws1
mainbus failover -e aws1                       # to the first running node that does not hold the address
mainbus failover -e aws1 --to mainbus-node-2   # to the node named
```

**`mainbus status`** shows the stack, each node's instance and addresses, the
holder of the VPN's address, the health of the load balancer's targets and
the latest CloudTrail events of the environment. It only reads.

**`mainbus drift`** compares AWS with the configuration: the stack against
its template and against changes made by hand, the instances against the
inventory, and `provider.yml` against the stack. It exits with 0 and "no
drift", or with 2 and one line per difference. It creates a change set for
the comparison and deletes it again.

**`mainbus failover`** moves the VPN's address by hand, for when the nodes
cannot do it themselves. It refuses a node that is not running or not in the
inventory. The nodes' own addresses are never moved.

## mainbus down and mainbus purge

```sh
mainbus down -e aws1                      # the instances and their volumes; the addresses stay
mainbus purge -e aws1                     # everything of the environment but the buckets
mainbus purge -e aws1 --delete-age-key    # and the age key
```

> **Warning:** Both delete every workload and its data. Check that your
> [backups](backups.md) are current first.

Both ask for the environment's name and then a random code. `--force` skips
the questions, except on stage `prod`.

| | `mainbus down` | `mainbus purge` |
|---|---|---|
| Instances and their volumes | deleted | deleted |
| Seed volumes and snapshots of an interrupted first boot | deleted | deleted |
| Host keys | forgotten | forgotten |
| The stack: network, Elastic IPs, load balancer | kept | deleted |
| AMIs and their snapshots, `provider.yml` | kept | deleted |
| `.secrets` | kept | deleted, except the age key and the root CA. `--delete-age-key` deletes those too |
| Both buckets | kept | kept |

After `mainbus down` the addresses and `vpn.endpoint` stay, and the next
`mainbus up` creates the nodes on the same addresses.

- An instance in the environment's VPC without its tag stops the run before
  any change.
- If a run stops halfway, run it again. It continues with what is left.
- A purge fails and names what is left if an address, a network interface or
  a load balancer of the environment still exists at the end.

MainBus never deletes a bucket on AWS. To delete the logs bucket, empty and
delete it in the S3 console. The bootstrap stack `mainbus-<env>-iam` stays as
well: delete it in the CloudFormation console when you no longer need it.

After a purge, check in the AWS console that nothing billed remains.

## Cost

Approximate figures in USD per month for the example environment in
`eu-central-1`, on demand, 730 hours. Use the
[AWS Pricing Calculator](https://calculator.aws/) for your account.

| Item | Per month |
|---|---|
| 3 x c6a.2xlarge | 764 |
| EBS gp3, 3 x 180 GB | 51 |
| Network Load Balancer | 20 |
| 5 public IPv4 addresses (3 nodes, VPN, load balancer) | 18 |
| The AMI's snapshot | under 1 |
| S3 in `eu-west-1`, 10 GB, and the transfer to it | 1 |
| **Total** | **about 855** |

- With 0.65 TB stored and 0.5 TB transferred a month, add about 25.
- On m6a.2xlarge (32 GiB per node, the size `mainbus sizing` recommends for a
  full installation), expect about 960.
- After `mainbus down`, the stack and the AMI cost about 39.
