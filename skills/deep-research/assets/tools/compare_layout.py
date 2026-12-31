#!/usr/bin/env python3
"""Compare the layout of two builds of the site, page by page.

    python tools/compare_layout.py BASE_SITE HEAD_SITE [--hide 1000:.toc-rail ...]

Serves both folders on local ports and opens every page of BASE_SITE in
headless Chromium at 1400, 1000 and 390 px wide. With the window scrolled to
the top, it records for each element in the page the box (left, top, width,
height) and the computed margins, padding, line height, font size and gaps,
then reports every element whose values differ between the two builds. Run
it after a change to site.css, with a build of the commit before the change
as BASE_SITE: a change that keeps the defaults reports nothing.

`--hide WIDTH:SELECTOR` removes the matching elements from both builds at
that width before measuring, for a part of the page that is meant to change.
The folding contents (`details.toc-fold` and its `summary`) do not count as
elements, so the list's items keep their paths in a build without them.
Needs Playwright for Python with Chromium; it is a local check.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

WIDTHS = (1400, 1000, 390)
HEIGHT = 900

MEASURE_JS = """hide => {
  for (const sel of hide) document.querySelectorAll(sel).forEach(e => e.style.setProperty('display', 'none', 'important'));
  window.scrollTo(0, 0);
  const PROPS = ['marginTop', 'marginRight', 'marginBottom', 'marginLeft',
                 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft',
                 'lineHeight', 'fontSize', 'rowGap', 'columnGap', 'display'];
  const out = {};
  const r2 = v => Math.round(v * 100) / 100;
  const walk = (el, path) => {
    const counts = {};
    for (const c of el.children) {
      if (c.matches('script, style, noscript, .toc-fold > summary')) continue;
      if (c.matches('details.toc-fold')) { walk(c, path); continue; }
      const tag = c.tagName.toLowerCase();
      counts[tag] = (counts[tag] || 0) + 1;
      const p = path + '/' + tag + counts[tag];
      const b = c.getBoundingClientRect(), s = getComputedStyle(c);
      out[p] = [r2(b.left), r2(b.top + scrollY), r2(b.width), r2(b.height)].concat(PROPS.map(k => s[k]));
      walk(c, p);
    }
  };
  walk(document.body, 'body');
  return out;
}"""
FIELDS = ["left", "top", "width", "height", "margin-top", "margin-right", "margin-bottom",
          "margin-left", "padding-top", "padding-right", "padding-bottom", "padding-left",
          "line-height", "font-size", "row-gap", "column-gap", "display"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def serve(folder: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def measure(page, url: str, width: int, hide: list[str]) -> dict:
    page.set_viewport_size({"width": width, "height": HEIGHT})
    page.goto(url, wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    return page.evaluate(MEASURE_JS, hide)


def diff(a: dict, b: dict, limit: int) -> list[str]:
    lines = []
    for path in sorted(set(a) | set(b)):
        if path not in a or path not in b:
            lines.append(f"  {path}: only in {'head' if path in b else 'base'}")
        elif a[path] != b[path]:
            changed = [f"{f} {x} -> {y}" for f, x, y in zip(FIELDS, a[path], b[path]) if x != y]
            lines.append(f"  {path}: " + ", ".join(changed))
        if len(lines) >= limit:
            lines.append("  ...")
            break
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("base", type=Path)
    ap.add_argument("head", type=Path)
    ap.add_argument("--hide", action="append", default=[], metavar="WIDTH:SELECTOR")
    ap.add_argument("--pages", nargs="*", help="page paths relative to the site; default: all")
    ap.add_argument("--limit", type=int, default=12, help="differences shown per page and width")
    args = ap.parse_args()

    hide: dict[int, list[str]] = {}
    for item in args.hide:
        w, sel = item.split(":", 1)
        hide.setdefault(int(w), []).append(sel)
    pages = args.pages or sorted(p.relative_to(args.base).as_posix() for p in args.base.rglob("*.html"))
    servers = [serve(args.base), serve(args.head)]
    (_, base_url), (_, head_url) = servers
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        for rel in pages:
            differs = False
            for width in WIDTHS:
                a = measure(page, base_url + rel, width, hide.get(width, []))
                b = measure(page, head_url + rel, width, hide.get(width, []))
                lines = diff(a, b, args.limit)
                if lines:
                    failures += 1
                    differs = True
                    print(f"DIFF {rel} at {width} px ({len(a)} elements)")
                    print("\n".join(lines))
            print(f"{'DIFF' if differs else 'same'} {rel}", flush=True)
        browser.close()
    for server, _ in servers:
        server.shutdown()
    print(f"{len(pages)} pages, {len(WIDTHS)} widths, {failures} page-widths differ")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
