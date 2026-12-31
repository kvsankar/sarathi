#!/usr/bin/env python3
"""Draw the architecture diagram and the landscape map as PNGs at full detail.

Run it after a build, with Playwright for Python and its Chromium:

    uv run --with playwright==1.58.0 python tools/figures/render_map_pngs.py

It serves site/ on a local port and opens each map page the corpus has in
headless Chromium, in the light theme. The architecture diagram gives one
PNG per tab and view, each with its legend, named
architecture-<depth>-<view>.png from architecture.json. The landscape map
gives the whole map and one PNG per theme. Every text level is shown, and
each PNG is drawn at twice the drawing's own scale, or less when a side
would pass the 16,384 px a browser captures in one image. The files go to
content/img/maps/, with manifest.tsv (sizes and a hash of each map's
sources) and images.tsv (provenance). The script then rewrites the map
pages, so their Download sections list the new files, and runs
merge_refs.py, so the corpus images.tsv lists them. Build again afterwards.
"""
from __future__ import annotations

import functools
import http.server
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import map_pngs  # noqa: E402
import architecture_map  # noqa: E402

ROOT = TOOLS.parent
SITE = ROOT / "site"
CONTENT = ROOT / "content"
FOLDER = map_pngs.folder(ROOT)
MARGIN = 32

SOURCE_NOTE = {
    "architecture": ("Drawn from architecture.tsv and architecture.json by the diagram's own "
                     "script, with every text level and the legend shown."),
    "landscape": ("Drawn from landscape.tsv by the map's own script, with every branch open."),
}

# Copy the diagram, at scale 1 and with every text level, into a plain box at
# the top left of the window, with the legend under it. The page's own
# level-of-detail style is removed, because its rules would hide text in the
# copy too, and a resize makes the page's script write new rules into it.
ARCH_EXPORT = """([depth, facet, margin]) => {
  const root = document.getElementById('archmap');
  root.querySelector('.ad-tab[data-depth="' + depth + '"]').click();
  root.querySelector('.ad-facet[data-facet="' + facet + '"]').click();
  const svg = root.querySelector('svg.ad-svg');
  const world = svg.querySelector('.ad-world');
  const b = world.getBBox();
  root.querySelectorAll('svg style').forEach(s => s.remove());
  const W = Math.ceil(b.width + 2 * margin), H = Math.ceil(b.height + 2 * margin);
  const c = svg.cloneNode(true);
  c.querySelector('.ad-world').setAttribute('transform', 'translate(' + (margin - b.x) + ',' + (margin - b.y) + ')');
  c.setAttribute('width', W); c.setAttribute('height', H);
  c.style.cssText = 'display:block;width:' + W + 'px;height:' + H + 'px;max-width:none;max-height:none';
  const legend = root.querySelector('.ad-legend').cloneNode(true);
  legend.hidden = false;
  legend.style.cssText = 'margin:0;padding:0 ' + margin + 'px ' + margin + 'px;font-size:20px;width:' + W + 'px;box-sizing:border-box';
  const wrap = document.createElement('div');
  wrap.className = root.className;
  root.id = 'archmap-page';
  wrap.id = 'archmap';
  wrap.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;margin:0;padding:0;border:0;'
    + 'width:' + W + 'px;background:#fff';
  wrap.appendChild(c); wrap.appendChild(legend);
  document.body.appendChild(wrap);
  document.documentElement.style.overflow = 'hidden';
  window.scrollTo(0, 0);
  const r = wrap.getBoundingClientRect();
  return [Math.ceil(r.width), Math.ceil(r.height)];
}"""

