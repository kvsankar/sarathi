#!/usr/bin/env python3
"""
Check raw research notes and case studies against the shape AGENTS.md prescribes.

    python tools/check_notes.py                      # all of content/10-raw and content/15-case-studies
    python tools/check_notes.py 05-lunar-limb
    python tools/check_notes.py 15-case-studies/01-alpha-tram

Reports, per note: missing front matter keys, a missing `::: summary` block,
a summary with the wrong shape (see AGENTS.md, "Summaries"), a page that does
not teach before its reference part (see AGENTS.md, "The lesson and the
reference"), missing required sections, citation slugs not defined in any refs.tsv,
glossary slugs not defined in any terms.tsv, word count, citation count, and
em-dashes (the writing standard forbids them). Without arguments it also checks
the summary and the lesson on every other page of content/ that has a summary.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
RAW = CONTENT / "10-raw"
CASES = CONTENT / "15-case-studies"

REQUIRED_META = ("title", "description", "order", "status", "updated")
CASE_REQUIRED_META = REQUIRED_META + ("category",)
REQUIRED_SECTIONS = ("sources compared", "what a developer should do", "what this changes", "open questions")
CASE_MODEL_RE = re.compile(r"^#{2,3}\s+.*(?:departs from|and the model differ)", re.M)
CASE_PROFILE_RE = re.compile(r"^#{2,3}\s+.*system profile", re.M)
CITE_RE = re.compile(r"\[@([A-Za-z0-9][A-Za-z0-9._-]*)\]")
GLOSS_RE = re.compile(r"\[\?([A-Za-z0-9][A-Za-z0-9._-]*)(?:\|[^\]]+)?\]")
CODE_RE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`]*?`)", re.S)


SUMMARY_RE = re.compile(r"^:{3,}[ \t]*summary[ \t]*\n(.*?)^:{3,}[ \t]*$", re.S | re.M)
BULLET_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.M)
LINK_TARGET_RE = re.compile(r"\]\([^)\s]*\)")
NUMBER_RE = re.compile(r"(?<![\w.,-])\d[\d.,]*")
SUMMARY_MAX_WORDS = 250
SUMMARY_MAX_BULLETS = 5
SUMMARY_MAX_NUMBERS = 8


def summary_issues(text: str) -> list[str]:
    """What is wrong with the shape of the page's summary, if it has one."""
    m = SUMMARY_RE.search(text)
    if not m:
        return []
    body = LINK_TARGET_RE.sub("]", m.group(1)).strip()
    issues = []
    if BULLET_RE.match(body):
        issues.append("summary opens with a list, not with the page's answer")
    bullets = len(BULLET_RE.findall(body))
    if bullets > SUMMARY_MAX_BULLETS:
        issues.append(f"summary has {bullets} bullets, over {SUMMARY_MAX_BULLETS}")
    words = len(body.split())
    if words > SUMMARY_MAX_WORDS:
        issues.append(f"summary has {words} words, over {SUMMARY_MAX_WORDS}")
    numbers = len(NUMBER_RE.findall(BULLET_RE.sub("", body)))
    if numbers > SUMMARY_MAX_NUMBERS:
        issues.append(f"summary has {numbers} numbers, over {SUMMARY_MAX_NUMBERS}")
    return issues


REFERENCE_RE = re.compile(r"^##[ \t]+Reference\b.*$", re.M)
H2_RE = re.compile(r"^##[ \t]+.*$", re.M)
PICTURE_RE = re.compile(r"\]\(([^)\s]*img/[^)\s]+)\)")
TABLE_RE = re.compile(r"(?:^\|.*\n?)+", re.M)
LIST_ITEM_RE = re.compile(r"\n(?=[ \t]*(?:[-*+]|\d+[.)])[ \t])")
MOVES_RE = re.compile(r"<animate|<script")
REFERENCE_PAGE_RE = re.compile(r"\A---\n(?:.*\n)*?shape:[ \t]*reference[ \t]*\n")
LESSON_MAX_WORDS = 3000
LESSON_MAX_TABLE_ROWS = 6
PARAGRAPH_MAX_NUMBERS = 8
PARAGRAPH_MAX_CITATIONS = 3


