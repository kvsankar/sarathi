/* The landscape map: draws the outline in #mindmap as a mind map.

   The page holds the outline as nested lists of links (landscape.tsv,
   written by tools/landscape_map.py), so it reads with no script. This
   script reads those lists and draws them as a two-sided tree: the root in
   the middle, two themes to the right and two to the left.

   Focus and expand: one concept is selected at a time. The path from the
   root to it is open, it shows its own parts, and every other branch is
   closed. The panel beside the map gives the selected concept's line, its
   section in the corpus, its parts and its related concepts. "Whole map"
   opens a dialog with every concept, to pan and zoom. */
(function () {
  "use strict";
  var box = document.getElementById("mindmap");
  if (!box || !window.SVGElement || !document.createElement("canvas").getContext) return;
  var NS = "http://www.w3.org/2000/svg";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- the outline ---- */
  var byId = {}, all = [];
  function child(el, sel) {
    for (var c = el.firstElementChild; c; c = c.nextElementSibling) if (c.matches(sel)) return c;
    return null;
  }
  function read(li, parent, depth) {
    var head = child(li, "a, .mm-label"), line = child(li, ".mm-line");
    var n = {
      id: li.getAttribute("data-id"), label: head.textContent.trim(),
      href: head.tagName === "A" ? head.getAttribute("href") : "",
      line: line ? line.textContent.trim() : "", where: li.getAttribute("data-where") || "",
      rel: (li.getAttribute("data-rel") || "").split(",").filter(Boolean),
      parent: parent, depth: depth, kids: [], side: parent ? parent.side : 0
    };
    byId[n.id] = n; all.push(n);
    var ul = child(li, "ul");
    if (ul) for (var c = ul.firstElementChild; c; c = c.nextElementSibling) n.kids.push(read(c, n, depth + 1));
    return n;
  }
  var outlineEl = box.querySelector(".mm-outline");
  var first = outlineEl && outlineEl.querySelector("ul > li");
  if (!first) return;
  var top = read(first, null, 0);
  // On a wide stage the first half of the themes go right and the rest
  // left. A narrow stage puts every theme on the right, so the map stays
  // at a readable size.
  var half = Math.ceil(top.kids.length / 2), twoSided = null, TWO_FROM = 760;
  function setSide(n, s) { n.side = s; n.kids.forEach(function (k) { setSide(k, s); }); }
  function assignSides(two) {
    if (two === twoSided) return false;
    twoSided = two;
    top.kids.forEach(function (t, i) { setSide(t, two && i >= half ? -1 : 1); });
    return true;
  }
  // Related links work both ways.
  all.forEach(function (n) { n.related = []; });
  all.forEach(function (n) {
    n.rel.forEach(function (id) {
      var m = byId[id];
      if (!m) return;
      if (n.related.indexOf(m) < 0) n.related.push(m);
      if (m.related.indexOf(n) < 0) m.related.push(n);
    });
  });
  function ancestors(n) { var a = []; for (var p = n.parent; p; p = p.parent) a.unshift(p); return a; }

  /* ---- measuring text ---- */
  var ctx = document.createElement("canvas").getContext("2d");
  var family = getComputedStyle(box).fontFamily || "sans-serif";
  var SIZES = [15, 14, 14, 13, 13];
  var WEIGHTS = [600, 600, 600, 500, 400];
  function font(d) { return WEIGHTS[Math.min(d, 4)] + " " + SIZES[Math.min(d, 4)] + "px " + family; }
  var widths = {};
  function textW(n) {
    if (widths[n.id] === undefined) { ctx.font = font(n.depth); widths[n.id] = ctx.measureText(n.label).width; }
    return widths[n.id];
  }

  /* ---- layout ----
     Returns {id: {x, y, w, side}} for every visible node. x is the inner
     anchor, where the line from the parent ends; the label runs outwards
     from it. */
  var DOT = 9, BADGE = 24, GX = 36, ROW = 30, GROUP = 10;
  function layout(isOpen) {
    var pos = {}, vis = [];
    (function walk(n) { vis.push(n); if (isOpen(n)) n.kids.forEach(walk); })(top);
    var rootHalf = textW(top) / 2 + 16;
    var maxW = { "1": [], "-1": [] };
    vis.forEach(function (n) {
      if (!n.depth) return;
      var m = maxW[n.side];
      m[n.depth] = Math.max(m[n.depth] || 0, textW(n) + (n.kids.length ? BADGE : 0));
    });
    function colX(side, depth) {
      var x = rootHalf + GX;
      for (var d = 1; d < depth; d++) x += DOT + (maxW[side][d] || 0) + GX;
      return x;
    }
    [1, -1].forEach(function (side) {
      var cursor = 0, ys = [];
      function place(n) {
        var kids = isOpen(n) ? n.kids : [];
        if (!kids.length) { n._y = cursor; cursor += ROW; }
        else {
          kids.forEach(function (k, i) {
            var big = isOpen(k) && k.kids.length;
            if (big && i) cursor += GROUP;
            place(k);
            if (big && i < kids.length - 1) cursor += GROUP;
          });
          n._y = (kids[0]._y + kids[kids.length - 1]._y) / 2;
        }
        ys.push(n._y);
        pos[n.id] = { x: side * colX(side, n.depth), y: 0, w: textW(n), side: side };
      }
      var themes = isOpen(top) ? top.kids.filter(function (t) { return t.side === side; }) : [];
      themes.forEach(function (t, i) { if (i) cursor += GROUP * 2; place(t); });
      if (!ys.length) return;
      var mid = (Math.min.apply(null, ys) + Math.max.apply(null, ys)) / 2;
      themes.forEach(function (t) {
        (function shift(n) { pos[n.id].y = n._y - mid; if (isOpen(n)) n.kids.forEach(shift); })(t);
      });
    });
    pos[top.id] = { x: 0, y: 0, w: textW(top), side: 0 };
    return { pos: pos, vis: vis, rootHalf: rootHalf };
  }
  // The point where a line leaves a node towards its children.
  function outer(n, p, L) {
    if (!n.depth) return { x: 0, y: p.y, half: L.rootHalf };
    // Only an open node has lines to children, and an open node has no badge.
    return { x: p.x + p.side * (DOT + p.w + 6), y: p.y };
  }
  function curve(a, b, side, rootHalf) {
    var ax = a.half ? side * a.half : a.x;
    var mx = (ax + b.x) / 2;
    return "M" + r1(ax) + "," + r1(a.y) + "C" + r1(mx) + "," + r1(a.y) + " " + r1(mx) + "," + r1(b.y) + " " + r1(b.x) + "," + r1(b.y);
  }
  function r1(v) { return Math.round(v * 10) / 10; }

  /* ---- drawing ---- */
  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  /* Draw a layout into an SVG world group. Returns the elements, so a
     transition can move them. */
  function draw(world, L, isOpen, sel, onPick, keyNav) {
    world.textContent = "";
    var gEdges = el("g", { "class": "mm-edges" }, world);
    var gRel = el("g", { "class": "mm-rels" }, world);
    var gNodes = el("g", { "class": "mm-nodes" }, world);
    var path = sel ? ancestors(sel).concat([sel]) : [];
    var onPath = {};
    path.forEach(function (n) { onPath[n.id] = true; });
    var items = { nodes: {}, edges: [], rels: [] };
    L.vis.forEach(function (n) {
      if (n.parent) {
        var e = el("path", { "class": "mm-edge" + (onPath[n.id] ? " is-path" : "") }, gEdges);
        items.edges.push({ el: e, from: n.parent, to: n });
      }
    });
    if (sel) sel.related.forEach(function (m) {
      if (!L.pos[m.id]) return;
      var e = el("path", { "class": "mm-rel" }, gRel);
      items.rels.push({ el: e, from: sel, to: m });
    });
    L.vis.forEach(function (n) {
      var open = isOpen(n) && n.kids.length;
      var cls = "mm-node d" + Math.min(n.depth, 4) + (n === sel ? " is-sel" : onPath[n.id] ? " is-path" : "")
        + (n.kids.length ? (open ? " is-open" : " is-closed") : "")
        + (sel && sel.related.indexOf(n) >= 0 ? " is-rel" : "");
      var label = n.label + (n.kids.length ? (open ? ", open" : ", " + n.kids.length + " parts, closed") : "");
      var g = el("g", { "class": cls, tabindex: n === sel ? "0" : "-1", role: "button",
                        "aria-label": label, "data-id": n.id }, gNodes);
      if (n.kids.length) g.setAttribute("aria-expanded", open ? "true" : "false");
      var p = L.pos[n.id], s = p.side || 1, w = p.w;
      if (!n.depth) {
        el("rect", { "class": "mm-pill", x: r1(-w / 2 - 16), y: -17, width: r1(w + 32), height: 34, rx: 17 }, g);
        el("text", { "class": "mm-text", x: 0, y: 0, "text-anchor": "middle" }, g).textContent = n.label;
      } else {
        var tx = s * DOT, ext = DOT + w + 8 + (n.kids.length && !open ? BADGE : 0);
        el("rect", { "class": "mm-hit", x: r1(s > 0 ? -8 : -ext), y: -13,
                     width: r1(ext + 8), height: 26, rx: 6 }, g);
        el("circle", { "class": "mm-dot", cx: 0, cy: 0, r: 3.5 }, g);
        el("text", { "class": "mm-text", x: tx, y: 0, "text-anchor": s > 0 ? "start" : "end" }, g).textContent = n.label;
        if (n.kids.length && !open) {
          var bx = s * (DOT + w + 14);
          el("circle", { "class": "mm-badge", cx: r1(bx), cy: 0, r: 9 }, g);
          el("text", { "class": "mm-count", x: r1(bx), y: 0, "text-anchor": "middle" }, g).textContent = String(n.kids.length);
        }
      }
      g.addEventListener("click", function (ev) { if (!ev.defaultPrevented) onPick(n); });
      g.addEventListener("keydown", function (ev) { keyNav(ev, n); });
      items.nodes[n.id] = { el: g, n: n };
    });
    return items;
  }
  /* Put every element at its place for positions P. */
  function place(items, P, rootHalf, L) {
    for (var id in items.nodes) {
      var p = P[id];
      items.nodes[id].el.setAttribute("transform", "translate(" + r1(p.x) + "," + r1(p.y) + ")");
    }
    items.edges.concat(items.rels).forEach(function (e) {
      var a = P[e.from.id], b = P[e.to.id];
      if (!a || !b) return;
      if (e.el.getAttribute("class") === "mm-rel") {
        e.el.setAttribute("d", relCurve(a, b));
      } else {
        e.el.setAttribute("d", curve(outer(e.from, a, L), b, b.side, rootHalf));
      }
    });
  }
  function relCurve(a, b) {
    var lift = Math.max(40, Math.abs(a.x - b.x) * 0.25);
    var my = Math.min(a.y, b.y) - lift;
    return "M" + r1(a.x) + "," + r1(a.y) + "Q" + r1((a.x + b.x) / 2) + "," + r1(my) + " " + r1(b.x) + "," + r1(b.y);
  }
  function bounds(L, list) {
    var x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    (list || L.vis).forEach(function (n) {
      var p = L.pos[n.id], s = p.side || 1, ext = n.depth ? DOT + p.w + (n.kids.length ? BADGE : 0) : 0;
      var a = n.depth ? p.x : -L.rootHalf, b = n.depth ? p.x + s * ext : L.rootHalf;
      x0 = Math.min(x0, a, b); x1 = Math.max(x1, a, b);
      y0 = Math.min(y0, p.y - 16); y1 = Math.max(y1, p.y + 16);
    });
    return { x0: x0, x1: x1, y0: y0, y1: y1 };
  }

  /* ---- pan and zoom ---- */
  function Viewport(svg, world, opts) {
    var v = { k: 1, x: 0, y: 0, svg: svg, world: world, min: opts.min, max: opts.max, moved: false };
    v.apply = function () {
      world.setAttribute("transform", "translate(" + r1(v.x) + "," + r1(v.y) + ") scale(" + Math.round(v.k * 1000) / 1000 + ")");
    };
    v.size = function () { var r = svg.getBoundingClientRect(); return { w: r.width, h: r.height }; };
    v.fitTo = function (b, pad, kMax) {
      var s = v.size(), k = Math.min((s.w - 2 * pad) / (b.x1 - b.x0), (s.h - 2 * pad) / (b.y1 - b.y0), kMax);
      k = Math.max(v.min, Math.min(v.max, k));
      return { k: k, x: s.w / 2 - k * (b.x0 + b.x1) / 2, y: s.h / 2 - k * (b.y0 + b.y1) / 2 };
    };
    v.zoomAt = function (px, py, f) {
      var k = Math.max(v.min, Math.min(v.max, v.k * f));
      v.x = px - (px - v.x) * k / v.k; v.y = py - (py - v.y) * k / v.k; v.k = k; v.apply();
    };
    var pts = {}, start = null, pinch = null;
    svg.addEventListener("pointerdown", function (e) {
      if (e.button) return;
      pts[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(pts);
      if (ids.length === 1) { start = { x: e.clientX, y: e.clientY, vx: v.x, vy: v.y }; v.moved = false; }
      if (ids.length === 2 && opts.pinch) {
        var a = pts[ids[0]], b = pts[ids[1]];
        pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), k: v.k };
      }
    });
    svg.addEventListener("pointermove", function (e) {
      if (!pts[e.pointerId]) return;
      pts[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(pts);
      if (pinch && ids.length === 2) {
        var a = pts[ids[0]], b = pts[ids[1]], r = svg.getBoundingClientRect();
        var d = Math.hypot(a.x - b.x, a.y - b.y);
        v.zoomAt((a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top, (pinch.k * d / pinch.d) / v.k);
        v.moved = true;
        return;
      }
      if (!start) return;
      var dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (!v.moved && Math.hypot(dx, dy) < 5) return;
      if (!v.moved) { v.moved = true; svg.setPointerCapture(e.pointerId); svg.classList.add("is-dragging"); }
      v.x = start.vx + dx; v.y = start.vy + dy; v.apply();
    });
    function up(e) {
      delete pts[e.pointerId];
      if (Object.keys(pts).length < 2) pinch = null;
      if (!Object.keys(pts).length) { start = null; svg.classList.remove("is-dragging"); }
    }
    svg.addEventListener("pointerup", up);
    svg.addEventListener("pointercancel", up);
    // A drag ends with a click on whatever is under the pointer: swallow it.
    svg.addEventListener("click", function (e) { if (v.moved) { e.preventDefault(); e.stopPropagation(); v.moved = false; } }, true);
    if (opts.wheel) svg.addEventListener("wheel", function (e) {
      e.preventDefault();
      var r = svg.getBoundingClientRect();
      v.zoomAt(e.clientX - r.left, e.clientY - r.top, e.deltaY < 0 ? 1.12 : 1 / 1.12);
    }, { passive: false });
    return v;
  }

  /* ---- the callout ----
     A concept's line, in a narrow box beside it: on mouse hover after a
     short pause, and on keyboard focus. The browser's own tooltip (an SVG
     title) shows the line on one long row and cannot be styled. */
  var tipN = 0;
  function Callout(svg) {
    var tip = document.createElement("div");
    tip.className = "mm-tip";
    tip.id = "mm-tip-" + (++tipN);
    tip.setAttribute("role", "tooltip");
    tip.hidden = true;
    // Not inside #mindmap: its container query makes it the box that fixed
    // positions count from. The dialog sits in the top layer, so its callout
    // must be inside it.
    (svg.closest("dialog") || document.body).appendChild(tip);
    var timer = 0, at = null;
    function nodeOf(t) { return t && t.closest ? t.closest(".mm-node") : null; }
    function show(g) {
      var n = byId[g.getAttribute("data-id")];
      if (!n || !n.line) return;
      tip.textContent = "";
      var b = document.createElement("strong");
      b.textContent = n.label;
      tip.appendChild(b);
      tip.appendChild(document.createTextNode(n.line));
      tip.hidden = false;
      at = g;
      g.setAttribute("aria-describedby", tip.id);
      var r = (g.querySelector(".mm-text") || g).getBoundingClientRect();
      var w = tip.offsetWidth, h = tip.offsetHeight, GAP = 8, M = 8;
      var x = Math.max(M, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - M));
      var y = r.bottom + GAP;
      if (y + h > window.innerHeight - M) y = Math.max(M, r.top - GAP - h);
      tip.style.left = Math.round(x) + "px";
      tip.style.top = Math.round(y) + "px";
    }
    function hide() {
      clearTimeout(timer);
      aim = null;
      if (at) at.removeAttribute("aria-describedby");
      at = null;
      tip.hidden = true;
    }
    // Movement, not "pointerover": a redraw puts a new node under a mouse
    // that has not moved, and that node should not get a callout.
    var aim = null;
    svg.addEventListener("pointermove", function (e) {
      var g = nodeOf(e.target);
      if (e.pointerType !== "mouse" || e.buttons || g === aim) return;
      aim = g;
      clearTimeout(timer);
      if (g && g !== at) timer = setTimeout(function () { show(g); }, at ? 0 : 350);
    });
    svg.addEventListener("pointerout", function (e) {
      var g = nodeOf(e.target);
      if (g && !g.contains(e.relatedTarget)) { clearTimeout(timer); aim = null; if (g === at) hide(); }
    });
    svg.addEventListener("focusin", function (e) {
      var g = nodeOf(e.target);
      if (g && g.matches(":focus-visible")) show(g);
    });
    svg.addEventListener("focusout", hide);
    svg.addEventListener("pointerdown", hide);
    svg.addEventListener("wheel", hide, { passive: true });
    svg.addEventListener("keydown", function (e) { if (e.key === "Escape" && at) hide(); });
    return { hide: hide };
  }

  /* ---- the page view ---- */
  var bar = box.querySelector(".mm-bar"), view = box.querySelector(".mm-view");
  var svg = box.querySelector(".mm-svg"), panel = box.querySelector(".mm-panel");
  var world = el("g", { "class": "mm-world" }, svg);
  var vp = Viewport(svg, world, { min: 0.62, max: 1.6, pinch: true, wheel: false });
  var tipPage = Callout(svg);
  var sel = top, items = null, L = null, anim = 0;

  function openIn(focus) {
    // The overview opens the root and the themes; otherwise the path to the
    // selected concept and the concept itself are open.
    if (focus === top) return function (n) { return n === top || n.parent === top; };
    var open = {};
    ancestors(focus).concat([focus]).forEach(function (n) { open[n.id] = true; });
    return function (n) { return !!open[n.id]; };
  }

  function select(n, how) {
    tipPage.hide();
    how = how || {};
    var old = L ? L.pos : null, from = { k: vp.k, x: vp.x, y: vp.y };
    if (assignSides(vp.size().w >= TWO_FROM)) old = null;
    sel = n;
    var isOpen = openIn(n);
    L = layout(isOpen);
    items = draw(world, L, isOpen, n, function (m) { select(m === sel && m !== top ? m.parent : m, { focus: true }); }, keyNav);
    var b = bounds(L), target = vp.fitTo(b, 28, 1);
    // When the open branch fits only at a scale too small to read, keep the
    // selected concept, its parent and its parts in view instead: they are
    // what the reader asked for. On a narrow stage the parent goes first.
    // The overview shows the whole landscape whenever the minimum scale
    // allows it.
    var s = vp.size(), PAD = 16, READ = 0.78;
    var allFit = (b.x1 - b.x0) * target.k <= s.w - 56 + 0.5 && (b.y1 - b.y0) * target.k <= s.h - 56 + 0.5;
    var keepAll = target.k >= READ || (n === top && allFit);
    var kids = isOpen(n) ? n.kids : [];
    var near = [n].concat(n.parent ? [n.parent] : [], kids);
    var kNear = vp.fitTo(bounds(L, near), PAD, 1).k;
    if (kNear <= vp.min && n.parent) {
      near = [n].concat(kids);
      kNear = vp.fitTo(bounds(L, near), PAD, 1).k;
    }
    if (!keepAll && kNear > target.k) {
      target = { k: kNear, x: s.w / 2 - kNear * (b.x0 + b.x1) / 2, y: s.h / 2 - kNear * (b.y0 + b.y1) / 2 };
    }
    var f = bounds(L, near), k = target.k;
    var fx0 = target.x + k * f.x0, fx1 = target.x + k * f.x1;
    var fy0 = target.y + k * f.y0, fy1 = target.y + k * f.y1;
    if (fx1 - fx0 <= s.w - 2 * PAD) {
      if (fx1 > s.w - PAD) target.x -= fx1 - (s.w - PAD);
      else if (fx0 < PAD) target.x += PAD - fx0;
    } else target.x += s.w / 2 - (fx0 + fx1) / 2;
    if (fy1 - fy0 <= s.h - 2 * PAD) {
      if (fy1 > s.h - PAD) target.y -= fy1 - (s.h - PAD);
      else if (fy0 < PAD) target.y += PAD - fy0;
    } else target.y += s.h / 2 - (fy0 + fy1) / 2;
    var start = {};
    L.vis.forEach(function (m) {
      var p = L.pos[m.id];
      var q = old && old[m.id];
      if (!q && old) for (var a = m.parent; a && !q; a = a.parent) q = old[a.id];
      start[m.id] = q ? { x: q.x, y: q.y, w: p.w, side: p.side } : p;
    });
    cancelAnimationFrame(anim);
    var t0 = performance.now(), dur = reduce || !old || how.instant ? 0 : 240;
    (function frame(now) {
      var t = dur ? Math.min(1, (now - t0) / dur) : 1, e = 1 - Math.pow(1 - t, 3);
      var P = {};
      L.vis.forEach(function (m) {
        var a = start[m.id], b = L.pos[m.id];
        P[m.id] = { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, w: b.w, side: b.side };
      });
      place(items, P, L.rootHalf, L);
      vp.k = from.k + (target.k - from.k) * e; vp.x = from.x + (target.x - from.x) * e; vp.y = from.y + (target.y - from.y) * e;
      vp.apply();
      if (t < 1) anim = requestAnimationFrame(frame);
    })(t0);
    showPanel(n);
    if (how.focus && items.nodes[n.id]) items.nodes[n.id].el.focus({ preventScroll: true });
    if (!how.noHash && history.replaceState) {
      history.replaceState(null, "", n === top ? location.pathname + location.search : "#mm-" + n.id);
    }
  }

  function keyNav(ev, n) {
    var k = ev.key, s = n.side || 1, go = null;
    if (k === "Enter" || k === " ") { ev.preventDefault(); select(n === sel && n !== top ? n.parent : n, { focus: true }); return; }
    var sibs = n.parent ? n.parent.kids : [n], i = sibs.indexOf(n);
    if (k === "ArrowDown") go = sibs[i + 1];
    else if (k === "ArrowUp") go = sibs[i - 1];
    else if ((k === "ArrowRight" && s > 0) || (k === "ArrowLeft" && s < 0)) go = n.kids[0] || (n === top ? n.kids[0] : null);
    else if ((k === "ArrowLeft" && s > 0) || (k === "ArrowRight" && s < 0)) go = n.parent;
    else if (k === "Home") go = top;
    if (n === top && k === "ArrowLeft") go = twoSided ? top.kids[half] || null : null;
    if (go) { ev.preventDefault(); select(go, { focus: true }); }
  }

  /* ---- the panel ---- */
  function h(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function pickButton(m, withLine) {
    var b = h("button", "mm-pick");
    b.type = "button";
    b.appendChild(h("span", "mm-pick-label", m.label));
    if (withLine && m.line) b.appendChild(h("span", "mm-pick-line", m.line));
    b.addEventListener("click", function () { select(m, { focus: true }); });
    return b;
  }
  function showPanel(n) {
    panel.textContent = "";
    var path = ancestors(n);
    if (path.length) {
      var crumbs = h("p", "mm-crumbs");
      path.forEach(function (a, i) {
        if (i) crumbs.appendChild(h("span", "mm-sep", "/"));
        var b = h("button", "mm-crumb", a.label);
        b.type = "button";
        b.addEventListener("click", function () { select(a, { focus: true }); });
        crumbs.appendChild(b);
      });
      panel.appendChild(crumbs);
    }
    panel.appendChild(h("p", "mm-title", n.label));
    if (n.line) panel.appendChild(h("p", "mm-text", n.line));
    if (n.href) {
      var read = h("p", "mm-read"), a = h("a", "", "");
      a.href = n.href;
      a.appendChild(h("span", "mm-read-k", "Read"));
      a.appendChild(document.createTextNode(" " + (n.where || n.label)));
      read.appendChild(a);
      panel.appendChild(read);
    }
    if (n.kids.length) {
      panel.appendChild(h("p", "mm-sub", n === top ? "Themes" : "Parts"));
      var ul = h("ul", "mm-list");
      n.kids.forEach(function (m) { var li = h("li"); li.appendChild(pickButton(m, true)); ul.appendChild(li); });
      panel.appendChild(ul);
    }
    if (n.related.length) {
      panel.appendChild(h("p", "mm-sub", "Related"));
      var rl = h("ul", "mm-list");
      n.related.forEach(function (m) {
        var li = h("li"); var b = pickButton(m, false);
        var where = ancestors(m).slice(1).map(function (x) { return x.label; }).join(" / ");
        if (where) b.appendChild(h("span", "mm-pick-line", where));
        li.appendChild(b); rl.appendChild(li);
      });
      panel.appendChild(rl);
    }
  }

  /* ---- the whole map ---- */
  var dlg = box.querySelector(".mm-whole");
  var wsvg = box.querySelector(".mm-wsvg");
  var wworld = el("g", { "class": "mm-world" }, wsvg);
  var wvp = Viewport(wsvg, wworld, { min: 0.08, max: 2.5, pinch: true, wheel: true });
  var tipWhole = Callout(wsvg);
  var wL = null;
  function allOpen() { return true; }
  function openWhole() {
    if (!dlg || !dlg.showModal) return;
    dlg.showModal();
    assignSides(wvp.size().w >= TWO_FROM);
    wL = layout(allOpen);
    var wItems = draw(wworld, wL, allOpen, sel, function (m) {
      dlg.close();
      select(m, { focus: true });
    }, function (ev, m) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); dlg.close(); select(m, { focus: true }); }
    });
    place(wItems, wL.pos, wL.rootHalf, wL);
    fitWhole();
    var g = wItems.nodes[sel.id];
    if (g) g.el.focus({ preventScroll: true });
  }
  function fitWhole() {
    var t = wvp.fitTo(bounds(wL), 24, 1);
    wvp.k = t.k; wvp.x = t.x; wvp.y = t.y; wvp.apply();
  }
  if (dlg) {
    dlg.addEventListener("click", function (e) {
      var b = e.target.closest && e.target.closest("button[data-act]");
      if (!b) return;
      var s = wvp.size(), act = b.getAttribute("data-act");
      if (act === "zin") wvp.zoomAt(s.w / 2, s.h / 2, 1.3);
      else if (act === "zout") wvp.zoomAt(s.w / 2, s.h / 2, 1 / 1.3);
      else if (act === "fit") fitWhole();
      else if (act === "close") dlg.close();
    });
    dlg.addEventListener("close", function () {
      tipWhole.hide();
      if (assignSides(vp.size().w >= TWO_FROM)) select(sel, { instant: true, noHash: true });
      var g = items && items.nodes[sel.id];
      if (g) g.el.focus({ preventScroll: true });
    });
    dlg.addEventListener("keydown", function (e) {
      var s = wvp.size();
      if (e.key === "+" || e.key === "=") { e.preventDefault(); wvp.zoomAt(s.w / 2, s.h / 2, 1.3); }
      else if (e.key === "-" || e.key === "_") { e.preventDefault(); wvp.zoomAt(s.w / 2, s.h / 2, 1 / 1.3); }
      else if (e.key === "0") { e.preventDefault(); fitWhole(); }
    });
  }

  /* ---- the bar ---- */
  var listBtn = bar.querySelector('[data-act="list"]');
  bar.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("button[data-act]");
    if (!b) return;
    var act = b.getAttribute("data-act");
    if (act === "overview") select(top, { focus: true });
    else if (act === "whole") openWhole();
    else if (act === "list") {
      var on = listBtn.getAttribute("aria-pressed") !== "true";
      listBtn.setAttribute("aria-pressed", on ? "true" : "false");
      box.classList.toggle("is-list", on);
      view.hidden = on;
      if (!on) select(sel, { instant: true, noHash: true });
    }
  });

  /* ---- the width of the map ----
     The CSS width counts from a fixed navigation width, but the columns are
     centred and the reader can drag the navigation wider. Size the box from
     where it actually starts to near the window's right edge, so that it
     neither stops short of the edge nor runs past it. */
  var WIDE_FROM = 861, EDGE = 24, MAX_W = 1600;
  var fitVw = 0;   // the page width the box was last sized for
  function fitBox() {
    box.style.width = "";
    var vw = fitVw = document.documentElement.clientWidth;
    if (vw < WIDE_FROM) return;
    // The columns are centred on their content, so a wider box moves its
    // own left edge. Measure again until the width holds (two passes, as a
    // rule; three at most).
    for (var pass = 0; pass < 3; pass++) {
      var w = Math.floor(Math.max(320, Math.min(MAX_W, vw - box.getBoundingClientRect().left - EDGE)));
      if (box.style.width === w + "px") break;
      box.style.width = w + "px";
    }
  }

  /* ---- start ---- */
  fitBox();
  box.classList.add("is-live");
  bar.hidden = false;
  view.hidden = false;
  var start = top;
  var m = /^#mm-([a-z0-9-]+)$/.exec(location.hash);
  if (m && byId[m[1]]) start = byId[m[1]];
  select(start, { instant: true, noHash: true });
  // A link to another concept on this page changes only the hash.
  window.addEventListener("hashchange", function () {
    var h = /^#mm-([a-z0-9-]+)$/.exec(location.hash);
    if (h && byId[h[1]] && byId[h[1]] !== sel) select(byId[h[1]], { noHash: true });
  });
  var resizeT = 0;
  window.addEventListener("resize", function () {
    clearTimeout(resizeT);
    resizeT = setTimeout(function () { fitBox(); if (!view.hidden) select(sel, { instant: true, noHash: true }); }, 150);
  });
  // Hiding the navigation or dragging its edge moves the box without a
  // window resize. The site script records both on <html>: a class and a
  // style property.
  var boxAt = "";
  function refit() {
    var r = box.getBoundingClientRect(), at = Math.round(r.left) + "," + Math.round(r.width);
    fitBox();
    r = box.getBoundingClientRect();
    var now = Math.round(r.left) + "," + Math.round(r.width);
    if (now === boxAt && now === at) return;
    boxAt = now;
    if (!view.hidden) select(sel, { instant: true, noHash: true });
  }
  if (window.MutationObserver) {
    new MutationObserver(function () {
      clearTimeout(resizeT);
      resizeT = setTimeout(refit, 150);
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["class", "style"] });
  }
  // The script runs before the rest of the page is parsed. The vertical
  // scroll bar appears later, narrows the page by its width and fires no
  // resize event. Size the box again whenever the page width differs from
  // the width it was sized for.
  function checkWidth() {
    if (document.documentElement.clientWidth === fitVw) return;
    clearTimeout(resizeT);
    resizeT = setTimeout(refit, 150);
  }
  if (window.ResizeObserver) new ResizeObserver(checkWidth).observe(document.documentElement);
  window.addEventListener("load", checkWidth);
  // The theme toggle changes no sizes, but a late web font would: measure again.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () {
    widths = {};
    select(sel, { instant: true, noHash: true });
  });
})();
