/* Architecture diagram: draws the outline written by tools/architecture_map.py,
   as architecture.json describes it (the page carries the config in
   data-config). One tab per depth, one view per facet, pan and zoom, and text
   that appears as the boxes grow on screen, like the labels of a map. No
   dependencies; the page works from file://. The styles are the .ad-* rules
   in site.css; the page writes the colours of the colour facets.
   guides/architecture-diagram.md has the method. */
(function () {
  "use strict";
  var root = document.getElementById("archmap");
  if (!root || !window.SVGElement || !document.createElement("canvas").getContext) return;
  var NS = "http://www.w3.org/2000/svg";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var bar = root.querySelector(".ad-bar"), view = root.querySelector(".ad-view");
  var stage = root.querySelector(".ad-stage"), svg = root.querySelector(".ad-svg");
  var panel = root.querySelector(".ad-panel"), legend = root.querySelector(".ad-legend");
  var outlineEl = root.querySelector(".ad-outline"), tip = root.querySelector(".ad-tip");

  var CFG;
  try { CFG = JSON.parse(root.getAttribute("data-config") || "{}"); } catch (err) { return; }
  var DEPTHS = CFG.depths || ["Layers", "Parts", "Components"], MAXD = DEPTHS.length;
  var GROUPS = CFG.groups || [], ROLE = {}, GROUP = {};
  GROUPS.forEach(function (g) { ROLE[g.id] = g.role; GROUP[g.id] = g; });
  // Each facet, with its values by code: label, tag and place in the order.
  var FACETS = {}, FACET_ORDER = [];
  (CFG.facets || []).forEach(function (f) {
    f.byCode = {};
    f.values.forEach(function (v, i) { v.index = i; f.byCode[v.code] = v; });
    FACETS[f.id] = f; FACET_ORDER.push(f);
  });
  var LOGICAL = CFG.logical || { label: "Logical", legend: "" };

  /* ---- the outline as a tree ---- */
  var byId = {}, tops = {};
  function kidsOf(el, sel) {
    return Array.prototype.filter.call(el.children, function (c) { return c.matches(sel); });
  }
  function read(li, parent, depth) {
    var a = kidsOf(li, "a")[0], lab = kidsOf(li, ".ad-label")[0], ln = kidsOf(li, ".ad-line")[0];
    var n = {
      id: li.getAttribute("data-id"), label: (a || lab).textContent.trim(),
      href: a ? a.getAttribute("href") : "", line: ln ? ln.textContent.trim() : "",
      where: li.getAttribute("data-where") || "", vals: {},
      examples: (li.getAttribute("data-examples") || "").split(";").map(function (s) { return s.trim(); }).filter(Boolean),
      parent: parent, depth: depth, kids: []
    };
    n.group = parent ? parent.group : n.id;
    n.role = ROLE[n.group] || "";
    FACET_ORDER.forEach(function (f) {
      var v = li.getAttribute("data-f-" + f.id) || "";
      n.vals[f.id] = f.kind === "placement" ? v.split(",").filter(Boolean) : v;
    });
    byId[n.id] = n;
    var ul = kidsOf(li, "ul")[0];
    if (ul) kidsOf(ul, "li").forEach(function (c) { n.kids.push(read(c, n, depth + 1)); });
    return n;
  }
  var topUl = kidsOf(outlineEl, "ul")[0];
  if (!topUl) return;
  kidsOf(topUl, "li").forEach(function (li) { var n = read(li, null, 0); tops[n.id] = n; });
  // The columns of the logical view, left to right: the stack and loop groups.
  var COLUMNS = GROUPS.filter(function (g) { return (g.role === "stack" || g.role === "loop") && tops[g.id]; })
    .map(function (g) { return tops[g.id]; });
  if (!COLUMNS.length) return;

  /* ---- measuring and wrapping text ---- */
  var ctx = document.createElement("canvas").getContext("2d");
  var family = getComputedStyle(root).fontFamily || "sans-serif";
  var wrapCache = {};
  function wrap(text, size, weight, maxW) {
    var key = text + "|" + size + "|" + weight + "|" + Math.round(maxW);
    if (wrapCache[key]) return wrapCache[key];
    ctx.font = weight + " " + size + "px " + family;
    var lines = [], cur = "";
    text.split(/\s+/).forEach(function (w) {
      if (!w) return;
      var t = cur ? cur + " " + w : w;
      if (cur && ctx.measureText(t).width > maxW) { lines.push(cur); cur = w; } else cur = t;
    });
    if (cur) lines.push(cur);
    return (wrapCache[key] = lines);
  }
  /* A title wraps at spaces only, so one word wider than the box would run
     past its edge. Such a title gets a smaller font, just small enough for
     its longest word to fit, and never smaller than floor. */
  function fitSize(text, size, weight, maxW, floor) {
    ctx.font = weight + " " + size + "px " + family;
    var widest = 0;
    text.split(/\s+/).forEach(function (w) { widest = Math.max(widest, ctx.measureText(w).width); });
    if (widest <= maxW) return size;
    return Math.max(floor, Math.floor(size * maxW / widest * 100) / 100);
  }

  /* Sizes in world units, per depth tab. A text shows when its size on
     screen reaches MIN_LABEL (names) or MIN_TEXT (lines, examples). */
  var T = {
    1: { leafW: 360, lab: 28, line: 14, ex: 12, pad: 16, gap: 14, band: 34, box: 26, group: 32, hw: 260, flowW: 240, flow: 22 },
    2: { leafW: 220, lab: 26, line: 12, ex: 10.5, pad: 12, gap: 12, band: 36, box: 24, group: 48, hw: 260, flowW: 300, flow: 22 },
    3: { leafW: 170, lab: 15, line: 10, ex: 9, pad: 9, gap: 9, band: 54, box: 40, group: 74, hw: 360, flowW: 460, flow: 34 }
  };
  var MIN_LABEL = 8, MIN_TEXT = 9.5, MIN_TAG = 7, TAG = 0.78, STRETCH = 1.5;

  var depth = 1, facet = "logical", sel = null, t = T[1];

  /* A colour view puts a tag at the top right of each box; the name wraps
     short of it, or starts below it (labelLines). */
  function colourValue(n) {
    var f = FACETS[facet];
    return f && f.kind === "colour" ? f.byCode[n.vals[facet]] || null : null;
  }
  function tagText(n) {
    var v = colourValue(n);
    return v ? v.tag || "" : "";
  }
  function tagW(n) {
    var tag = tagText(n);
    if (!tag) return 0;
    var ts = t.lab * TAG;
    ctx.font = "600 " + ts + "px " + family;
    return ctx.measureText(tag).width + ts * 0.9;
  }
  /* The name's lines beside the tag, or, when one of its words is too long
     to fit there, below the tag at the full width. dy is the drop. */
  function labelLines(n, inner) {
    var tw = tagW(n), room = inner - (tw ? tw + t.pad * 0.6 : 0);
    if (tw) {
      ctx.font = "600 " + t.lab + "px " + family;
      var long = n.label.split(/\s+/).some(function (w) { return ctx.measureText(w).width > room; });
      if (long) return { lines: wrap(n.label, t.lab, 600, inner), dy: t.lab * 1.4 };
    }
    return { lines: wrap(n.label, t.lab, 600, room), dy: 0 };
  }
  function leafNeedH(n, w) {
    var inner = w - 2 * t.pad, h = t.pad, lab = labelLines(n, inner);
    h += lab.dy + lab.lines.length * t.lab * 1.2;
    if (n.line) h += t.lab * 0.3 + wrap(n.line, t.line, 400, inner).length * t.line * 1.35;
    if (n.examples.length) h += t.line * 0.45 + wrap(n.examples.join(" · "), t.ex, 400, inner).length * t.ex * 1.35;
    return h + t.pad;
  }
  function gridShape(count) {
    var rows = Math.max(1, Math.round(Math.sqrt(count / 2.2)));
    return { rows: rows, cols: Math.ceil(count / rows) };
  }

  /* ---- layout specs: natural width, needed height for a width, placement ---- */
  var items = [];
  function Leaf(n) {
    return {
      natW: function () { return t.leafW; },
      needH: function (w) { return leafNeedH(n, w); },
      place: function (x, y, w, h) { items.push({ kind: "leaf", node: n, x: x, y: y, w: w, h: h }); }
    };
  }
  function Box(title, node, leaves, oneRow) {
    var g = oneRow ? { rows: 1, cols: leaves.length } : gridShape(leaves.length);
    function cellW(w) { return (w - 2 * t.pad - (g.cols - 1) * t.gap) / g.cols; }
    function headH(w) { return wrap(title, t.box, 650, w - 2 * t.pad).length * t.box * 1.2; }
    function rowHs(w) {
      var cw = cellW(w), hs = [];
      for (var r = 0; r < g.rows; r++) {
        var m = 0;
        for (var c = 0; c < g.cols; c++) { var i = r * g.cols + c; if (i < leaves.length) m = Math.max(m, leaves[i].needH(cw)); }
        hs.push(m);
      }
      return hs;
    }
    return {
      natW: function () { return g.cols * t.leafW + (g.cols - 1) * t.gap + 2 * t.pad; },
      needH: function (w) {
        var hs = rowHs(w);
        return t.pad + headH(w) + t.gap + hs.reduce(function (a, b) { return a + b; }, 0) + (g.rows - 1) * t.gap + t.pad;
      },
      place: function (x, y, w, h) {
        items.push({ kind: "box", node: node, title: title, x: x, y: y, w: w, h: h });
        var cw = cellW(w), hs = rowHs(w), yy = y + t.pad + headH(w) + t.gap;
        for (var r = 0; r < g.rows; r++) {
          for (var c = 0; c < g.cols; c++) {
            var i = r * g.cols + c;
            if (i < leaves.length) leaves[i].place(x + t.pad + c * (cw + t.gap), yy, cw, hs[r]);
          }
          yy += hs[r] + t.gap;
        }
      }
    };
  }
  function Band(title, node, kids) {
    function widths(w) {
      var nat = kids.map(function (k) { return k.natW(); });
      var sum = nat.reduce(function (a, b) { return a + b; }, 0);
      var avail = w - t.hw - 2 * t.pad - (kids.length - 1) * t.gap;
      var s = Math.min(STRETCH, avail / sum);
      return nat.map(function (v) { return v * s; });
    }
    function headH() { return wrap(title, t.band, 650, t.hw - 2 * t.pad).length * t.band * 1.15; }
    return {
      natW: function () {
        return t.hw + kids.reduce(function (a, k) { return a + k.natW(); }, 0) + (kids.length - 1) * t.gap + 2 * t.pad;
      },
      needH: function (w) {
        var ws = widths(w), m = headH();
        kids.forEach(function (k, i) { m = Math.max(m, k.needH(ws[i])); });
        return m + 2 * t.pad;
      },
      place: function (x, y, w, h) {
        items.push({ kind: "band", node: node, title: title, x: x, y: y, w: w, h: h });
        var ws = widths(w), xx = x + t.pad + t.hw;
        kids.forEach(function (k, i) { k.place(xx, y + t.pad, ws[i], h - 2 * t.pad); xx += ws[i] + t.gap; });
      }
    };
  }
  function Column(title, node, kids) {
    return {
      natW: function () {
        ctx.font = "700 " + t.group + "px " + family;
        return Math.max.apply(null, kids.map(function (k) { return k.natW(); }).concat([ctx.measureText(title).width]));
      },
      place: function (x, y, w) {
        items.push({ kind: "title", node: node, title: title, x: x, y: y, w: w, h: t.group * 1.2 });
        var yy = y + t.group * 1.5;
        kids.forEach(function (k) { var h = k.needH(w); k.place(x, yy, w, h); yy += h + t.gap * 1.5; });
        return yy - y;
      }
    };
  }

  function unit(n) {   // a layer or block at the current depth
    if (depth === 1 || !n.kids.length) return Leaf(n);
    return Band(n.label, n, n.kids.map(function (p) {
      if (depth === 2 || !p.kids.length) return Leaf(p);
      return Box(p.label, p, p.kids.map(Leaf));
    }));
  }
  function bandUnit(c) {   // a group that applies across all the columns
    if (depth === 1) return Box(c.label, c, c.kids.map(Leaf), true);
    return Band(c.label, c, c.kids.map(function (n) {
      if (depth === 1 || !n.kids.length) return Leaf(n);
      return Box(n.label, n, n.kids.map(Leaf));
    }));
  }
  function flowsBetween(a, b) {
    return GROUPS.filter(function (g) {
      return g.role === "flows" && tops[g.id] && g.between && g.between[0] === a && g.between[1] === b;
    });
  }

  function layoutLogical() {
    // The columns, left to right, with room for the flows between two of them.
    var x = 0, placed = [];
    COLUMNS.forEach(function (c, i) {
      if (i) x += flowsBetween(COLUMNS[i - 1].id, c.id).length ? t.flowW : t.gap * 6;
      var col = Column(c.label, c, c.kids.map(unit)), w = col.natW();
      placed.push({ id: c.id, x: x, w: w, h: col.place(x, 0, w) });
      x += w;
    });
    var byCol = {};
    placed.forEach(function (p) { byCol[p.id] = p; });
    // The flows, between their two columns: the first goes forward (left
    // to right), the next back, unless the config gives each a direction.
    // Between neighbours a flow is a straight arrow in the gap; between
    // columns that are not neighbours it runs in a lane of its own under
    // all the columns.
    var order = COLUMNS.map(function (c) { return c.id; }), distant = [];
    GROUPS.forEach(function (g) {
      if (g.role !== "flows" || !tops[g.id] || !g.between) return;
      var a = byCol[g.between[0]], b = byCol[g.between[1]];
      if (!a || !b) return;
      var fl = tops[g.id].kids, dirs = g.directions || {};
      var near = order.indexOf(b.id) - order.indexOf(a.id) === 1;
      var top = t.group * 1.5, mid = top + (Math.min(a.h, b.h) - top) / 2;
      fl.forEach(function (f, i) {
        var dir = dirs[f.id] ? (dirs[f.id] === "back" ? -1 : 1) : (i % 2 ? -1 : 1);
        if (!near) { distant.push({ node: f, dir: dir, a: a, b: b }); return; }
        var off = (i - (fl.length - 1) / 2) * t.flow * 6.4;
        items.push({ kind: "flow", node: f, dir: dir, x: a.x + a.w + t.gap * 2, y: mid + off,
          w: b.x - (a.x + a.w) - t.gap * 4, h: 0 });
      });
    });
    var bottom = Math.max.apply(null, placed.map(function (p) { return p.h; }));
    var y = bottom + t.gap * 2;
    // The narrowest span gets the top lane, and each lower lane starts
    // further out, so no line crosses another or a label.
    distant.sort(function (p, q) { return (p.b.x - p.a.x) - (q.b.x - q.a.x); });
    distant.forEach(function (d, k) {
      var s = k * t.gap * 3;
      var xa = d.a.x + d.a.w / 2 - s, xb = d.b.x + d.b.w / 2 + s;
      var lines = wrap(d.node.label, t.flow, 600, xb - xa - t.gap * 4);
      var lineY = y + lines.length * t.flow * 1.2 + t.flow * 0.5;
      var pts = [[xa, d.a.h], [xa, lineY], [xb, lineY], [xb, d.b.h]];
      if (d.dir < 0) pts.reverse();
      items.push({ kind: "flow", node: d.node, dir: d.dir, x: xa, y: y, w: xb - xa, h: lineY - y,
        pts: pts, lines: lines, tx: xa + t.gap * 2, ty: y });
      y = lineY + t.gap * 2;
    });
    // The bands across all the columns, under them.
    var total = x;
    GROUPS.forEach(function (g) {
      if (g.role !== "band" || !tops[g.id]) return;
      var bu = bandUnit(tops[g.id]), h = bu.needH(total);
      bu.place(0, y, total, h);
      y += h + t.gap * 2;
    });
  }

  function layoutPlacement(f) {   // one band per place, in the facet's order
    var bands = [];
    f.values.forEach(function (v) {
      var code = v.code, groups = [];
      COLUMNS.forEach(function (top) {
        top.kids.forEach(function (layer) {
          if (layer.vals[f.id].indexOf(code) < 0) return;
          if (depth === 1) { groups.push(Leaf(layer)); return; }
          var found = [];
          (function walk(n) {
            if (n.depth === depth || (!n.kids.length && n.depth < depth)) {
              if (n.vals[f.id].indexOf(code) >= 0) found.push(n);
              return;
            }
            n.kids.forEach(walk);
          })(layer);
          if (found.length) groups.push(Box(layer.label, layer, found.map(Leaf)));
        });
      });
      if (groups.length) bands.push(Band(v.label, null, groups));
    });
    var col = Column(f.title || f.label, null, bands);
    col.place(0, 0, col.natW());
  }

  /* ---- drawing ---- */
  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  var tiers = [];   // [{cls, kmin}]
  function tier(size, min) {
    var kmin = min / size;
    for (var i = 0; i < tiers.length; i++) if (Math.abs(tiers[i].kmin - kmin) < 1e-6) return tiers[i].cls;
    var cls = "adz" + tiers.length;
    tiers.push({ cls: cls, kmin: kmin });
    return cls;
  }
  function textBlock(parent, x, y, lines, size, weight, cls, lh, min) {
    var tx = el("text", { "class": cls + " " + tier(size, min), x: x, y: y + size * 0.93,
      "font-size": size, "font-weight": weight }, parent);
    lines.forEach(function (ln, i) {
      var sp = el("tspan", { x: x, dy: i ? size * lh : 0 }, tx);
      sp.textContent = ln;
    });
    return y + lines.length * size * lh;
  }

  var world, defs, lodStyle, focusables = [], instances = {};
  function draw() {
    items = []; tiers = []; instances = {}; focusables = [];
    if (FACETS[facet] && FACETS[facet].kind === "placement") layoutPlacement(FACETS[facet]); else layoutLogical();
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    defs = el("defs", {}, svg);
    var mk = el("marker", { id: "ad-arrow", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7,
      orient: "auto-start-reverse" }, defs);
    el("path", { d: "M0,0 L10,5 L0,10 z", "class": "ad-arrowhead" }, mk);
    world = el("g", { "class": "ad-world" }, svg);
    var bounds = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
    items.forEach(function (it) {
      bounds.x0 = Math.min(bounds.x0, it.x); bounds.y0 = Math.min(bounds.y0, it.y);
      bounds.x1 = Math.max(bounds.x1, it.x + it.w); bounds.y1 = Math.max(bounds.y1, it.y + it.h);
      if (it.kind === "title") {
        textBlock(world, it.x, it.y, [it.title], t.group, 700, "ad-gtitle", 1.2, MIN_LABEL);
      } else if (it.kind === "band" || it.kind === "box") {
        var g = el("g", { "class": "ad-" + it.kind + (it.node ? " ad-hit" : ""), "data-id": it.node ? it.node.id : null }, world);
        el("rect", { "class": "ad-rect", x: it.x, y: it.y, width: it.w, height: it.h, rx: it.kind === "band" ? 10 : 7 }, g);
        var fs = it.kind === "band" ? t.band : t.box;
        var maxW = it.kind === "band" ? t.hw - 2 * t.pad : it.w - 2 * t.pad;
        fs = fitSize(it.title, fs, 650, maxW, t.lab);
        textBlock(g, it.x + t.pad, it.y + t.pad, wrap(it.title, fs, 650, maxW), fs, 650, "ad-head", 1.15, MIN_LABEL);
        if (it.node) note(it.node, g);
      } else if (it.kind === "leaf") {
        drawLeaf(it);
      } else if (it.kind === "flow") {
        var fg = el("g", { "class": "ad-flow ad-hit", "data-id": it.node.id }, world);
        if (it.pts) {
          el("polyline", { "class": "ad-flowline", fill: "none", "marker-end": "url(#ad-arrow)",
            points: it.pts.map(function (p) { return p[0] + "," + p[1]; }).join(" ") }, fg);
          textBlock(fg, it.tx, it.ty, it.lines, t.flow, 600, "ad-flowtext", 1.2, MIN_LABEL);
          note(it.node, fg);
          return;
        }
        var x0 = it.x, x1 = it.x + it.w;
        el("line", { "class": "ad-flowline", x1: it.dir > 0 ? x0 : x1, y1: it.y, x2: it.dir > 0 ? x1 : x0, y2: it.y,
          "marker-end": "url(#ad-arrow)" }, fg);
        var lines = wrap(it.node.label, t.flow, 600, it.w);
        textBlock(fg, x0, it.y - (it.dir > 0 ? lines.length * t.flow * 1.2 + t.flow * 0.4 : -t.flow * 0.5), lines, t.flow, 600,
          "ad-flowtext", 1.2, MIN_LABEL);
        note(it.node, fg);
      }
    });
    bounds.w = bounds.x1 - bounds.x0; bounds.h = bounds.y1 - bounds.y0;
    world.bounds = bounds;
    // One class per text size: hidden while its size on screen is too small.
    lodStyle = el("style", {}, svg);
    lodStyle.shown = null;
    markSelection();
  }
  function note(n, g) { (instances[n.id] = instances[n.id] || []).push(g); }

  function drawLeaf(it) {
    var n = it.node;
    var cls = "ad-leaf ad-hit d" + n.depth;
    var cv = colourValue(n);
    if (cv) cls += " k-" + facet + "-" + cv.index;
    var g = el("g", { "class": cls, "data-id": n.id, tabindex: 0, role: "button",
      "aria-label": n.label + (n.line ? ". " + n.line : "") }, world);
    el("rect", { "class": "ad-rect", x: it.x, y: it.y, width: it.w, height: it.h, rx: 6 }, g);
    var inner = it.w - 2 * t.pad, x = it.x + t.pad, y = it.y + t.pad, tw = tagW(n), lab = labelLines(n, inner);
    y = textBlock(g, x, y + lab.dy, lab.lines, t.lab, 600, "ad-lab", 1.2, MIN_LABEL);
    var lineCls = null;
    if (n.line) {
      y += t.lab * 0.3;
      y = textBlock(g, x, y, wrap(n.line, t.line, 400, inner), t.line, 400, "ad-ln", 1.35, MIN_TEXT);
      lineCls = tier(t.line, MIN_TEXT);
    }
    if (n.examples.length) {
      y += t.line * 0.45;
      textBlock(g, x, y, wrap(n.examples.join(" · "), t.ex, 400, inner), t.ex, 400, "ad-ex", 1.35, MIN_TEXT);
    }
    if (tw) {
      var ts = t.lab * TAG, th = ts * 1.4, tx = it.x + it.w - t.pad - tw, ty = it.y + t.pad + (t.lab * 1.2 - th) / 2;
      var tg = el("g", { "class": "ad-tag " + tier(ts, MIN_TAG) }, g);
      el("rect", { x: tx, y: ty, width: tw, height: th, rx: ts * 0.3 }, tg);
      var tt = el("text", { x: tx + tw / 2, y: ty + th / 2 + ts * 0.35, "font-size": ts, "font-weight": 600,
        "text-anchor": "middle" }, tg);
      tt.textContent = tagText(n);
    }
    g.lineCls = lineCls;
    note(n, g);
    focusables.push(g);
  }

  /* ---- the view: pan and zoom ---- */
  var vx = 0, vy = 0, vk = 1, kMin = 0.05, kMax = 4, anim = 0;
  function apply() {
    if (world) world.setAttribute("transform", "translate(" + vx + "," + vy + ") scale(" + vk + ")");
    lod();
  }
  function lod() {
    if (!lodStyle) return;
    var hidden = tiers.filter(function (x) { return vk < x.kmin; }).map(function (x) { return x.cls; });
    var key = hidden.join(",");
    if (key === lodStyle.shown) return;
    lodStyle.shown = key;
    lodStyle.textContent = hidden.length ? hidden.map(function (c) { return "#archmap ." + c; }).join(",") + "{display:none}" : "";
  }
  function size() { return { w: svg.clientWidth || 800, h: svg.clientHeight || 500 }; }
  function fitTo(b, margin, kCap) {
    var s = size(), m = margin === undefined ? 24 : margin;
    var k = Math.min((s.w - 2 * m) / b.w, (s.h - 2 * m) / b.h);
    if (kCap) k = Math.min(k, kCap);
    return { k: k, x: (s.w - b.w * k) / 2 - b.x0 * k, y: (s.h - b.h * k) / 2 - b.y0 * k };
  }
  function goTo(to, instant) {
    cancelAnimationFrame(anim);
    if (instant || reduce) { vx = to.x; vy = to.y; vk = to.k; apply(); return; }
    var from = { x: vx, y: vy, k: vk }, t0 = performance.now(), dur = 260;
    (function step(now) {
      var p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      vk = from.k + (to.k - from.k) * e; vx = from.x + (to.x - from.x) * e; vy = from.y + (to.y - from.y) * e;
      apply();
      if (p < 1) anim = requestAnimationFrame(step);
    })(t0);
  }
  function fitAll(instant) {
    var to = fitTo(world.bounds, 20);
    kMin = to.k * 0.5;
    kMax = Math.max(3, to.k * 4);
    goTo(to, instant);
  }
  function zoomAt(px, py, f) {
    cancelAnimationFrame(anim);
    var k = Math.max(kMin, Math.min(kMax, vk * f));
    vx = px - (px - vx) * k / vk; vy = py - (py - vy) * k / vk; vk = k;
    apply();
  }
  function boxOf(g) {
    var r = g.querySelector(".ad-rect");
    if (!r) { var bb = g.getBBox(); return { x0: bb.x, y0: bb.y, w: bb.width, h: bb.height }; }
    return { x0: +r.getAttribute("x"), y0: +r.getAttribute("y"), w: +r.getAttribute("width"), h: +r.getAttribute("height") };
  }
  function zoomToNode(n, instant) {
    var gs = instances[n.id];
    if (!gs || !gs.length) return;
    var b = boxOf(gs[0]), s = size();
    // Leave the panel's side free when the panel is open.
    var side = !panel.hidden && s.w > 560 ? panel.offsetWidth + 20 : 0, w = s.w - side;
    var fitK = Math.min((w - 80) / b.w, (s.h - 80) / b.h);
    // Close enough to read the box's line; the box takes at most half the view.
    var readK = MIN_TEXT / t.line * 1.15;
    var k = Math.min(kMax, Math.max(readK, Math.min(fitK * 0.5, 1.6)));
    if (k > fitK) k = Math.max(fitK, Math.min(k, readK));
    goTo({ k: k, x: w / 2 - (b.x0 + b.w / 2) * k, y: s.h / 2 - (b.y0 + b.h / 2) * k }, instant);
  }
  function panIntoView(g) {
    var b = boxOf(g), s = size();
    var x0 = vx + b.x0 * vk, y0 = vy + b.y0 * vk, x1 = x0 + b.w * vk, y1 = y0 + b.h * vk;
    var labelK = MIN_LABEL / t.lab * 1.1;
    if (vk < labelK) { zoomToNode(byId[g.getAttribute("data-id")]); return; }
    if (x0 >= 0 && y0 >= 0 && x1 <= s.w && y1 <= s.h) return;
    goTo({ k: vk, x: vx + (s.w / 2 - (x0 + x1) / 2), y: vy + (s.h / 2 - (y0 + y1) / 2) });
  }

  /* Pointer: drag to pan, wheel and pinch to zoom, a tap selects. */
  var pts = {}, drag = null, pinch = null, moved = false, downOn = null;
  function local(e) { var r = svg.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  svg.addEventListener("pointerdown", function (e) {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    pts[e.pointerId] = local(e);
    var ids = Object.keys(pts);
    if (ids.length === 1) {
      drag = { p: pts[e.pointerId], x: vx, y: vy }; moved = false;
      downOn = e.target.closest ? e.target.closest(".ad-hit") : null;
    } else if (ids.length === 2) {
      var a = pts[ids[0]], b = pts[ids[1]];
      pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: vk }; moved = true;
    }
    try { svg.setPointerCapture(e.pointerId); } catch (err) { /* old browsers */ }
    hideTip();
  });
  svg.addEventListener("pointermove", function (e) {
    if (!pts[e.pointerId]) { hover(e); return; }
    pts[e.pointerId] = local(e);
    var ids = Object.keys(pts);
    if (pinch && ids.length >= 2) {
      var a = pts[ids[0]], b = pts[ids[1]];
      var d = Math.hypot(a.x - b.x, a.y - b.y), f = (pinch.k * d / pinch.d) / vk;
      zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, f);
    } else if (drag) {
      var dx = pts[e.pointerId].x - drag.p.x, dy = pts[e.pointerId].y - drag.p.y;
      if (!moved && Math.abs(dx) + Math.abs(dy) > 5) { moved = true; svg.classList.add("is-dragging"); }
      if (moved) { cancelAnimationFrame(anim); vx = drag.x + dx; vy = drag.y + dy; apply(); }
    }
  });
  function up(e) {
    if (!pts[e.pointerId]) return;
    delete pts[e.pointerId];
    if (Object.keys(pts).length) return;
    svg.classList.remove("is-dragging");
    if (!moved && !pinch && downOn) select(byId[downOn.getAttribute("data-id")]);
    else if (!moved && !pinch && !downOn) select(null);
    drag = null; pinch = null; downOn = null;
  }
  svg.addEventListener("pointerup", up);
  svg.addEventListener("pointercancel", up);
  svg.addEventListener("wheel", function (e) {
    e.preventDefault();
    var p = local(e), dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    zoomAt(p.x, p.y, Math.exp(-dy * 0.0016));
    hideTip();
  }, { passive: false });
  svg.addEventListener("dblclick", function (e) {
    var g = e.target.closest && e.target.closest(".ad-hit");
    if (g) zoomToNode(byId[g.getAttribute("data-id")]);
    else { var p = local(e); zoomAt(p.x, p.y, 2); }
  });
  svg.addEventListener("focusin", function (e) {
    var g = e.target.closest && e.target.closest(".ad-leaf");
    if (g && g.matches(":focus-visible")) { panIntoView(g); showTip(g); }
  });
  svg.addEventListener("focusout", hideTip);
  svg.addEventListener("keydown", function (e) {
    var g = e.target.closest && e.target.closest(".ad-leaf");
    if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(byId[g.getAttribute("data-id")]); }
  });
  // Escape, from anywhere on the page, first closes the panel and then
  // leaves the fallback full screen. The browser's own full screen handles
  // Escape itself.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (sel) select(null);
    else if (root.classList.contains("is-full") && document.fullscreenElement !== root) setFull(false);
  });
  root.addEventListener("keydown", function (e) {
    if (e.target.closest && e.target.closest("input, textarea, select")) return;
    if (!view.contains(e.target) && e.target !== root) return;
    var s = size();
    if (e.key === "+" || e.key === "=") { zoomAt(s.w / 2, s.h / 2, 1.3); e.preventDefault(); }
    else if (e.key === "-" || e.key === "_") { zoomAt(s.w / 2, s.h / 2, 1 / 1.3); e.preventDefault(); }
    else if (e.key === "0") { fitAll(); e.preventDefault(); }
    else if (e.target === svg && /^Arrow/.test(e.key)) {
      var d = 80, dx = e.key === "ArrowLeft" ? d : e.key === "ArrowRight" ? -d : 0, dy = e.key === "ArrowUp" ? d : e.key === "ArrowDown" ? -d : 0;
      goTo({ x: vx + dx, y: vy + dy, k: vk }, true); e.preventDefault();
    }
  });

  /* ---- the callout: a box's name and line when the line is too small to read ---- */
  var tipT = 0, tipFor = null;
  function hover(e) {
    var g = e.target.closest && e.target.closest(".ad-leaf");
    if (g === tipFor) { if (g) placeTip(e.clientX, e.clientY); return; }
    hideTip();
    if (!g) return;
    tipFor = g;
    clearTimeout(tipT);
    tipT = setTimeout(function () { showTip(g, e.clientX, e.clientY); }, 300);
  }
  function showTip(g, cx, cy) {
    var n = byId[g.getAttribute("data-id")];
    var lineShown = g.lineCls && !(lodStyle.shown || "").split(",").some(function (c) { return c === g.lineCls; });
    if (!n || lineShown || !n.line) return;
    tip.innerHTML = "";
    var s = document.createElement("strong"); s.textContent = n.label; tip.appendChild(s);
    tip.appendChild(document.createTextNode(n.line));
    tip.hidden = false;
    tipFor = g;
    if (cx === undefined) { var r = g.getBoundingClientRect(); cx = r.left + r.width / 2; cy = r.bottom; }
    placeTip(cx, cy);
  }
  function placeTip(cx, cy) {
    if (tip.hidden) return;
    var w = tip.offsetWidth, h = tip.offsetHeight, vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var x = Math.min(Math.max(8, cx + 14), vw - w - 8), y = cy + 18;
    if (y + h > vh - 8) y = cy - h - 14;
    tip.style.left = Math.round(x) + "px"; tip.style.top = Math.round(Math.max(8, y)) + "px";
  }
  function hideTip() { clearTimeout(tipT); tip.hidden = true; tipFor = null; }
  svg.addEventListener("pointerleave", hideTip);

  /* ---- selection and the panel ---- */
  function markSelection() {
    Array.prototype.forEach.call(svg.querySelectorAll(".is-sel, .is-path"), function (g) {
      g.classList.remove("is-sel"); g.classList.remove("is-path");
    });
    if (!sel) return;
    var shown = sel;
    while (shown && !instances[shown.id]) shown = shown.parent;
    if (!shown) return;
    instances[shown.id].forEach(function (g) { g.classList.add(shown === sel ? "is-sel" : "is-path"); });
  }
  function h(tag, cls, text, parent) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function pickButton(n, parent) {
    var b = h("button", "ad-pick", null, parent);
    b.type = "button";
    h("span", "ad-pick-label", n.label, b);
    if (n.line) h("span", "ad-pick-line", n.line, b);
    b.addEventListener("click", function () { go(n); });
    return b;
  }
  function go(n) {   // open a box, at its own depth when it is deeper than the tab
    if (n.depth >= 1 && n.depth > depth && n.role !== "flows") setDepth(Math.min(MAXD, n.depth), true);
    select(n);
    zoomToNode(n);
  }
  function renderPanel() {
    panel.innerHTML = "";
    panel.hidden = !sel;
    if (!sel) return;
    var n = sel;
    var close = h("button", "ad-close", "Close", panel);
    close.type = "button"; close.setAttribute("aria-label", "Close the detail");
    close.addEventListener("click", function () { select(null); svg.focus(); });
    var crumbs = h("p", "ad-crumbs", null, panel), chain = [];
    for (var p = n.parent; p; p = p.parent) chain.unshift(p);
    chain.forEach(function (c, i) {
      if (i) h("span", "ad-sep", "›", crumbs);
      var b = h("button", "ad-crumb", c.label, crumbs);
      b.type = "button";
      b.addEventListener("click", function () { go(c); });
    });
    h("p", "ad-title", n.label, panel);
    if (n.line) h("p", "ad-text", n.line, panel);
    var dl = h("dl", "ad-facts", null, panel);
    function fact(k, v) { if (!v) return; h("dt", null, k, dl); h("dd", null, v, dl); }
    if (n.role === "band" && n.depth > 0) fact("Applies to", GROUP[n.group].applies_to);
    if (n.role !== "flows" && n.depth > 0) {
      FACET_ORDER.forEach(function (f) {
        if (f.kind === "placement") {
          if (n.role === "band") return;
          fact(f.fact, n.vals[f.id].map(function (c) { return f.byCode[c] ? f.byCode[c].label : c; }).join(", "));
        } else {
          var v = f.byCode[n.vals[f.id]];
          fact(f.fact, v ? v.label : "");
        }
      });
    }
    if (n.examples.length) fact("Examples", n.examples.join(", "));
    if (n.href) {
      var rd = h("p", "ad-read", null, panel);
      h("span", "ad-read-k", "Read", rd);
      var a = h("a", null, n.where || n.label, rd);
      a.href = n.href;
    }
    var tools = h("p", "ad-ptools", null, panel);
    var zb = h("button", "ad-btn", "Zoom to it", tools);
    zb.type = "button";
    zb.addEventListener("click", function () { zoomToNode(n); });
    if (n.kids.length) {
      h("p", "ad-sub", n.depth === 0 ? "In it" : DEPTHS[n.depth] || "In it", panel);
      var ul = h("ul", "ad-list", null, panel);
      n.kids.forEach(function (c) { pickButton(c, h("li", null, null, ul)); });
    }
  }
  function select(n, opts) {
    opts = opts || {};
    sel = n || null;
    markSelection();
    renderPanel();
    if (!opts.noHash && history.replaceState) {
      history.replaceState(null, "", sel ? "#ad-" + sel.id : location.pathname + location.search);
    }
  }

  /* ---- tabs, views, legend, list, full screen ---- */
  var tabBtns = Array.prototype.slice.call(root.querySelectorAll(".ad-tab"));
  var facetBtns = Array.prototype.slice.call(root.querySelectorAll(".ad-facet"));
  // A link to the PNG of the view on screen, when the page has the PNGs.
  var pngBase = root.getAttribute("data-png"), pngLink = null;
  var DEPTH_NAMES = {};
  DEPTHS.forEach(function (d, i) { DEPTH_NAMES[i + 1] = d.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, ""); });
  if (pngBase) {
    pngLink = document.createElement("a");
    pngLink.className = "ad-btn ad-png";
    pngLink.setAttribute("download", "");
    pngLink.textContent = "PNG";
    var toolsEl = root.querySelector(".ad-tools");
    toolsEl.insertBefore(pngLink, toolsEl.querySelector('[data-act="full"]'));
  }
  function syncControls() {
    if (pngLink) {
      pngLink.href = pngBase + DEPTH_NAMES[depth] + "-" + facet + ".png";
      pngLink.title = "Download this view as a PNG";
    }
    tabBtns.forEach(function (b) {
      var on = +b.getAttribute("data-depth") === depth;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    });
    facetBtns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-facet") === facet ? "true" : "false"); });
    svg.setAttribute("class", "ad-svg f-" + facet);
    renderLegend();
  }
  function setDepth(d, keepView) {
    depth = d; t = T[d];
    syncControls(); draw();
    if (!keepView) fitAll(true);
  }
  function setFacet(f) {
    facet = f;
    syncControls(); draw(); fitAll(true);
  }
  tabBtns.forEach(function (b, i) {
    b.addEventListener("click", function () { setDepth(+b.getAttribute("data-depth")); });
    b.addEventListener("keydown", function (e) {
      var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : -1;
      if (j >= 0 && j < tabBtns.length) { e.preventDefault(); tabBtns[j].focus(); tabBtns[j].click(); }
    });
  });
  facetBtns.forEach(function (b) { b.addEventListener("click", function () { setFacet(b.getAttribute("data-facet")); }); });

  function renderLegend() {
    legend.innerHTML = "";
    var f = FACETS[facet];
    h("p", "ad-legend-text", f ? f.legend : LOGICAL.legend, legend);
    if (f && f.kind === "colour") {
      // A key shows the value's label, after its tag when the label does
      // not already start with it ("Team: Our team", "Vendor").
      var ul = h("ul", "ad-keys", null, legend);
      f.values.forEach(function (v) {
        var li = h("li", null, null, ul);
        h("span", "ad-sw k-" + f.id + "-" + v.index, null, li);
        var tagged = f.legend_tags !== false && v.tag && v.label.indexOf(v.tag) !== 0;
        h("span", null, tagged ? v.tag + ": " + v.label : v.label, li);
      });
    }
  }

  root.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-act]");
    if (!b || !root.contains(b)) return;
    var act = b.getAttribute("data-act"), s = size();
    if (act === "zin") zoomAt(s.w / 2, s.h / 2, 1.4);
    else if (act === "zout") zoomAt(s.w / 2, s.h / 2, 1 / 1.4);
    else if (act === "fit") fitAll();
    else if (act === "list") {
      var on = !root.classList.contains("is-list");
      root.classList.toggle("is-list", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    } else if (act === "full") toggleFull();
  });

  var fullBtn = root.querySelector('[data-act="full"]');
  function setFull(on) {
    root.classList.toggle("is-full", on);
    fullBtn.setAttribute("aria-pressed", on ? "true" : "false");
    fullBtn.textContent = on ? "Exit full screen" : "Full screen";
    document.documentElement.classList.toggle("ad-full-open", on);
  }
  function toggleFull() {
    var on = !root.classList.contains("is-full");
    if (on && root.requestFullscreen) {
      // Some browsers and embedded views neither grant nor refuse the
      // request: then the diagram fills the window instead.
      var done = false;
      var p = root.requestFullscreen();
      if (p && p.then) p.then(function () { done = true; }, function () { done = true; setFull(true); });
      setTimeout(function () { if (!done && document.fullscreenElement !== root) setFull(true); }, 400);
    } else if (!on && document.fullscreenElement === root) {
      document.exitFullscreen();
    } else setFull(on);
  }
  document.addEventListener("fullscreenchange", function () { setFull(document.fullscreenElement === root); });

  /* The box is wider than the text column: from where it starts to EDGE px
     short of the window's right edge, at most MAX_W. The columns are centred,
     so a wider box moves its own left edge: measure until the width holds. */
  var WIDE_FROM = 861, EDGE = 24, MAX_W = 1600, fitVw = 0;
  function fitBox() {
    root.style.width = "";
    var vw = fitVw = document.documentElement.clientWidth;
    if (vw < WIDE_FROM) return;
    for (var pass = 0; pass < 3; pass++) {
      var w = Math.floor(Math.max(320, Math.min(MAX_W, vw - root.getBoundingClientRect().left - EDGE)));
      if (root.style.width === w + "px") break;
      root.style.width = w + "px";
    }
  }

  /* The stage changes size with the window, the navigation and full screen:
     keep the centre of the view where it was. */
  var stageW = 0, stageH = 0, resizeT = 0;
  function onStageResize() {
    var s = size();
    if (!stageW) { stageW = s.w; stageH = s.h; return; }
    if (s.w === stageW && s.h === stageH) return;
    vx += (s.w - stageW) / 2; vy += (s.h - stageH) / 2;
    stageW = s.w; stageH = s.h;
    apply();
  }
  function refit() { if (!root.classList.contains("is-full")) fitBox(); onStageResize(); }
  function later() { clearTimeout(resizeT); resizeT = setTimeout(refit, 120); }
  window.addEventListener("resize", later);
  window.addEventListener("load", function () { if (document.documentElement.clientWidth !== fitVw) later(); });
  if (window.MutationObserver) {
    new MutationObserver(later).observe(document.documentElement, { attributes: true, attributeFilter: ["class", "style"] });
  }
  if (window.ResizeObserver) {
    new ResizeObserver(function () {
      if (document.documentElement.clientWidth !== fitVw) later(); else onStageResize();
    }).observe(svg);
  }

  /* ---- start ---- */
  fitBox();
  root.classList.add("is-live");
  bar.hidden = false; view.hidden = false; legend.hidden = false;
  panel.hidden = true;
  svg.setAttribute("tabindex", "0");
  var start = /^#ad-([a-z0-9-]+)$/.exec(location.hash);
  var startNode = start && byId[start[1]];
  depth = startNode && startNode.depth > 1 && startNode.role !== "flows" ? Math.min(MAXD, startNode.depth) : 1;
  t = T[depth];
  syncControls(); draw(); fitAll(true);
  var s0 = size(); stageW = s0.w; stageH = s0.h;
  if (startNode) { select(startNode, { noHash: true }); zoomToNode(startNode, true); }
  window.addEventListener("hashchange", function () {
    var m = /^#ad-([a-z0-9-]+)$/.exec(location.hash);
    if (m && byId[m[1]] && byId[m[1]] !== sel) go(byId[m[1]]);
  });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () {
    wrapCache = {}; draw(); apply();
  });
})();
