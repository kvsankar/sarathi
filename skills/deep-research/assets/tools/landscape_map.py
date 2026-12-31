"""Write the landscape map page (content/landscape.md) from landscape.tsv.

landscape.tsv is a hand-kept outline of the corpus, one row per node:

    id  parent  label  line  link  related

The page holds the outline as nested lists of links, which work with no
script, and one inline script (tools/landscape_map.js) that draws the
outline as an interactive mind map. The styles are the .mm-* rules in
site.css. guides/landscape-map.md has the method: how to choose the
outline, write the rows and review them.

    python tools/landscape_map.py           # check landscape.tsv, write the page
    python tools/landscape_map.py --check   # check only

The check fails on a duplicate or unknown id, a cycle, a label of more than
four words, a line of more than 25 words, a link to a missing page or
heading, and characters the build would read as Markdown markup.
"""

from __future__ import annotations

import argparse
import datetime
import html
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_pngs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SOURCE = ROOT / "landscape.tsv"
SCRIPT = Path(__file__).resolve().with_suffix(".js")
PAGE = CONTENT / "landscape.md"
COLUMNS = ["id", "parent", "label", "line", "link", "related"]
MAX_LABEL_WORDS = 4
MAX_LINE_WORDS = 25
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FRONT_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
# Sequences the build reads before pandoc: citations, glossary markers.
MARKUP_RE = re.compile(r"\[[@?]|[\t\r\n]")

PAGE_HEAD = """---
title: Landscape map
description: The whole corpus as a mind map of concepts, each linked to the section that explains it.
order: 1
updated: {updated}
toc: false
---

The map starts with {themes}. Select a concept to open it: its parts appear and the rest of the map closes. The panel beside the map says what the corpus finds and links to the section with the detail and its sources. "Whole map" shows every concept at once, to pan and zoom.

"""


