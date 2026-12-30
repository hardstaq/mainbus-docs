# MainBus documentation

The documentation of [MainBus](https://github.com/hardstaq/mainbus), an
integrated open-source platform on Kubernetes, provisioned and operated as
code. Published at <https://docs.hardstaq.com/mainbus/>.

The pages describe the code at the release tag
[v0.2.1](https://github.com/hardstaq/mainbus/tree/v0.2.1): every link into
the code is an absolute URL at that tag, and the checks below can compare
the pages with a checkout of the code.

## Layout

| Path | What |
|---|---|
| `src/` | The pages, in Markdown; `src/SUMMARY.md` is the table of contents, `src/llms.txt` the agent index, `src/images/` the SVG diagrams |
| `theme/` | The hardstaq/MainBus mdBook stylesheet and favicons |
| `AGENTS.md` | Short guide for AI agents reading or contributing to this repository |
| `book.toml` | The mdBook configuration (site URL `/mainbus/`) |
| `scripts/set_release.py` | Moves the pages to another release: `python3 scripts/set_release.py vX.Y.Z` |
| `scripts/check.py` | The checks: links and anchors, dashes, forbidden patterns, and drift against the code |
| `.github/workflows/checks.yml` | CI: build and checks on every push and pull request |
| `book/` | The built site (gitignored) |

## Build locally

The site is built with [mdBook](https://github.com/rust-lang/mdBook)
**v0.5.4**, pinned here and in CI. Install exactly that version, for
example the release binary:

```sh
curl -fsSLO https://github.com/rust-lang/mdBook/releases/download/v0.5.4/mdbook-v0.5.4-x86_64-unknown-linux-gnu.tar.gz
echo "3f28de05dafca9d0f2eab99c662116b0e37b89b1d96a08f8f430b9eeae958cd7  mdbook-v0.5.4-x86_64-unknown-linux-gnu.tar.gz" | sha256sum -c
tar -xzf mdbook-v0.5.4-x86_64-unknown-linux-gnu.tar.gz mdbook
```

or `cargo install mdbook --version 0.5.4 --locked`. Then:

```sh
mdbook build            # the site in book/; must print no warning
mdbook serve --open     # a local preview that rebuilds on every change
```

The heading anchors matter: the code links to them (every alert's
`runbook_url` is `alerts.html#<alert>`, and messages point at sections),
so a renamed heading breaks a link in the code. The drift check below
finds those.

## Checks

```sh
mdbook build
python3 scripts/check.py                          # the pages alone
CODE_DIR=<checkout of hardstaq/mainbus> python3 scripts/check.py   # and against the code
```

`scripts/check.py` needs Python 3.11 or later and nothing else. It reads
the built site in `book/` and the sources, and fails on:

- an internal link to a page or an anchor that does not exist, and a page
  that is not in `SUMMARY.md`;
- an em or en dash in any tracked text file;
- a home path or a bare issue reference, and the patterns of an optional
  extra file: `CHECK_EXTRA_PATTERNS=<file>`, one `pattern <category>
  <regex>` per line (case-insensitive; a finding prints the category);
- `flux` in prose, where the name is Flux;
- a statement a page must keep (`STATEMENTS` in the script: facts readers
  act on) that is missing or contradicted;
- the restore procedure of `backups.md` out of order, or its snippet not
  making what the procedure waits for.

With `CODE_DIR` set to a checkout of the code it also checks that the
alerts catalog and the runbook sections of `alerts.md` match the alert
rules, that the hostname table of `naming.md` matches
`mainbus_hostnames`, that `cluster-access.md` installs the release's
kubelogin, that the customer manual's examples of "Your data" are the ones
the code's kind test applies, that every `mainbus <command>` the pages show
is a command of the CLI, that every link into the code names a file that
exists, and
that every documentation URL the code prints resolves to a page and an
anchor here. Without `CODE_DIR` these are skipped.

## Publishing

A push to `master` publishes the site to Cloudflare Pages, after the checks
pass (the job `deploy` of `.github/workflows/checks.yml`). It is skipped until
the repository has:

- the variable `CF_PAGES_PROJECT`, the name of the Pages project;
- the secrets `CLOUDFLARE_API_TOKEN` (permission Cloudflare Pages: Edit) and
  `CLOUDFLARE_ACCOUNT_ID`.

The pages are served under `/mainbus/`, and the root redirects there.

## Contributing

Issues and pull requests are welcome. A pull request needs the
[Hardstaq Contributor License Agreement](https://github.com/hardstaq/cla)
signed by its author. You sign it once, on your first pull request: the
cla-assistant check posts a link, and you agree with your GitHub account.
The signature covers every Hardstaq project. You keep the copyright of
your contribution; the agreement is a licence, not a transfer. It lets
Hardstaq also license the documentation under other terms, and your
contribution stays available under CC BY 4.0.

## Licence

The documentation is licensed under the Creative Commons Attribution 4.0
International licence (CC BY 4.0): see [LICENSE](LICENSE). The code of
MainBus is licensed separately, under the AGPL-3.0, in its own repository.
Neither licence grants any right to the names Hardstaq or MainBus or to
their logos.

## 🤖 AI attribution

[AIA Primarily AI, New content, Human-initiated, Reviewed, Claude Opus 5.5/5.6, Claude Sonnet 5.5, Claude Fable 5.2, Gemini 4 Neon v1.0](https://aiattribution.github.io/)

MainBus is written with AI: the code, the tests, the CI pipelines, the
documentation and the issues. Human authors decide what is built, and
review and approve every change.
