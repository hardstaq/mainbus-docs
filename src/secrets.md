# Secrets

Platform secrets are committed to Git encrypted with SOPS and age, and Flux
decrypts them when it applies them to the cluster.

They are the database passwords for CloudNativePG, Forgejo's and
authentik's credentials, the backup encryption keys and the service tokens.

The cloud provider credentials (Hetzner Cloud API tokens, AWS access keys)
are not among them. They belong to the operator, not to the installation, so
they are encrypted only to the operator's recipients and never to an
environment's key, which the cluster holds
([Hetzner Cloud](hcloud.md#the-token-ceremony),
[AWS](aws.md#the-key-ceremony)).

## How a secret flows

<figure class="mb-diagram">
  <img class="diagram-dark" src="images/secrets-flow-dark.svg" alt="Bootstrap secrets flow: mainbus secret-set/new/edit encrypts values with SOPS to the environment age public key, git push publishes the SOPS file, and Flux kustomize-controller decrypts it with flux-system/sops-age into a plain Kubernetes Secret.">
  <img class="diagram-light" src="images/secrets-flow-light.svg" alt="Bootstrap secrets flow: mainbus secret-set/new/edit encrypts values with SOPS to the environment age public key, git push publishes the SOPS file, and Flux kustomize-controller decrypts it with flux-system/sops-age into a plain Kubernetes Secret.">
</figure>

- **One age key per environment,** at `environments/<env>/.secrets/age.key`
  (gitignored, mode 0600). `mainbus secrets-init` generates it once and
  never regenerates it. Without it `mainbus up` stops in its preflight.
- **`.sops.yaml`** at the root of the
  [environment repository](environments.md) has one creation rule per
  environment. Files matching `^clusters/<env>/.*\.sops\.yaml$` are
  encrypted to that environment's public key (its age "recipient"), and only
  the values under `data` and `stringData`. Kind, name and namespace stay
  readable, so a review shows which Secret changed, not what it contains.
  The SOPS MAC covers the whole file: tampering with the clear parts fails
  decryption.
- **The recipient is committed.** It is a public key. It starts as the
  placeholder `PLACEHOLDER_AGE_RECIPIENT_<env>`, which sops refuses to
  encrypt to. When the key is generated, the playbook writes its public key
  in place of the placeholder and asks you to **commit `.sops.yaml`**.
- **Flux gets the private key** as the Secret `sops-age` in `flux-system`
  (key `age.agekey`), which the `flux` role creates before the FluxInstance,
  without logging it.
- **Decryption is opt-in per Flux Kustomization:**
  `decryption: {provider: sops, secretRef: {name: sops-age}}`.
  [The layouts README](https://github.com/hardstaq/mainbus/blob/v0.2.1/layouts/README.md)
  has an example and the namespace ordering rule.

### The tools

`sops`, `age`, `kubectl`, `helm`, `virtctl`, Rust, `promtool`, `amtool` and
`alloy` are pinned in the release file (`releases/<release>.yaml`,
`toolchain.workstation`). `mainbus tools` checks them against their sha256
and installs them into `~/.cache/mainbus/bin/<release>`, without sudo. Each
release has its own directory, so environments on different releases keep
their own versions.

The `mainbus` commands call them by full path; `scripts/tools-bin.sh <env>`
names the directory. `mainbus lint` and `mainbus test` use the newest
release's (`mainbus tools --release newest`). To use them in your shell:

```sh
eval "$(bin/mainbus env <env>)"
```

`mainbus secret-new` and `mainbus secret-edit` open nvim, vim or vi, tried in
that order, and ignore `EDITOR`, `VISUAL` and `SOPS_EDITOR`
([Why only a terminal editor](#why-only-a-terminal-editor)).
`scripts/prepare-workstation.sh` installs vim when none of the three is
present.

## Guards

**`mainbus up` and `mainbus secrets-init` stop** when:

- the age key is missing while `.sops.yaml` already names a recipient for
  the environment, because a new key could not read the committed files;
- the key on disk is not one of the recipients.

`mainbus up` checks this in its
[preflight](local-environment.md#preflight), together with every generated
and typed secret. Each must exist and be in what Flux reads, or it says which
to create, commit or push.

**`mainbus purge` keeps the age key** and the root CA (`mainbus-ca.crt`,
`mainbus-ca.key.age`), whose key is encrypted to it. While the backup store
VM exists it also keeps the environment's SSH key (`id_ed25519`, `.pub`),
because the store accepts only the key of its first boot
([Backups and restore](backups.md)). The next `mainbus up` regenerates
everything else in `.secrets/` (SSH keys, deploy key, cluster token,
kubeconfig).

To delete the age key and the root CA as well:

```sh
mainbus purge -e <env> --delete-age-key
```

`bin/mainbus down <env> --purge --delete-age-key` does the same.

> **Warning:** The age key cannot be replaced. Without it, neither the
> encrypted secrets nor the backups of the environment can be read.

At stage `prod` this also needs `MAINBUS_CONFIRM_PROD=<env>` in the
environment and the typed confirmation (the environment's name, then the
code), which `--force` does not skip
([Environments](environments.md#stage-prod)).

**`mainbus test` fails** on:

- a Secret with `data` or `stringData` in clear under `clusters/` or
  `platform/`;
- a `*.sops.yaml` that is not encrypted;
- a Flux Kustomization that applies `*.sops.yaml` files without the
  `decryption` block;
- a `*.sops.yaml` listed directly in `clusters/<env>/kustomization.yaml`,
  because the FluxInstance's sync does not decrypt.

## Adding a secret

A secret whose values are random belongs in the declaration of
[generated secrets](#generated-secrets). For one you have to type in, such
as a token from an outside service, declare it and write it with
`mainbus secret-set`, which needs no editor.

1. Declare it in the environment's `typed_secrets.yml`
   (`environments/<env>/inventory/group_vars/hypervisor/`): file, name,
   namespace, keys.
2. From the code checkout, write it, then commit and push it:

```sh
ENV=<env>                    # the environment, named once
DATA=$(bin/mainbus locate $ENV --field data_root)   # its environment repository
mainbus secrets-init -e $ENV   # once per machine and environment, before `mainbus up`
mainbus secret-set -e $ENV --file clusters/$ENV/secrets/mail-relay/mail-relay-upstream.sops.yaml
                             # FILE is relative to $DATA; one hidden prompt per declared key; --force to replace
git -C "$DATA" add clusters/$ENV/secrets/mail-relay/mail-relay-upstream.sops.yaml   # encrypted
git -C "$DATA" commit -m "mail-relay-upstream" && git -C "$DATA" push
```

A file declared there is never generated, even when the shared declaration
of generated secrets has it: the typed declaration wins. The backup store's
key on Hetzner Cloud is one, and `mainbus secrets-init` refuses to generate
it there.

### Options of `mainbus secret-set`

- **Keys.** It takes the namespace, the Secret's name and its keys from the
  file's `typed_secrets.yml` entry. For a file that has none, give them:
  `--namespace mainbus-forgejo --keys "ADMIN_USER=admin ADMIN_TOKEN"`. A key
  written `KEY=value` is a literal, for what is not secret (a user name).
  Every other key gets a hidden prompt; only the value's length is shown.
- **Piped values.** One line per prompted key, in order:
  `bw get password <item> | mainbus secret-set -e $ENV --file ... --force`.
- **Rotation.** It refuses an existing file unless you give `--force`, which
  replaces every value. This is how you rotate a token. Then
  [check it](#check-the-typed-credentials).
- **Checks.** It refuses empty values, control characters and keys other
  than the declared ones, and then writes nothing.

The Secret is built in memory, as `stringData`, and piped into `sops encrypt
--filename-override`, so **no plaintext is written anywhere**. The file is
then decrypted again and compared with what you entered.

### Check the typed credentials

`mainbus secret-set` encrypts what you type and cannot tell whether it works.
Try every credential at its own service before the first `mainbus up`, and
after each rotation:

```sh
mainbus secret-check -e $ENV
```

It prints one line per credential: `OK`, `FAIL` with the reason, or `SKIP`.
It never prints a value, creates nothing, and sends no mail and no Discord
message. The exit code is 0 when nothing failed, 1 when a credential failed
and 2 when the check could not start.

| Credential | What is tried |
|---|---|
| Hetzner tokens | Accepted, different from each other, and Read & Write (a `read` token only has to be accepted). The write check sends an empty request, which Hetzner refuses for its content |
| AWS access keys | Each belongs to its own IAM user in the environment's account |
| `backup-store`, `logs-store` on Hetzner Cloud | Each key sees its own bucket and not the other one, and the backup bucket has Object Lock on stage `pre` and `prod`: the rules of the preflight. The logs bucket may not exist yet |
| `backup-store`, `logs-store` on AWS | As the other AWS keys |
| `backup-store`, `logs-store` on libvirt | The key sees its bucket. `SKIP` while the lab's own store does not run yet |
| `alertmanager-discord` | The webhook exists |
| `mail-relay-upstream` | The server offers STARTTLS with a trusted certificate, and accepts the login and `mail.from`. Some servers judge the sender only when a mail is sent, which this does not show. `SKIP` when the username or password has a character outside ASCII, which the check cannot send |

It checks what the environment declares in `typed_secrets.yml` and
`environment.yml`. A credential the environment needs and does not declare is
a `FAIL`. A typed secret of your own is a `SKIP`, because no check for it is
known.

The Hetzner tokens and AWS keys are encrypted to your hardware keys, so they
cost one PIN and one touch. Leave them out when you rotated something else:

```sh
mainbus secret-check -e $ENV --skip-provider-tokens
```

### Edit by hand

```sh
mainbus secret-new -e $ENV --file clusters/$ENV/secrets/forgejo/admin.sops.yaml --namespace mainbus-forgejo
                        # Secret "admin" in namespace mainbus-forgejo, opened in nvim/vim/vi
mainbus secret-edit -e $ENV --file clusters/$ENV/secrets/forgejo/admin.sops.yaml
```

`secret-new` pipes a skeleton (`stringData: {key: change-me}`) into sops, so
no plaintext file is written, and the editor works on sops' temporary file.
Use `stringData` for plain values. The Secret's name is the file name without
`.sops.yaml`.

Then add a Flux Kustomization with `decryption` for the directory, as in
[the layouts README](https://github.com/hardstaq/mainbus/blob/v0.2.1/layouts/README.md).

Both commands (`scripts/secret.py`) protect the plaintext:

- **Before:** they stop if there is no nvim, vim or vi, before writing
  anything.
- **During:** vim and nvim run with `-n -i NONE` and `noundofile nobackup
  nowritebackup`, so there is no swap file, no shada or viminfo, no undo
  file and no backup copy. sops makes its temporary directory under
  `$TMPDIR`, which points at a fresh mode 0700 directory under
  `$XDG_RUNTIME_DIR` (a per-user tmpfs) for the call.
- **After:** anything left in that directory is reported by path,
  overwritten and deleted. The file must have changed and must decrypt. For
  `secret-new` it must no longer hold the skeleton's `key: change-me` and
  must have a key in `data` or `stringData`. If the edit did not reach the
  file, the command fails and says so, and `secret-new` removes the
  untouched skeleton.

### Read a secret

From the code checkout, without editing:

```sh
ENV=<env>
SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)
DATA=$(bin/mainbus locate $ENV --field data_root)
SOPS_AGE_KEY_FILE=$SECRETS/age.key $(scripts/tools-bin.sh $ENV)/sops decrypt "$DATA/clusters/$ENV/secrets/<component>/<name>.sops.yaml"
```

### Why only a terminal editor

sops needs an editor that blocks until you quit it. A graphical editor that
hands the file over and returns at once (a launcher script that starts VS
Code, for example) defeats it: sops sees an unchanged file, deletes its
temporary directory and exits, leaving the encrypted skeleton in the
repository. Saving in the graphical editor then recreates the temporary file
**in clear**, mode 0644, and the editor's local history may keep another
copy.

> **Warning:** The commands cannot stop an editor you started by hand on a
> file sops already deleted. If an editor window is still open on a sops
> temporary file, close it **without saving**.

## Generated secrets

Most component secrets are random values nobody needs to choose: database
passwords, initial admin passwords, an application's signing keys. They are
declared once in the code, and `mainbus secrets-init` generates them per
environment. `mainbus up` stops in its preflight while one is missing or not
pushed.

The declaration is `mainbus_generated_secrets` in
`ansible/inventory/group_vars/hypervisor/generated_secrets.yml`. It is in the
shared inventory, so every environment gets the same list and an environment
repository holds no copy:

```yaml
mainbus_generated_secrets:
  - file: db/db-forgejo.sops.yaml   # under clusters/<env>/secrets/
    name: db-forgejo            # the file is always <name>.sops.yaml
    namespace: mainbus-db
    type: kubernetes.io/basic-auth    # default Opaque
    labels:
      cnpg.io/reload: "true"          # strings only: quote "true"
    data:
      username: {value: forgejo}                       # literal, not secret
      password: {generate: password, length: 40}       # letters and digits
  - file: forgejo/forgejo-config.sops.yaml
    name: forgejo-config
    namespace: mainbus-forgejo
    data:
      database-password: {template: "${mainbus-db/db-forgejo/password}"}
      jwt-secret: {generate: base64url, bytes: 32}
```

**`file` is relative to the environment's secrets directory,**
`clusters/<env>/secrets/`: always `<component>/<name>.sops.yaml`.
`<component>` is the directory a Flux Kustomization with decryption applies,
and `<name>` is the Secret's name. For `local`, the first entry above is
`clusters/local/secrets/db/db-forgejo.sops.yaml` of `mainbus-env-local`.

The generator refuses a `file` that starts with `clusters/`, is absolute,
contains `..`, has more or fewer than one directory, or does not end in
`.sops.yaml`, and says what to write instead. References between Secrets name
the Secret, never its file.

### Values

Per key, exactly one of:

| Spec | Value |
|---|---|
| `value: <string>` | The literal, for what is not secret (a user name). A bare string is refused, so a password cannot be committed in the declaration by mistake |
| `generate: password`, `length: N` | N letters and digits (default 32): safe in URLs, INI files, shells and YAML |
| `generate: hex`, `bytes: N` | N random bytes (default 32), hex |
| `generate: base64` / `base64url`, `bytes: N` | N random bytes, standard base64 / unpadded URL-safe base64 |
| `template: "...${<namespace>/<name>/<key>}..."` | Text with references to other keys of the same run, in the same or another Secret: a connection string reusing a role's password |
| `template: "${...}"`, `hash: argon2id` | An Argon2id PHC string of the template's text, with a fresh salt, for software that takes a hash (Vaultwarden's `ADMIN_TOKEN`). The clear value stays in the key referred to, for the person who types it |
| `copy: <namespace>/<name>/<key>` | The value of another Secret's key, for a pod in another namespace that cannot read across ([Copies](#copies)) |

Sizes run from 16 to 256. Randomness comes from Python's `secrets` module.
The Argon2id parameters are those of `vaultwarden hash`: 64 MiB, 3
iterations, 4 lanes, 32-byte salt and output.

### What a run does

For each declared file that does not exist, `mainbus secrets-init` renders
the Secret in memory, pipes it into the pinned sops and writes only the
ciphertext. Then it lists the new files. **It never rewrites or rotates an
existing file.** A second run changes nothing, and adding an entry creates
only that file.

After a run, `git add` the listed files (and `.sops.yaml` on the first run)
in the environment repository, commit and push. Flux reads the pushed
branch, decrypts it and creates the Secrets.

**Shared values stay consistent.** Files linked by a `template`, directly or
through others, form a group and are generated together in one run. If some
files of a group exist and others do not, the run **fails**, writes nothing
and names both sets. Then do one of these:

- If nothing uses the existing files, delete them too and run again.
- Otherwise create the missing one with `mainbus secret-set` (or `mainbus
  secret-new`), copying the shared value from `sops decrypt` of the existing
  one.

**One file per Secret.** Neither `mainbus secrets-init` nor `mainbus
secret-set` writes a file for a Secret (namespace and name) that another file
of the environment already holds, because two Flux Kustomizations would apply
the same Secret, each over the other. They refuse and name the other file.

### Change or rotate a generated value

Edit it with `mainbus secret-edit -e <env> --file ...`, and for a shared
value also the other files of its group. Use the same command to add a key to
an entry whose file exists: running `mainbus secrets-init` again does not add
it.

Deleting a file and running `mainbus secrets-init` also gives fresh values,
for the whole group. Do that only when the old values are not in use, or when
the component reads the new ones (for example a role password CloudNativePG
reloads).

### Copies

An entry with `copy:` is the same value again in another namespace. Every key
of the entry but literals copies, from one Secret that is no copy itself. An
example is `logs-store`, the backup store's key for Loki in the local
environment
([the logs component](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/monitoring-logs/README.md)).

- **Neither exists:** the copy is generated with its source.
- **The source exists, or is typed in** (`typed_secrets.yml`): the run
  decrypts the source in memory with the environment's age key and writes the
  copy alone. While a typed source is missing the copy waits, and the run
  and the preflight say so.
- **The source is rotated** with `mainbus secret-set --force`: its copies are
  rewritten with the same values.
- **The source is changed in another way** (`mainbus secret-edit`): the
  copies stay as they are. Delete each copy and run `mainbus secrets-init`
  again.

**A copy with a value of its own.** Declare it in the environment's
`typed_secrets.yml` (the same file). It is then never generated and never
rewritten by `mainbus secret-set` of the source. On Hetzner Cloud
`logs-store` must be declared like this, because its bucket is in the cluster
project and the backup store's in the backup project.

If a copy's file holds other values than the source without that declaration,
`mainbus secret-set` of the source refuses and writes nothing. Declare the
copy in `typed_secrets.yml` to keep it, or delete it to have it copied.

### An environment's own declaration

An environment that needs other declarations sets the whole variable in
`environments/<env>/inventory/group_vars/hypervisor/generated_secrets.yml`.
That copy replaces the shared one for the environment. The two are never
merged, so a component missing from the copy gets no generated secret. Only
`group_vars/hypervisor/` works, and `mainbus test` refuses a copy anywhere
else, and more than one.

`mainbus test` validates the shared declaration and every environment's: the
paths, names and specs, that every reference exists, and that each file lands
in a directory a Flux Kustomization with `decryption` applies.

## Back up the key

**Outside the cluster, the age key exists in exactly one place: your
workstation.** Inside, Flux holds it as the Secret `flux-system/sops-age`,
which is lost with the cluster. Without the key, every committed
`*.sops.yaml` of that environment is unreadable.

Back up `environments/<env>/.secrets/age.key` outside the machine right after
it is generated. Keep two copies, one in a password manager outside every
MainBus installation and one offline, as in
[Keeping secrets off the cluster](operator-secrets.md).

> **Warning:** Do not keep the key in the Vaultwarden of the same
> installation. That Vaultwarden is backed up with keys encrypted to this age
> key, so losing the cluster and the key together leaves nothing to restore.

The key also protects:

- **The backups.** The backup encryption keys exist only in
  `backup-encryption.sops.yaml`, encrypted to it
  ([Backups and restore](backups.md)). Without the age key no backup can be
  read.
- **The root CA's key,** `mainbus-ca.key.age`
  ([the platform CA component](https://github.com/hardstaq/mainbus/blob/v0.2.1/platform/mainbus-ca/README.md)).
  Back that file and `mainbus-ca.crt` up together with `age.key`.

**To restore it,** copy it back to the path `bin/mainbus locate <env> --field
age_key` prints, mode 0600, and run `mainbus up -e <env>`. The guard checks
that it matches `.sops.yaml`.

## Rotating the key

Rotate when the key may have leaked, when someone who had it leaves, or on a
schedule. It needs no downtime. From the code checkout:

```sh
ENV=<env>
SECRETS=$(bin/mainbus locate $ENV --field secrets_dir)
DATA=$(bin/mainbus locate $ENV --field data_root)    # its .sops.yaml is "$DATA/.sops.yaml"
```

1. Generate a new key next to the old one:
   `$(scripts/tools-bin.sh $ENV)/age-keygen -pq=false -o "$SECRETS/age.key.new"`.
   Keep `-pq=false`: MainBus uses classic age keys, and `age-keygen` makes a
   post-quantum key by default. age prints a warning about classic keys on
   every use, which you can ignore.
2. Add its public key to the environment's rule in `"$DATA/.sops.yaml"`,
   comma separated after the old one.
3. Run `mainbus secret-updatekeys -e $ENV`. It re-encrypts every
   `*.sops.yaml` of the environment to both keys. Commit and push in `$DATA`.
   Flux, still holding the old key, keeps working.
4. Swap the key on disk: `mv "$SECRETS/age.key" "$SECRETS/age.key.old"` and
   `mv "$SECRETS/age.key.new" "$SECRETS/age.key"`.
5. Re-encrypt the root CA's key to the new key. Through the pipe it is never
   on disk in clear:

   ```sh
   AGE=$(scripts/tools-bin.sh $ENV)/age
   "$AGE" -d -i "$SECRETS/age.key.old" "$SECRETS/mainbus-ca.key.age" \
     | "$AGE" -e -a -r <new recipient> -o "$SECRETS/mainbus-ca.key.age.new"
   ```

   Keep a copy of the old `mainbus-ca.key.age`, then replace it with the new
   file.
6. Run `mainbus up -e $ENV` (or only its playbook `40-flux.yml`).
   The `sops-age` Secret now holds the new key, which can read every file. A
   full `mainbus up` stops if the root CA's key does not decrypt or does not
   match its certificate.
7. Remove the old recipient from `"$DATA/.sops.yaml"`, run `mainbus
   secret-updatekeys -e $ENV` again, and commit and push in `$DATA`.
8. Back up the new key and the new `mainbus-ca.key.age`
   ([Routine](operator-secrets.md#routine)). Destroy `age.key.old` and every
   copy of it.

> **Warning:** Never drop the old recipient (step 7) before Flux has the new
> key (step 6). In between, Git would hold files the cluster cannot decrypt.

Rotating the key does **not** rotate the secrets. The old ciphertexts stay in
Git history, readable with the old key. If the key leaked, change the secret
values themselves (database passwords, tokens) as well.

## When the customer takes over

A customer can take an installation over from the operator (the Build or
Handover mode, [Scope](scope.md#how-it-is-delivered)), or leave the operator.
The operator's copy of the age key must then stop mattering:

1. [Rotate the key](#rotating-the-key), with the new key generated and kept
   by the customer.
2. **Change every secret value.** The old ciphertexts stay in Git history,
   and the operator's copy of the old key still reads them. Make the
   generated secrets again with `mainbus secrets-init` after deleting their
   files, and the typed ones with `mainbus secret-set`. For a value a running
   component has stored, follow
   [Change or rotate a generated value](#change-or-rotate-a-generated-value).

> **Warning:** Do not delete `backup-encryption.sops.yaml` while you want the
> backups made with it: new keys cannot read them.

Customer data leaves service by service, as in the
[Customer manual](customer-manual.md#taking-your-data-out).

## If the key is lost

SOPS has no back door, so a lost key without a backup cannot be recovered.
Start again with a new one:

1. Set the environment's `age` value in its environment repository's
   `.sops.yaml` back to `PLACEHOLDER_AGE_RECIPIENT_<env>`.
2. Run `mainbus secrets-init -e <env>`. It generates a new key and writes the
   new recipient.
3. Re-create every `*.sops.yaml` of the environment with new values. Delete
   the generated ones and run `mainbus secrets-init -e <env>` again; make the
   others with `mainbus secret-new -e <env>`.
4. Change those credentials wherever they are used. A database whose password
   Git no longer knows has to be reset at the database.
5. Commit and push in the environment repository.
6. Replace the root CA, whose key was encrypted to the lost key
   ([Replacing the root CA](operator-records.md#replacing-the-root-ca)). Its
   `mainbus up` also updates `sops-age` in the cluster.
7. Back up the new key and the new root CA.

Backups made before the loss cannot be read with the new key.