def pandoc_id(text: str) -> str:
    """The identifier pandoc's auto_identifiers extension gives a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)          # links
    text = re.sub(r"\[([^\]]*)\]\{[^}]*\}", r"\1", text)          # spans
    text = re.sub(r"[*`]", "", text)                               # emphasis, code
    text = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", text)           # _emphasis_
    out = []
    for ch in text:
        if ch.isalnum() or ch in "_-.":
            out.append(ch.lower())
        elif ch.isspace():
            out.append("-")
    ident = "".join(out)
    m = re.search(r"[^\W\d_]", ident)
    ident = ident[m.start():] if m else ""
    return ident or "section"


def headings(md_path: Path) -> tuple[str, dict[str, str]]:
    """The page title and its headings by identifier, as pandoc numbers
    duplicates (-1, -2, ...)."""
    text = md_path.read_text(encoding="utf-8")
    title = ""
    front = FRONT_RE.match(text)
    if front:
        m = re.search(r"^title:\s*(.*)$", front.group(1), re.M)
        if m:
            title = m.group(1).strip().strip('"')
        text = text[front.end():]
    found: dict[str, str] = {}
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        text_part = re.sub(r"\s+\{[^}]*\}$", "", m.group(2))
        explicit = re.search(r"\{[^}]*#([^\s}]+)[^}]*\}$", m.group(2))
        if explicit:
            found[explicit.group(1)] = text_part
            continue
        base = pandoc_id(text_part)
        ident, k = base, 0
        while ident in found:
            k += 1
            ident = f"{base}-{k}"
        found[ident] = text_part
    return title, found


def short_title(title: str) -> str:
    """A page title as a reader names it: the part before the colon
    ("Part 2: Sensors" is "Part 2")."""
    return title.split(":")[0].strip()


def clean_heading(text: str) -> str:
    return re.sub(r"^\d+\.\s*", "", text).split(":")[0].strip()


def load(path: Path) -> list[dict]:
    rows = []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].split("\t") != COLUMNS:
        raise SystemExit(f"{path.name}: the first row must be: " + "\t".join(COLUMNS))
    for no, line in enumerate(lines[1:], start=2):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != len(COLUMNS):
            raise SystemExit(f"{path.name}:{no}: {len(cells)} columns, expected {len(COLUMNS)}")
        row = dict(zip(COLUMNS, (c.strip() for c in cells)))
        row["no"] = no
        rows.append(row)
    return rows


def check(rows: list[dict]) -> list[str]:
    errors: list[str] = []
    ids: dict[str, dict] = {}
    for r in rows:
        where = f"line {r['no']} ({r['id'] or '?'})"
        if not ID_RE.match(r["id"]):
            errors.append(f"{where}: id must be lower-case kebab-case")
        if r["id"] in ids:
            errors.append(f"{where}: duplicate id")
        ids[r["id"]] = r
        if not r["label"]:
            errors.append(f"{where}: no label")
        elif len(r["label"].split()) > MAX_LABEL_WORDS:
            errors.append(f"{where}: label has more than {MAX_LABEL_WORDS} words")
        if not r["line"]:
            errors.append(f"{where}: no line")
        elif len(r["line"].split()) > MAX_LINE_WORDS:
            errors.append(f"{where}: line has more than {MAX_LINE_WORDS} words")
        for col in ("label", "line"):
            if MARKUP_RE.search(r[col]):
                errors.append(f"{where}: {col} holds citation or glossary markup")
    roots = [r for r in rows if not r["parent"]]
    if len(roots) != 1:
        errors.append(f"expected one root (a row with no parent), found {len(roots)}")
    for r in rows:
        where = f"line {r['no']} ({r['id']})"
        if r["parent"] and r["parent"] not in ids:
            errors.append(f"{where}: unknown parent {r['parent']!r}")
        for rel in filter(None, r["related"].split(",")):
            if rel not in ids:
                errors.append(f"{where}: unknown related id {rel!r}")
            elif rel == r["id"]:
                errors.append(f"{where}: related to itself")
        if len(list(filter(None, r["related"].split(",")))) > 3:
            errors.append(f"{where}: more than three related ids")
    for r in rows:
        seen, cur = set(), r
        while cur and cur["parent"]:
            if cur["id"] in seen:
                errors.append(f"line {r['no']} ({r['id']}): the parents form a cycle")
                break
            seen.add(cur["id"])
            cur = ids.get(cur["parent"])
    cache: dict[str, tuple[str, dict]] = {}
    for r in rows:
        where = f"line {r['no']} ({r['id']})"
        if not r["link"]:
            # The root and the themes may stand without a page of their own.
            top = roots[0]["id"] if roots else ""
            if r["parent"] in ("", top):
                continue
            errors.append(f"{where}: no link")
            continue
        page, _, frag = r["link"].partition("#")
        src = CONTENT / page
        if not page.endswith(".md") or not src.is_file():
            errors.append(f"{where}: no page {page}")
            continue
        if page not in cache:
            cache[page] = headings(src)
        title, heads = cache[page]
        if frag and frag not in heads:
            errors.append(f"{where}: {page} has no heading #{frag}")
            continue
        r["where"] = short_title(title) + (f" › {clean_heading(heads[frag])}" if frag else "")
    return errors


def outline(rows: list[dict]) -> str:
    kids: dict[str, list[dict]] = {}
    for r in rows:
        kids.setdefault(r["parent"], []).append(r)
    esc = html.escape

    def item(r: dict) -> str:
        attrs = f' data-id="{esc(r["id"])}"'
        if r["related"]:
            attrs += f' data-rel="{esc(r["related"])}"'
        if r.get("where"):
            attrs += f' data-where="{esc(r["where"])}"'
        head = (f'<a href="{esc(r["link"])}">{esc(r["label"])}</a>' if r["link"]
                else f'<span class="mm-label">{esc(r["label"])}</span>')
        out = f"<li{attrs}>{head} <span class=\"mm-line\">{esc(r['line'])}</span>"
        children = kids.get(r["id"], [])
        if children:
            out += "<ul>" + "".join(item(c) for c in children) + "</ul>"
        return out + "</li>"

    root = next(r for r in rows if not r["parent"])
    return '<ul>' + item(root) + '</ul>'


NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def themes_phrase(rows: list[dict]) -> str:
    """'four themes': the number of the root's children, in words."""
    root = next(r["id"] for r in rows if not r["parent"])
    n = sum(1 for r in rows if r["parent"] == root)
    word = NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)
    return f"{word} theme" + ("" if n == 1 else "s")


