# Releases and versions

This page explains how MainBus versions are numbered, what a release
contains, how to upgrade to one and how to check what you run.

## Versions

The whole platform has one version, in the form of
[SemVer](https://semver.org/). Every tag `vX.Y.Z[-suffix]` has its release
file, `releases/vX.Y.Z.yaml` in the tagged tree, with the pinned versions and
digests of what the platform installs, and a `status`:

| Tag | Status | Use it on stage |
|---|---|---|
| `vX.Y.Z` | `certified` | `lab`, `pre` and `prod` |
| `vX.Y.Z-alpha.N`, `-beta.N` or `-rc.N` | `draft` | `lab` and `pre` |

- **`certified`** means that the version passed the install and restore checks
  of the [release checklist](drills.md#release-checklist). Its release file
  records the result of each check, the upgrade from the previous release
  included.
- **`-alpha.N`** still gains features, **`-beta.N`** is feature-complete, and
  **`-rc.N`** is a candidate for certification.

Stage `prod` runs only the exact tag of a certified release
([Stage prod](environments.md#stage-prod)).

Security fixes are released for the latest minor release line only, in a new
patch release
([SECURITY.md](https://github.com/hardstaq/mainbus/blob/v0.2.2/SECURITY.md)).

## What a release contains

Each version is a GitHub Release of
[hardstaq/mainbus](https://github.com/hardstaq/mainbus/releases), named after
its tag. A tag with a suffix is marked as a pre-release. The release carries:

- the version's changelog entry as its notes;
- the release file, `releases/vX.Y.Z.yaml`;
- from v0.2.2 on, the `mainbus` CLI for Linux x86_64, one static file, with
  its SHA-256 (`.sha256`) and its attestation (`.sigstore.json`).

The downloaded CLI alone is enough for `mainbus kubeconfig --domain`
([Cluster access](cluster-access.md)). To operate an installation, build it
from the checkout of that release, with `bin/mainbus deps` and `bin/mainbus
cli-install` ([A new workstation](new-workstation.md)).

### Check the downloaded CLI

The attestation is GitHub's signed statement that the release workflow of
`hardstaq/mainbus` built this very file at this tag. Check it with the
[GitHub CLI](https://cli.github.com/); with the `.sigstore.json` file beside
the binary, no GitHub account is needed:

```sh
V=v0.2.2
F=mainbus-$V-linux-x86_64
curl -fsSLO --remote-name-all https://github.com/hardstaq/mainbus/releases/download/$V/$F{,.sigstore.json}
gh attestation verify $F --bundle $F.sigstore.json --repo hardstaq/mainbus \
  --signer-workflow hardstaq/mainbus/.github/workflows/release.yml \
  --source-ref refs/tags/$V
install -m 755 $F ~/.local/bin/mainbus
```

Install it only if the check exits 0. The SHA-256 alone finds a damaged
download, not a file somebody replaced together with it.

The attestation says where the file was built, not that its source is right:
that is what the signature on the tag is for. To rely on neither GitHub nor
the download, build the tag yourself and compare. It needs docker, and the
same commit gives the same file:

```sh
git clone --branch $V https://github.com/hardstaq/mainbus && cd mainbus
scripts/cli-release.sh /tmp/mainbus-cli
sha256sum /tmp/mainbus-cli/mainbus
```

## Upgrade an environment

1. Read "Upgrade notes" in the changelog entry of the new version, and of every
   version in between.
2. Try the version on a non-production installation with the
   [release checklist](drills.md#release-checklist).
3. Check out the new version on the workstation, then run `bin/mainbus deps`,
   with the `--extras` you use, and `bin/mainbus cli-install`. The `mainbus`
   command in `~/.local/bin` is not rebuilt when the checkout moves.
4. Run `mainbus backup -e <env>` from that checkout, and keep its output with
   the time it ended: they are the way back
   ([Backups](backups.md#before-the-cycle)).
5. Move `release` and `code.ref` to the new version in one reviewed commit of
   the environment repository, and push it.
6. Run `mainbus up -e <env>` from the checkout of the new version
   ([Environments](environments.md)), then `mainbus smoke -e <env>`.
7. If the release has a new Longhorn, wait until every volume is on the new
   engine
   ([Longhorn](https://github.com/hardstaq/mainbus/blob/v0.2.2/platform/longhorn/README.md),
   "The upgrade, step by step").
8. If the release has a new RKE2, run `mainbus maintain -e <env>`: `mainbus up`
   does not upgrade an installed RKE2.

RKE2 moves one minor version at a time, and the bundled Traefik and the
workstation's `kubectl` move with it
([Upgrade RKE2](maintenance.md#how-an-rke2-upgrade-flows)).

## Go back to the previous release

MainBus has no downgrade in place. The upgrade migrates the databases and the
storage, and the older versions cannot read the result. The way back is a new
installation of the previous release, restored to the moment before the
upgrade. Users, repositories, packages and customer volumes written after that
moment are lost, so decide early.

You need the output of the `mainbus backup` you ran before the upgrade. It
names the platform database's server (`platform-<id>`) and lists the volume
backups.

> **Warning:** Never run the previous release's `mainbus up` on the upgraded
> cluster. From v0.2.2 on, the preflight refuses a release older than the one
> the cluster runs. The checkouts of v0.2.0 and v0.2.1 do not check it.

1. Take `T`, the time that backup ended, from its output. Any later time must
   still be before the `mainbus up` of the new version.
2. Run `mainbus down -e <env>` from the checkout of the new version. The
   backup store stays.
3. Move `release` and `code.ref` back to the previous version in one commit of
   the environment repository, and push it.
4. Run `mainbus up -e <env>` from a checkout of the previous version.
5. Restore the state of `T`, from the same checkout:

   ```sh
   mainbus restore -e <env> --from platform-<id> --target-time <T>
   ```

   Then run the commands it prints for the operator's VPN peer. Without
   `--target-time` it refuses, because the newest state is the new version's
   ([The release of the backup](backups.md#the-release-of-the-backup)).

   The `mainbus restore` of v0.2.0 and v0.2.1 has no `--target-time`: to go
   back to one of them, follow [Restore by hand](backups.md#restore-by-hand)
   with `T` set.
6. Restore the customer databases to `T` as well
   ([After a rebuild: the order](backups.md#after-a-rebuild-the-order)).
7. Run `mainbus smoke -e <env>`, then check a sign-in, a repository and a
   customer application.

### Rehearse the way back

Do this on a non-production installation before you upgrade production:

1. Push a commit to a test repository and write a file to a customer volume.
2. Run `mainbus backup -e <env>`, and upgrade the installation.
3. Push a second commit and change the file.
4. Go back with the steps above.
5. Check that the first commit and the first version of the file are there,
   that the second ones are not, and that a user who existed before can sign
   in.

## Verifying a release

`mainbus --version` says which release the checkout is. At a release tag it
prints that tag. Elsewhere it says that the checkout is not a release and names
the commit. It also says when tracked files were changed. Give its output when
you report a problem.

Every upstream version is pinned in the release file: images by digest; the
installers, the OS image, the Flux Operator manifest and the workstation tools
by checksum. `mainbus up` checks the checksums before it uses them
([How up works](local-environment.md#how-up-works)). So you can check that what
runs matches a release file.

Release tags are signed with an SSH key held on a hardware token, and GitHub
shows them as **Verified**. MainBus's own image and the other release artefacts
carry no signature of their own: take releases only from
[hardstaq/mainbus](https://github.com/hardstaq/mainbus/releases), and check out
the tag.

## The changelog

[CHANGELOG.md](https://github.com/hardstaq/mainbus/blob/v0.2.2/CHANGELOG.md)
records what each version adds, changes and fixes. Every tag has its own entry,
pre-releases included. An entry uses the sections of Keep a Changelog (Added,
Changed, Deprecated, Removed, Fixed, Security), then "Upgrade notes" for what
an operator must do before or during the upgrade.

A contribution that changes behaviour adds its item under `## [Unreleased]`,
which becomes the version's heading, `## [<tag>] - YYYY-MM-DD`, at the release:

- Write one sentence per item, for an operator: what changed and why it
  matters.
- A **Fixed** item names the symptom (what failed and where), not only the
  cause.
- Write in English, without em or en dashes.

## Dependency updates

Version bumps are reviewed once a month, one group per ecosystem:

- the GitHub Actions (SHA pins);
- the Python toolchain (`pyproject.toml`, `uv.lock`);
- the Dockerfile's base images (digests). The rust tag follows the release
  file's Rust.

Flux, the Helm charts, the vendored manifests, `requirements.yml` (Ansible
collections, each at a commit of its Git repository) and `releases/*.yaml` are
updated by hand. A version is edited in
the release file alone: `mainbus pins` then writes it to every manifest and
build file that repeats it, and `mainbus pins --check` names the places that
differ. Every update reaches an
installation as part of a release.
