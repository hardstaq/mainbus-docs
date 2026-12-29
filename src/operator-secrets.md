# Keeping secrets off the cluster

How an operator keeps, copies and restores the files under
`environments/<env>/.secrets/`, so that a lost or stolen laptop neither loses
nor leaks them.

The files are gitignored and live only on the operator's workstation
([What the operator keeps](operator-records.md)). `bin/mainbus locate <env>
--field secrets_dir` prints where. This guide uses standard `age` and `tar`
commands.

## The rule

- **Keep two copies outside the laptop, in two different kinds of place:**
  one online (a password manager), one offline (an encrypted file on
  removable media, decryptable with hardware keys and a paper key).
- **Never keep them in the Vaultwarden of an installation those keys
  protect.** That Vaultwarden runs on the cluster the keys open, and its
  backups are encrypted with keys that `age.key` protects
  ([Backups and restore](backups.md), [Secrets](secrets.md)). Losing the
  cluster and the key together leaves nothing to restore from. Keys of one
  installation may live in another only when that other one does not depend
  on them.
- **No secret leaves the workstation in clear:** not in a mail, a chat, a
  ticket, a commit or a cloud drive.

## What there is, by tier

The files of an environment after `mainbus secrets-init` and `mainbus up`.
You do not need to open any of them to follow this guide.

### Tier 1: irreplaceable, always two copies outside the laptop