def page(rows: list[dict], updated: str, pngs: list[dict] | None = None) -> str:
    """The page: the outline, the script, and the Download section of the
    map's PNGs (map_pngs.py) when it has any."""
    pngs = map_pngs.load_manifest() if pngs is None else pngs
    script = SCRIPT.read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise SystemExit(f"{SCRIPT.name} must not contain a closing script tag")
    body = (
        '<div class="mindmap" id="mindmap">\n'
        '<div class="mm-bar" hidden>'
        '<button type="button" class="mm-btn" data-act="overview">Overview</button>'
        '<button type="button" class="mm-btn" data-act="whole">Whole map</button>'
        '<button type="button" class="mm-btn" data-act="list" aria-pressed="false">List</button>'
        '<span class="mm-hint">Select a concept to open it. Drag to move the map.</span>'
        '</div>\n'
        '<div class="mm-view" hidden>'
        '<div class="mm-stage"><svg class="mm-svg" role="group" aria-label="Landscape map"></svg></div>'
        '<aside class="mm-panel" aria-live="polite" aria-label="Selected concept"></aside>'
        '</div>\n'
        '<nav class="mm-outline" aria-label="Landscape outline">\n'
        + outline(rows) +
        '\n</nav>\n'
        '<dialog class="mm-whole" aria-label="Whole landscape map">'
        '<div class="mm-wbar"><span class="mm-wtitle">Whole map</span>'
        '<span class="mm-whint">Drag to move. Scroll or pinch to zoom. Select a concept to open it on the page.</span>'
        '<button type="button" class="mm-btn" data-act="zin">Zoom in</button>'
        '<button type="button" class="mm-btn" data-act="zout">Zoom out</button>'
        '<button type="button" class="mm-btn" data-act="fit">Fit</button>'
        '<button type="button" class="mm-btn" data-act="close">Close</button></div>'
        '<div class="mm-wstage"><svg class="mm-wsvg" role="group" aria-label="Whole landscape map"></svg></div>'
        '</dialog>\n'
        '</div>\n'
        '<script>\n' + script.rstrip() + '\n</script>\n'
    )
    return (PAGE_HEAD.format(updated=updated, themes=themes_phrase(rows)) + "```{=html}\n" + body
            + "```\n" + map_pngs.gallery("landscape", pngs))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="check landscape.tsv only")
    ap.add_argument("--updated", default=datetime.date.today().isoformat(),
                    help="the page's updated date (default today)")
    ap.add_argument("--source", type=Path, default=SOURCE, help="the outline file (default landscape.tsv)")
    args = ap.parse_args()
    rows = load(args.source)
    errors = check(rows)
    for e in errors:
        print(f"landscape.tsv: {e}", file=sys.stderr)
    if errors:
        return 1
    if not args.check:
        text = page(rows, args.updated)
        PAGE.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {PAGE.relative_to(ROOT).as_posix()}: {len(rows)} nodes")
        if map_pngs.manifest_path().is_file():
            for e in map_pngs.stale("landscape", map_pngs.load_manifest(),
                                    map_pngs.source_hash("landscape")):
                print(f"warning: {e}", file=sys.stderr)
    else:
        print(f"landscape.tsv: {len(rows)} nodes, no errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
