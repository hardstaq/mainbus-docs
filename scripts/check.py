#!/usr/bin/env python3
"""The checks of the MainBus documentation. Standard library only.

Run after `mdbook build` (it reads the built site in book/ for the links
and anchors, exactly as mdBook made them):

    python3 scripts/check.py
    CODE_DIR=<checkout of hardstaq/mainbus> python3 scripts/check.py
    CHECK_EXTRA_PATTERNS=<file> python3 scripts/check.py

Always:
  - every internal link of a page reaches a built page, and its anchor an
    id on that page; every page of src/ is in SUMMARY.md;
  - no em or en dash in any tracked text file;
  - no forbidden word (FORBIDDEN below, and the patterns of the file
    CHECK_EXTRA_PATTERNS names, when it is set);
  - every link into the code is at the release the pages describe (CODE_REF
    of .github/workflows/checks.yml);
  - Flux is capitalised in prose (flux only in code format);
  - the statements a page must keep (STATEMENTS below): facts readers act
    on, with their exact wording;
  - the restore procedure of backups.md: its snippet runs and makes what
    the procedure waits for, and its steps come in their order.

With CODE_DIR, against the code (skipped when it is unset):
  - the alerts catalog and runbook sections of alerts.md against the alert
    rules of platform/**/rules.yaml (and the event alerts of authentik's
    blueprint);
  - the hostname table of naming.md against mainbus_hostnames;
  - the kubelogin of the newest release file in cluster-access.md;
  - the customer manual's examples of "Your data" against the examples
    the code's kind test applies (tests/customer_layer/policy_live.py);
  - every `mainbus <command>` the pages show in code is a command of the
    CLI (cli/src/commands.rs and the frame's verbs);
  - every link into the code names a path that exists in CODE_DIR;
  - every docs URL the code prints (https://docs.hardstaq.com/mainbus/...)
    reaches a page and an anchor of the built site.

Exit 0 when everything passed, 1 otherwise.
"""

import html.parser
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
BOOK = ROOT / "book"
DOCS_URL = "https://docs.hardstaq.com/mainbus/"
CODE_URL = re.compile(r"https://github\.com/hardstaq/mainbus/(?:blob|tree)/v[0-9][^/\s)]*/([^\s)#>\"']+)")

# Generic rules for the public pages. Case-insensitive regular expressions.
# More can be given in a file named by CHECK_EXTRA_PATTERNS (see
# extra_patterns below); this list stays generic on purpose.
FORBIDDEN = {
    r"/home/[a-z_]|/Users/[A-Za-z_]": "a home path; write a placeholder",
    r"\bhardstaq/mainbus#\d+": "a bare issue reference; link the issue's URL",
}
DASHES = re.compile("[\\u2013\\u2014]")

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    print(("ok   " if cond else "FAIL ") + msg)
    return cond