# Open the whole map, copy its drawing at scale 1 into a plain box at the top
# left, and close the dialog, whose backdrop would cover the copy. Returns the
# box size and, per theme, the rectangle around the theme's concepts.
LAND_EXPORT = """([margin]) => {
  const box = document.getElementById('mindmap');
  box.querySelector('.mm-bar [data-act="whole"]').click();
  const dlg = box.querySelector('dialog.mm-whole');
  const svg = dlg.querySelector('svg.mm-wsvg');
  const world = svg.querySelector('g.mm-world');
  const b = world.getBBox();
  const W = Math.ceil(b.width + 2 * margin), H = Math.ceil(b.height + 2 * margin);
  const c = svg.cloneNode(true);
  c.querySelector('g.mm-world').setAttribute('transform', 'translate(' + (margin - b.x) + ',' + (margin - b.y) + ')');
  c.setAttribute('width', W); c.setAttribute('height', H);
  c.style.cssText = 'display:block;width:' + W + 'px;height:' + H + 'px;max-width:none;max-height:none';
  dlg.close();
  const wrap = document.createElement('div');
  wrap.className = 'mindmap';
  wrap.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;margin:0;padding:0;border:0;'
    + 'width:' + W + 'px;height:' + H + 'px;background:#fff';
  wrap.appendChild(c);
  document.body.appendChild(wrap);
  document.documentElement.style.overflow = 'hidden';
  window.scrollTo(0, 0);
  const themes = [];
  box.querySelectorAll('.mm-outline > ul > li > ul > li[data-id]').forEach(li => {
    const ids = [li.getAttribute('data-id')].concat(
      Array.from(li.querySelectorAll('li[data-id]')).map(x => x.getAttribute('data-id')));
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    ids.forEach(id => {
      const g = c.querySelector('g.mm-node[data-id="' + id + '"]');
      if (!g) return;
      const r = g.getBoundingClientRect();
      x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top);
      x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom);
    });
    const head = li.querySelector(':scope > a, :scope > .mm-label');
    themes.push({ id: li.getAttribute('data-id'), label: head.textContent.trim(), count: ids.length,
      x: Math.max(0, Math.floor(x0 - margin)), y: Math.max(0, Math.floor(y0 - margin)),
      x1: Math.min(W, Math.ceil(x1 + margin)), y1: Math.min(H, Math.ceil(y1 + margin)) });
  });
  return { w: W, h: H, total: box.querySelectorAll('.mm-outline li[data-id]').length, themes: themes };
}"""


def serve(directory: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass
    handler = functools.partial(Quiet, directory=str(directory))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"


def new_page(browser, scale: float):
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000},
                              device_scale_factor=scale, color_scheme="light")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    return ctx, page, errors


def shoot(page, path: Path, w: int, h: int, clip: dict | None = None) -> None:
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_timeout(200)
    page.screenshot(path=str(path), clip=clip or {"x": 0, "y": 0, "width": w, "height": h})


def row(name: str, path: Path, title: str, caption: str, source: str) -> dict:
    w, h = map_pngs.png_size(path)
    return {"file": path.relative_to(CONTENT).as_posix(), "map": name, "title": title,
            "caption": caption, "width": str(w), "height": str(h),
            "bytes": str(path.stat().st_size), "source": source}


def open_map(browser, url: str, ready: str, export: str, args: list, scale: float):
    ctx, page, errors = new_page(browser, scale)
    page.goto(url)
    page.wait_for_selector(ready)
    return ctx, page, errors, page.evaluate(export, args)


def render_architecture(browser, base: str, info: dict) -> list[dict]:
    cfg = architecture_map.read_config(ROOT / "architecture.json")
    depths = cfg["depths"]
    views = [("logical", cfg["logical"]["label"], cfg["logical"]["caption"])] + [
        (f["id"], f["label"], f["caption"]) for f in cfg["facets"]]
    source = map_pngs.source_hash("architecture", ROOT)
    rows = []
    for d, (dlabel, dname) in enumerate(zip(depths, architecture_map.depth_slugs(cfg)), start=1):
        for facet, flabel, fdesc in views:
            ctx, page, errors, (w, h) = open_map(browser, base + info["page"], "#archmap .ad-world",
                                                ARCH_EXPORT, [d, facet, MARGIN], map_pngs.SCALE)
            scale = map_pngs.scale_for(w, h)
            if scale != map_pngs.SCALE:
                ctx.close()
                ctx, page, errors, (w, h) = open_map(browser, base + info["page"], "#archmap .ad-world",
                                                    ARCH_EXPORT, [d, facet, MARGIN], scale)
            path = FOLDER / f"architecture-{dname}-{facet}.png"
            shoot(page, path, w, h)
            if errors:
                raise SystemExit(f"architecture {dname}/{facet}: page errors: {errors}")
            ctx.close()
            rows.append(row("architecture", path, f"Architecture: {dlabel}, {flabel}",
                            f"The {dlabel} tab in the {flabel} view: {fdesc}.", source))
            print(f"  {path.name}: {rows[-1]['width']} x {rows[-1]['height']} px"
                  + (f" (scale {scale})" if scale != map_pngs.SCALE else ""))
    return rows