| File | Why it cannot be recreated |
|---|---|
| `age.key` | Decrypts every `*.sops.yaml` of the environment, the root CA's key and, through `backup-encryption.sops.yaml`, every backup ([Back up the key](secrets.md#back-up-the-key)) |
| `mainbus-ca.key.age` | The root CA's key, encrypted to `age.key`. A new one is a new CA, trusted again on every device |
| `id_ed25519` (and `.pub`) | Root SSH to the nodes; the nodes accept only this key. Without it every node is rebuilt ([What the operator keeps](operator-records.md#go-on-without-a-lost-file)) |
| `rke2-token` | The cluster's join token. Readable from a server while SSH works; with SSH also lost, the environment is rebuilt |

Keep `mainbus-ca.crt` with them. It is public, and can be read back from the
cluster while it runs (`ca.crt` of `cert-manager/mainbus-ca`).

### Tier 2: regenerable, not backed up

| File | How it comes back |
|---|---|
| `kubeconfig` | `mainbus up`, from a server (needs SSH, so tier 1) |
| `flux-deploy-key`, `.pub`, `flux-known_hosts` | A new key from `mainbus up`, registered again as a read-only deploy key on the environment repository ([Creating an environment repository](environments.md#creating-an-environment-repository)) |
| `flux-code-key`, `.pub`, `flux-code-known_hosts` (two sources only) | The same, on the code repository ([Two sources](environments.md#two-sources)) |
| `wg-<env>.conf` | `mainbus up`, from wg-portal's API |
| `known_hosts` (and `known_hosts.old`) | Re-collected; check the fingerprints |
| `credentials.md` | `mainbus credentials -e <env>`; derived from the encrypted secrets |
| `alertmanager-webhook.token` | `mainbus credentials -e <env>`, from the encrypted Secret `alertmanager-webhook` |

## Where the copies live

| Copy | Where | Protects against |
|---|---|---|
| Working copy | The laptop's disk, full disk encryption (LUKS), files mode 0600 | Theft of a powered-off laptop |
| **Copy A** | A password manager outside every MainBus installation, with two-step login on hardware keys (FIDO2). One secure note per environment and file (all of tier 1 is small text: the age identity, the armored `mainbus-ca.key.age`, the SSH key, the token) | Loss of the laptop |
| **Copy B** | Offline: one age-encrypted tarball of tier 1 per environment, on removable media kept in a different place from the laptop, decryptable with either of two hardware keys or with a paper key | Loss of the laptop and of the password manager account |

### Copy A: the password manager

- **Choose a plan that is meant to last.** Free tiers change.
- **It is a subprocessor.** Once a customer's keys are in it, the password
  manager's provider holds encrypted copies of them. Name it in the
  subprocessor list and in the security answers you give customers.

### Copy B: the offline file

- **Recipients:** two hardware keys (YubiKey or compatible) through
  `age-plugin-yubikey`, and a paper key. The paper key is an age X25519
  identity generated once, printed, kept sealed and never stored on a disk.
  It replaces a passphrase, which age cannot mix with other recipients.
- **Nothing in clear on disk:** a pipe writes the tarball.

```sh
# Once: the recipients file (public keys only, not secret)
age-plugin-yubikey --list >> ~/.config/mainbus/backup-recipients.txt   # both keys
# plus the paper key's public line (age1...)

# After each change to tier 1 ("Routine", below), from the code checkout
ENV=<env>
tar -C "$(bin/mainbus locate $ENV --field secrets_dir)" -cf - \
    age.key mainbus-ca.key.age mainbus-ca.crt id_ed25519 id_ed25519.pub rke2-token \
  | "$(scripts/tools-bin.sh $ENV)/age" -e -R ~/.config/mainbus/backup-recipients.txt \
      -o <media>/mainbus-$ENV-tier1-$(date +%Y%m%d).tar.age
```

After writing a copy B to new recipients, decrypt it once with each hardware
key alone plugged in before you rely on it:

```sh
age-plugin-yubikey --identity > ~/.config/mainbus/yubikey-identity.txt   # a stub, not a secret
"$(scripts/tools-bin.sh $ENV)/age" -d -i ~/.config/mainbus/yubikey-identity.txt \
    <media>/mainbus-$ENV-tier1-<date>.tar.age | tar -tf - >/dev/null && echo OK
```

> **Note:** Use age-plugin-yubikey 0.6.0 or later, with an identity stub that
> version wrote. From 0.6.0 on, `--list` prints `age1tag1...` recipients
> instead of `age1yubikey1...`, and age 1.4.0 and later encrypt to them in a
> form (`p256tagv2`) that older plugins and older stubs cannot decrypt. A new
> stub decrypts both kinds, and a recipients file with `age1yubikey1...`
> lines keeps working.

## Hardware keys: keeping the uses apart

A hardware key can serve several uses. Plan the slots so they do not
collide:

| Use | Applet and slot |
|---|---|
| Copy B | PIV, a retired slot (P-256), one identity per key, through `age-plugin-yubikey` |
| The cloud provider's credentials at rest, one identity per installation on each key | PIV, one retired slot per key and installation (P-256), through `age-plugin-yubikey` ([below](#the-operators-hardware-key-identities)) |
| Two-step login to copy A | FIDO2 |

- PIV has four named slots (9a, 9c, 9d, 9e) and twenty retired ones. Copy B
  and the provider credentials share the retired slots, so count them before
  you add installations.
- FIDO2 and OpenPGP keys do not use PIV slots.
- YubiKey firmware before 5.7 is affected by EUCLEAK, a side channel on
  ECDSA. Prefer keys with firmware 5.7 or later.

MainBus itself uses the files of tier 1 for SSH to the nodes
(`id_ed25519`) and for the root CA (`mainbus-ca.key.age`), not a hardware
key.

## The operator's hardware key identities

An installation's cloud provider credentials are in
`environments/<env>/secrets/hcloud.sops.yaml` on Hetzner Cloud and
`environments/<env>/secrets/aws.sops.yaml` on AWS. They are encrypted only to
the operator, never to the environment's `age.key`, which the cluster holds
([Hetzner Cloud](hcloud.md#the-token-ceremony),
[AWS](aws.md#the-key-ceremony)). The operator's recipients are two hardware
key identities per installation.

- **One identity per installation on each hardware key.** `age-plugin-yubikey
  --generate` makes it in a PIV retired slot (P-256), the first free one
  unless `--slot` names another, with PIN policy `once` and touch policy
  `cached`. The private key is generated on the hardware key and cannot be
  exported: **no plaintext key file exists**. Each further installation takes
  one more retired slot on each key.
- **Two hardware keys, both recipients of every credentials file.** Either
  one decrypts, so a lost or broken key costs only its replacement: a new
  identity, the recipients written again and the file re-encrypted to them
  ([Removing a YubiKey](hcloud.md#removing-a-yubikey-lost-broken-or-retired),
  [Adding a YubiKey](hcloud.md#adding-a-yubikey)). For a lost key, also
  revoke the tokens or access keys in the provider's console, store new ones
  and run `mainbus up`. `mainbus check` accepts a rule with one key, so you can
  commit the removal at once; add the second key as soon as you have it.
- **The recipients are public.** They are the `age1yubikey1...` or
  `age1tag1...` lines in `.sops.yaml`, committed. `mainbus check` fails when
  that rule names an environment's key, and `mainbus
  hcloud-operator-recipients` and `mainbus aws-operator-recipients` refuse to
  write one. No command checks that a recipient is a hardware key: review that
  when `.sops.yaml` changes.
- **The identities file is a pointer, not a secret.**
  `~/.config/mainbus/identities/<repository>.txt`, or
  `~/.config/mainbus/operator-identities.txt` for a repository without a file of
  its own, holds, per hardware key, comment lines (serial, slot, name, policies,
  the recipient) and one `AGE-PLUGIN-YUBIKEY-1...` stub naming which key and slot
  to ask. It decrypts nothing without the key, its PIV PIN and a touch. Keep
  a note of it in copy A for convenience. If it is lost, make it again with
  `age-plugin-yubikey --identity`, once per key (`--slot` when a key holds
  other identities).
- **Decrypting costs one PIV PIN and one touch per `mainbus` run** on Hetzner
  Cloud. `bin/mainbus` decrypts the token file once per run and hands the
  playbook only the keys that verb needs
  ([How a run gets the token](hcloud.md#how-a-run-gets-the-token)). A
  deployment (`mainbus reserve`, `mainbus node-image` and `mainbus up`) takes
  three.
- **Never in the customer's cluster.** Neither the identities nor a decrypted
  token reach Kubernetes. One token, `failover`, sits on the installation's
  Hetzner servers: `mainbus up` and `mainbus rebuild` write it to a root-only
  file for keepalived's reconcile
  ([Hetzner Cloud](hcloud.md#the-vpn-address-on-the-servers)).

The record of these identities is `.sops.yaml` (the recipients) and the
identities file (each key's serial and slot). There is no private key to
store.

## The cluster's copy of the age key

`age.key` also lives in the cluster, as the Secret `flux-system/sops-age`,
because Flux's kustomize-controller needs the X25519 key in software to
decrypt. Anyone with cluster-admin, or `get` on Secrets in `flux-system`, can
read it. Wrapping `age.key` with a hardware key protects only the laptop's
copy.

## Routine

Make or refresh both copies:

1. **After `mainbus secrets-init` creates an age key:** a new environment, or
   a recovery after [a lost key](secrets.md#if-the-key-is-lost).
2. **After a [rotation](secrets.md#rotating-the-key)** of the age key: the new `age.key` and the re-encrypted `mainbus-ca.key.age`.
   Then destroy the old copies of the old key.
3. **After a `mainbus up` that creates a root CA, an SSH key or a join
   token:** the first `mainbus up` of an environment, a new root with
   `env_secrets_allow_new_ca=true`, or a `mainbus rebuild` that made a new SSH
   key.
4. **Once a year,** check that copy B decrypts with each hardware key and
   with the paper key, into a pipe (`age -d ... | tar -tf -`), so the file
   names are listed and nothing is written.

## Restore on a new laptop

1. Prepare the workstation as in [A new workstation](new-workstation.md): uv,
   docker, `scripts/prepare-workstation.sh` for libvirt, `mainbus deps`. On
   Hetzner Cloud and AWS also `age-plugin-yubikey`, pcscd and the operator
   identities in `~/.config/mainbus/`. Clone the code repository and the
   environment's repository next to it, then register the latter
   ([Environment repositories](environments.md#environment-repositories)) and
   install the tools:

   ```sh
   bin/mainbus repo add <checkout of mainbus-env-<name>>
   mainbus tools -e <env>
   ```

2. Restore tier 1 into the environment's secrets directory, mode 0600, from
   copy A, or from copy B with a hardware key, from the code checkout:

   ```sh
   ENV=<env>
   SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)   # environments/<env>/.secrets of its repository
   mkdir -m 0700 -p "$SECRETS"
   # age-plugin-yubikey 0.6.0 or later: an older one cannot open a copy B
   # written to age1tag1... recipients (copy B, above)
   age-plugin-yubikey --identity > ~/.config/mainbus/yubikey-identity.txt   # a stub, not a secret
   "$(scripts/tools-bin.sh $ENV)/age" -d -i ~/.config/mainbus/yubikey-identity.txt \
       mainbus-$ENV-tier1-<date>.tar.age | tar -C "$SECRETS" -xf -
   chmod 0600 "$SECRETS"/*
   ```

3. Run `mainbus up -e $ENV`. Its preflight checks the age key against the
   environment repository's `.sops.yaml` and the records against the nodes
   ([What `mainbus up` checks](operator-records.md#what-mainbus-up-checks)).
   It brings back tier 2: kubeconfig, VPN peer, deploy keys, known hosts.
4. Register the new deploy keys if any were made.
5. Run `mainbus credentials -e $ENV`, `mainbus trust-ca -e $ENV` for the
   browser and `mainbus vpn-import -e $ENV` for the tunnel.

## Continuity

Plan for the operator being unavailable. A sound arrangement:

- The customer holds its own age key and a sealed break-glass copy in its own
  safe.
- A named deputy holds a sealed copy of the operator's per-customer keys,
  with written release conditions.

Vaultwarden's emergency access is not enough on its own, because it depends
on mail and on the operator's own installation. Without such an arrangement,
copies A and B are the only copies, and both depend on the operator.
