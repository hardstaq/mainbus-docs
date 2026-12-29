# A new workstation

This page sets up a machine to run MainBus: what to install, the first
commands, and the inputs to restore before you touch an existing environment.

You need two repositories, anywhere on disk: the code, and an environment
repository (`mainbus-env-<name>`). Git carries neither the keys nor the caches
nor anything under `$HOME`; everything else a run needs is on this page.

## What to install

Use a Linux machine on x86_64. Every tool a release pins (`releases/`) is a
Linux amd64 binary, and `mainbus tools` refuses another architecture. The
package names below are examples for Debian or Ubuntu, Fedora and Arch Linux.

| | Needed for |
|---|---|
| [System tools](#system-tools) | everything |
| [uv](#uv) | everything |
| [libvirt](#libvirt) | libvirt environments |
| [Docker](#docker) | `mainbus up` |
| [Hardware keys](#hardware-keys) | Hetzner Cloud and AWS environments |
| [A VPN client](#a-vpn-client) | the web tools, after `mainbus up` |
| [The cnpg plugin for kubectl](#the-cnpg-plugin-for-kubectl) | the database runbooks |

The GitHub CLI (`gh`) is optional: a shortcut for adding deploy keys.

### System tools

Most are in every base system. Install the others:

```sh
sudo apt install git openssh-client openssl curl xz-utils unzip util-linux gcc    # Debian, Ubuntu
sudo dnf install git openssh-clients openssl curl xz unzip util-linux gcc         # Fedora
sudo pacman -S --needed git openssh openssl curl xz unzip util-linux gcc         # Arch Linux
```

They provide `git`, `ssh`, `ssh-keygen`, `openssl`, `curl`, `xz`, `unzip`,
`flock` and `cc`, the C compiler's driver that links the CLI. The preflight of
`mainbus up` checks the ones it calls. The full list is `SYSTEM_TOOLS` in
`tests/fresh_clone/test_fresh_clone.py`.

### uv

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) from the
distribution (`dnf install uv`, `pacman -S uv`) or with its installer, which puts
it in `~/.local/bin`. The CLI adds that directory to `PATH`.

uv brings the Python the code pins (`.python-version`, 3.13), whatever Pythons
the machine has.

### libvirt

Only for libvirt environments: their VMs run on QEMU and KVM. A machine that only
drives Hetzner Cloud or AWS environments needs none of this, and runs
`bin/mainbus deps --extras hcloud`.

**On Arch Linux,** `sudo scripts/prepare-workstation.sh` does all of this section
in one run ([First time](local-environment.md#first-time)). It refuses any other
distribution.

**On another distribution:**

1. Install QEMU with KVM, libvirt and its headers, dnsmasq (the network's DHCP
   and DNS), nftables (libvirt's NAT), `pkg-config` and a C compiler. The headers
   and the compiler build `libvirt-python` the first time `mainbus deps` or
   `mainbus up` installs it:

   ```sh
   sudo apt install qemu-system-x86 libvirt-daemon-system libvirt-dev dnsmasq-base nftables gcc pkg-config   # Debian, Ubuntu
   sudo dnf install qemu-kvm libvirt libvirt-devel dnsmasq nftables gcc pkgconf-pkg-config               # Fedora
   sudo pacman -S --needed qemu-base libvirt dnsmasq nftables gcc pkgconf                                 # Arch Linux
   ```

2. Start the libvirt daemon (`sudo systemctl enable --now libvirtd`, or the
   modular daemons your distribution enables instead).
3. Add your user to the `libvirt` group (`sudo usermod -aG libvirt $USER`), then
   log out and back in.
4. Install vi, vim or nvim: `mainbus secret-new` and `mainbus secret-edit` accept
   no other editor ([Secrets](secrets.md)).
5. With systemd-resolved, install the libvirt network hook, so that each
   environment's domain, and nothing else, resolves through its network's
   dnsmasq. Restart the libvirt daemon afterwards:

   ```sh
   sudo install -D -m 0755 scripts/libvirt-network-hook.sh /etc/libvirt/hooks/network.d/mainbus-dns
   ```

6. With ufw active, allow DHCP, DNS, forwarding and the alerts port on each
   environment's bridge only, after `mainbus repo add`.
   `scripts/prepare-workstation.sh --bridges` prints each bridge and port, and
   the script's own ufw lines are the rules to add.

### Docker

`mainbus up` builds and pushes MainBus's own image, and its preflight checks for
[Docker](https://docs.docker.com/engine/install/) with the buildx plugin.
`mainbus lint` and `mainbus test` need neither.

### Hardware keys

For Hetzner Cloud and AWS environments: two hardware keys (YubiKey or
compatible), `age-plugin-yubikey` and `pcscd`. To set them up, follow
[Store the tokens on hardware keys](hcloud.md#the-token-ceremony) on Hetzner
Cloud or [Store the keys on hardware keys](aws.md#the-key-ceremony) on AWS.

### A VPN client

After `mainbus up`, for the operator's VPN: NetworkManager
(`mainbus vpn-import`, `mainbus vpn-up`), or `wireguard-tools` with `sudo` and
systemd-resolved's `resolvectl`
([Reaching the web tools](local-environment.md#reaching-the-web-tools-the-vpn)).

### The cnpg plugin for kubectl

The database runbooks use `kubectl cnpg`, a plugin that `mainbus tools` does not
install. Install the version of the release's CloudNativePG operator
(`db.cloudnative_pg.version` in the release file), as the
[CloudNativePG documentation](https://cloudnative-pg.io/docs/) describes under
"Kubectl Plugin", and update it with every release that moves the operator.

## The first run, in order

1. From the code checkout, install the dependencies and the CLI, then register
   and check the environment repository:

   ```sh
   bin/mainbus deps                   # .venv, .collections, the pinned Rust, the CLI (--extras hcloud without libvirt)
   bin/mainbus cli-install            # the CLI as ~/.local/bin/mainbus
   mainbus repo add <path to mainbus-env-<name>>   # ~/.config/mainbus/repos
   mainbus tools -e <env>             # the pinned tools into ~/.cache/mainbus/bin/<release>
   mainbus check --repo <path to mainbus-env-<name>> --all   # offline
   ```

2. For an existing environment, restore its inputs (below) before the first
   `mainbus secrets-init` or `mainbus up`. For a new one, follow
   [Creating an environment repository](environments.md#creating-an-environment-repository).

If a step is missing, the next command names it:

| Message | Fix |
|---|---|
| `bin/mainbus` says uv is missing | Install [uv](#uv) |
| `No such environment` | `mainbus repo add` |
| `mainbus check` asks for the tools | `mainbus tools -e <env>` |
| `mainbus up` asks for the collections | `mainbus deps` |

### Restore the environment's keys

Restore **all** of tier 1 of each environment's `.secrets` from the backup, not
only the age key
([Keeping secrets off the cluster](operator-secrets.md)):

- `age.key`;
- `mainbus-ca.crt` and `mainbus-ca.key.age`;
- `rke2-token`;
- `id_ed25519`.

> **Warning:** With only the age key restored, and neither the nodes nor the
> backup store reachable, `mainbus secrets-init` makes new files for the rest. A
> new root CA is a new CA for every client
> ([What the operator keeps](operator-records.md)).

`mainbus secrets-init` refuses a missing age key while `.sops.yaml` names its
recipient ("Restore the key from your backup"), and changes nothing. It refuses
to replace the other files only while the environment's nodes or backup store
answer.

### Restore the operator identities

For Hetzner Cloud, restore `~/.config/mainbus/operator-identities.txt` or
`~/.config/mainbus/identities/<repository>.txt`: the stubs that
`age-plugin-yubikey --identity` writes. Without them every Hetzner command says
`No operator identities at <path>`.

The tokens are in the environment repository, encrypted to those identities, so
there is nothing else to restore. A new environment gets them with
`mainbus hcloud-operator-recipients`, then `mainbus hcloud-token-set`.

### Add the deploy keys

`mainbus secrets-init` makes the Flux deploy keys where `.secrets` has none. The
Git host does not know a new key, so the preflight of `mainbus up` says
`Flux cannot read <url> with its deploy key` and names the public key's file.

Add that file's content to its repository as a deploy key without write access,
in the Git host's web UI (on GitHub: the repository's Settings, Deploy keys). For
a repository on GitHub the message also has the `gh repo deploy-key add` command.

### Type in the secrets

A new environment needs its typed secrets, such as the Mail Relay's login. The
preflight names each one with its command,
`mainbus secret-set -e <env> --file <file>`. An existing environment has them
committed, encrypted.

### SSH settings

Ansible's SSH to the nodes and the backup store reads no `ssh_config` (`-F
/dev/null`), so your `~/.ssh/config` does not affect a run.

## Check a fresh clone {#what-the-test-proves}

`mainbus test` includes the suite `fresh_clone`, which follows this page on a
machine that has nothing but the system tools and uv. Run it after a change to
the code, to see that a new clone still works:

```sh
mainbus test --suite fresh_clone
```

It takes 4 to 6 minutes. It clones the code and an environment repository built
from `examples/` into a temporary directory with a `HOME` of its own, and runs
the steps above, offline, up to the first SSH connection to a node. It changes
nothing in your registry, tools or environments.

**What it runs on.** The suite uses HEAD, plus staged changes and changes to
files Git tracks. It never uses an untracked file, and names each one it left
out: a file you forgot to `git add` fails the suite as it would on a new machine.

**What it covers:**

- the refusal of each missing input, with the message that names it;
- `mainbus deps`, `mainbus tools`, `mainbus repo add`, `mainbus check` and
  `mainbus secrets-init`, for a libvirt and a Hetzner Cloud sample;
- the token ceremony, `mainbus reserve`, `mainbus node-image` and the full
  preflight of `mainbus up`, against a simulated Hetzner API;
- the preflight for libvirt, against a simulated `virsh`.

**What it does not cover:**

- downloads and source packages: the tools, Python packages and collections come
  from this machine's caches. `FRESH_CLONE=online mainbus test --suite
  fresh_clone` downloads everything into empty caches instead;
- real Hetzner Cloud, hardware keys, deploy keys on GitHub, Docker, libvirt and
  KVM, and `prepare-workstation.sh`;
- anything after the first SSH connection to a node.

`FRESH_CLONE_KEEP=yes` keeps the test directory.

## Check your own environment repositories

`mainbus test-fresh-clone-envs` does the same for every repository in this
workstation's registry (`~/.config/mainbus/repos`), offline and next to a fresh
clone of the code:

```sh
mainbus test-fresh-clone-envs
```

For each repository it:

- fails on a file that Git neither tracks nor ignores, because a fresh clone does
  not have it. Commit it or ignore it. The file is named, never opened;
- names ignored files outside `.secrets/`, uncommitted changes, and commits not
  pushed as of the last fetch;
- clones the repository from its HEAD and runs `mainbus check` there with
  throwaway keys. No key of the environment is read.

It stops where `mainbus check` stops: it does not read what only `mainbus up`
reads (`provider.yml`, the typed secrets).
