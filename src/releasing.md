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

## What a release contains

Each version is a GitHub Release of
[hardstaq/mainbus](https://github.com/hardstaq/mainbus/releases), named after
its tag. A tag with a suffix is marked as a pre-release. The release carries:

- the version's changelog entry as its notes;
- the release file, `releases/vX.Y.Z.yaml`.

Build the `mainbus` CLI from the checkout of that release, with `bin/mainbus
deps` and `bin/mainbus cli-install`
([A new workstation](new-workstation.md)).

## Upgrade an environment

1. Read "Upgrade notes" in the changelog entry of the new version, and of every
   version in between.
2. Try the version on a non-production installation with the
   [release checklist](drills.md#release-checklist).
3. Run `mainbus backup -e <env>`, keep its output and note the time it ended:
   they are the way back ([Backups](backups.md#before-the-cycle)).
4. Move `release` and `code.ref` to the new version in one reviewed commit of
   the environment repository, and push it.
5. Run `mainbus up -e <env>` from a checkout of the new version
   ([Environments](environments.md)).

RKE2 moves one minor version at a time, and the bundled Traefik and the
workstation's `kubectl` move with it
([Upgrade RKE2](maintenance.md#how-an-rke2-upgrade-flows)).

## Verifying a release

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

[CHANGELOG.md](https://github.com/hardstaq/mainbus/blob/v0.2.0/CHANGELOG.md)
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
collections) and `releases/*.yaml` are updated by hand. A version is edited in
the release file alone: `mainbus pins` then writes it to every manifest and
build file that repeats it, and `mainbus pins --check` names the places that
differ. Every update reaches an
installation as part of a release.
