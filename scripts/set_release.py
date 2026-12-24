#!/usr/bin/env python3
"""Move the documentation to a release of MainBus. Standard library only.

    python3 scripts/set_release.py v0.2.1

The release the pages describe is CODE_REF in .github/workflows/checks.yml.
This writes it there, in every link into the code (blob/ and tree/ of
hardstaq/mainbus) and in every other mention of the present release, and
lists the sentences that name it outside a link: read those, since a number
alone may not make them true again (the tables of licences.md cover one
release). scripts/check.py fails while a page links to another release.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/checks.yml"
REF = re.compile(r"^  CODE_REF: (v\d+\.\d+\.\d+)$", re.M)


def present():
    return REF.search(WORKFLOW.read_text())[1]


def main(argv):
    if len(argv) != 1 or not re.fullmatch(r"v\d+\.\d+\.\d+", argv[0]):
        print("usage: set_release.py vX.Y.Z", file=sys.stderr)
        return 2
    old, new = present(), argv[0]
    name = re.compile(rf"(?<![\w.]){re.escape(old)}(?![\w-]|\.\d)")
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "README.md", "AGENTS.md", "src",
                            str(WORKFLOW.relative_to(ROOT))], capture_output=True, text=True, check=True).stdout
    count = 0
    for f in filter(None, files.split("\0")):
        path = ROOT / f
        if path.suffix not in (".md", ".txt", ".yml"):
            continue
        text = path.read_text()
        changed, n = name.subn(new, text)
        count += n
        if n:
            path.write_text(changed)
        for i, line in enumerate(changed.splitlines(), 1):
            if new in re.sub(r"https://\S+", "", line):
                print(f"read {f}:{i}: {line.strip()}")
    print(f"{old} -> {new}: {count} place(s). Next: mdbook build, then scripts/check.py with CODE_DIR.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
