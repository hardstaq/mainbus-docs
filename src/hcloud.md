# Hetzner Cloud

Install and operate MainBus on Hetzner Cloud: three servers on a private
Network behind a Load Balancer, with backups in a separate Hetzner project.

Start with [First installation](#the-first-mainbus-up). The sections after it
are the reference for the configuration, the credentials, the buckets and
each `mainbus` command. `hcloud1` is the example environment in commands and
paths; replace it with the name of yours.

## First installation {#the-first-mainbus-up}

You need:

- a workstation prepared as in [A new workstation](new-workstation.md);
- two YubiKeys (on an environment of stage `lab` a plain age key can take
  their place: [A lab without a hardware key](#a-lab-without-a-hardware-key));
- two Hetzner Cloud projects, one for the cluster and one for the backups;
- an environment repository made from `examples/environments/hcloud-sample`
  and `examples/clusters/hcloud-sample`
  ([Environments](environments.md#creating-an-environment-repository)).

Three CPX42 servers need 24 vCPUs and three CPX52 need 36, plus the
temporary server that builds the node image. New Hetzner accounts start with
a low vCPU limit, and Hetzner may not raise it in an account's first month.
Check the limit of the cluster project in the Hetzner Console first.

1. **Configure the environment.** Fill in `environment.yml`
   ([Configure the environment](#the-environment-hcloud1)) and declare
   `backup-store`, `logs-store` and the mail relay's login in
   `typed_secrets.yml`, as the sample does.
2. **Store the API tokens** on your YubiKeys
   ([Store the tokens on hardware keys](#the-token-ceremony)). `mainbus tools`
   installs the pinned sops that this needs:

   ```sh
   mainbus tools -e <env>
   mainbus hcloud-operator-recipients -e <env>
   mainbus hcloud-token-set -e <env> --project cluster
   mainbus hcloud-token-set -e <env> --project cluster --kind failover
   ```

3. **Check the token and the project** with one temporary server, for a few
   cents ([mainbus hcloud-smoke](#mainbus-hcloud-smoke)):

   ```sh
   mainbus hcloud-smoke -e <env>
   ```

4. **Reserve the addresses.** This creates every object that outlives a
   server and writes `provider.yml`:

   ```sh
   mainbus reserve -e <env>
   ```

5. **Set the VPN endpoint.** Copy the address
   `mainbus_provider_addresses.vpn` from `provider.yml` into
   `environment.yml` as `vpn.endpoint: <that address>:51821`. Commit both
   files. `mainbus up` refuses any other endpoint.
6. **Create the secrets.** Create the backup bucket and the S3 keys
   ([Buckets](#the-buckets)), then:

   ```sh
   mainbus secrets-init -e <env>
   mainbus secret-set -e <env> --file clusters/<env>/secrets/mail-relay/mail-relay-upstream.sops.yaml
   mainbus secret-set -e <env> --file clusters/<env>/secrets/backup/backup-store.sops.yaml
   mainbus secret-set -e <env> --file clusters/<env>/secrets/monitoring/logs-store.sops.yaml
   ```

   Try the tokens and what you typed at their services. This creates nothing
   and sends no mail
   ([Check the typed credentials](secrets.md#check-the-typed-credentials)):

   ```sh
   mainbus secret-check -e <env>
   ```

   [Back up the age key](secrets.md#back-up-the-key) at once. Add both
   deploy keys, read only: `flux-deploy-key` on the environment repository
   and `flux-code-key` on the code repository.
7. **Build the node image.** It takes about 4 minutes:

   ```sh
   mainbus node-image -e <env>
   ```

8. **Check, commit and push** the environment repository. Flux reads what is
   pushed:

   ```sh
   bin/mainbus check --repo ~/src/mainbus-env-hcloud1 --all
   ```

9. **Install.** A first run on three CPX42 servers takes about 40 minutes:

   ```sh
   mainbus up -e <env>
   mainbus smoke -e <env>
   ```

`mainbus reserve`, `mainbus secret-check`, `mainbus node-image` and
`mainbus up` each ask for one YubiKey PIN and one touch.

Every step is safe to run again. `mainbus reserve` writes the same addresses,
`mainbus node-image` keeps the snapshot it finds, and `mainbus up` resumes
where an earlier run stopped. The preflight of `mainbus up` names a step that
is missing.

## Configure the environment {#the-environment-hcloud1}

The provider's settings are the `hcloud` section of
`environments/<env>/inventory/environment.yml`. It is plain data, without
secrets.

| Key | What |
|---|---|
| `location` | Where the servers run: `fsn1`, `nbg1` or `hel1`, Hetzner's EU locations. Any other is refused |
| `projects.cluster`, `projects.backup` | The names of the two Hetzner projects, as the Console shows them |
| `backup_location` | The location of the backup bucket, in another country than `location` |
| `network` | `cidr`, `nodes` and `loadbalancer`, the ranges of the private Network, and `loadbalancer_ip`, the Load Balancer's fixed address in its subnet |
| `server_type`, `nodes` | The type and number of the nodes |
| `volumes` | Optional: `data_gb` (default 100) and `images_gb` (default 40), each node's Volumes for Longhorn data and container images, 10 to 10240 GB |
| `loadbalancer_type` | Optional: `lb11` by default. `mainbus reserve` changes an existing Load Balancer to this type |
| `smoke` | Optional, for `mainbus hcloud-smoke`: `server_type`, `image`, `max_hourly_eur` (net), `ssh_sources` |

Every key without "Optional" is required to run MainBus. The preflight of
`mainbus up` checks them.

`volumes` applies to new nodes. The Volumes of a running node are never
grown, and Hetzner cannot shrink a Volume, so a value below the size of an
existing one is refused.

The rest of the file is the same on every provider
([Environments](environments.md#the-configuration-file)), with these
requirements on Hetzner Cloud:

- `network.encrypt_pod_traffic: true`;
- `vpn.endpoint` is the reserved Floating IP on port 51821;
- each node has its fixed private address in the host variable
  `mainbus_node_ip`, for example 10.0.1.11 to 10.0.1.13;
- `firewall.operator_sources` lists who may reach SSH on the nodes: single
  addresses, each a `/32`, or exactly `[0.0.0.0/0]`, which admits every
  address. Name single addresses if yours are static
  ([Node firewall](node-firewall.md));
- `logs.bucket` and `backup_store` name the two [buckets](#the-buckets).

Three CPX42 (8 vCPU and 16 GB each) run the platform, with little memory to
spare while one node is down
([Node capacity](environments.md#node-capacity)). For a full installation
`mainbus sizing` recommends three CPX52, or a dedicated type with 32 GB.

### Change the server type

`mainbus up` never changes the type of an existing server. With another
`server_type` it warns and leaves the servers as they are.

To change it without data loss, resize one node at a time. Rehearse this on a
non-production installation first.

1. Check that the project's vCPU limit allows the new type.
2. Drain the node in the order of [Node maintenance](maintenance.md).
   `mainbus maintain` itself has no pause for a resize.
3. Power the server off in the Hetzner Console and rescale it with **CPU and
   RAM only**. The disk keeps its size, so you can go back to the smaller
   type.
4. Power it on. Wait until the node is Ready and the Longhorn volumes are
   healthy:

   ```sh
   kubectl get nodes
   kubectl -n longhorn-system get volumes.longhorn.io
   ```

5. Uncordon the node, then start with the next one.
6. Set the new `server_type`, commit it and run `mainbus up -e <env>`.

If the installation holds nothing you need, start over instead: run
`mainbus down -e <env>`, set the new `server_type`, commit it, then run
`mainbus up -e <env>`. The addresses stay.

> **Warning:** `mainbus down` deletes the servers and Volumes with all their
> data.

## API tokens {#the-tokens}

Hetzner binds a token to one project. Projects and tokens are created by
hand in the Hetzner Console: project, **Security**, **API tokens**,
**Read & Write**.

**Accounts.** On a customer installation the projects belong to the
customer's own account (bring your own cloud). The customer owns and pays the
projects and invites the operator's account as a member; the operator creates
the tokens there ([Onboarding a customer](onboarding.md)). Give the operator
the role **Admin**: [Hetzner's FAQ](https://docs.hetzner.com/cloud/general/faq/)
gives an Admin, and not a Member, the management of API tokens and S3
credentials. After you change or remove a member, run
`mainbus hcloud-smoke` to check that the stored token still works.

The tokens are stored in `environments/<env>/secrets/hcloud.sops.yaml`, one
key per project and kind:

| Key | Token | Used by |
|---|---|---|
| `cluster_write` | cluster project, Read & Write | every command that changes Hetzner objects |
| `cluster_failover` | cluster project, Read & Write | the servers, to move the VPN address. `mainbus up` and `mainbus rebuild` write it to `/etc/mainbus/hcloud-failover.token` on each server |
| `backup_write` | backup project, Read & Write | optional; no command uses it |
| `cluster_read` | cluster project, Read | optional; no command uses it |

The file is **encrypted only to the operator's YubiKeys**, never to the
environment's age key. The cluster holds that age key and Flux fetches the
whole repository, so the cluster could decrypt anything encrypted to it.
`mainbus hcloud-token-set` refuses a `.sops.yaml` rule that names an
environment's recipient.

```sh
mainbus hcloud-token-set -e hcloud1 --project cluster                   # --kind write by default
mainbus hcloud-token-set -e hcloud1 --project cluster --kind failover
mainbus hcloud-token-set -e hcloud1 --project backup
mainbus hcloud-token-set -e hcloud1 --project cluster --kind read
mainbus hcloud-token-set -e hcloud1 --project cluster --force           # a rotated token
```

The command asks for the token at a hidden prompt, or reads one line from
stdin, for example from a password manager. A token is 64 letters and digits.
It goes to sops through a pipe and is never an argument, a file in clear or
part of the output; only its length is shown.

A rotated failover token reaches the servers with the next `mainbus up`.
[`mainbus secret-check`](secrets.md#check-the-typed-credentials) says whether
the stored tokens work and are Read & Write.

## Store the tokens on hardware keys {#the-token-ceremony}

Two YubiKeys protect the tokens. Each holds its own `age-plugin-yubikey`
identity, both are recipients in `.sops.yaml`, and either one decrypts. No
private key exists in a file. The policy for the keys is in
[Keeping secrets off the cluster](operator-secrets.md).

| Step | How often | Needs a YubiKey |
|---|---|---|
| [1. Prepare the workstation](#1-prepare-the-workstation) | Once per workstation | No |
| [2. Check each YubiKey](#2-check-each-yubikey) | Once per YubiKey | Plugged in |
| [3. Create the identities](#3-create-the-identities) | Once per YubiKey | PIV PIN, new PIN, touch |
| [4. Write the recipients](#4-write-the-recipients) | Once per installation, and when a YubiKey is added or removed | No |
| [5. Store each token](#5-store-each-token) | Once per token, not per YubiKey, and for each rotation | Not for the first token of a new file. PIN and touch for every later one |
| Run a command | Every run | PIN and touch |

### Who can use a token

| Who or what | Can use a token? |
|---|---|
| Someone with a copy of the environment repository | No: it holds only ciphertext and public keys |
| Someone with the laptop's disk | No: no private key is in a file |
| The cluster, or its administrators | Not the stored tokens: the file is not encrypted to the key the cluster holds |
| Root on a server | The failover token. It can change every object of the cluster project, but not the backup project |
| A program on the workstation | Not alone: it needs the YubiKey in the port, the PIV PIN and a touch. See the limits below |
| Someone with a YubiKey but not its PIN | No: three wrong PINs block PIV, and three wrong PUKs after that block it for good |
| Someone with the PIN but not a YubiKey | No |
| Someone with the Hetzner Console login | Yes, by creating new tokens. Protect that login with its own second factor and keep its recovery independent of the YubiKeys |

Limits to plan for:

- During a run the token is in the memory of `bin/mainbus` and in the
  environment of its `ansible-playbook` child. Any process of the same user
  can read it there.
- A touch is cached for 15 seconds. Another decryption in that window needs
  no new touch.
- A run executes the code of the checkout. Review changes to the checkout
  before you run a command with cloud credentials.

You can revoke a token in the Hetzner Console at any time.

### PIV PIN and FIDO2 PIN {#which-pin-piv-not-fido2}

A YubiKey holds several independent applets, each with its own keys and PIN:

| Applet | What uses it | PIN |
|---|---|---|
| FIDO2 / WebAuthn | Two-step login on websites, SSH with `ed25519-sk` | The FIDO2 PIN, at least 4 characters: the one typed on websites |
| OTP, OATH | One-time codes | Their own, if set |
| OpenPGP | GnuPG | OpenPGP's own user and admin PINs |
| **PIV** | **`age-plugin-yubikey`: these tokens** | **The PIV PIN**: factory PIN `123456`, PUK `12345678`, three tries each |

`age-plugin-yubikey` asks for the **PIV** PIN. A FIDO2 PIN typed there costs
one of the three tries. A correct PIN resets the counter, and
`ykman piv info` shows the tries left. Nothing here reads, changes or resets
FIDO2: website logins keep working even when PIV is blocked or reset.

### 1. Prepare the workstation

On Arch Linux:

```sh
sudo pacman -S yubikey-manager age-plugin-yubikey pcsclite ccid
sudo systemctl enable --now pcscd.socket
mkdir -p -m 0700 ~/.config/mainbus
```

`ykman` is part of `yubikey-manager`. `age-plugin-yubikey` must be on `PATH`
whenever sops encrypts to or decrypts with these recipients.

If GnuPG also uses a YubiKey, its `scdaemon` can keep `pcscd` from reaching
the card. Set `disable-ccid` and `pcsc-shared` in `~/.gnupg/scdaemon.conf`,
then run `gpgconf --kill scdaemon`.

### 2. Check each YubiKey

These commands only read:

```sh
ykman info        # the applets enabled over USB: PIV must be on
ykman piv info    # PIN tries left, default PIN, PUK or management key, the slots in use
```

A new YubiKey shows the factory PIN, PUK and management key and no slot in
use. A YubiKey with PIV already set up asks for its current PIN in step 3.
The plugin takes the first usable retired slot; `--slot` picks another.

### 3. Create the identities

Plug in the first YubiKey alone and run:

```sh
age-plugin-yubikey --generate --name mainbus-operator --pin-policy once --touch-policy cached \
  >> ~/.config/mainbus/operator-identities.txt
```

For identities that serve one environment repository only, write to
`~/.config/mainbus/identities/<repository>.txt` instead, here and below
([step 4](#4-write-the-recipients) says which file MainBus reads).

The prompts, in order:

1. **"Enter PIN for YubiKey with serial N (default is 123456)"**: type the
   **PIV** PIN, not the FIDO2 PIN.
2. **"Your YubiKey is using the default PIN. Let's change it! We'll also set
   the PUK equal to the PIN."** Choose a PIN of 6 to 8 characters; letters
   and symbols are allowed. The plugin may ask for the current PUK first
   (factory `12345678`). From now on **the PUK is the PIN**, so it is no way
   back from a forgotten PIN.
3. **"Your YubiKey is using the default management key. We'll migrate it to a
   PIN-protected management key."** There is nothing to write down, unless
   the plugin prints "SAVE THIS MANAGEMENT KEY". Then keep that key with the
   operator's records.
4. A touch confirms. The key pair is generated on the YubiKey; the private
   key never leaves it.

The identity is appended to the file: comment lines with the serial, slot,
policies and `Recipient: age1yubikey1...` (the public key), and one
`AGE-PLUGIN-YUBIKEY-1...` line. That line is a stub that names the YubiKey
and the slot, not a private key.

Then plug in the second YubiKey alone and run the same command into the same
file. Do both before you store a token, so that the token file is encrypted
to both from the start. Each YubiKey has its own PIV PIN.

With these policies a run asks for the PIN and one touch. The touch is cached
for 15 seconds.

> **Warning:** Three wrong PINs block the PIN. `ykman piv access unblock-pin`
> unblocks it with the PUK, which is the same PIN. Three wrong PUKs then
> block PIV for good: only `ykman piv reset` makes it usable again, without
> the identity. Treat that YubiKey as [lost](#removing-a-yubikey-lost-broken-or-retired).

### 4. Write the recipients

From the code checkout:

```sh
ENV=hcloud1
DATA=$(bin/mainbus locate $ENV --field data_root)   # its environment repository
mainbus hcloud-operator-recipients -e $ENV
git -C "$DATA" add .sops.yaml && git -C "$DATA" commit   # public keys only
```

The command reads the public `Recipient:` (or `public key:`) comment lines of
the operator's identities file: `~/.config/mainbus/identities/<repository>.txt`
if it exists, where `<repository>` is the directory name of the environment
repository's checkout, else `~/.config/mainbus/operator-identities.txt`.
`bin/mainbus locate $ENV --field identities` prints the one in use, and
`--operator-identities FILE` names another. It writes them over the placeholder
`PLACEHOLDER_OPERATOR_RECIPIENT_<env>` in the rule
`^environments/<env>/secrets/hcloud\.sops\.yaml$`.

It refuses a recipient that belongs to an environment. It replaces recipients
that are already set only with `--force`.

### 5. Store each token

```sh
mainbus hcloud-token-set -e hcloud1 --project cluster
mainbus hcloud-token-set -e hcloud1 --project cluster --kind failover
```

Run it **once per token, not once per YubiKey**: sops encrypts the file's
data key to every recipient, so one run serves both YubiKeys.

- The first token creates the file and needs no YubiKey.
- Every later token, and a rotation with `--force`, needs the PIN and a touch
  of whichever YubiKey is plugged in.
- The run ends with "ok: ... encrypted only to 2 operator recipient(s)".
  Commit the file.
- A file encrypted to other recipients than `.sops.yaml` names is refused:
  [re-encrypt it](#adding-a-yubikey) first. An existing key is replaced only
  with `--force`.

Then check that each YubiKey opens the file. Plug in one at a time:

```sh
IDS=$(bin/mainbus locate $ENV --field identities)
SOPS=$(scripts/tools-bin.sh $ENV)/sops
(cd "$DATA" && env -u SOPS_AGE_KEY SOPS_AGE_KEY_FILE=$IDS \
  "$SOPS" decrypt environments/$ENV/secrets/hcloud.sops.yaml > /dev/null && echo ok)
```

### What runs unattended

No stored token is used without the YubiKey, its PIN and a touch at the
moment of the run. Scheduled jobs and CI therefore cannot call the Hetzner
API with them.

The one exception is the failover token. The servers hold it, readable by
root only (mode 0400), so that they can move the VPN address by themselves
([The VPN address on the servers](#the-vpn-address-on-the-servers)).

### Use one of two plugged-in YubiKeys

The plugin tries the identities in the order of the file. When the first
one's YubiKey is absent, it asks `Please insert YubiKey with serial <n>
(press [1] for "YubiKey is plugged in" or [2] for "Skip this YubiKey")`.
Press [2] to go on to the next identity. To avoid the question, put the
YubiKey you use every day first in the file.

### Adding a YubiKey

You need a YubiKey that is already listed. Rehearse this on a non-production
installation first, and keep the listed YubiKey until the new one opens the
file.

1. Plug in the new YubiKey alone and [create its identity](#3-create-the-identities)
   in the same file. Keep the lines already there.
2. From the code checkout, write every recipient of the file into
   `.sops.yaml`:

   ```sh
   ENV=hcloud1
   DATA=$(bin/mainbus locate $ENV --field data_root)
   IDS=$(bin/mainbus locate $ENV --field identities)   # the operator's identities file
   SOPS=$(scripts/tools-bin.sh $ENV)/sops
   mainbus hcloud-operator-recipients -e $ENV --force
   ```

3. Encrypt the token file to the new list, with the PIN and touch of a listed
   YubiKey. sops shows the change and asks before it writes:

   ```sh
   (cd "$DATA" && env -u SOPS_AGE_KEY SOPS_AGE_KEY_FILE=$IDS \
     "$SOPS" --config .sops.yaml updatekeys environments/$ENV/secrets/hcloud.sops.yaml)
   ```

4. Check that the new YubiKey alone opens the file, with the command at the
   end of [step 5](#5-store-each-token).
5. Commit `.sops.yaml` and the token file together in `$DATA`.

Until step 3 is done, `mainbus hcloud-token-set` refuses the file.

### Removing a YubiKey (lost, broken or retired)

Rehearse this on a non-production installation first. With the remaining
YubiKey:

1. Delete the removed YubiKey's lines from the identity file: its comment
   block (the `Serial` line says which) and its `AGE-PLUGIN-YUBIKEY-1...`
   line.
2. Run steps 2 and 3 of [Adding a YubiKey](#adding-a-yubikey).
3. For a lost or stolen YubiKey, also give the file a new data key, then
   **revoke the tokens in the Hetzner Console** and store new ones, each
   `--project` and `--kind` the file holds:

   ```sh
   (cd "$DATA" && env -u SOPS_AGE_KEY SOPS_AGE_KEY_FILE=$IDS \
     "$SOPS" --config .sops.yaml rotate -i environments/$ENV/secrets/hcloud.sops.yaml)
   mainbus hcloud-token-set -e $ENV --project cluster --force
   mainbus hcloud-token-set -e $ENV --project cluster --kind failover --force
   mainbus hcloud-token-set -e $ENV --project backup --force
   ```

4. Commit `.sops.yaml` and the token file in the environment repository.
5. Run `mainbus up -e $ENV`, which writes the new failover token to the
   servers. Until then they cannot move the VPN address.

`updatekeys` alone is not enough for a lost YubiKey. Whoever holds it and its
PIN can open older copies of the file in Git, and with the same data key also
tokens stored later. Revoking the tokens is what makes the old copies
useless.

### Losing every YubiKey

Nothing else can decrypt the file, but the tokens can be replaced:

1. Revoke them in the Hetzner Console.
2. [Create identities](#3-create-the-identities) on new YubiKeys, in a new
   identity file.
3. `git rm` the old token file.
4. Write the recipients with `--force` and store new tokens.

### Losing the identity file

It holds only stubs and public keys, and the YubiKeys can print it again. Run
this once per YubiKey, with `--slot` when it holds other age identities too:

```sh
age-plugin-yubikey --identity >> ~/.config/mainbus/operator-identities.txt
```

If the lost file was the repository's own,
`~/.config/mainbus/identities/<repository>.txt`, write to that path instead:
while it is missing, MainBus reads the shared file.

Back the file up with the operator's other records
([Keeping secrets off the cluster](operator-secrets.md)).

## A lab without a hardware key

On an environment of stage `lab` with nothing of value in its Hetzner projects,
a plain age key can take the place of the YubiKeys.

> **Warning:** The key is then a file. Any program that runs as your user can
> read it and decrypt the tokens, with no PIN and no touch, and so can anyone
> with a copy of the file. Customer environments and every environment of stage
> `prod` use hardware keys. MainBus does not enforce this.

With the pinned tools installed (`mainbus tools -e <env>`), from the code
checkout:

```sh
ENV=hcloud1
DATA=$(bin/mainbus locate $ENV --field data_root)   # its environment repository
mkdir -p -m 0700 ~/.config/mainbus/identities
"$(scripts/tools-bin.sh $ENV)/age-keygen" -pq=false \
  -o ~/.config/mainbus/identities/$(basename "$DATA").txt
mainbus hcloud-operator-recipients -e $ENV
git -C "$DATA" add .sops.yaml && git -C "$DATA" commit   # the public key only
```

- MainBus uses that file for every environment of this repository, in place of
  `operator-identities.txt`, and for no other repository.
- `-pq=false` makes a classic X25519 key, the kind MainBus uses for its own
  age keys.
- Make a new key for it. MainBus refuses the environment's own `age.key`,
  because the cluster holds it.

Then [store each token](#5-store-each-token). Keep a copy of the file off the
workstation. If it is lost, replace the tokens as in
[Losing every YubiKey](#losing-every-yubikey).

To move to hardware keys, add them as in [Adding a YubiKey](#adding-a-yubikey),
with the plain key in place of a listed one. Then delete the plain key's lines
from the file and go on as for a lost YubiKey
([Removing a YubiKey](#removing-a-yubikey-lost-broken-or-retired)): older copies
of the token file in Git stay readable with the plain key until you revoke the
tokens.

## How a run gets the token

`bin/mainbus` reads the provider from the environment: an `hcloud` section is
Hetzner Cloud. An environment with sections of two providers is refused. Each
command gets only the tokens it needs:

| Command | Tokens | Playbook |
|---|---|---|
| `reserve` | `cluster_write` | `05-reserve.yml` |
| `node-image` | `cluster_write` | `07-node-image.yml` |
| `up` | `cluster_write`, `cluster_failover` | `up.yml` |
| `rebuild` | `cluster_write`, `cluster_failover` | `rebuild.yml`, in place ([Node maintenance](maintenance.md#rebuild-a-node)) |
| `down`, `purge` | `cluster_write` | `down.yml`; with `--logs-bucket` first `logs-bucket.yml`, which reads only |
| `hcloud-smoke`, `hcloud-sweep` | `cluster_write` | `hcloud-smoke.yml` |
| `maintain`, `drill` | none | as on libvirt |

Not available on Hetzner Cloud:

| Command | Use instead |
|---|---|
| `stop`, `start` | `mainbus down` and `mainbus up`, which keep the addresses but not the data. Hetzner bills stopped servers as running ones |
| `status` | `kubectl get nodes` and the Hetzner Console |
| `drift` | Run `mainbus reserve` again: it puts back manual changes to the reserved objects |
| `failover` | The servers move the VPN address themselves. If they cannot, assign the Floating IP in the Hetzner Console |

The commands of every provider are in
[Environments](environments.md#the-commands-by-provider).

Before it takes the lock or asks a question, `bin/mainbus` checks that the
token file holds every token the command needs, and names the
`mainbus hcloud-token-set` that stores a missing one. It then decrypts the
file **once**, right before the playbook, so a run costs one PIN and one
touch.

- `cluster_write` reaches the playbook as `HCLOUD_TOKEN` and
  `cluster_failover` as `MAINBUS_HCLOUD_FAILOVER_TOKEN`, in its environment
  only. They are never an argument, a file or part of the output, also with
  `-vvv`.
- A token in your shell's environment is not used.
- The token is sent over HTTPS to Hetzner's API only. Redirects are not
  followed and `HCLOUD_ENDPOINT` is ignored.

For every command, `bin/mainbus` also removes the Ansible settings that would
print secrets or skip tasks: `ANSIBLE_DEBUG`, `ANSIBLE_VERBOSITY`,
`ANSIBLE_LOG_VERBOSITY`, `ANSIBLE_NO_LOG`, `ANSIBLE_ENABLE_TASK_DEBUGGER`,
`ANSIBLE_INJECT_INVOCATION`, `ANSIBLE_DISPLAY_ARGS_TO_STDOUT`,
`ANSIBLE_RUN_TAGS`, `ANSIBLE_SKIP_TAGS`, `ANSIBLE_CONFIG`,
`ANSIBLE_STDOUT_CALLBACK` and `ANSIBLE_DISPLAY_OK_HOSTS`, and on Hetzner
Cloud `ANSIBLE_KEEP_REMOTE_FILES`.

> **Note:** Always use `bin/mainbus`. A playbook started with
> `ansible-playbook` has none of these guards.

`mainbus deps` installs the pinned `hetzner.hcloud` collection and its Python
requirements. A command that needs them stops before the lock when they are
missing.

## Buckets {#the-buckets}

An installation has two buckets, each in its own Hetzner project. Hetzner
issues S3 keys per project, not per bucket, so the project decides what a key
can reach.

| | The backup bucket | The logs bucket |
|---|---|---|
| Name | `backup_store.bucket`, `mainbus<env>` without hyphens ([Naming](naming.md#the-backup-bucket)), for example `mainbushcloud1` | `logs.bucket`, `mainbus<env>logs` ([Naming](naming.md#the-logs-bucket)), for example `mainbushcloud1logs` |
| Project | `hcloud.projects.backup` | `hcloud.projects.cluster` |
| Created by | you, in the Hetzner Console | `mainbus up`, when it does not exist |
| Location | `backup_store.region` at `backup_store.endpoint` | the same endpoint and region |
| Object Lock | stage `pre` and `prod`: required, Compliance, 14 days. Stage `lab`: none | never: Loki deletes expired logs itself |
| Key | the Secret `backup-store`, in `clusters/<env>/secrets/backup/backup-store.sops.yaml` | the Secret `logs-store`, in `clusters/<env>/secrets/monitoring/logs-store.sops.yaml` |

The servers reach a bucket in another location over Hetzner's network, and
traffic between its EU locations is free.

> **Warning:** Never store the backup project's key as `logs-store`. The two
> keys are what keeps the backups out of reach of the cluster project.
> `mainbus secrets-init` and the preflight refuse an environment that does
> not declare both.

### Create the buckets and keys

1. **Create the backup bucket.** In the Hetzner Console open the backup
   project, **Object Storage**, **Create Bucket**:
   - **Location**: `backup_store.region`, for example **Falkenstein, fsn1**.
   - **Name**: exactly `backup_store.bucket`, lowercase letters and digits
     only. The Console refuses a hyphen.
   - **Visibility**: **Private**.
   - **Object Lock**: **on** for stage `pre` and `prod`. It cannot be turned
     on later; a bucket without it has to be replaced. Leave the default
     retention to `mainbus up`, which sets Compliance and 14 days
     (`mainbus_backup_object_lock_days`). For stage `lab`, **off**.
2. **Create and store the backup project's key.** In the same project open
   **Object Storage**, **S3 credentials**, **Generate credentials**. Type the
   Access Key and then the Secret Key at the two hidden prompts:

   ```sh
   mainbus secret-set -e <env> --file clusters/<env>/secrets/backup/backup-store.sops.yaml
   ```

   `environments/<env>/inventory/group_vars/hypervisor/typed_secrets.yml`
   declares it: name `backup-store`, namespace `mainbus-backup`, keys
   `access-key-id` and `secret-access-key`.
3. **Create and store the cluster project's key**, the same way in the
   cluster project. Declare it in `typed_secrets.yml`: name `logs-store`,
   namespace `mainbus-monitoring`, the same two keys, file
   `monitoring/logs-store.sops.yaml`. Then:

   ```sh
   mainbus secret-set -e <env> --file clusters/<env>/secrets/monitoring/logs-store.sops.yaml
   ```

4. **Name the buckets** in `environment.yml`: `logs.bucket` and
   `backup_store`. Commit `environment.yml`, `typed_secrets.yml` and both
   `*.sops.yaml` files, and push. `mainbus secret-check -e <env>` tries both
   keys at once, by the rules below.
5. **Run `mainbus up -e <env>`.** Before it changes anything, its preflight
   refuses:
   - a key that the store does not accept;
   - a backup key that does not see the backup bucket;
   - a logs key that sees the backup bucket, or a backup key that sees the
     logs bucket;
   - on stage `pre` and `prod`, a backup bucket without Object Lock.

   It then creates the logs bucket and, on stage `pre` and `prod`, sets the
   backup bucket's default retention.
6. **Check the logs bucket** once Loki runs. This prints no error:

   ```sh
   kubectl -n mainbus-monitoring logs loki-0 -c loki | grep -i s3
   ```

   Within the hour the bucket holds objects under `index/` and `fake/`
   (Loki's single tenant).

Two alerts watch the buckets:
[MainBusLogsStoreWriteFailing](alerts.md#mainbuslogsstorewritefailing) when
log writes keep failing, and
[MainBusBackupObjectLockMissing](alerts.md#mainbusbackupobjectlockmissing)
when the check of the Object Lock, every 24 hours on stage `pre` and `prod`,
fails or stops succeeding ([Backups and restore](backups.md#the-store)).

MainBus never deletes the backup bucket. The logs bucket is deleted only by
[mainbus purge --logs-bucket](#delete-the-logs-bucket).

## mainbus reserve

```sh
mainbus reserve -e <env>
```

Creates, or brings back to its configuration, every object that keeps its
identity when the servers change. Each is labelled `mainbus/env=<env>`:

| Object | Name | What |
|---|---|---|
| Network | `mainbus-<env>` | `hcloud.network.cidr` with the subnets `network.nodes` and `network.loadbalancer`. Delete protection |
| Firewall | `mainbus-<env>-nodes` | Inbound: TCP 22 from `firewall.operator_sources`, UDP 51821 (the VPN) and ICMP from anywhere. Outbound: open |
| Placement group | `mainbus-<env>` | `spread`: no two nodes on the same host |
| SSH key | `mainbus-<env>` | `.secrets/id_ed25519.pub` of the environment, created when it is missing |
| Primary IPv4, one per node | the node's name | Stays when its server is deleted. Delete protection |
| Floating IP | `mainbus-<env>-vpn` | The VPN's address. A new run leaves it on the server that holds it. Delete protection |
| Load Balancer | `mainbus-<env>-ingress` | `hcloud.loadbalancer_type`, with its own IPv4 and the fixed private address `network.loadbalancer_ip`. Delete protection |

The Load Balancer sends to every server labelled
`mainbus/env=<env>,mainbus/role=server` over the private Network. A service
on any other port is removed.

| Port | PROXY protocol | Health check |
|---|---|---|
| 80, 443 | Yes | TCP every 5 s, timeout 3 s, 2 retries |
| 6443 (Kubernetes API) | No | HTTPS `/readyz`, status 200, every 3 s, timeout 2 s, 2 retries |

The API server answers anonymous requests on `/readyz` only.

The run then writes `environments/<env>/inventory/provider.yml` with the
addresses of the Load Balancer, the VPN and each node. Commit the file and
never edit it. A second run changes nothing.

**What it refuses, before any change:**

- an object of the same name without the label `mainbus/env=<env>`, which
  belongs to another environment or was made by hand;
- the environment's SSH key already in the project under another name, or a
  different key under its name;
- a Primary IP outside `hcloud.location`;
- a Load Balancer attached at another private address, or with a target that
  does not use the private Network;
- a location, node count, range or address in `environment.yml` that does not
  fit.

## mainbus node-image

```sh
mainbus node-image -e <env>
```

Builds the nodes' operating system as a snapshot in the cluster project, once
per installation and OS release. Run `mainbus reserve` first.

Hetzner has no image upload, so the run uses a temporary server:

1. It checks the release, the objects of `mainbus reserve` and the temporary
   server's type. The type must be orderable in the location, of the same
   architecture as the nodes and with a disk no larger than theirs.
2. It looks for a usable snapshot of this environment and release. If there
   is one, the run ends without a change.
3. It creates the server `mainbus-<env>-image` behind the nodes' Firewall and
   boots it into Hetzner's rescue system.
4. It downloads the image to the server's disk and checks the pinned sha256.
   A failed attempt starts again, three times at most.
5. It powers the server off, takes the snapshot and always deletes the
   server, also after a failure.
6. It deletes the snapshot it replaces once the new one is available.

You can run it again at any point. A temporary server left by an interrupted
run is deleted and the build starts over. Snapshots of another environment or
OS release are never touched; delete old ones in the Hetzner Console.

If the run reports that the rescue system's SSH does not answer, check that
`firewall.operator_sources` includes your address.

**The image** is openSUSE Leap Micro 6.2 Base, x86_64, about 1.2 GB
compressed. The release file pins its URL and sha256 in `nodes.os.raw`.
openSUSE publishes the sha256 in `<url>.sha256` and signs it in
`<url>.sha256.asc` with the openSUSE Project Signing Key,
`AD48 5664 E901 B867 051A B15F 35A2 F86E 29B7 00A4`. The run checks the
sha256, not the signature: verify the signature when you pin another image.

**Options:**

```sh
bin/mainbus node-image <env> -e hcloud_image_server_type=<type>   # when CPX22, the default, is not orderable
bin/mainbus node-image <env> -e hcloud_image_rebuild=true         # build again although a usable snapshot exists
```

**Cost:** one hour of the temporary server and its IPv4 address, then the
snapshot's storage, a few cents a month.

## Nodes {#the-nodes}

`mainbus up` creates the nodes one at a time (`10-hcloud-nodes.yml`), so a
fault stops the run at one server. For each node it does one of three things:

| Action | When | What the run does |
|---|---|---|
| create | no server of the node's name exists | Creates the Volumes `<node>-data` (100 GB), `<node>-images` (40 GB) and `<node>-seed` (10 GB, temporary) and the server from the snapshot, with its Primary IP, no IPv6, the Firewall and the placement group. Then the first boot |
| resume | the server is still labelled `mainbus/first-boot=pending` | Continues the first boot where an earlier run stopped |
| keep | any other server | Sets labels and Firewall, checks the private address and powers the server on if it is off. Never touches its disks |

**What it refuses, before any change,** all in one message:

- a server or Volume of a node's name without this environment's labels, or a
  Volume attached to another server;
- a missing object of `mainbus reserve`, or a `provider.yml` that does not
  match the Primary IPs;
- a server at another private address than its `mainbus_node_ip`;
- a Volume larger than its size in `hcloud.volumes`;
- for a new server, a type that is not orderable in the location or has a
  smaller disk than the snapshot needs, or no snapshot of this environment
  and release.

**The first boot.** The server starts into Hetzner's rescue system. There the
run writes the first-boot configuration to the seed Volume and formats the
data Volume (ext4, label `longhorn`) and the images Volume (XFS, label
`rke2-images`). It then restarts the server into its own system, where
Combustion sets the hostname, root's SSH key and key-only SSH. The run checks
the marker `/etc/mainbus-firstboot`, deletes the seed Volume and removes the
pending label.

If a server booted its image without the seed Volume, the run stops and asks
you to delete that server. The next run creates it again at the same address.

## mainbus up

```sh
mainbus up -e <env>
```

Installs the cluster and the platform, or brings a running installation to
the state of its configuration. The provider decides only how the nodes and
the buckets are made:

| Step | libvirt | Hetzner Cloud |
|---|---|---|
| `preflight.yml` | every group | every group, and `hcloud` |
| `00-hypervisor.yml` | pinned tools, the environment's secrets, the network, the pool, the base image | pinned tools, the environment's secrets |
| `10-vms.yml` | the node VMs | skipped |
| `10-hcloud-nodes.yml` | skipped | the missing servers and Volumes ([Nodes](#the-nodes)) |
| `15-backup-store.yml` | the backup store VM | skipped: Object Storage |
| `16-object-store.yml` | skipped | the logs bucket, and the backup bucket's retention on stage `pre` and `prod` ([Buckets](#the-buckets)) |
| `20-nodes.yml` to `47-mainbus-image.yml` | shared | shared |

`mainbus up` never creates the objects of `mainbus reserve` or the snapshot;
it refuses to run without them.

**The preflight** only reads, and reports every problem in one message with
its fix:

- Hetzner accepts both tokens, and the failover token belongs to the cluster
  project;
- every object of `mainbus reserve` exists with this environment's label;
- the addresses in `provider.yml` and `vpn.endpoint` match Hetzner's;
- the nodes can be created or kept ([Nodes](#the-nodes));
- each S3 key sees its own bucket only, and the backup bucket has Object Lock
  where the stage requires it.

It asks Hetzner only when `environment.yml` and `provider.yml` are complete.

## The VPN address on the servers

The VPN's Floating IP follows a healthy server. keepalived elects that server,
and `mainbus-vpn-address` on it assigns the address through Hetzner's API.

`mainbus up` and `mainbus rebuild` configure on every node:

- the data and images Volumes, found by their labels;
- the private interface, as the NetworkManager connection `mainbus-private`.
  A changed configuration is applied without taking the interface down;
- `mainbus-addresses.service`, which puts the Floating IP on `lo` at every
  boot, before RKE2.

And on every server:

- keepalived, over the private Network, with a check of the local etcd
  member's `/health`;
- `mainbus-vpn-address`, every 15 seconds and at once when the server becomes
  MASTER. It assigns the Floating IP to this server when Hetzner names
  another holder;
- the failover token, in `/etc/mainbus/hcloud-failover.token`.

To see the state on a server:

```sh
cat /run/mainbus/vrrp-state
journalctl -u mainbus-vpn-address
cat /run/mainbus-vpn-address.prom
```

Three alerts watch the address:
[MainBusVPNAddressReconcileFailing](alerts.md#mainbusvpnaddressreconcilefailing),
[MainBusVPNAddressUnheld](alerts.md#mainbusvpnaddressunheld) and
[MainBusVPNAddressServerNotReady](alerts.md#mainbusvpnaddressservernotready).

## mainbus down and mainbus purge

```sh
mainbus down -e <env>     # the servers and Volumes; the addresses stay
mainbus purge -e <env>    # everything of the environment but the buckets
```

> **Warning:** Both delete every workload and its data. Check that your
> [backups](backups.md) are current first.

Both ask for the environment's name and then a random code. `--force` skips
the questions, except on stage `prod`.

| | `mainbus down` | `mainbus purge` |
|---|---|---|
| Servers of the environment, also ones no longer in the inventory | deleted | deleted |
| Volumes | deleted | deleted |
| Host keys (`.secrets/known_hosts`) | forgotten | forgotten |
| Primary IPs and the VPN's Floating IP | kept | deleted |
| Load Balancer, Network, Firewall, placement group, SSH key, `provider.yml` | kept | deleted |
| Snapshots | kept | deleted |
| `.secrets` | kept | deleted, except the age key and the root CA. `--delete-age-key` deletes those too |
| The backup bucket | kept | kept |
| The logs bucket | kept | kept, unless you [delete it](#delete-the-logs-bucket) |

After `mainbus down`, DNS records and VPN clients still point at the right
addresses, and `mainbus up` brings the servers back behind them. What stays
costs about 12 EUR a month (approximate, check Hetzner's price list).

- Only objects labelled `mainbus/env=<env>` are deleted. If the project holds
  a server without that label, the run stops before any change.
- Delete protection is lifted just before each delete.
- If a run stops halfway, run it again. It continues with what is left.
- A run fails and names what is left if a server, a Volume or, after a purge,
  an address still exists at the end.

After a purge, check in the Hetzner Console that nothing billed remains in
the project.

### Delete the logs bucket

A purge keeps the logs. To delete them with their bucket, run `mainbus down`
first, because Loki writes to it:

```sh
mainbus down -e <env>
mainbus purge -e <env> --logs-bucket
```

On stage `pre`, add `--logs-bucket-pre`. This also works for an environment
that is already purged. `mainbus up` creates the bucket again.

The run shows the bucket's name, its objects, versions and unfinished
uploads, and their size. Read them before you type the environment's name and
the code; `--force` is refused.

**What it refuses:**

- stage `prod`, where you delete the bucket by hand, and any other stage than
  `lab` or `pre`;
- an environment that still has servers;
- a `logs-store` key that sees the backup bucket, or `logs.bucket` equal to
  `backup_store.bucket`;
- an empty or invalid `backup_store.bucket`;
- a bucket that belongs to another project or key.

**What it does:**

1. It deletes the bucket before anything else of the purge. If that fails,
   the addresses, the snapshot and `.secrets` are untouched.
2. It aborts unfinished uploads, then deletes every object, version and
   delete marker, then the bucket. An object under Object Lock stops the run:
   nothing bypasses a retention.
3. It waits until the store no longer lists the bucket, at most 180 seconds.
4. It says whether the bucket was deleted or was already absent.

If a run stops midway, the bucket may be partly emptied. Run the command
again.

Before you confirm, check two things that MainBus cannot check for you:

- **The key.** If `logs-store` held the backup project's key, `logs.bucket`
  named the backup bucket and `backup_store.bucket` was mistyped, the backup
  bucket would be deleted. Only the Object Lock of stage `pre` would stop it.
- **The endpoint.** A wrong `backup_store.endpoint` that answers, such as
  another Hetzner location, reports the bucket as absent, and the purge
  succeeds without deleting it.

Write a bucket name in quotes if YAML could read it as a number or a
boolean; such a name is refused unquoted. An unfinished upload whose key has a
`.` or `..` segment is reported; abort it in the Hetzner Console.

> **Warning:** Do not run `down.yml` with `ansible-playbook`. It would read
> `mainbus_purge_logs_bucket` from the inventory as permission to delete the
> bucket. `bin/mainbus` sets that permission on every run from the options you
> give.

## mainbus hcloud-smoke

```sh
mainbus hcloud-smoke -e hcloud1
```

Checks the token, the API and a server from end to end in about a minute, and
leaves nothing behind. It needs only the `hcloud` section of the environment
and the `cluster_write` token.

1. It reads the location, the server types, the image and the prices. It
   stops before creating anything when no type is orderable, the type costs
   more than `smoke.max_hourly_eur`, or the image is missing.
2. It uploads the environment's SSH key, or uses the one already in the
   project.
3. It creates a Network, a Firewall that admits SSH from
   `smoke.ssh_sources`, and one server: `smoke.server_type` if it is
   orderable, else the cheapest orderable x86 type.
4. It waits for SSH and runs `uname -srm && ip -brief -4 address`.
5. It deletes everything it created, whatever failed, and fails if anything
   is left.
6. It prints the result, the duration and the estimated cost: one hour of the
   server and its IPv4 address, about one cent for a CX23.

Every object carries the labels `mainbus/env=<env>` and `mainbus/smoke=<run>`,
and only objects with both are deleted.

## mainbus hcloud-sweep

```sh
mainbus hcloud-sweep -e hcloud1
```

Deletes what an interrupted `mainbus hcloud-smoke` of the environment left:
every object labelled `mainbus/env=<env>` that also has a `mainbus/smoke`
label, and nothing else.
