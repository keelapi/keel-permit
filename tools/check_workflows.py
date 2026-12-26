#!/usr/bin/env python3
"""Workflow files: every action is pinned to a full commit, no expression is
pasted into a shell script, and the default token permissions are set.

A tag such as ``v4`` can be moved to other code. An expression inside ``run:``
becomes part of the script; pass the value through ``env:`` instead.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PINNED = re.compile(r"^(\./|[\w.-]+/[\w./-]+@[0-9a-f]{40}\s+# v\d)")


def problems(text: str) -> list[str]:
    found = []
    if not re.search(r"^permissions:", text, re.MULTILINE):
        found.append("no top-level permissions")
    script_indent = None
    for number, line in enumerate(text.splitlines(), 1):
        body = line.lstrip(" ")
        indent = len(line) - len(body)
        if script_indent is not None and body and indent <= script_indent:
            script_indent = None
        key = re.match(r"(- +)?([\"']?)(uses|run)\2\s*:\s*(.*)", body)
        if script_indent is None and key:
            if key[3] == "run":
                script_indent = indent + len(key[1] or "")
            elif not PINNED.match(key[4]):
                found.append(f"line {number}: action not pinned to a commit: {key[4]}")
        if script_indent is not None and "${{" in line:
            found.append(f"line {number}: expression inside a run script")
    return found


def test_the_check_finds_each_problem():
    assert problems("jobs: {}") == ["no top-level permissions"]
    bad = """permissions: {}
steps:
  - uses: actions/checkout@v4
  - name: x
    run: |
      echo "${{ inputs.ref }}"
    env:
      OK: ${{ inputs.ref }}
  - run: echo ${{ github.ref_name }}
"""
    assert [p.split(":")[0] for p in problems(bad)] == ["line 3", "line 6", "line 9"]


def main() -> int:
    test_the_check_finds_each_problem()
    failed = False
    files = sorted((ROOT / ".github").glob("workflows*/*.y*ml"))
    for path in files:
        for problem in problems(path.read_text(encoding="utf-8")):
            failed = True
            print(f"{path.relative_to(ROOT)}: {problem}", file=sys.stderr)
    if failed or not files:
        return 1
    print(f"Workflow files: {len(files)} checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
