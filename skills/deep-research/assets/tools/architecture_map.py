#!/usr/bin/env python3
"""Write the architecture diagram page from architecture.json and its table.

architecture.json, in the corpus root, describes the diagram: its groups and
their roles, its depths, its facets, the report whose names the table must
match, and the page text. guides/architecture-diagram.md has the method and
the config keys; tools/examples/architecture/ is a small complete example.

The table (architecture.tsv by default) has one row per box, in up to four
depths:

    depth 0  the groups, one row each, as the config lists them
    depth 1  the layers, blocks or concerns of each group
    depth 2  their parts
    depth 3  the components of each part

Columns: id  parent  label  line  examples  link, then one column per
facet, in the config's order.

The page holds the table as nested lists of links, which work with no
script, and one inline script (tools/architecture_map.js) that draws it with
a tab per depth, zoom that shows more text as the boxes grow, full screen,
and one view per facet. The styles are the .ad-* rules in site.css; the
colours of the colour facets are written into the page.

    python tools/architecture_map.py           # check, then write the page
    python tools/architecture_map.py --check   # check only

A parent's blank facet cell is filled from its children: the union of
their places; for a colour facet with "parent": "first-of-children", the
first of their values; with "parent": "same-or-mixed", their value when
they all agree and the facet's "mixed" value when they differ.

The check fails on a malformed row, a broken link, a value outside its list,
a parent whose places do not cover its children's, a parent whose value
differs from the one its children give (when the facet asks for it), and a
layer, block or part name that differs from the report's tables.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = Path(__file__).resolve().with_suffix(".js")
CONFIG = ROOT / "architecture.json"

BASE_COLUMNS = ["id", "parent", "label", "line", "examples", "link"]
ROLES = ("stack", "loop", "band", "flows")
PARENT_RULES = ("first-of-children", "same-or-mixed")
COLUMN_ROLES = ("stack", "loop")
KINDS = ("placement", "colour")
DEFAULT_LIMITS = {"label_words": 4, "line_words": 25, "examples": 4}
DEFAULT_LOGICAL = {"label": "Logical", "legend": "Boxes are grouped by layer and block.",
                   "caption": "boxes grouped by layer and block"}
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MARKUP_RE = re.compile(r"\[[@?]|[\t\r\n]")
HUES = ("c1", "c2", "c3", "c4", "c5", "c6", "n")
# A link into a code repository's checkout: name:path#anchor.
REPO_LINK_RE = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*):([^#]+)(?:#(.*))?$")
LINE_ANCHOR_RE = re.compile(r"^L\d+(?:-L\d+)?$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
COLOUR_RE = re.compile(r"^(?:(c[1-6]|n)|(c[1-6]|n) (\d{1,2}|100)%|plain)$")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landscape_map import clean_heading, headings, short_title  # noqa: E402
import map_pngs  # noqa: E402


# --------------------------------------------------------------------------- #
# the config
# --------------------------------------------------------------------------- #

def read_config(path: Path) -> dict:
    """The config with its defaults filled in. Its folder is the corpus root."""
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"{path.name}: {exc}")
    cfg.setdefault("table", "architecture.tsv")
    cfg.setdefault("depths", ["Layers", "Parts", "Components"])
    cfg["limits"] = {**DEFAULT_LIMITS, **cfg.get("limits", {})}
    cfg["logical"] = {**DEFAULT_LOGICAL, **cfg.get("logical", {})}
    page = cfg.setdefault("page", {})
    page.setdefault("file", "architecture.md")
    page.setdefault("title", "Architecture diagram")
    page.setdefault("description", "The architecture as one diagram.")
    page.setdefault("order", 2)
    page.setdefault("intro", "")
    cfg.setdefault("groups", [])
    cfg.setdefault("facets", [])
    for f in cfg["facets"]:
        f.setdefault("label", f.get("id", "").capitalize())
        f.setdefault("fact", f.get("label", ""))
        f.setdefault("legend", "")
        f.setdefault("caption", f"boxes by {f.get('label', '').lower()}")
        f.setdefault("values", [])
        if f.get("kind") == "placement":
            f.setdefault("title", f.get("label", ""))
        else:
            f.setdefault("legend_tags", True)
    return cfg


def columns(cfg: dict) -> list[str]:
    return BASE_COLUMNS + [f["column"] for f in cfg["facets"]]


def groups_by_role(cfg: dict, *roles: str) -> list[dict]:
    return [g for g in cfg["groups"] if g.get("role") in roles]


def config_errors(cfg: dict) -> list[str]:
    errors: list[str] = []
    depths = cfg.get("depths", [])
    if not 1 <= len(depths) <= 3 or not all(isinstance(d, str) and d for d in depths):
        errors.append("depths: give one to three names, one per tab")
    seen: set[str] = set()
    for g in cfg["groups"]:
        gid = g.get("id", "")
        if not ID_RE.match(gid):
            errors.append(f"group {gid!r}: id must be lower-case kebab-case")
        if gid in seen:
            errors.append(f"group {gid!r}: duplicate group id")
        seen.add(gid)
        if g.get("role") not in ROLES:
            errors.append(f"group {gid!r}: role must be one of {', '.join(ROLES)}")
    cols = [g["id"] for g in groups_by_role(cfg, *COLUMN_ROLES)]
    if not cols:
        errors.append("groups: no group with role stack or loop")
    for g in groups_by_role(cfg, "flows"):
        between = g.get("between", [])
        if len(between) != 2 or not all(b in cols for b in between):
            errors.append(f"group {g.get('id')!r}: between must name two stack or loop groups")
        elif cols.index(between[1]) <= cols.index(between[0]):
            errors.append(f"group {g.get('id')!r}: the groups in between must be in column "
                          "order, the first on the left")
        for row_id, d in g.get("directions", {}).items():
            if d not in ("forward", "back"):
                errors.append(f"group {g.get('id')!r}: direction of {row_id} must be "
                              "forward or back")
    fids: set[str] = set()
    taken = set(BASE_COLUMNS)
    for f in cfg["facets"]:
        fid = f.get("id", "")
        where = f"facet {fid!r}"
        if not ID_RE.match(fid) or fid == "logical":
            errors.append(f"{where}: id must be lower-case kebab-case and not 'logical'")
        if fid in fids:
            errors.append(f"{where}: duplicate facet id")
        fids.add(fid)
        if f.get("kind") not in KINDS:
            errors.append(f"{where}: kind must be one of {', '.join(KINDS)}")
        col = f.get("column", "")
        if not ID_RE.match(col) or col in taken:
            errors.append(f"{where}: column clashes with another column or is not kebab-case")
        taken.add(col)
        values = f.get("values", [])
        if not values:
            errors.append(f"{where}: no values")
        codes = [v.get("code", "") for v in values]
        for code in codes:
            if not code or codes.count(code) > 1 or "," in code or "|" in code:
                errors.append(f"{where}: duplicate value or bad code {code!r}")
        for v in values:
            if not v.get("label"):
                errors.append(f"{where}: value {v.get('code')!r} has no label")
            if f.get("kind") == "colour":
                if "colour" not in v:
                    errors.append(f"{where}: value {v.get('code')!r} has no colour")
                elif not COLOUR_RE.match(v["colour"]):
                    errors.append(f"{where}: colour must be c1 to c6 or n, a hue and a "
                                  f"percentage ('c3 40%'), or plain; {v['colour']!r}")
                if not v.get("tag"):
                    errors.append(f"{where}: value {v.get('code')!r} has no tag")
        if f.get("kind") == "colour" and f.get("parent") not in (None, *PARENT_RULES):
            errors.append(f"{where}: parent must be first-of-children, same-or-mixed "
                          "or left out")
        if f.get("parent") == "same-or-mixed" and f.get("mixed") not in codes:
            errors.append(f"{where}: mixed must be one of the facet's values")
    for name, repo in cfg.get("repos", {}).items():
        if not ID_RE.match(name):
            errors.append(f"repo {name!r}: the name must be lower-case kebab-case")
        if not isinstance(repo, dict) or not repo.get("path") or not repo.get("url"):
            errors.append(f"repo {name!r}: give a path (the checkout, from the corpus root) "
                          "and a url (the address of a file is url + its path)")
        elif not repo["url"].endswith("/"):
            errors.append(f"repo {name!r}: the url must end with /")
    names = cfg.get("names")
    if names:
        for gid in names.get("tables", {}):
            if gid not in cols:
                errors.append(f"names: unknown group in names: {gid!r}")
    return errors


# --------------------------------------------------------------------------- #
# the table and its check
# --------------------------------------------------------------------------- #

def load(path: Path, cfg: dict) -> list[dict]:
    cols = columns(cfg)
    rows = []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].split("\t") != cols:
        raise SystemExit(f"{path.name}: the first row must be: " + "\t".join(cols))
    for no, line in enumerate(lines[1:], start=2):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != len(cols):
            raise SystemExit(f"{path.name}:{no}: {len(cells)} columns, expected {len(cols)}")
        row = dict(zip(cols, (c.strip() for c in cells)))
        row["no"] = f"{path.name}:{no}"
        rows.append(row)
    derive(rows, cfg)
    return rows


def derive(rows: list[dict], cfg: dict) -> None:
    """Fill a parent's blank facet cells from its children, in a stack or
    loop group below depth 0: a placement takes the union of the children's
    places, in the config's value order; a colour facet with a parent rule
    takes the value that rule gives (see parent_value). A filled cell stays
    as written and the check holds it to the same rule."""
    ids = {r["id"]: r for r in rows}
    role = {g["id"]: g["role"] for g in cfg["groups"]}
    kids: dict[str, list[dict]] = {}
    for r in rows:
        kids.setdefault(r["parent"], []).append(r)
    facets = [f for f in cfg["facets"]
              if f["kind"] == "placement" or f.get("parent") in PARENT_RULES]

    def fill(r: dict, seen: frozenset) -> None:
        if r["id"] in seen:
            return
        children = kids.get(r["id"], [])
        for c in children:
            fill(c, seen | {r["id"]})
        if not r["parent"] or not children or role.get(group_of(r, ids)) not in COLUMN_ROLES:
            return
        for f in facets:
            col, order = f["column"], [v["code"] for v in f["values"]]
            if r[col]:
                continue
            if f["kind"] == "placement":
                have = {x for c in children for x in values_of(c, col)}
                r[col] = ",".join([x for x in order if x in have]
                                  + sorted(have - set(order)))
            else:
                r[col] = parent_value(f, children)

    for r in rows:
        if not r["parent"] or r["parent"] not in ids:
            fill(r, frozenset())


def parent_value(f: dict, children: list[dict]) -> str:
    """The value a colour facet's parent rule gives a parent: the first of
    its children's values, in the value order ("first-of-children"), or
    their one value when they all agree and the facet's "mixed" value when
    they differ ("same-or-mixed"). Empty when no child has a value."""
    col, order = f["column"], [v["code"] for v in f["values"]]
    vals = [c[col] for c in children if c[col] in order]
    if not vals:
        return ""
    if f.get("parent") == "same-or-mixed":
        return vals[0] if len(set(vals)) == 1 else f["mixed"]
    return min(vals, key=order.index)


def report_names(path: Path, parts_header: str = "Parts") -> dict[str, dict[str, list[str]]]:
    """The report's tables whose second header is `parts_header`, by their
    first header ("Layer", "Block"): each row's name and its parts, in order."""
    out: dict[str, dict[str, list[str]]] = {}
    table: dict[str, list[str]] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if not m:
            table = None
            continue
        if set(m.group(1)) <= set("-: "):
            continue
        if m.group(2) == parts_header:
            table = out.setdefault(m.group(1), {})
            continue
        if table is not None:
            name, parts = (re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", c) for c in m.groups())
            table[name] = [p.strip() for p in parts.split(",")]
    return out


def github_id(text: str) -> str:
    """The anchor GitHub gives a Markdown heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1), text)     # links
    text = re.sub(r"<[^>]+>", "", text)                         # tags
    text = text.strip().lower()
    text = "".join(ch for ch in text if ch.isalnum() or ch in " -_")
    return text.replace(" ", "-")


def repo_headings(path: Path) -> tuple[str, dict[str, str]]:
    """A repository document's title (front matter, else its first heading)
    and its headings by GitHub anchor, numbered -1, -2 when repeated."""
    text = path.read_text(encoding="utf-8")
    title = ""
    fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if fm:
        m = re.search(r"^title:\s*(.+?)\s*$", fm.group(1), re.M)
        if m:
            title = m.group(1).strip().strip("\"'")
        text = text[fm.end():]
    heads: dict[str, str] = {}
    fenced = False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        m = None if fenced else HEADING_RE.match(line)
        if not m:
            continue
        label = m.group(2).replace("`", "")
        label = re.sub(r"(\*\*|\*|__)", "", label)
        title = title or label
        base = github_id(label)
        ident, n = base, 0
        while ident in heads:
            n += 1
            ident = f"{base}-{n}"
        heads[ident] = label
    return title or path.stem, heads


def check_repo_link(r: dict, cfg: dict, root: Path) -> str | None:
    """Check a name:path#anchor link and set the row's href and where.
    Returns an error, or None."""
    m = REPO_LINK_RE.match(r["link"])
    name, rel, frag = m.group(1), m.group(2), m.group(3) or ""
    repo = cfg.get("repos", {}).get(name)
    if not repo:
        return f"unknown repo {name!r}; name it under repos in the config"
    checkout = (root / repo["path"]).resolve()
    if not checkout.is_dir():
        return f"repo {name!r}: no checkout at {repo['path']}"
    src = checkout / rel
    if not src.is_file():
        return f"repo {name!r} has no file {rel}"
    if src.suffix.lower() == ".md":
        title, heads = repo_headings(src)
        if frag and frag not in heads:
            return f"{name}:{rel} has no heading #{frag}"
        r["where"] = short_title(title) + (f" › {heads[frag]}" if frag else "")
    else:
        if frag and not LINE_ANCHOR_RE.match(frag):
            return f"{name}:{rel}: a code link takes a line anchor (#L12 or #L12-L30), not #{frag}"
        r["where"] = rel
    r["href"] = repo["url"] + rel + (f"#{frag}" if frag else "")
    return None


def norm(s: str) -> str:
    return s.strip().lower()


def depth_of(r: dict, ids: dict[str, dict]) -> int:
    d, cur, seen = 0, r, set()
    while cur["parent"]:
        if cur["id"] in seen or cur["parent"] not in ids:
            return -1
        seen.add(cur["id"])
        cur = ids[cur["parent"]]
        d += 1
    return d


def group_of(r: dict, ids: dict[str, dict]) -> str:
    cur = r
    while cur["parent"] and cur["parent"] in ids:
        cur = ids[cur["parent"]]
    return cur["id"]


def values_of(r: dict, col: str) -> list[str]:
    return [x for x in r[col].split(",") if x]


def check(rows: list[dict], cfg: dict, content: Path,
          report: dict[str, dict[str, list[str]]] | None = None) -> list[str]:
    errors: list[str] = []
    limits = cfg["limits"]
    max_depth = len(cfg["depths"])
    role = {g["id"]: g["role"] for g in cfg["groups"]}
    ids: dict[str, dict] = {}
    for r in rows:
        where = f"{r['no']} ({r['id'] or '?'})"
        if not ID_RE.match(r["id"]):
            errors.append(f"{where}: id must be lower-case kebab-case")
        if r["id"] in ids:
            errors.append(f"{where}: duplicate id")
        ids[r["id"]] = r
    for g in cfg["groups"]:
        if g["id"] not in ids:
            errors.append(f"group {g['id']} has no row in the table")
    for r in rows:
        where = f"{r['no']} ({r['id']})"
        if r["parent"] and r["parent"] not in ids:
            errors.append(f"{where}: unknown parent {r['parent']!r}")
            r["depth"] = -1
            continue
        r["depth"] = depth_of(r, ids)
        if r["depth"] < 0:
            errors.append(f"{where}: the parents form a cycle")
            continue
        if r["depth"] > max_depth:
            errors.append(f"{where}: deeper than {cfg['depths'][-1]} (depth {r['depth']})")
        r["group"] = group_of(r, ids)
        r["role"] = role.get(r["group"], "")
        if r["depth"] == 0 and r["id"] not in role:
            errors.append(f"{where}: a row with no parent must be one of {', '.join(role)}")
        if not r["label"]:
            errors.append(f"{where}: no label")
        elif len(r["label"].split()) > limits["label_words"]:
            errors.append(f"{where}: label has more than {limits['label_words']} words")
        if r["depth"] > 0:
            if not r["line"]:
                errors.append(f"{where}: no line")
            elif len(r["line"].split()) > limits["line_words"]:
                errors.append(f"{where}: line has more than {limits['line_words']} words")
        for col in ("label", "line", "examples"):
            if MARKUP_RE.search(r[col]):
                errors.append(f"{where}: {col} holds citation or glossary markup")
        if len([e for e in r["examples"].split(";") if e.strip()]) > limits["examples"]:
            errors.append(f"{where}: more than {limits['examples']} examples")
        if r["depth"] <= 0 or r["role"] == "flows":
            continue
        for f in cfg["facets"]:
            col, codes = f["column"], [v["code"] for v in f["values"]]
            if f["kind"] == "placement":
                vals = values_of(r, col)
                if r["role"] == "band":
                    if vals:
                        errors.append(f"{where}: a {r['group']} row applies everywhere, so it "
                                      f"has no {col}")
                    continue
                if not vals:
                    errors.append(f"{where}: no {col}")
                for x in vals:
                    if x not in codes:
                        errors.append(f"{where}: {col} {x!r} is not one of {', '.join(codes)}")
                if f.get("one_at_deepest") and r["depth"] == max_depth and len(vals) != 1:
                    errors.append(f"{where}: a row at the deepest depth has exactly one place "
                                  f"in {col}")
            elif r[col] not in codes:
                errors.append(f"{where}: {col} must be one of {', '.join(codes)}")
    # A placement: a child is only where its parent is, and a parent only
    # where one of its children is. A colour facet with a parent rule: the
    # parent's value is the one the rule gives (parent_value).
    kids: dict[str, list[dict]] = {}
    for r in rows:
        kids.setdefault(r["parent"], []).append(r)
    for f in cfg["facets"]:
        col = f["column"]
        order = [v["code"] for v in f["values"]]
        for p in rows:
            if p.get("depth", -1) < 1 or p.get("role") not in COLUMN_ROLES:
                continue
            children = kids.get(p["id"], [])
            if not children:
                continue
            if f["kind"] == "placement":
                have = set(values_of(p, col))
                union: set[str] = set()
                for c in children:
                    mine = set(values_of(c, col))
                    union |= mine
                    if mine - have:
                        errors.append(f"{c['no']} ({c['id']}): {col} {', '.join(sorted(mine - have))} "
                                      f"but its parent {p['id']} does not")
                if have - union:
                    errors.append(f"{p['no']} ({p['id']}): {col} {', '.join(sorted(have - union))} "
                                  "but none of its children does")
            elif f.get("parent") in PARENT_RULES:
                want = parent_value(f, children)
                if want and p[col] in order and p[col] != want:
                    if f["parent"] == "first-of-children":
                        errors.append(f"{p['no']} ({p['id']}): {col} {p[col]} but its first "
                                      f"child value is {want}")
                    else:
                        errors.append(f"{p['no']} ({p['id']}): {col} {p[col]} but its "
                                      f"children give {want}")
    # The names under a group are the report's.
    names = cfg.get("names")
    if names:
        if report is None:
            path = content / names["report"]
            if not path.is_file():
                errors.append(f"names: no report {names['report']}")
                report = {}
            else:
                report = report_names(path, names.get("parts_header", "Parts"))
        for gid, head in names.get("tables", {}).items():
            table = report.get(head, {})
            mine = kids.get(gid, [])
            found, exp = [r["label"] for r in mine], list(table)
            if [norm(n) for n in found] != [norm(n) for n in exp]:
                errors.append(f"{gid}: the rows under it must be {exp} in that order, "
                              f"found {found}")
                continue
            for r in mine:
                parts = [p["label"] for p in kids.get(r["id"], [])]
                exp_parts = table[exp[[norm(n) for n in found].index(norm(r["label"]))]]
                if [norm(p) for p in parts] != [norm(p) for p in exp_parts]:
                    errors.append(f"{r['id']}: its parts must be {exp_parts} in that order, "
                                  f"found {parts}")
    # Links.
    cache: dict[str, tuple[str, dict]] = {}
    for r in rows:
        where = f"{r['no']} ({r['id']})"
        if not r["link"]:
            if r.get("depth", 0) >= 2 or (r.get("depth") == 1 and r.get("role") != "flows"):
                errors.append(f"{where}: no link")
            continue
        if REPO_LINK_RE.match(r["link"]):
            problem = check_repo_link(r, cfg, content.parent)
            if problem:
                errors.append(f"{where}: {problem}")
            continue
        page, _, frag = r["link"].partition("#")
        src = content / page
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


# --------------------------------------------------------------------------- #
# the page
# --------------------------------------------------------------------------- #

def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def depth_slugs(cfg: dict) -> list[str]:
    """The depth names as they appear in PNG file names ("layers")."""
    return [slug(d) for d in cfg["depths"]]


def outline(rows: list[dict], cfg: dict) -> str:
    kids: dict[str, list[dict]] = {}
    for r in rows:
        kids.setdefault(r["parent"], []).append(r)
    esc = html.escape
    facet_cols = [(f["id"], f["column"]) for f in cfg["facets"]]

    def item(r: dict) -> str:
        attrs = f' data-id="{esc(r["id"])}"'
        for fid, col in facet_cols:
            if r.get(col):
                attrs += f' data-f-{fid}="{esc(r[col])}"'
        for col in ("examples", "where"):
            if r.get(col):
                attrs += f' data-{col}="{esc(r[col])}"'
        href = r.get("href", r["link"])
        head = (f'<a href="{esc(href)}">{esc(r["label"])}</a>' if r["link"]
                else f'<span class="ad-label">{esc(r["label"])}</span>')
        out = f"<li{attrs}>{head}"
        if r["line"]:
            out += f' <span class="ad-line">{esc(r["line"])}</span>'
        children = kids.get(r["id"], [])
        if children:
            out += "<ul>" + "".join(item(c) for c in children) + "</ul>"
        return out + "</li>"

    order = [g["id"] for g in cfg["groups"]]
    tops = sorted((r for r in rows if not r["parent"]),
                  key=lambda r: order.index(r["id"]) if r["id"] in order else 99)
    return "<ul>" + "".join(item(r) for r in tops) + "</ul>"


def script_config(cfg: dict) -> dict:
    """What the drawing script needs: depths, groups, the logical view and
    the facets. The report check and the page text stay here."""
    return {"depths": cfg["depths"], "groups": cfg["groups"], "logical": cfg["logical"],
            "facets": [{k: v for k, v in f.items() if k != "caption"} for f in cfg["facets"]]}


def colour_rule(spec: str) -> str:
    m = COLOUR_RE.match(spec)
    if spec == "plain":
        return "fill: var(--surface); background: var(--surface); stroke-dasharray: 4 3;"
    if m.group(1):
        hue = m.group(1)
        return (f"fill: var(--{hue}-tint); background: var(--{hue}-tint); "
                f"stroke: var(--{hue}-line);")
    mix = f"color-mix(in srgb, var(--{m.group(2)}) {m.group(3)}%, var(--surface))"
    return f"fill: {mix}; background: {mix};"


def colour_css(cfg: dict) -> str:
    """One rule per value of each colour facet, for its boxes and its legend
    swatch. Colours come from the site's tokens only."""
    out = []
    for f in cfg["facets"]:
        if f["kind"] != "colour":
            continue
        for i, v in enumerate(f["values"]):
            cls = f"k-{f['id']}-{i}"
            out.append(f".ad-svg .{cls} > .ad-rect, .ad-sw.{cls} {{ {colour_rule(v['colour'])} }}")
    return "\n".join(out)


def yaml_scalar(text: str) -> str:
    if re.search(r"^[\s\"'\[{>|*&!%@`#-]|: | #|:$", text):
        return json.dumps(text, ensure_ascii=False)
    return text


def page(rows: list[dict], cfg: dict, updated: str, pngs: list[dict] | None = None,
         root: Path = ROOT) -> str:
    pngs = map_pngs.load_manifest(map_pngs.manifest_path(root)) if pngs is None else pngs
    png_attr = (' data-png="img/maps/architecture-"'
                if any(r["map"] == "architecture" for r in pngs) else "")
    script = SCRIPT.read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise SystemExit(f"{SCRIPT.name} must not contain a closing script tag")
    esc = html.escape
    tabs = "".join(
        f'<button type="button" role="tab" class="ad-tab" data-depth="{d}" '
        f'aria-selected="false">{esc(t)}</button>'
        for d, t in enumerate(cfg["depths"], start=1))
    views = [("logical", cfg["logical"]["label"])] + [(f["id"], f["label"]) for f in cfg["facets"]]
    facets = "".join(
        f'<button type="button" class="ad-btn ad-facet" data-facet="{f}" '
        f'aria-pressed="false">{esc(t)}</button>' for f, t in views)
    data = esc(json.dumps(script_config(cfg), ensure_ascii=False, separators=(",", ":")))
    body = (
        f'<style>\n{colour_css(cfg)}\n</style>\n'
        f'<div class="archmap" id="archmap" data-config="{data}"{png_attr}>\n'
        '<div class="ad-bar" hidden>'
        f'<div class="ad-tabs" role="tablist" aria-label="Depth">{tabs}</div>'
        f'<div class="ad-facets" role="group" aria-label="View">{facets}</div>'
        '<div class="ad-tools">'
        '<button type="button" class="ad-btn" data-act="zout" aria-label="Zoom out">−</button>'
        '<button type="button" class="ad-btn" data-act="zin" aria-label="Zoom in">+</button>'
        '<button type="button" class="ad-btn" data-act="fit">Fit</button>'
        '<button type="button" class="ad-btn" data-act="list" aria-pressed="false">List</button>'
        '<button type="button" class="ad-btn" data-act="full" aria-pressed="false">Full screen</button>'
        '</div></div>\n'
        '<div class="ad-body"><div class="ad-view" hidden>'
        '<div class="ad-stage"><svg class="ad-svg" role="group" aria-label="Architecture diagram"></svg>'
        '<p class="ad-hint">Drag to move. Scroll, pinch or use + and − to zoom. Select a box for its detail.</p></div>'
        '<aside class="ad-panel" aria-live="polite" aria-label="Selected box"></aside>'
        '</div></div>\n'
        '<div class="ad-legend" hidden></div>\n'
        '<nav class="ad-outline" aria-label="Architecture outline">\n'
        + outline(rows, cfg) +
        '\n</nav>\n'
        '<div class="ad-tip" role="tooltip" hidden></div>\n'
        '</div>\n'
        '<script>\n' + script.rstrip() + '\n</script>\n'
    )
    p = cfg["page"]
    head = (f"---\ntitle: {yaml_scalar(p['title'])}\n"
            f"description: {yaml_scalar(p['description'])}\n"
            f"order: {p['order']}\nupdated: {updated}\ntoc: false\n---\n\n")
    intro = p["intro"].strip()
    return (head + (intro + "\n\n" if intro else "") + "```{=html}\n" + body + "```\n"
            + map_pngs.gallery("architecture", pngs))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="check the config and the table only")
    ap.add_argument("--config", type=Path, default=CONFIG,
                    help="the config (default architecture.json in the corpus root)")
    ap.add_argument("--updated", default=datetime.date.today().isoformat(),
                    help="the page's updated date (default today)")
    ap.add_argument("--source", type=Path, action="append",
                    help="a table file; repeat to join several (default: the config's table)")
    args = ap.parse_args()
    if not args.config.is_file():
        print(f"architecture: no {args.config.name}; see guides/architecture-diagram.md",
              file=sys.stderr)
        return 1
    root = args.config.resolve().parent
    content = root / "content"
    cfg = read_config(args.config)
    errors = config_errors(cfg)
    for e in errors:
        print(f"architecture: {args.config.name}: {e}", file=sys.stderr)
    if errors:
        return 1
    sources = args.source or [root / cfg["table"]]
    rows = [r for s in sources for r in load(s, cfg)]
    errors = check(rows, cfg, content)
    for e in errors:
        print(f"architecture: {e}", file=sys.stderr)
    if errors:
        return 1
    counts = [sum(1 for r in rows if r.get("depth") == d) for d in range(len(cfg["depths"]) + 1)]
    if args.check:
        print(f"architecture: {len(rows)} rows (depths 0-{len(cfg['depths'])}: {counts}), no errors")
        return 0
    out = content / cfg["page"]["file"]
    out.write_text(page(rows, cfg, args.updated, root=root), encoding="utf-8", newline="\n")
    manifest = map_pngs.manifest_path(root)
    if manifest.is_file():
        for e in map_pngs.stale("architecture", map_pngs.load_manifest(manifest),
                                map_pngs.source_hash("architecture", root)):
            print(f"warning: {e}", file=sys.stderr)
    print(f"wrote {out.relative_to(root).as_posix()}: {len(rows)} rows "
          f"(depths 0-{len(cfg['depths'])}: {counts})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
