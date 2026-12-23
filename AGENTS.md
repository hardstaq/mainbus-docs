# Guide for AI agents working with MainBus docs

If you are an agent reading MainBus documentation to help a user operate or
use MainBus, start with [src/llms.txt](src/llms.txt) (published at
`https://docs.hardstaq.com/mainbus/llms.txt`): it lists every page with a
one-line summary, task lookup and key operational invariants.

If you are editing this repository (`hardstaq/mainbus-docs`), follow the
rules below before opening a pull request.

## Build and checks

Install mdBook **v0.5.4** (pinned in `README.md` and
`.github/workflows/checks.yml`), then run:

```sh
mdbook build
python3 scripts/check.py
CODE_DIR=<checkout of hardstaq/mainbus> python3 scripts/check.py
```

`mdbook build` must emit zero warnings (`WARN` fails CI). `scripts/check.py`
needs only Python 3.11+ and checks both the pages and drift against the code.

## Hard rules enforced by CI

- **No em dashes or en dashes** in any tracked text file (Markdown, CSS,
  SVGs, TOML, scripts). Use commas, colons or parentheses.
- **Capitalise `Flux`** in prose (`flux` only inside code spans/blocks).
- **No internal references:** no bare issue references or local home paths
  (use placeholders).
- **Keep heading anchors stable:** the code repository links to over 200
  specific `https://docs.hardstaq.com/mainbus/<page>.html#<anchor>` URLs
  (including every alert runbook). Renaming a page or heading breaks
  `check_docs_urls`.
- **Keep `src/SUMMARY.md` and `src/llms.txt` in sync:** every page in
  `src/*.md` must appear in both; `scripts/check.py` enforces this.
- **Keep `STATEMENTS` intact:** `scripts/check.py` guards specific
  sentences across `naming.md`, `cluster-access.md`,
  `alerts.md`, `customer-manual.md`, `verify-installation.md` and
  `environments.md`.

## Styling and diagrams

- Theme assets live in `theme/` (`hardstaq.css`, `favicon.svg`,
  `favicon.png`) and `src/assets/` (MainBus lockups and self-hosted fonts).
  Keep dark (carbon `#0F0F0F`, orange `#F58819`) and light (paper `#F5F3EF`,
  rust `#A3540A` for text/links) contrast compliant.
- Diagrams live in `src/images/` as paired `*-dark.svg` and `*-light.svg`
  files embedded inside `<figure class="mb-diagram">` so they follow the
  active mdBook theme automatically. Always provide descriptive `alt` text.
