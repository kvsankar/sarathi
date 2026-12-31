#!/usr/bin/env python3
"""Check case-study facet tables and build the cross-case comparison page.

A corpus with case studies keeps them under content/15-case-studies/:

    content/15-case-studies/facets.tsv           # id, label, page, question
    content/15-case-studies/<NN-case>/facets.tsv # facet, status, summary, section

Each case study folder holds one main Markdown note (plus _index.md, refs.tsv,
terms.tsv, images.tsv and facets.tsv). This tool verifies that every case study
covers every corpus facet with a valid status, a concise uncited summary, a
working distinct heading anchor, and a Markdown link to each facet page, then
generates content/15-case-studies/comparison.md.

    python tools/case_studies.py           # check tables, write comparison.md
    python tools/case_studies.py --check   # check tables and comparison.md freshness
"""

from __future__ import annotations

import argparse
from datetime import date as calendar_date
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
CASES_DIR = CONTENT / "15-case-studies"
FACETS_FILE = CASES_DIR / "facets.tsv"
PAGE = CASES_DIR / "comparison.md"

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
EXPLICIT_ID_RE = re.compile(r"\s*\{#([A-Za-z0-9_.:-]+)\}\s*$")
FRONT_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
CITE_OR_GLOSS_RE = re.compile(r"\[[@?]")
CODE_RE = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]+`", re.S)
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]\n]*\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+\"[^\"]*\")?\)")
UPDATED_RE = re.compile(r"^updated:\s*(.+)$", re.M)
UNREAD_NOTE_RE = re.compile(
    r"\b(?:search excerpt|search summar|not fetched|not directly read|not read directly|summarised only)\b",
    re.I,
)
PROCESS_PROSE_RE = re.compile(r"\b(?:search excerpt|search summar(?:y|ies))\b", re.I)

MAX_SUMMARY_WORDS = 25
VALID_STATUSES = ("documented", "partial", "not-disclosed", "not-applicable")
STATUS_LABELS = {
    "documented": "Documented",
    "partial": "Partial",
    "not-disclosed": "Not disclosed",
    "not-applicable": "Not applicable",
}


def pandoc_id(text: str) -> str:
    """The identifier pandoc's auto_identifiers extension gives a heading."""
    explicit = EXPLICIT_ID_RE.search(text)
    if explicit:
        return explicit.group(1)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\{[^}]*\}", r"\1", text)
    text = re.sub(r"[*`]", "", text)
    text = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", text)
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


def parse_front_matter(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    m = FRONT_RE.match(text)
    if not m:
        return meta
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_][\w.-]*)\s*:\s*(.*)$", line.strip())
        if kv:
            val = kv.group(2).strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            meta[kv.group(1)] = val
    return meta


def headings_of(md_path: Path) -> set[str]:
    text = md_path.read_text(encoding="utf-8")
    m = FRONT_RE.match(text)
    if m:
        text = text[m.end():]
    found: set[str] = set()
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        hm = HEADING_RE.match(line)
        if not hm:
            continue
        base = pandoc_id(hm.group(2))
        ident, k = base, 0
        while ident in found:
            k += 1
            ident = f"{base}-{k}"
        found.add(ident)
    return found


def linked_pages_of(md_path: Path) -> set[Path]:
    """Resolved internal Markdown pages linked from prose in md_path."""
    text = CODE_RE.sub("", md_path.read_text(encoding="utf-8"))
    out: set[Path] = set()
    for m in MD_LINK_RE.finditer(text):
        url = m.group(1)
        if url.startswith(("http://", "https://", "#", "mailto:")):
            continue
        rel_target, _, _ = url.partition("#")
        if rel_target:
            out.add((md_path.parent / rel_target).resolve())
    return out


