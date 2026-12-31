#!/usr/bin/env python3
"""
Apply corpus-approved literal replacements in prose, leaving quotations, code,
URLs, math and citation tags untouched.

    python tools/normalise_prose.py --check   # report, change nothing
    python tools/normalise_prose.py           # rewrite content/**/*.md

Replacements come from `normalisations.tsv` at the corpus root, one
case-sensitive `source<TAB>replacement` row per rule. The file is empty by
default: a generic research scaffold must not inherit terminology choices from
the case study that produced it.

Protected spans, in this order: fenced code blocks, inline code spans, math
(`$...$` and `$$...$$`), URLs, markdown link targets, `[@slug]`, `[?slug]`,
and any text inside double quotation marks (straight or curly). Quoted source
text must keep its own spelling, so the site can quote NASA's "Catalog" while
writing "catalogue" in its own voice.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"

PROTECT = re.compile(
    r"```.*?```"                      # fenced code
    r"|~~~.*?~~~"
    r"|`[^`]*`"                       # inline code
    r"|\$\$.*?\$\$"                   # display math
    r"|\$[^$\n]+?\$"                  # inline math
    r"|https?://\S+"                  # bare URLs
    r"|\]\([^)]*\)"                   # link targets
    r"|\[@[^\]]*\]"                   # citations
    r"|\[\?[^\]]*\]"                  # glossary tags
    r"|“[^”]*”"        # curly double quotes
    r'|"[^"\n]*"',                    # straight double quotes
    re.S,
)

CONFIG = ROOT / "normalisations.tsv"


def load_subs() -> tuple[list[tuple[re.Pattern, str]], list[str]]:
    """Load case-sensitive literal replacements, rejecting ambiguous rows."""
    if not CONFIG.exists():
        return [], []
    subs: list[tuple[re.Pattern, str]] = []
    errors: list[str] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(CONFIG.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) != 2 or not parts[0]:
            errors.append(
                f"normalisations.tsv line {lineno}: expected source<TAB>replacement")
            continue
        source, replacement = parts
        if source in seen:
            errors.append(
                f"normalisations.tsv line {lineno}: duplicate source {source!r}")
            continue
        seen.add(source)
        subs.append((re.compile(re.escape(source)), replacement))
    return subs, errors


def fix_prose(text: str, subs: list[tuple[re.Pattern, str]]) -> str:
    for pat, rep in subs:
        text = pat.sub(rep, text)
    return text


def process(body: str, subs: list[tuple[re.Pattern, str]]) -> str:
    out: list[str] = []
    pos = 0
    for m in PROTECT.finditer(body):
        out.append(fix_prose(body[pos:m.start()], subs))
        out.append(m.group(0))
        pos = m.end()
    out.append(fix_prose(body[pos:], subs))
    return "".join(out)


def main() -> int:
    check = "--check" in sys.argv
    subs, errors = load_subs()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 2
    changed = 0
    for md in sorted(CONTENT.rglob("*.md")):
        text = md.read_text(encoding="utf-8")
        new = process(text, subs)
        if new != text:
            changed += 1
            n = sum(1 for a, b in zip(text.split("\n"), new.split("\n")) if a != b)
            print(f"{'would change' if check else 'changed'} {md.relative_to(ROOT).as_posix()} ({n} lines)")
            if not check:
                md.write_text(new, encoding="utf-8", newline="\n")
    print(f"{changed} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