def lesson_issues(text: str, folder: Path) -> list[str]:
    """What keeps the page from teaching a beginner before it serves an expert.

    The lesson is everything between the summary and the first "## Reference"
    heading. A page that is a reference as a whole says so in its front
    matter, with `shape: reference`.
    """
    if REFERENCE_PAGE_RE.match(text):
        return []
    m = SUMMARY_RE.search(text)
    body = text[m.end():] if m else text
    issues = []
    cut = REFERENCE_RE.search(body)
    if cut:
        body = body[:cut.start()]
    else:
        issues.append("no '## Reference' part for expert readers")
    heads = [h.start() for h in H2_RE.finditer(body)]
    first = body[:heads[1]] if len(heads) > 1 else body
    if TABLE_RE.search(first):
        issues.append("lesson opens with a table, not with an easy example")
    if "$$" in first:
        issues.append("lesson opens with a formula, not with an easy example")
    pictures = list(dict.fromkeys(PICTURE_RE.findall(body)))
    moving = [p for p in pictures if (folder / p).suffix in (".svg", ".html")
              and (folder / p).is_file()
              and MOVES_RE.search((folder / p).read_text(encoding="utf-8"))]
    if len(pictures) == len(moving):
        issues.append("no diagram in the lesson")
    if not moving:
        issues.append("no animation, or figure that the reader operates, in the lesson")
    for table in TABLE_RE.findall(body):
        rows = len(table.strip().splitlines()) - 2
        if rows > LESSON_MAX_TABLE_ROWS:
            issues.append(f"table of {rows} rows in the lesson, over {LESSON_MAX_TABLE_ROWS}: "
                          f"{table.splitlines()[0][:60]}")
    prose = TABLE_RE.sub("\n", body)
    prose = re.sub(r"\$\$.*?\$\$", "", prose, flags=re.S)
    prose = re.sub(r"^#.*$|^:{3,}.*$|^!\[.*$", "", prose, flags=re.M)
    for block in re.split(r"\n[ \t]*\n", prose):
        for para in LIST_ITEM_RE.split(block):
            bare = BULLET_RE.sub("", LINK_TARGET_RE.sub("]", para))
            numbers = len(NUMBER_RE.findall(CITE_RE.sub("", GLOSS_RE.sub("", bare))))
            cites = len(CITE_RE.findall(para))
            start = " ".join(para.split()[:8])
            if numbers > PARAGRAPH_MAX_NUMBERS:
                issues.append(f"{numbers} numbers in one paragraph of the lesson: {start}")
            if cites > PARAGRAPH_MAX_CITATIONS:
                issues.append(f"{cites} citations in one paragraph of the lesson: {start}")
    words = len(body.split())
    if words > LESSON_MAX_WORDS:
        issues.append(f"lesson has {words} words, over {LESSON_MAX_WORDS}")
    return issues


def load_slugs(name: str) -> set[str]:
    slugs = set()
    for frag in (ROOT / "content").rglob(name):
        for line in frag.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                slugs.add(line.split("\t")[0].strip())
    return slugs


def resolve_targets(args: list[str]) -> list[Path]:
    if not args:
        out = [RAW]
        if CASES.is_dir():
            out.append(CASES)
        return out
    out = []
    for a in args:
        direct = CONTENT / a
        if direct.exists():
            out.append(direct)
        else:
            out.append(RAW / a)
    return out


def main() -> int:
    refs = load_slugs("refs.tsv")
    terms = load_slugs("terms.tsv")
    targets = resolve_targets(sys.argv[1:])
    checked: set[Path] = set()
    problems = 0
    for base in targets:
        for md in sorted(base.rglob("*.md")):
            checked.add(md.resolve())
            text = md.read_text(encoding="utf-8")
            rel = md.relative_to(ROOT).as_posix()
            in_cases = CASES in md.parents
            is_generated_comparison = in_cases and md.name == "comparison.md"
            is_ref_page = bool(REFERENCE_PAGE_RE.match(text))
            issues = []
            fm = {}
            if text.startswith("---"):
                block = text.split("---", 2)[1]
                for line in block.splitlines():
                    m = re.match(r"^([A-Za-z_]+)\s*:\s*(.*)$", line.strip())
                    if m:
                        fm[m.group(1)] = m.group(2)
            if in_cases and not is_generated_comparison and md.name != "_index.md" and is_ref_page:
                issues.append("case study note may not set 'shape: reference'")
            skip_note_shape = md.name == "_index.md" or (is_ref_page and (not in_cases or is_generated_comparison))
            req_meta = CASE_REQUIRED_META if (in_cases and not skip_note_shape) else REQUIRED_META
            missing_meta = [k for k in req_meta if k not in fm]
            if md.name != "_index.md" and missing_meta:
                issues.append(f"front matter missing {', '.join(missing_meta)}")
            body = "".join(p for i, p in enumerate(CODE_RE.split(text)) if i % 2 == 0)
            if not skip_note_shape:
                if "::: summary" not in text:
                    issues.append("no ::: summary block")
                issues += summary_issues(text)
                issues += lesson_issues(text, md.parent)
                low = body.lower()
                for sec in REQUIRED_SECTIONS:
                    if not re.search(r"^#{2,3}\s+.*" + re.escape(sec), low, re.M):
                        issues.append(f"missing section '{sec}'")
                if in_cases and not CASE_PROFILE_RE.search(low):
                    issues.append("missing section 'system profile'")
                if in_cases and not CASE_MODEL_RE.search(low):
                    issues.append("missing section 'where reality departs from the model'")
            cites = CITE_RE.findall(body)
            unknown = sorted({c for c in cites if c not in refs})
            if unknown:
                issues.append(f"unknown citation slugs: {', '.join(unknown)}")
            gl = GLOSS_RE.findall(body)
            gunknown = sorted({g for g in gl if g not in terms})
            if gunknown:
                issues.append(f"unknown glossary slugs: {', '.join(gunknown)}")
            dashes = body.count("—")
            if dashes:
                issues.append(f"{dashes} em-dash(es)")
            words = len(re.findall(r"\w+", body))
            status = "OK " if not issues else "!! "
            print(f"{status}{rel}: {words} words, {len(cites)} citations, {len(set(cites))} distinct")
            for i in issues:
                print(f"     - {i}")
                problems += 1
    if not sys.argv[1:]:
        for md in sorted((ROOT / "content").rglob("*.md")):
            if md.resolve() in checked and md.name != "_index.md":
                continue
            text = md.read_text(encoding="utf-8")
            found = summary_issues(text)
            if md.name != "_index.md" and SUMMARY_RE.search(text):
                found += lesson_issues(text, md.parent)
            for i in found:
                print(f"!! {md.relative_to(ROOT).as_posix()}\n     - {i}")
                problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