def render_landscape(browser, base: str, info: dict) -> list[dict]:
    source = map_pngs.source_hash("landscape", ROOT)
    ctx, page, errors, got = open_map(browser, base + info["page"], "#mindmap .mm-svg g",
                                      LAND_EXPORT, [MARGIN], map_pngs.SCALE)
    scale = map_pngs.scale_for(got["w"], got["h"])
    if scale != map_pngs.SCALE:
        ctx.close()
        ctx, page, errors, got = open_map(browser, base + info["page"], "#mindmap .mm-svg g",
                                          LAND_EXPORT, [MARGIN], scale)
    rows = []
    path = FOLDER / "landscape-whole.png"
    shoot(page, path, got["w"], got["h"])
    rows.append(row("landscape", path, "Landscape map: all concepts",
                    f"The whole map: all {got['total']} concepts, with every branch open.", source))
    for t in got["themes"]:
        path = FOLDER / f"landscape-{t['id'].removeprefix('t-')}.png"
        clip = {"x": t["x"], "y": t["y"], "width": t["x1"] - t["x"], "height": t["y1"] - t["y"]}
        shoot(page, path, got["w"], got["h"], clip)
        rows.append(row("landscape", path, f"Landscape map: {t['label']}",
                        f"The theme \"{t['label']}\" with its {t['count'] - 1} concepts.", source))
    if errors:
        raise SystemExit(f"landscape: page errors: {errors}")
    ctx.close()
    for r in rows:
        print(f"  {Path(r['file']).name}: {r['width']} x {r['height']} px")
    return rows


def write_images_tsv(rows: list[dict]) -> None:
    lines = ["# path\tkind\tlicence\tsource\tnote\ttitle"]
    for r in rows:
        lines.append("\t".join([r["file"], "own", "Original generated image",
                                "tools/figures/render_map_pngs.py", SOURCE_NOTE[r["map"]], r["title"]]))
    (FOLDER / "images.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    found = map_pngs.maps(ROOT)
    if not found:
        print("error: this corpus has no map (architecture.json or landscape.tsv)", file=sys.stderr)
        return 1
    for name, info in found.items():
        if not (SITE / info["page"]).is_file():
            print(f"error: {SITE / info['page']} missing; build the site first", file=sys.stderr)
            return 1
    FOLDER.mkdir(parents=True, exist_ok=True)
    httpd, base = serve(SITE)
    rows: list[dict] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            if "architecture" in found:
                print("architecture diagram:")
                rows += render_architecture(browser, base, found["architecture"])
            if "landscape" in found:
                print("landscape map:")
                rows += render_landscape(browser, base, found["landscape"])
            browser.close()
    finally:
        httpd.shutdown()
    keep = {CONTENT / r["file"] for r in rows}
    for old in FOLDER.glob("*.png"):
        if old not in keep:
            old.unlink()
    map_pngs.write_manifest(rows, map_pngs.manifest_path(ROOT))
    write_images_tsv(rows)
    scripts = {"architecture": "architecture_map.py", "landscape": "landscape_map.py"}
    for name in found:
        subprocess.run([sys.executable, str(TOOLS / scripts[name])], check=True, cwd=ROOT)
    # The PNGs' provenance rows go into the corpus images.tsv now, so the
    # build that follows finds them.
    subprocess.run([sys.executable, str(TOOLS / "merge_refs.py")], check=True, cwd=ROOT)
    print(f"wrote {len(rows)} PNGs to {FOLDER.relative_to(ROOT).as_posix()}; build again")
    return 0


if __name__ == "__main__":
    sys.exit(main())
