#!/usr/bin/env python3
"""
Link the first mention of a mapped subject on each page.

    python tools/autolink.py            # report the links it would add, per page
    python tools/autolink.py --apply    # add them to the Markdown in content/
    python tools/autolink.py --move     # also move links that sit after the first mention

The map is `links.tsv` at the repository root: a pattern and a target per row.
A target is either a page of this site, relative to content/, or a canonical
page outside it on a host listed in CANONICAL_SITES in tools/build.py. Each
target is linked at most once per page, at its first mention in prose, and a
page never links to itself or repeats a target it already links.

Prose only: front matter, headings, image lines, fenced divs, block quotes,
quotations, tables' rule lines, code, maths, HTML, URLs, existing links,
citations, glossary markers and bold run-in labels are never touched. Run it after writing a note, then read the
diff: a mapped phrase can still mean something else in a given sentence.

A glossary marker `[?slug]` is the first mention of its term: the term's
canonical page counts as linked, and so does any row whose mapped name is the
marker's visible text. A name is not linked again after its explainer,
or after a link with the same words to another page.

Text written above a link later leaves the link at a later mention. `--move`
moves such a link to the first mention in prose, when the link's own text is
the mapped name; a hand-written link with other text is left where it is.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
MAP = ROOT / "links.tsv"
GLOSSARY = ROOT / "glossary.tsv"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import site_name  # noqa: E402

# Spans that are not prose. Order does not matter: they are merged into one mask.
PROTECTED = [
    re.compile(r"\A---\n.*?\n---\n", re.S),               # front matter
    re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.S | re.M),   # fenced code
    # The page summary, which stands alone and carries no links of its own.
    re.compile(r"^:{3,}[ \t]*summary[ \t]*\n.*?^:{3,}[ \t]*$", re.S | re.M),
    re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$", re.S),         # display maths
    re.compile(r"`[^`\n]+`"),                              # inline code
    re.compile(r"(?<![\\$])\$(?!\s)[^$\n]+?(?<![\s\\])\$"),  # inline maths
    # Links and images, whose text may run over lines and hold [@cite] markers.
    re.compile(r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\((?:[^()\s]|\([^()\s]*\))*[^)]*\)"),
    re.compile(r"\[[@?][^\]\n]*\]"),                       # citations, glossary markers
    re.compile(r"<!--.*?-->", re.S),                       # comments
    re.compile(r"<[^>\n]+>"),                              # HTML tags
    re.compile(r"https?://\S+"),                           # bare URLs
    re.compile(r"\{[^}\n]*\}"),                            # attribute blocks
    re.compile(r'"[^"\n]{1,600}"|“[^”\n]{1,600}”'),           # quotations
    re.compile(r"^(?:#|!\[|:::|>|\|?[ \t]*:?-{3,}).*$", re.M),  # whole lines
    # A bold run-in label that opens a paragraph, as in "**ASME V&V 40-2018.**",
    # or any bold run that opens a list item, as in "- **Sirius** lets ...":
    # each acts as a heading.
    re.compile(r"^[ \t]*\*\*[^*\n]+?[.:]\*\*", re.M),
    re.compile(r"^[ \t]*(?:[-*+]|\d+\.)[ \t]+\*\*[^*\n]+\*\*", re.M),
]

# One level of parentheses inside a URL, as in Wikipedia's Io_(moon).
LINK_TARGET_RE = re.compile(r"(?<!!)\[[^\]\n]*\]\(((?:[^()\s]|\([^()\s]*\))+)[^)]*\)")
# The same, with the link text as group 1 and the URL as group 2.
LINK_RE = re.compile(r"(?<!!)\[([^\[\]\n]*)\]\(((?:[^()\s]|\([^()\s]*\))+)[^)]*\)")
GLOSS_RE = re.compile(r"\[\?([A-Za-z0-9][A-Za-z0-9._-]*)(?:\|([^\]]+))?\]")


def load_glossary() -> tuple[dict[str, str], dict[str, str]]:
    """(slug -> canonical url, slug -> label), from glossary.tsv."""
    urls, labels = {}, {}
    if GLOSSARY.is_file():
        for raw in GLOSSARY.read_text(encoding="utf-8").splitlines():
            parts = raw.split("\t")
            if raw.startswith("#") or len(parts) < 3:
                continue
            labels[parts[0]] = parts[1]
            if len(parts) > 3 and parts[3].strip():
                urls[parts[0]] = parts[3].strip()
    return urls, labels


def load_map() -> list[tuple[re.Pattern, str]]:
    rows = []
    for lineno, raw in enumerate(MAP.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) < 2:
            raise SystemExit(f"links.tsv line {lineno}: expected pattern<TAB>target")
        pattern, target = parts[0], parts[1].strip()
        if target.startswith("http"):
            if site_name(target) is None:
                raise SystemExit(f"links.tsv line {lineno}: {target} is not on a canonical host")
        elif not (CONTENT / target.partition("#")[0]).is_file():
            raise SystemExit(f"links.tsv line {lineno}: no page content/{target}")
        rows.append((re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])"), target))
    return rows


def protected_mask(text: str) -> bytearray:
    mask = bytearray(len(text))
    for rx in PROTECTED:
        for m in rx.finditer(text):
            mask[m.start():m.end()] = b"\x01" * (m.end() - m.start())
    return mask


def page_key(page: Path) -> str:
    return page.relative_to(CONTENT).as_posix()


def link_key(page: Path, url: str) -> str | None:
    """A link's target as links.tsv names it: a URL, or a content-relative path."""
    if url.startswith("http"):
        return url
    if url.startswith(("#", "mailto:")):
        return None
    path = url.partition("#")[0]
    if not path:
        return None
    resolved = (page.parent / path).resolve()
    try:
        return resolved.relative_to(CONTENT.resolve()).as_posix()
    except ValueError:
        return None


