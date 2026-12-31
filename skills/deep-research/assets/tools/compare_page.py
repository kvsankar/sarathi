#!/usr/bin/env python3
"""
What a rewrite of a page lost, and what it added.

    python tools/compare_page.py content/10-raw/01-x/x.md            # against HEAD
    python tools/compare_page.py --against REV content/10-raw/01-x/x.md

A rewrite may move, split and reword text. It must keep every sourced fact.
The report lists what the old page had and the new one lacks: headings (their
anchors), citations, glossary terms, links, pictures, formulas, numbers and
long quotations. It also lists each citation that is used fewer times, and
each number that is new, with its line: a new number must belong to a worked
example that says it is one. The exit code is 1 when something was lost.
Each loss needs a reason, for example a link that the page no longer needs.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

FRONT_RE = re.compile(r"\A---\n.*?\n---\n", re.S)
CITE_RE = re.compile(r"\[@([A-Za-z0-9][\w.-]*)\]")
GLOSS_RE = re.compile(r"\[\?([A-Za-z0-9][\w.-]*)(?:\|[^\]]+)?\]")
PICTURE_RE = re.compile(r"\]\(([^)\s]*img/[^)\s]+)\)")
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
DISPLAY_RE = re.compile(r"\$\$(.+?)\$\$", re.S)
HEADING_RE = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*(?:\{#([\w-]+)[^}]*\})?[ \t]*$", re.M)
QUOTE_RE = re.compile(r"[\"“]([^\"”\n]{30,}?)[\"”]")
NUMBER_RE = re.compile(r"(?<![\w.,/^-])\d[\d,]*(?:\.\d+)?")
STEP_RE = re.compile(r"^[ \t]*\d+[.)][ \t]+", re.M)


def anchor(heading: str) -> str:
    """The id pandoc gives a heading."""
    text = GLOSS_RE.sub(lambda m: m.group(0).strip("[]?").split("|")[-1], heading)
    text = re.sub(r"[^\w\s.-]", "", text.lower())
    return re.sub(r"^[^a-z]+", "", re.sub(r"\s+", "-", text.strip()))


def numbers_text(body: str) -> str:
    """The text whose numbers are facts: no targets, slugs or step numbers."""
    body = LINK_RE.sub("]", CITE_RE.sub("", GLOSS_RE.sub("", body)))
    return STEP_RE.sub("", body)


def numbers(body: str) -> list[str]:
    return [x.rstrip(",") for x in NUMBER_RE.findall(numbers_text(body))]


def facts(text: str) -> dict[str, list[str]]:
    body = FRONT_RE.sub("", text)
    pictures = PICTURE_RE.findall(body)
    found = {
        "headings": [m.group(2) or anchor(m.group(1)) for m in HEADING_RE.finditer(body)],
        "citations": CITE_RE.findall(body),
        "glossary terms": GLOSS_RE.findall(body),
        "links": [x for x in LINK_RE.findall(body) if x not in pictures],
        "pictures": pictures,
        "formulas": [" ".join(x.split()) for x in DISPLAY_RE.findall(body)],
        "numbers": numbers(body),
        "quotations": [" ".join(x.split()) for x in QUOTE_RE.findall(body)],
    }
    return {kind: list(dict.fromkeys(items)) for kind, items in found.items()}


def lost(old: str, new: str) -> dict[str, list[str]]:
    """What the old page has and the new one lacks, by kind."""
    before, after = facts(old), facts(new)
    out = {}
    for kind, items in before.items():
        gone = [x for x in items if x not in after[kind]]
        if gone:
            out[kind] = gone
    return out


def fewer(old: str, new: str) -> dict[str, tuple[int, int]]:
    """Citations that the new page still has, but uses fewer times."""
    a, b = Counter(CITE_RE.findall(old)), Counter(CITE_RE.findall(new))
    return {k: (v, b[k]) for k, v in a.items() if 0 < b[k] < v}


def added_numbers(old: str, new: str) -> list[tuple[str, str]]:
    """Numbers that the old page does not have, each with its line."""
    known, out = set(facts(old)["numbers"]), []
    for line in FRONT_RE.sub("", new).splitlines():
        for x in numbers(line):
            if x not in known:
                known.add(x)
                out.append((x, line.strip()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pages", nargs="+", type=Path)
    ap.add_argument("--against", default="HEAD", help="git revision of the old page")
    args = ap.parse_args()
    bad = 0
    for page in args.pages:
        show = subprocess.run(["git", "show", f"{args.against}:./{page.name}"],
                              cwd=page.resolve().parent, capture_output=True, text=True,
                              encoding="utf-8")
        if show.returncode:
            print(f"{page}: not in {args.against}: {show.stderr.strip()}")
            bad = 1
            continue
        old, new = show.stdout, page.read_text(encoding="utf-8")
        gone = lost(old, new)
        print(f"{page}: {len(old.split())} words before, {len(new.split())} now")
        for kind, items in gone.items():
            print(f"  LOST {kind}: " + "; ".join(items))
        for slug, (a, b) in fewer(old, new).items():
            print(f"  cited fewer times: {slug} {a} -> {b}")
        for x, line in added_numbers(old, new):
            print(f"  new number {x}: {line[:150]}")
        bad = bad or bool(gone)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