def tracked_files():
    """Every tracked text file, or every file but book/ and .git/ outside Git."""
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others",
                        "--exclude-standard"], capture_output=True, text=True)
    if r.returncode == 0:
        names = [n for n in r.stdout.split("\0") if n]
    else:
        names = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
                 if p.is_file() and not {".git", "book"} & set(p.relative_to(ROOT).parts)]
    out = []
    for n in sorted(names):
        p = ROOT / n
        try:
            out.append((n, p.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            pass
    return out


# ---------------------------------------------------------------------------
# The built site: pages, their ids and their links.

class Page(html.parser.HTMLParser):
    """The ids of a built page, and the links of its content (<main>)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.depth = set(), [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "main":
            self.depth += 1
        elif self.depth and tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "main" and self.depth:
            self.depth -= 1


def summary_pages():
    text = (SRC / "SUMMARY.md").read_text()
    return re.findall(r"\]\(([^)#\s]+\.md)\)", text)


def built_pages():
    pages = {}
    for md in summary_pages():
        built = BOOK / (md[:-3] + ".html")
        if built.is_file():
            p = Page()
            p.feed(built.read_text(encoding="utf-8"))
            pages[md[:-3] + ".html"] = p
    return pages


def check_links(pages):
    print("\n# Pages and links")
    in_summary = set(summary_pages())
    sources = {p.name for p in SRC.glob("*.md")} - {"SUMMARY.md"}
    check(sources == in_summary,
          f"every page of src/ is in SUMMARY.md and every entry has a page "
          f"{sorted(sources ^ in_summary) or ''}")
    missing = [md for md in in_summary if md[:-3] + ".html" not in pages]
    check(not missing, f"every page is built ({missing or 'mdbook build first'})")
    broken = []
    for name, page in sorted(pages.items()):
        for href in page.links:
            u = urlsplit(href)
            if u.scheme or href.startswith("//"):
                continue
            target = name if not u.path else os.path.normpath(
                os.path.join(os.path.dirname(name), unquote(u.path)))
            if target.endswith(".md"):
                broken.append(f"{name}: {href} (a .md link mdBook did not rewrite)")
                continue
            if target not in pages:
                if not (BOOK / target).is_file():
                    broken.append(f"{name}: {href} (no such page)")
                continue
            if u.fragment and unquote(u.fragment) not in pages[target].ids:
                broken.append(f"{name}: {href} (no such anchor)")
    for b in broken:
        print("     " + b)
    check(not broken, f"every internal link and anchor resolves ({len(broken)} broken)")
    llms = SRC / "llms.txt"
    if check(llms.is_file(), "src/llms.txt exists for AI agents"):
        llms_text = llms.read_text(encoding="utf-8")
        listed = {f"{m}.md" for m in re.findall(re.escape(DOCS_URL) + r"([a-z0-9-]+)\.html", llms_text)}
        listed -= {"print.md"}
        check(listed == in_summary,
              f"src/llms.txt lists every page of SUMMARY.md "
              f"(missing {sorted(in_summary - listed)}, extra {sorted(listed - in_summary)})")


# ---------------------------------------------------------------------------
# Text rules over every tracked file.

def check_text(files):
    print("\n# Text")
    dashes = [f"{n}:{t[:m.start()].count(chr(10)) + 1}" for n, t in files for m in DASHES.finditer(t)]
    check(not dashes, f"no em or en dash in a tracked file {dashes or ''}")
    me = "scripts/check.py"
    rules = [(re.compile(p, re.I), f"{why} ({p})") for p, why in FORBIDDEN.items()]
    rules += extra_patterns()
    for rx, why in rules:
        hits = [f"{n}:{t[:m.start()].count(chr(10)) + 1}: {m.group(0)!r}"
                for n, t in files if n != me for m in rx.finditer(t)]
        check(not hits, f"no {why} {hits[:10] or ''}")
    flux = [f"{n}:{i}" for n, t in files if n.startswith("src/") and n.endswith(".md")
            for i, ln in enumerate(md_prose(t).split("\n"), 1)
            for _ in re.finditer(r"(?<![\w/.$:{\-])flux(?![\w/}\-]|\.\w)", ln)]
    check(not flux, f"'Flux' is capitalised in the prose of a page; flux only in code format {flux or ''}")


def md_prose(text):
    """The prose of a Markdown text, same length and lines, code and links blanked."""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # noqa: E731
    text = re.sub(r"^[ \t]*(```|~~~)[^\n]*\n.*?^[ \t]*\1[^\n]*$", blank, text, flags=re.M | re.S)
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    text = re.sub(r"(`+)(?:(?!\1).)+?\1", blank, text, flags=re.S)
    text = re.sub(r"\]\([^)\s]*\)|<https?://[^>\s]*>|https?://[^\s)>\]|]+", blank, text)
    return text


# ---------------------------------------------------------------------------
# Statements the pages keep: facts readers act on. Each is (page, after,
# length, must, must not, what): the text of the page with its whitespace
# collapsed, from the first `after` (the whole page when it is None) for `length`
# characters (to the end when None), must hold every phrase of `must` and
# none of `must not` (a phrase starting with "re:" is a regular expression).
# Bold marks are not read: the phrases may be bold or not.

STATEMENTS = [
    ("naming.md", "## Reserved", None, ["`int`"], [],
     "naming.md reserves int.<domain>, the customers' VPN-only subzone"),
    ("naming.md", "## Hostnames", 3000, [], ["| `int.<domain>` |"],
     "naming.md: no platform hostname is int.<domain>"),
    ("naming.md", None, None, ["re:\\| Identity \\| [^|]* \\| authentik \\|"], [],
     "naming.md calls the tile that links to authentik Identity, as the MainBus UI does"),
    ("cluster-access.md", None, None, ["operator only"], [],
     "cluster-access.md says mainbus-viewers is for the operator only"),
    ("alerts.md", "## authentik's invariant alerts", 6000,
     ["mainbus-vpn-users", "add_user", "customer-admin", "any group, whatever its name", "customer-admins"], [],
     "alerts.md, how the invariant rule works: which member changes of mainbus-vpn-users by a customer admin do "
     "not fire, and that any group a non-operator creates or changes does"),
    ("alerts.md", "### MainBusAuthentikInvariantChanged", 6000,
     ["mainbus-vpn-users", "add_user", "customer-admin", "re:any other name|[Aa]ny group"], [],
     "alerts.md, the invariant alert's runbook: the same exception, and any other group fires"),
    ("alerts.md", None, None,
     ["added and removed again", "shorter than the worker's latency", "up to 20 s under load",
      "first customer onboarding"],
     ["re:about half a second|about 2 seconds|(inside|within) the worker's 1 to 3 seconds",
      "not left silent", "within moments"],
     "alerts.md names the accepted gap (a membership added and removed again inside the worker's latency, "
     "up to 20 s under load) and what to watch at the first customer onboarding"),
    ("alerts.md", "A member change of `mainbus-vpn-users` by a customer admin", 1200, ["remove", "leavers"], [],
     "alerts.md: a removal from mainbus-vpn-users raises no alert, and the leavers' check is what remains"),
    ("customer-manual.md", None, None,
     ["they cannot create a group", "ask the operator"], [],
     "the customer manual: who creates a group (the operator, on a ticket)"),
    ("customer-manual.md", "## Getting help", 6000,
     ["Account is suspended", "restricted"],
     ["arrives at the repository", "sign in prohibited"],
     "the customer manual's Getting help: a "
     "deactivated account sees 'Account is suspended' (a changed visibility or a restricted account gets 404)"),
    ("customer-manual.md", "**Who adds people.**", 2500, ["gives that person nothing", "alert"],
     [], "the customer manual: what putting a person in an operator group does (nothing, and an alert)"),
    ("customer-manual.md", None, None, [], ["cannot add anybody to the operator's groups"],
     "the customer manual does not say a customer admin cannot put anybody in an operator group"),
    ("customer-manual.md", "**Developers read the Secrets", 2200, ["system:serviceaccounts:c-", "another namespace"],
     [], "the customer manual warns that a ServiceAccount group of another namespace gets edit where it is bound"),
    ("customer-manual.md", "### The VPN on a Linux computer", 2400,
     ["`resolv.conf mode: stub`", "Both ways below need it", "nmcli connection down <name> # imported"], [],
     "the customer manual, the VPN on Linux: NetworkManager and wg-quick both need systemd-resolved, and the recovery "
     "covers both"),
    ("customer-manual.md", "### The VPN on a Linux computer", 2400,
     ["at most 15 characters", "sudo wg-quick up ./<name>.conf", "sudo wg-quick down ./<name>.conf"],
     ["re:wg-quick down [^.]"],
     "the customer manual, the VPN on Linux: the file name's limit, and wg-quick gets a path, not a bare name"),
    ("verify-installation.md", None, None,
     ["**The customer's groups.** These checks need no account",
      "Watch Alertmanager during the first onboarding of a customer's"], [],
     "verify-installation.md: how to check the customer's groups, and to watch the invariant alert during the first "
     "onboarding"),
    ("environments.md", None, None, ["every name in `operator.usernames` must exist"], [],
     "environments.md: every name in operator.usernames must exist in authentik before the first customer admin "
     "is appointed"),
    ("environments.md", "`MAINBUS_CODE_REF=<ref>`", 2400, ["mainbus-environment", "suspend"], [],
     "environments.md: patching mainbus-environment for a branch un-suspends the Kustomizations"),
]


def flat(text):
    """A text with its whitespace collapsed and no bold marks."""
    return " ".join(text.replace("**", "").split())


def check_statements():
    print("\n# Statements")
    for page, after, length, must, must_not, what in STATEMENTS:
        text = flat((SRC / page).read_text())
        if after is not None:
            at = text.find(flat(after))
            text = text[at:] if at >= 0 else ""
        text = text[:length] if length else text

        def has(p):
            return re.search(p[3:], text) is not None if p.startswith("re:") else flat(p) in text
        missing = [p for p in must if not has(p)] + ([after] if after is not None and not text else [])
        found = [p for p in must_not if has(p)]
        check(not missing and not found, f"{what} (missing {missing}, refused {found})" if missing or found else what)


def check_restore():
    """backups.md's restore procedure, as the operator types it."""
    print("\n# The restore procedure")
    text = (SRC / "backups.md").read_text()
    restore = text.split("## Restore", 1)[1].split("\n## ", 1)[0] if "## Restore" in text else ""
    cmds = restore.replace("\\\n", " ").splitlines()
    volumes = [c for c in cmds if "backup-restore.py volume" in c]
    check(len(volumes) >= 2 and all(
        c.rstrip().endswith("| kubectl apply --server-side --field-manager=mainbus-restore -f -") for c in volumes),
          "a restored claim is applied server side under its own manager, so Flux does not take over volumeName")
    waits = [c for c in cmds if "kubectl -n longhorn-system wait volumes.longhorn.io/" in c]
    names = sorted({c.split("volumes.longhorn.io/")[1].split()[0] for c in waits})
    check(names == ["mainbus-forgejo-forgejo-data-restored", "mainbus-vaultwarden-vaultwarden-b3d2dd61"] and all(
        any(n in c and "{.status.restoreInitiated}'=true" in c for c in waits)
        and any(n in c and "{.status.restoreRequired}'=false" in c for c in waits)
        and [i for i, c in enumerate(waits) if n in c and "restoreInitiated" in c][0]
        < [i for i, c in enumerate(waits) if n in c and "restoreRequired" in c][0] for n in names),
          "each volume restore waits for Longhorn to start it before waiting for it to finish")
    check(any("scale deployment forgejo --replicas=1" in c for c in cmds),
          "Forgejo is scaled back up: its HelmRelease has no drift detection, so resuming it does not")
    # Before the cycle: the snippet that backs up every volume of the group,
    # run on two volumes as kubectl prints them. Each Backup names its
    # snapshot and carries the claim as KubernetesStatus (what the restore
    # reads after the cluster is gone); each Snapshot carries the label the
    # wait selects.
    before = text.split("### Before the cycle", 1)[-1].split("**0. Check.**", 1)[0]
    snippet = before.split("python3 -c '", 1)[-1].split("' > before.jsonl", 1)[0]
    vols = {"items": [{"metadata": {"name": f"pvc-{i}"}, "status": {"kubernetesStatus": {
        "namespace": ns, "pvcName": "data", "pvName": f"pvc-{i}"}}} for i, ns in ((1, "c-acme"), (2, "mainbus-forgejo"))]}
    r = subprocess.run([sys.executable, "-I", "-c", snippet], input=json.dumps(vols), capture_output=True, text=True)
    objs = [json.loads(line) for line in r.stdout.splitlines() if line.strip()] if r.returncode == 0 else []
    snaps = [o for o in objs if o.get("kind") == "Snapshot"]
    bks = [o for o in objs if o.get("kind") == "Backup"]
    selector = re.search(r"wait snapshots\.longhorn\.io -l (\S+)=(\S+)", before)
    if not check(r.returncode == 0 and len(snaps) == 2 and len(bks) == 2,
                 f"the snippet prints a Snapshot and a Backup per volume {r.stderr.strip()}"):
        return
    check(all(b["spec"]["snapshotName"] == s["metadata"]["name"]
              and b["metadata"]["labels"]["backup-volume"] == s["spec"]["volume"] for s, b in zip(snaps, bks)),
          "each Backup is of its volume's snapshot, labelled with the volume")
    check(all(json.loads(b["spec"]["labels"]["KubernetesStatus"])["pvcName"] == "data" for b in bks),
          "each Backup carries the claim as KubernetesStatus")
    check(selector is not None and all(s["metadata"].get("labels", {}).get(selector[1]) == selector[2] for s in snaps),
          "the wait selects exactly the snapshots the snippet makes")
    step1 = restore.split("**1. The platform database.**", 1)[-1].split("**2.", 1)[0]
    purge = step1.find('gw purge "gateway:db/platform-$NEW"')
    check(purge >= 0 and step1.find("rollout restart deployment backup-gateway") > purge,
          "after the purge the gateway restarts, so no replica lists the purged archive from its cache")
    vpn = [step1.find(s) for s in ("rollout restart deployment wg-portal", "--field wg_conf", "mainbus up -e $ENV",
                                   "mainbus vpn-import -e $ENV")]
    check(-1 not in vpn and vpn == sorted(vpn),
          "the operator's VPN after the restore: wg-portal restarted, the client file moved aside, mainbus up, "
          "the import")
    step4 = restore.split("**4. Customer volumes**", 1)[-1].split("**5.", 1)[0]
    check("grep '^c-'" in step4 and "restoreInitiated" in step4 and "restoreRequired" in step4,
          "every customer claim is restored, each waited for to start and then to finish")


def extra_patterns():
    """The patterns of the file CHECK_EXTRA_PATTERNS names, if it is set.

    One `pattern <category> <regex>` per line, fields separated by
    whitespace, the regex being the rest of the line (case-insensitive);
    blank lines, `#` comments and other line kinds are ignored. A finding
    prints the category only, never the regex.
    """
    name = os.environ.get("CHECK_EXTRA_PATTERNS", "").strip()
    if not name:
        return []
    path = Path(name).expanduser()
    if not check(path.is_file(), "CHECK_EXTRA_PATTERNS names a readable file"):
        return []
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        parts = line.split(None, 2)
        if len(parts) < 3 or parts[0] != "pattern":
            continue
        try:
            out.append((re.compile(parts[2], re.I), f"{parts[1]} (extra pattern, line {n})"))
        except re.error as e:
            check(False, f"extra pattern, line {n}, compiles: {e}")
    print(f"     {len(out)} extra patterns")
    return out


# ---------------------------------------------------------------------------
# Drift against the code (CODE_DIR).

def alert_rule_names(code):
    names = []
    for rules in sorted((code / "platform").rglob("rules.yaml")):
        names += re.findall(r"^\s*-?\s*alert:\s*['\"]?([A-Za-z0-9_]+)", rules.read_text(), re.M)
    return names


def event_alert_names(code):
    bp = code / "platform/authentik/blueprints/authentik-alerts.yaml"
    return set(re.findall(r"\b(MainBus[A-Za-z0-9]+)\b", bp.read_text())) if bp.is_file() else set()


def check_alerts(code):
    doc = (SRC / "alerts.md").read_text()
    rules = alert_rule_names(code)
    events = event_alert_names(code) - set(rules)
    check(bool(rules), f"alert rules found under {code}/platform ({len(rules)})")
    own = {n for n in rules if n.startswith("MainBus")} | events
    catalog = dict(re.findall(r"^\| \[`(MainBus\w+)`\]\(#([\w-]+)\) \|", doc, re.M))
    sections = set(re.findall(r"^### (MainBus\w+)\s*$", doc, re.M))
    check(set(catalog) == own,
          f"alerts.md's catalog lists exactly the code's MainBus alerts "
          f"(missing {sorted(own - set(catalog))}, extra {sorted(set(catalog) - own)})")
    check(all(a == n.lower() for n, a in catalog.items()),
          "every catalog row links its own section")
    check(sections == own,
          f"alerts.md has one runbook section per alert "
          f"(missing {sorted(own - sections)}, extra {sorted(sections - own)})")


def check_hostnames(code):
    allyml = code / "ansible/inventory/group_vars/all.yml"
    text = allyml.read_text() if allyml.is_file() else ""
    block = re.search(r"^mainbus_hostnames:\n((?:[ \t]+\S.*\n)+)", text, re.M)
    code_hosts = dict(re.findall(r"^\s+([a-z_]+):\s*([a-z0-9.-]+)\s*$", block.group(1), re.M)) if block else {}
    naming = (SRC / "naming.md").read_text()
    section = naming.split("## Hostnames", 1)[1].split("\n## ", 1)[0] if "## Hostnames" in naming else ""
    doc_hosts = {k: n for n, k in re.findall(
        r"^\| `([a-z0-9.-]+)\.<domain>` \|[^\n]*\| `([a-z_]+)` \|$", section, re.M)}
    check(bool(code_hosts) and code_hosts == doc_hosts,
          f"naming.md's hostname table is mainbus_hostnames ({code_hosts} vs {doc_hosts})")


def newest_release(code):
    def key(p):
        m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", p.stem)
        if not m:
            return None
        pre = {"alpha": 0, "beta": 1, "rc": 2, None: 3}[m.group(4)]
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre, int(m.group(5) or 0))
    files = [(key(p), p) for p in (code / "releases").glob("v*.yaml") if key(p)]
    return max(files)[1] if files else None


def check_kubelogin(code):
    rel = newest_release(code)
    if not check(rel is not None, f"a release file in {code}/releases"):
        return
    block = re.search(r"^  kubelogin:\n((?:    .*\n|\s*\n)+)", rel.read_text(), re.M)
    fields = dict(re.findall(r"^    (version|sha256):\s*(\S+)", block.group(1), re.M)) if block else {}
    doc = (SRC / "cluster-access.md").read_text()
    check(len(fields) == 2 and all(v in doc for v in fields.values()),
          f"cluster-access.md installs the kubelogin of {rel.name} ({fields or 'none found'})")


def check_customer_examples(code):
    """The manual's "Your data" shows the examples E1 to E7 exactly as the
    code's kind test applies them (EXAMPLES of policy_live.py), document for
    document; a fenced YAML block that is no Kubernetes object (a Flux
    fragment) is not one of them."""
    live = code / "tests/customer_layer/policy_live.py"
    src = live.read_text() if live.is_file() else ""
    m = re.search(r'^EXAMPLES = """\n(.*?)"""', src, re.M | re.S)
    examples = sorted(d.strip() for d in m.group(1).split("\n---\n") if d.strip()) if m else []
    manual = (SRC / "customer-manual.md").read_text()
    data = manual.split("\n## Your data", 1)[-1].split("\n## ", 1)[0]
    shown = sorted(d.strip() for b in re.findall(r"```yaml\n(.*?)```", data, re.S) for d in b.split("\n---\n")
                   if re.search(r"^kind: ", d, re.M))
    check(len(examples) == 7 and shown == examples,
          f"customer-manual.md's \"Your data\" shows E1 to E7 exactly as {live.relative_to(code)} applies them "
          f"({len(shown)} shown, {len(examples)} in the code; differing: "
          f"{[d.splitlines()[1:3] for d in set(shown) ^ set(examples)] or 'none'})")


# Words after `mainbus` in code format that are not commands of the CLI.
PROPOSED = {"export", "secrets-backup", "version-matrix"}


def check_commands(code, files):
    """Every `mainbus <command>` a page shows in code (a code span or a
    fenced block) is a command of the CLI: cli/src/commands.rs (cli, frame,
    step and verb entries, and those written out with name:), `mainbus run`, or one PROPOSED. The flags are
    not checked here."""
    rs = code / "cli/src/commands.rs"
    known = {a or b for a, b in re.findall(r'\b(?:cli|frame|step|verb)\(\s*"([a-z0-9-]+)"|\bname:\s*"([a-z0-9-]+)"',
                                           rs.read_text() if rs.is_file() else "")}
    if not check(len(known) > 20, f"the CLI's commands are read from {rs.relative_to(code)} ({len(known)})"):
        return
    wrong, seen = set(), 0
    for n, t in files:
        if not (n.startswith("src/") and n.endswith(".md")):
            continue
        pieces = re.findall(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", t, re.M | re.S)
        prose = re.sub(r"^[ \t]*```[^\n]*\n.*?^[ \t]*```", "", t, flags=re.M | re.S)
        pieces += re.findall(r"`([^`]+)`", prose.replace("\n", " "))
        for piece in pieces:
            words = piece.split()
            for i, w in enumerate(words[:-1]):
                if w.lstrip("(\"'$") not in ("mainbus", "bin/mainbus"):
                    continue
                if i > 0 and words[i - 1].endswith(":"):
                    continue  # a value in YAML (runs-on: mainbus), not a command
                cmd = words[i + 1].rstrip(",.;):\"'").removesuffix("'s")
                if not cmd or not cmd[0].islower() or "=" in cmd or not re.fullmatch(r"[a-z0-9-]+", cmd):
                    continue
                if w.lstrip("(\"'$") == "bin/mainbus" and i + 2 < len(words) and not words[i + 2].startswith("-"):
                    continue
                seen += 1
                if cmd not in known and cmd != "run" and cmd not in PROPOSED:
                    wrong.add(f"{n}: mainbus {cmd}")
    check(seen > 100 and not wrong,
          f"every `mainbus <command>` the pages show is a command of the CLI ({seen} shown) {sorted(wrong) or ''}")


def check_release(files):
    """The pages describe one release: CODE_REF of the workflow, or what
    llms.txt says in a copy without it (the code's own tests make one)."""
    workflow = ROOT / ".github/workflows/checks.yml"
    if workflow.is_file():
        ref = re.search(r"^  CODE_REF: (\S+)$", workflow.read_text(), re.M)[1]
    else:
        ref = re.search(r"describe MainBus release `(v[^`]+)`", (SRC / "llms.txt").read_text())[1]
    other = sorted({f"{n}: {m.group(1)}" for n, t in files if n.endswith((".md", ".txt"))
                    for m in re.finditer(r"github\.com/hardstaq/mainbus/(?:blob|tree)/([^/\s)#>\"'`]+)", t)
                    if m.group(1) != ref})
    check(not other, f"every link into the code is at {ref} (scripts/set_release.py moves them) {other or ''}")


def check_code_links(code, files):
    paths = sorted({m.group(1).rstrip("/") for n, t in files if n.startswith("src/")
                    for m in CODE_URL.finditer(t)})
    missing = [p for p in paths if not (code / unquote(p)).exists()]
    check(not missing, f"every link into the code names a path of CODE_DIR ({len(paths)} paths) {missing or ''}")


def code_files(code):
    """The files of the code checkout: what git tracks or would add, so
    ignored state (other worktrees under .claude/, build output) is not
    read; every file but the usual build directories without git."""
    try:
        out = subprocess.run(["git", "-C", str(code), "ls-files", "-z", "-co", "--exclude-standard"],
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", "target", "node_modules", ".venv", ".collections"}
        return [p for p in code.rglob("*") if p.is_file() and not skip & set(p.relative_to(code).parts)]
    return [p for p in (code / n for n in out.decode().split("\0") if n) if p.is_file()]


def check_docs_urls(code, pages):
    rx = re.compile(re.escape(DOCS_URL) + r"([a-z0-9-]+\.html)(?:#([A-Za-z0-9_-]+))?")
    used, bad = set(), []
    for p in code_files(code):
        try:
            t = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for m in rx.finditer(t):
            used.add((m.group(1), m.group(2) or ""))
    for page, anchor in sorted(used):
        if page not in pages:
            bad.append(f"{page} (no such page)")
        elif anchor and anchor not in pages[page].ids:
            bad.append(f"{page}#{anchor} (no such anchor)")
    check(bool(used), f"the code names docs URLs ({len(used)} distinct)")
    check(not bad, f"every docs URL in the code resolves here {bad or ''}")


def check_drift(pages, files):
    code_dir = os.environ.get("CODE_DIR", "").strip()
    print("\n# Drift against the code")
    if not code_dir:
        print("skip CODE_DIR is not set: the checks against the code do not run")
        return
    code = Path(code_dir).expanduser()
    if not check(code.is_dir() and (code / "platform").is_dir(), f"CODE_DIR {code} is a checkout of the code"):
        return
    check_alerts(code)
    check_hostnames(code)
    check_kubelogin(code)
    check_customer_examples(code)
    check_commands(code, files)
    check_code_links(code, files)
    check_docs_urls(code, pages)


def main():
    if not (BOOK / "index.html").is_file():
        print("FAIL no built site in book/: run `mdbook build` first")
        return 1
    files = tracked_files()
    pages = built_pages()
    check_links(pages)
    check_text(files)
    check_release(files)
    check_statements()
    check_restore()
    check_drift(pages, files)
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