def existing_targets(page: Path, text: str, glossary: dict | None = None) -> set[str]:
    """Targets the page already links, as content-relative paths or URLs,
    counting the canonical page of each glossary term it marks."""
    out = {k for m in LINK_TARGET_RE.finditer(text) if (k := link_key(page, m.group(1)))}
    for m in GLOSS_RE.finditer(text):
        if (glossary or {}).get(m.group(1)):
            out.add(glossary[m.group(1)])
    return out


def marked_targets(text: str, rows, labels: dict) -> set[str]:
    """Targets of the rows whose mapped name is already on the page as the
    visible text of a glossary marker or of a link to any URL: that is the
    name's first mention, so it is not linked again."""
    out = set()
    shown = [m.group(2) or labels.get(m.group(1), "") for m in GLOSS_RE.finditer(text)]
    shown += [m.group(1) for m in LINK_RE.finditer(text)]
    for words in shown:
        for rx, target in rows:
            hit = rx.match(words)
            if hit and hit.end() == len(words):
                out.add(target)
    return out


def plan(page: Path, text: str, rows, glossary: dict | None = None,
         labels: dict | None = None) -> list[tuple[int, int, str]]:
    """The (start, end, href) of each link to add, in document order."""
    mask = protected_mask(text)
    used = (existing_targets(page, text, glossary) | {page_key(page)}
            | marked_targets(text, rows, labels or {}))
    # Words the page already shows as a link or a glossary term.
    shown = ({m.group(1) for m in LINK_RE.finditer(text)}
             | {m.group(2) or (labels or {}).get(m.group(1), "") for m in GLOSS_RE.finditer(text)})
    candidates = []
    for rx, target in rows:
        base_target = target.partition("#")[0]
        if target in used or base_target == page_key(page):
            continue
        for m in rx.finditer(text):
            if not any(mask[m.start():m.end()]):
                if m.group(0) not in shown:
                    candidates.append((m.start(), -(m.end() - m.start()), m.end(), target))
                break
    # Earliest first; at one position the longest phrase wins.
    candidates.sort()
    taken: list[tuple[int, int, str]] = []
    for start, _, end, target in candidates:
        if target in used or any(s < end and start < e for s, e, _ in taken):
            continue
        used.add(target)
        if target.startswith("http"):
            href = target
        else:
            t_path, hash_, frag = target.partition("#")
            href = os.path.relpath(CONTENT / t_path, page.parent).replace(os.sep, "/")
            if hash_:
                href += "#" + frag
        taken.append((start, end, href))
    return sorted(taken)