def read_tsv(path: Path, expected_cols: list[str], errors: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if not path.is_file():
        errors.append(f"missing {path.relative_to(ROOT).as_posix()}")
        return rows
    header_seen = False
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [c.strip() for c in line.split("\t")]
        if not header_seen and parts == expected_cols:
            header_seen = True
            continue
        header_seen = True
        if len(parts) != len(expected_cols):
            errors.append(
                f"{path.relative_to(ROOT).as_posix()} line {lineno}: "
                f"expected {len(expected_cols)} tab-separated fields, got {len(parts)}"
            )
            continue
        rows.append(dict(zip(expected_cols, parts)))
    return rows


def load_facets(errors: list[str]) -> list[dict[str, str]]:
    rows = read_tsv(FACETS_FILE, ["id", "label", "page", "question"], errors)
    seen: set[str] = set()
    heading_cache: dict[Path, set[str]] = {}
    for row in rows:
        fid = row["id"]
        if not ID_RE.fullmatch(fid):
            errors.append(f"facets.tsv: invalid facet id '{fid}'")
        elif fid in seen:
            errors.append(f"facets.tsv: duplicate facet id '{fid}'")
        seen.add(fid)
        if not row["label"]:
            errors.append(f"facets.tsv: facet '{fid}' has empty label")
        if not row["question"]:
            errors.append(f"facets.tsv: facet '{fid}' has empty question")
        page_spec = row["page"]
        rel_page, _, anchor = page_spec.partition("#")
        target = CONTENT / rel_page
        row["target_path"] = str(target.resolve())
        if not target.is_file():
            errors.append(f"facets.tsv: facet '{fid}' points to missing page '{rel_page}'")
        elif anchor:
            if target not in heading_cache:
                heading_cache[target] = headings_of(target)
            if anchor not in heading_cache[target]:
                errors.append(
                    f"facets.tsv: facet '{fid}' anchor '#{anchor}' not found in '{rel_page}'"
                )
    if not rows and FACETS_FILE.is_file():
        errors.append("facets.tsv: defines no facets")
    return rows


def discover_cases(errors: list[str]) -> list[dict]:
    cases: list[dict] = []
    if not CASES_DIR.is_dir():
        errors.append("missing content/15-case-studies/ directory")
        return cases
    for sub in sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")):
        notes = sorted(
            p for p in sub.glob("*.md")
            if p.name != "_index.md" and not p.name.startswith(".")
        )
        if not notes:
            if (sub / "facets.tsv").is_file():
                errors.append(
                    f"{sub.relative_to(ROOT).as_posix()}: has facets.tsv but no main case-study note"
                )
            continue
        if not (sub / "_index.md").is_file():
            errors.append(f"{sub.relative_to(ROOT).as_posix()}: missing _index.md")
        if len(notes) > 1:
            errors.append(
                f"{sub.relative_to(ROOT).as_posix()}: expected one main case-study note, "
                f"found {len(notes)}"
            )
        md = notes[0]
        rel_md = md.relative_to(ROOT).as_posix()
        text = md.read_text(encoding="utf-8")
        meta = parse_front_matter(text)
        if meta.get("shape", "").strip().lower() == "reference":
            errors.append(
                f"{rel_md}: case-study notes cannot use 'shape: reference' (only comparison.md may)"
            )
        title = meta.get("title") or sub.name
        short = meta.get("short_title", "").strip() or title.split(":", 1)[0].strip()
        category = meta.get("category", "").strip().lower()
        if not category:
            errors.append(f"{rel_md}: missing 'category' in front matter")
        elif not ID_RE.fullmatch(category) or category == "all":
            errors.append(
                f"{rel_md}: invalid category '{category}' "
                f"(use lower-case kebab-case, not 'all')"
            )
        try:
            order = int(meta.get("order", "999"))
        except ValueError:
            order = 999
        cases.append({
            "folder": sub,
            "id": sub.name,
            "md": md,
            "rel_from_cases": md.relative_to(CASES_DIR).as_posix(),
            "title": title,
            "short": short,
            "category": category or "uncategorised",
            "description": meta.get("description", ""),
            "order": order,
            "headings": headings_of(md),
            "linked_pages": linked_pages_of(md),
            "cells": {},
        })
    cases.sort(key=lambda c: (c["order"], c["id"]))
    return cases


def load_case_facets(facets: list[dict[str, str]], cases: list[dict], errors: list[str]) -> None:
    facet_by_id = {f["id"]: f for f in facets}
    facet_ids = [f["id"] for f in facets]
    for case in cases:
        fpath = case["folder"] / "facets.tsv"
        rows = read_tsv(fpath, ["facet", "status", "summary", "section"], errors)
        seen: set[str] = set()
        seen_sections: dict[str, str] = {}
        rel = fpath.relative_to(ROOT).as_posix()
        rel_md = case["md"].relative_to(ROOT).as_posix()
        for row in rows:
            fid = row["facet"]
            if fid not in facet_by_id:
                errors.append(f"{rel}: unknown facet '{fid}'")
                continue
            if fid in seen:
                errors.append(f"{rel}: duplicate row for facet '{fid}'")
                continue
            seen.add(fid)
            status = row["status"]
            if status not in VALID_STATUSES:
                errors.append(
                    f"{rel}: facet '{fid}' has invalid status '{status}' "
                    f"(expected one of {', '.join(VALID_STATUSES)})"
                )
            summary = row["summary"]
            if not summary:
                errors.append(f"{rel}: facet '{fid}' has empty summary")
            elif len(summary.split()) > MAX_SUMMARY_WORDS:
                errors.append(
                    f"{rel}: facet '{fid}' summary has {len(summary.split())} words, "
                    f"over {MAX_SUMMARY_WORDS} words"
                )
            if CITE_OR_GLOSS_RE.search(summary):
                errors.append(
                    f"{rel}: facet '{fid}' summary contains citation or glossary markup; "
                    f"keep citations in the linked section"
                )
            if "—" in summary:
                errors.append(f"{rel}: facet '{fid}' summary contains an em-dash")
            if ";" in summary:
                errors.append(
                    f"{rel}: facet '{fid}' summary contains a semicolon; "
                    f"use periods or commas instead"
                )
            section = row["section"].lstrip("#")
            if not section:
                errors.append(f"{rel}: facet '{fid}' has empty section anchor")
            elif section not in case["headings"]:
                errors.append(
                    f"{rel}: facet '{fid}' section '#{section}' not found in {rel_md}"
                )
            elif section in seen_sections:
                errors.append(
                    f"{rel}: facet '{fid}' reuses section '#{section}' "
                    f"already used by '{seen_sections[section]}'"
                )
            else:
                seen_sections[section] = fid
            # Check that the case study links to the corpus's home page for this facet.
            target_path = Path(facet_by_id[fid]["target_path"])
            if status != "not-applicable" and target_path not in case["linked_pages"]:
                errors.append(
                    f"{rel_md}: missing link to facet '{fid}' page "
                    f"'{facet_by_id[fid]['page']}'"
                )
            case["cells"][fid] = {
                "status": status,
                "summary": summary,
                "section": section,
            }
        missing = [fid for fid in facet_ids if fid not in seen]
        if missing:
            errors.append(f"{rel}: missing facet(s): {', '.join(missing)}")
        check_case_provenance(case, errors)


def check_case_provenance(case: dict, errors: list[str]) -> None:
    """Reject unread search-summary rows graded 'primary' and search-process
    narration in case-study prose (AGENTS.md Invariant 7)."""
    refs_path = case["folder"] / "refs.tsv"
    if refs_path.is_file():
        rel_refs = refs_path.relative_to(ROOT).as_posix()
        for lineno, raw in enumerate(refs_path.read_text(encoding="utf-8").splitlines(), 1):
            line = raw.strip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = [c.strip() for c in line.split("\t")]
            if len(parts) >= 5 and parts[1].lower() == "primary" and UNREAD_NOTE_RE.search(parts[4]):
                errors.append(
                    f"{rel_refs} line {lineno}: slug '{parts[0]}' is graded 'primary' "
                    f"but its note says it was not read directly"
                )
    rel_md = case["md"].relative_to(ROOT).as_posix()
    body = CODE_RE.sub("", case["md"].read_text(encoding="utf-8"))
    hit = PROCESS_PROSE_RE.search(body)
    if hit:
        errors.append(
            f"{rel_md}: prose narrates search process ({hit.group(0)!r}); "
            f"state secondhand evidence instead"
        )


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def render_comparison(facets: list[dict[str, str]], cases: list[dict], updated: str) -> str:
    categories: list[str] = []
    cat_counts: dict[str, int] = {}
    for c in cases:
        cat = c["category"]
        if cat not in cat_counts:
            categories.append(cat)
            cat_counts[cat] = 0
        cat_counts[cat] += 1

    status_counts = {st: 0 for st in VALID_STATUSES}
    for f in facets:
        for c in cases:
            st = c["cells"][f["id"]]["status"]
            status_counts[st] += 1
    total_cells = len(facets) * len(cases)

    cat_buttons = [
        f'<button type="button" class="cs-btn is-active" data-cat="all" '
        f'aria-pressed="true">All ({len(cases)})</button>'
    ]
    for cat in categories:
        label = cat.replace("-", " ").capitalize()
        cat_buttons.append(
            f'<button type="button" class="cs-btn" data-cat="{esc(cat)}" '
            f'aria-pressed="false">{esc(label)} ({cat_counts[cat]})</button>'
        )

    status_buttons = [
        f'<button type="button" class="cs-btn is-active" data-status="all" '
        f'aria-pressed="true">All statuses ({total_cells})</button>'
    ]
    for st in VALID_STATUSES:
        status_buttons.append(
            f'<button type="button" class="cs-btn" data-status="{esc(st)}" '
            f'aria-pressed="false">{esc(STATUS_LABELS[st])} ({status_counts[st]})</button>'
        )

    head_cells = ['<th scope="col" class="cs-facet-col">Facet</th>']
    for c in cases:
        cat_label = c["category"].replace("-", " ").capitalize()
        head_cells.append(
            f'<th scope="col" class="cs-case-col" data-cat="{esc(c["category"])}">'
            f'<a href="{esc(c["rel_from_cases"])}">{esc(c["short"])}</a>'
            f'<span class="cs-cat">{esc(cat_label)}</span></th>'
        )

    body_rows = []
    for f in facets:
        fid = f["id"]
        facet_href = "../" + f["page"]
        tds = [
            f'<th scope="row" class="cs-facet-head">'
            f'<a href="{esc(facet_href)}">{esc(f["label"])}</a>'
            f'<span class="cs-q">{esc(f["question"])}</span></th>'
        ]
        for c in cases:
            cell = c["cells"][fid]
            st = cell["status"]
            href = f'{c["rel_from_cases"]}#{cell["section"]}'
            tds.append(
                f'<td class="cs-cell" data-cat="{esc(c["category"])}" '
                f'data-status="{esc(st)}" data-case="{esc(c["short"])}">'
                f'<span class="cs-cell-case" aria-hidden="true">{esc(c["short"])}</span>'
                f'<span class="cs-badge cs-st-{esc(st)}">{esc(STATUS_LABELS[st])}</span> '
                f'<span class="cs-sum">{esc(cell["summary"])}</span> '
                f'<a class="cs-more" href="{esc(href)}">Details</a></td>'
            )
        body_rows.append("<tr>" + "".join(tds) + "</tr>")

    style = """<style>
.cs-matrix {
  --cs-doc-bg: #e7f4ec; --cs-doc-bd: #2e7d52; --cs-doc-fg: #144d2e;
  --cs-par-bg: #fdf2dc; --cs-par-bd: #a66a16; --cs-par-fg: #6b4108;
  --cs-nd-bg: #f1efea; --cs-nd-bd: #706b62; --cs-nd-fg: #45413b;
  --cs-na-bg: #f6f4f0; --cs-na-bd: #8a847b; --cs-na-fg: #514d46;
  margin: var(--block-margin, 18px) 0 28px;
}
html[data-theme="dark"] .cs-matrix {
  --cs-doc-bg: #183024; --cs-doc-bd: #4ea876; --cs-doc-fg: #b8ebd0;
  --cs-par-bg: #352714; --cs-par-bd: #d69c46; --cs-par-fg: #f7d9a6;
  --cs-nd-bg: #292730; --cs-nd-bd: #9690a0; --cs-nd-fg: #d2ceda;
  --cs-na-bg: #23212a; --cs-na-bd: #7f7a89; --cs-na-fg: #bcb8c5;
}
@media (prefers-color-scheme: dark) {
  html:not([data-theme="light"]) .cs-matrix {
    --cs-doc-bg: #183024; --cs-doc-bd: #4ea876; --cs-doc-fg: #b8ebd0;
    --cs-par-bg: #352714; --cs-par-bd: #d69c46; --cs-par-fg: #f7d9a6;
    --cs-nd-bg: #292730; --cs-nd-bd: #9690a0; --cs-nd-fg: #d2ceda;
    --cs-na-bg: #23212a; --cs-na-bd: #7f7a89; --cs-na-fg: #bcb8c5;
  }
}
.cs-controls[hidden] { display: none; }
.cs-controls { display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: center; margin-bottom: 10px; }
.cs-group { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.cs-glabel { font-size: 0.85em; color: var(--text-dim); margin-right: 2px; }
.cs-btn { font: inherit; font-size: 0.84em; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--line-strong); background: var(--surface); color: var(--text); cursor: pointer; }
.cs-btn:hover { border-color: var(--accent); background: var(--surface-2); }
.cs-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.cs-btn.is-active { background: var(--accent-soft); border-color: var(--accent); color: var(--text); font-weight: 600; }
.cs-statusline { font-size: 0.86em; color: var(--text-dim); margin: 0 0 10px; min-height: 1.3em; }
.cs-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); }
.doc table.cs-table { display: table; width: 100%; border-collapse: collapse; margin: 0; font-size: 0.88em; line-height: 1.45; background: none; }
.doc table.cs-table th, .doc table.cs-table td { border: none; border-bottom: 1px solid var(--line); border-right: 1px solid var(--line); padding: 9px 11px; vertical-align: top; text-align: left; }
.doc table.cs-table th:last-child, .doc table.cs-table td:last-child { border-right: none; }
.doc table.cs-table tbody tr:last-child th, .doc table.cs-table tbody tr:last-child td { border-bottom: none; }
.doc table.cs-table thead th { background: var(--surface-2); }
.cs-facet-col, .cs-facet-head { min-width: 170px; width: 18%; background: var(--surface-2); }
.cs-case-col { min-width: 175px; }
.cs-cat, .cs-q { display: block; font-weight: 400; font-size: 0.82em; color: var(--text-dim); margin-top: 3px; }
.cs-cell-case { display: none; font-weight: 600; font-size: 0.9em; margin-bottom: 3px; color: var(--text); }
.cs-badge { display: inline-block; font-size: 0.76em; font-weight: 600; padding: 1px 7px; border-radius: 4px; border: 1px solid var(--line-strong); margin-bottom: 4px; }
.cs-st-documented { background: var(--cs-doc-bg); border-color: var(--cs-doc-bd); color: var(--cs-doc-fg); }
.cs-st-partial { background: var(--cs-par-bg); border-color: var(--cs-par-bd); color: var(--cs-par-fg); }
.cs-st-not-disclosed { background: var(--cs-nd-bg); border-color: var(--cs-nd-bd); border-style: dashed; color: var(--cs-nd-fg); }
.cs-st-not-applicable { background: var(--cs-na-bg); border-color: var(--cs-na-bd); border-style: dotted; color: var(--cs-na-fg); }
.cs-sum { display: block; margin: 2px 0 5px; }
.cs-more { font-size: 0.84em; white-space: nowrap; }
.cs-cell.is-dim { background: var(--surface-2); }
.cs-cell.is-dim .cs-sum { color: var(--text-dim); }
.cs-hidden { display: none !important; }
@media (max-width: 640px) {
  .cs-wrap { overflow-x: visible; border: none; background: transparent; }
  .doc table.cs-table, .doc table.cs-table tbody, .doc table.cs-table tr, .doc table.cs-table th, .doc table.cs-table td { display: block; width: auto; min-width: 0; }
  .doc table.cs-table thead { display: none; }
  .doc table.cs-table tbody tr { border: 1px solid var(--line); border-radius: 6px; margin-bottom: 14px; background: var(--surface); overflow: hidden; }
  .doc table.cs-table th, .doc table.cs-table td { border-right: none; }
  .cs-cell-case { display: block; }
}
</style>"""

    script = """<script>
(function () {
  var root = document.getElementById('cs-matrix');
  if (!root) return;
  var bar = root.querySelector('.cs-controls');
  var live = root.querySelector('.cs-statusline');
  if (bar) bar.hidden = false;
  var cat = 'all', status = 'all';
  function apply() {
    root.querySelectorAll('[data-cat]').forEach(function (el) {
      if (el.tagName === 'BUTTON') return;
      var show = (cat === 'all' || el.getAttribute('data-cat') === cat);
      el.classList.toggle('cs-hidden', !show);
    });
    var visible = 0, matched = 0;
    root.querySelectorAll('td.cs-cell').forEach(function (td) {
      if (td.classList.contains('cs-hidden')) {
        td.classList.remove('is-dim');
        return;
      }
      visible++;
      var hit = (status === 'all' || td.getAttribute('data-status') === status);
      if (hit) matched++;
      td.classList.toggle('is-dim', !hit);
    });
    if (live) {
      if (status === 'all' && cat === 'all') {
        live.textContent = 'Showing all ' + visible + ' facet entries.';
      } else if (matched === 0) {
        live.textContent = 'No visible cells match this evidence status (0 of ' + visible + ').';
      } else {
        live.textContent = 'Highlighting ' + matched + ' of ' + visible + ' visible facet entries.';
      }
    }
  }
  root.addEventListener('click', function (ev) {
    var btn = ev.target.closest('button.cs-btn');
    if (!btn) return;
    if (btn.hasAttribute('data-cat')) {
      cat = btn.getAttribute('data-cat');
      root.querySelectorAll('button[data-cat]').forEach(function (b) {
        var on = b === btn;
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    } else if (btn.hasAttribute('data-status')) {
      status = btn.getAttribute('data-status');
      root.querySelectorAll('button[data-status]').forEach(function (b) {
        var on = b === btn;
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    }
    apply();
  });
  function sizeBox() {
    if (window.innerWidth <= 860) {
      root.style.width = '';
      return;
    }
    root.style.width = '';
    var left = root.getBoundingClientRect().left;
    var avail = Math.floor(document.documentElement.clientWidth - left - 24);
    if (avail > 360) {
      root.style.width = Math.min(1260, avail) + 'px';
    }
  }
  window.addEventListener('resize', sizeBox);
  if (typeof MutationObserver !== 'undefined') {
    new MutationObserver(sizeBox).observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'style'] });
  }
  sizeBox();
  apply();
})();
</script>"""

    matrix_html = (
        style + "\n"
        '<div class="cs-matrix" id="cs-matrix">\n'
        '<div class="cs-controls" hidden>'
        '<div class="cs-group"><span class="cs-glabel">Category:</span>'
        + "".join(cat_buttons) + "</div>"
        '<div class="cs-group"><span class="cs-glabel">Evidence:</span>'
        + "".join(status_buttons) + "</div>"
        "</div>\n"
        '<p class="cs-statusline" aria-live="polite"></p>\n'
        '<div class="cs-wrap"><table class="cs-table">\n'
        "<thead><tr>" + "".join(head_cells) + "</tr></thead>\n"
        "<tbody>\n" + "\n".join(body_rows) + "\n</tbody>\n"
        "</table></div>\n"
        "</div>\n"
        + script + "\n"
    )

    header = (
        "---\n"
        "title: Case study comparison\n"
        "description: Every case study mapped side by side against the facets of this corpus.\n"
        "order: 0\n"
        "status: working\n"
        f"updated: {updated}\n"
        "shape: reference\n"
        "toc: false\n"
        "---\n\n"
        "Each row is one facet of the corpus, linked to the page that treats it. "
        "Each column is one case study. Every cell states the finding in plain words, "
        "marks how far public sources document it, and links to the cited section.\n\n"
        "- **Documented:** primary or verified sources establish the key facts without major undisclosed gaps.\n"
        "- **Partial:** public sources establish some facts, while key figures, designs or approvals stay closed or secondhand.\n"
        "- **Not disclosed:** public documentation was checked and the maker does not publish this information.\n"
        "- **Not applicable:** the facet does not apply to this kind of artefact.\n\n"
        "```{=html}\n"
        + matrix_html
        + "```\n"
    )
    return header


def strip_updated(text: str) -> str:
    return UPDATED_RE.sub("updated: <DATE>", text, count=1)


def check_freshness(facets: list[dict[str, str]], cases: list[dict], errors: list[str]) -> None:
    if not PAGE.is_file():
        errors.append(
            f"missing {PAGE.relative_to(ROOT).as_posix()}; run `python tools/case_studies.py`"
        )
        return
    current = PAGE.read_text(encoding="utf-8")
    expected = render_comparison(facets, cases, "0000-00-00")
    if strip_updated(current) != strip_updated(expected):
        errors.append(
            f"{PAGE.relative_to(ROOT).as_posix()} is out of date; "
            f"run `python tools/case_studies.py`"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="check facet tables and comparison.md freshness, write nothing")
    ap.add_argument("--updated", default="", help="ISO date for comparison.md (defaults to today)")
    args = ap.parse_args()

    errors: list[str] = []
    facets = load_facets(errors)
    cases = discover_cases(errors)
    if facets and cases:
        load_case_facets(facets, cases, errors)
    elif not cases and CASES_DIR.is_dir():
        errors.append("no case study notes found under content/15-case-studies/")

    if args.check and not errors:
        check_freshness(facets, cases, errors)

    for err in errors:
        print(f"case_studies: {err}", file=sys.stderr)
    if errors:
        return 1

    if args.check:
        print(f"case studies OK: {len(cases)} case(s) across {len(facets)} facet(s)")
        return 0

    updated = args.updated or calendar_date.today().isoformat()
    PAGE.write_text(render_comparison(facets, cases, updated), encoding="utf-8", newline="\n")
    print(f"wrote {PAGE.relative_to(ROOT).as_posix()}: {len(cases)} case(s) across {len(facets)} facet(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