def apply(text: str, links) -> str:
    for start, end, href in reversed(links):
        text = f"{text[:start]}[{text[start:end]}]({href}){text[end:]}"
    return text


def plan_moves(page: Path, text: str, rows) -> list[tuple[int, int, int, int, str]]:
    """Links that sit after the first prose mention of their name.

    Each move is (link start, link end, mention start, mention end, href). A
    link moves only when its own text is the mapped name, so a hand-written
    link with other words stays where it is."""
    mask = protected_mask(text)
    links = [(m.start(), m.end(), m.group(1), m.group(2), link_key(page, m.group(2)))
             for m in LINK_RE.finditer(text)]
    candidates = []
    for rx, target in rows:
        first = next((m for m in rx.finditer(text) if not any(mask[m.start():m.end()])), None)
        if first is None:
            continue
        link = next((lk for lk in links if lk[4] == target), None)
        if link is None or link[0] < first.start():
            continue
        name = rx.match(link[2])
        if not name or name.end() != len(link[2]):
            continue
        candidates.append((first.start(), -(first.end() - first.start()), first.end(), link))
    candidates.sort()
    moves, spans = [], []
    for start, _, end, link in candidates:
        if any(s < end and start < e for s, e in spans) or any(m[0] == link[0] for m in moves):
            continue
        spans.append((start, end))
        moves.append((link[0], link[1], start, end, link[3]))
    return sorted(moves, key=lambda m: m[2])


def apply_moves(text: str, moves) -> str:
    edits = []
    for lstart, lend, start, end, href in moves:
        inner = LINK_RE.match(text, lstart).group(1)
        edits.append((lstart, lend, inner))
        edits.append((start, end, f"[{text[start:end]}]({href})"))
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


GENERATED_PAGES = {"landscape.md", "architecture.md", "15-case-studies/comparison.md"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="write the links into content/")
    ap.add_argument("--move", action="store_true",
                    help="first move links that sit after the first mention of their name")
    ap.add_argument("paths", nargs="*", help="pages to process (default: all of content/)")
    args = ap.parse_args()
    rows = load_map()
    glossary, labels = load_glossary()
    pages = [Path(p).resolve() for p in args.paths] or sorted(CONTENT.rglob("*.md"))
    total = moved = 0
    for page in pages:
        if page_key(page) in GENERATED_PAGES:
            continue
        original = text = page.read_text(encoding="utf-8")
        moves = plan_moves(page, text, rows) if args.move else []
        if moves:
            moved += len(moves)
            print(f"{page_key(page)}: {len(moves)} moved")
            for lstart, _, start, end, href in moves:
                line = text.count("\n", 0, start) + 1
                print(f"    line {line}: {text[start:end]!r} -> {href}")
            text = apply_moves(text, moves)
        links = plan(page, text, rows, glossary, labels)
        if links:
            total += len(links)
            print(f"{page_key(page)}: {len(links)}")
            for start, end, href in links:
                print(f"    {text[start:end]!r} -> {href}")
            text = apply(text, links)
        if args.apply and text != original:
            page.write_text(text, encoding="utf-8", newline="\n")
    verb = "added" if args.apply else "to add"
    if args.move:
        print(f"{moved} link(s) {'moved' if args.apply else 'to move'}")
    print(f"{total} link(s) {verb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
