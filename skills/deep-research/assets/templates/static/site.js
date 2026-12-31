(function () {
  "use strict";

  // Theme toggle: light -> dark -> system
  var KEY = "deep-research-theme-v1";
  var root = document.documentElement;

  function apply(v) {
    if (v === "light" || v === "dark") root.setAttribute("data-theme", v);
    else root.removeAttribute("data-theme");
  }

  var stored = null;
  try { stored = localStorage.getItem(KEY); } catch (e) { /* storage blocked */ }
  apply(stored);

  var tt = document.getElementById("themetoggle");
  if (tt) {
    tt.addEventListener("click", function () {
      var cur = root.getAttribute("data-theme") || "system";
      var next = cur === "light" ? "dark" : cur === "dark" ? "system" : "light";
      apply(next);
      try {
        if (next === "system") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, next);
      } catch (e) { /* ignore */ }
      tt.title = "Theme: " + next;
    });
  }


  // Keep the current sidebar entry in view on load.
  var cur = document.querySelector(".sidebar a.current");
  var side = cur && cur.closest(".sidebar");
  if (side) {
    // Move the sidebar only. Scrolling the entry into view would also scroll
    // the page, and the reader would miss its title.
    var box = cur.getBoundingClientRect();
    var frame = side.getBoundingClientRect();
    if (box.top < frame.top || box.bottom > Math.min(frame.bottom, window.innerHeight)) {
      side.scrollTop += box.top - frame.top - (side.clientHeight - box.height) / 2;
    }
  }
})();

/* Layout: the Menu button opens the navigation on a phone and
   hides or shows it on a desktop, and two handles resize the navigation and
   the prose column. The reader's choices are kept in localStorage. */
(function () {
  "use strict";
  var root = document.documentElement;
  var nt = document.getElementById("navtoggle");
  var sb = document.getElementById("sidebar");
  var layout = document.querySelector(".layout");
  if (!nt || !sb || !layout) return;
  var desk = window.matchMedia("(min-width: 861px)");
  var K_SIDE = "site-side-w", K_DOC = "site-doc-w", K_HIDE = "site-nav-hidden";
  var SIDE = { min: 160, max: 520, def: 270, hide: 110 };
  var DOC_MIN = 320;

  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function put(k, v) {
    try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); }
    catch (e) { /* storage blocked */ }
  }
  function px(v) { return Math.round(v) + "px"; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function hidden() { return root.classList.contains("nav-collapsed"); }
  function sync() {
    var open = desk.matches ? !hidden() : sb.classList.contains("open");
    nt.setAttribute("aria-expanded", open ? "true" : "false");
    nt.title = desk.matches ? (open ? "Hide navigation" : "Show navigation") : "";
  }
  function setHidden(h) {
    root.classList.toggle("nav-collapsed", h);
    put(K_HIDE, h ? "1" : null);
    sync();
  }

  var side = parseFloat(get(K_SIDE)), doc = parseFloat(get(K_DOC));
  if (side >= SIDE.min) root.style.setProperty("--side-w", px(clamp(side, SIDE.min, SIDE.max)));
  if (doc >= DOC_MIN) root.style.setProperty("--doc-w", px(doc));
  if (get(K_HIDE) === "1") root.classList.add("nav-collapsed");
  sync();

  nt.addEventListener("click", function () {
    if (desk.matches) setHidden(!hidden());
    else { sb.classList.toggle("open"); sync(); }
  });
  if (desk.addEventListener) desk.addEventListener("change", sync);

  function width(el) { return el.getBoundingClientRect().width; }

  /* A handle: role=separator, dragged with the pointer or moved with the
     arrow keys; a double click puts the column back to its default. */
  function handle(parent, before, label, o) {
    var g = document.createElement("div");
    g.className = "gutter";
    g.tabIndex = 0;
    g.setAttribute("role", "separator");
    g.setAttribute("aria-orientation", "vertical");
    g.setAttribute("aria-label", label);
    g.title = label + " (drag; double-click resets)";
    parent.insertBefore(g, before);
    function show() {
      g.setAttribute("aria-valuenow", Math.round(o.now()));
      g.setAttribute("aria-valuemin", o.min);
      g.setAttribute("aria-valuemax", Math.round(o.max()));
    }
    show();
    var startX = 0, startW = 0, factor = 1, id = null, lastDx = 0;
    g.addEventListener("pointerdown", function (e) {
      if (e.button !== 0) return;
      e.preventDefault();
      id = e.pointerId;
      g.setPointerCapture(id);
      startX = e.clientX; startW = o.now(); lastDx = 0;
      if (o.begin) o.begin();
      // A centred layout widens on both sides, so the handle moves half as
      // far as the column grows: grow it twice the pointer's travel.
      factor = layout.getBoundingClientRect().left > 1 ? 2 : 1;
      g.classList.add("drag");
      root.classList.add("resizing");
    });
    g.addEventListener("pointermove", function (e) {
      if (e.pointerId !== id) return;
      lastDx = e.clientX - startX;
      if (o.move) { o.move(lastDx, false); show(); return; }
      o.set(startW + lastDx * factor, false);
      if (factor === 2 && layout.getBoundingClientRect().left <= 1) {
        factor = 1; startX = e.clientX; startW = o.now();
      }
      show();
    });
    function end(e) {
      if (e.pointerId !== id) return;
      id = null;
      g.classList.remove("drag");
      root.classList.remove("resizing");
      if (o.move) o.move(lastDx, true);
      else o.set(o.now(), true);
      show();
    }
    g.addEventListener("pointerup", end);
    g.addEventListener("pointercancel", end);
    g.addEventListener("dblclick", function () { o.reset(); show(); });
    g.addEventListener("keydown", function (e) {
      var step = e.shiftKey ? 64 : 16;
      var dx = e.key === "ArrowLeft" ? -step : e.key === "ArrowRight" ? step : 0;
      if (dx && o.move) { o.begin(); o.move(dx, true); }
      else if (dx) o.set(o.now() + dx, true);
      else if (e.key === "Home") o.reset();
      else return;
      e.preventDefault();
      show();
    });
    return g;
  }

  var main = layout.querySelector("main");
  var wrap = document.querySelector(".colwrap.has-toc");
  var art = main && main.querySelector(".doc");
  var rail = wrap && wrap.querySelector(".toc-rail");
  function docMax() {
    // As wide as the window allows beside the navigation and the contents.
    var cs = getComputedStyle(main);
    var pad = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight);
    var beside = rail && getComputedStyle(wrap).display === "grid" ? 30 + width(rail) : 0;
    var room = window.innerWidth - (hidden() ? 0 : width(sb)) - pad - beside;
    return Math.max(DOC_MIN, room);
  }
  function setDoc(v, done) {
    v = clamp(v, DOC_MIN, docMax());
    root.style.setProperty("--doc-w", px(v));
    if (done) put(K_DOC, String(Math.round(v)));
  }
  function setSide(v, done) {
    // Dragged nearly shut, the navigation hides; the Menu button brings it back.
    if (done && v < SIDE.hide) { setHidden(true); return; }
    v = clamp(v, SIDE.min, SIDE.max);
    root.style.setProperty("--side-w", px(v));
    if (done) put(K_SIDE, String(Math.round(v)));
  }

  /* The navigation handle follows the pointer. Dragged left, the text
     column takes the room: the navigation keeps its width and moves into the
     free margin of a centred layout, and narrows only once it reaches the
     window's edge. Dragged right, the navigation widens and the text keeps
     its width. Each case grows a column by twice the travel while the
     layout is centred, since a centred layout grows on both sides. */
  var s0 = 0, d0 = 0, m0 = 0;
  handle(layout, main, "Resize navigation", {
    min: SIDE.min,
    max: function () { return SIDE.max; },
    now: function () { return width(sb); },
    set: setSide,
    begin: function () {
      s0 = width(sb);
      d0 = art ? width(art) : 0;
      m0 = Math.max(0, layout.getBoundingClientRect().left);
    },
    move: function (dx, done) {
      var t = Math.abs(dx), inMargin = Math.min(t, m0), past = t - inMargin;
      if (dx >= 0) {
        setSide(s0 + 2 * inMargin + past, done);
      } else {
        setSide(s0 - past, done);
        if (art) setDoc(d0 + 2 * inMargin + past, done);
      }
    },
    reset: function () { root.style.removeProperty("--side-w"); put(K_SIDE, null); }
  });

  if (art && rail) {
    handle(wrap, rail, "Resize text column", {
      min: DOC_MIN,
      max: docMax,
      now: function () { return width(art); },
      set: setDoc,
      reset: function () { root.style.removeProperty("--doc-w"); put(K_DOC, null); }
    });
  }
})();

/* Glossary explainers: hover and focus are CSS; this adds click/tap toggling
   and keeps the panel inside the viewport. */
(function () {
  "use strict";
  var terms = document.querySelectorAll(".gloss");
  if (!terms.length) return;

  function closeAll(except) {
    document.querySelectorAll(".gloss.open").forEach(function (g) {
      if (g !== except) g.classList.remove("open");
    });
  }

  function place(el) {
    var pop = el.querySelector(".gloss-pop");
    if (!pop) return;
    pop.classList.remove("flip-right", "flip-up");
    var r = pop.getBoundingClientRect();
    if (r.right > window.innerWidth - 8) pop.classList.add("flip-right");
    if (r.bottom > window.innerHeight - 8 && r.top > r.height + 40) {
      pop.classList.add("flip-up");
    }
  }

  terms.forEach(function (el) {
    el.addEventListener("mouseenter", function () { place(el); });
    el.addEventListener("focus", function () { place(el); });
    el.addEventListener("click", function (e) {
      if (e.target.closest(".gloss-pop")) return; // let text in the panel be selected
      e.preventDefault();
      var open = el.classList.contains("open");
      closeAll(el);
      el.classList.toggle("open", !open);
      if (!open) place(el);
    });
    el.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        el.classList.toggle("open");
        place(el);
      } else if (e.key === "Escape") {
        el.classList.remove("open");
        el.blur();
      }
    });
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest(".gloss")) closeAll(null);
  });
})();

/* The page contents fold to one line where they sit above the title. The
   stylesheet says which applies through --toc-fold, so the width lives in
   one place. The contents take the state for the width on load and when the
   window crosses it; between those the reader's choice holds. */
(function () {
  "use strict";
  var fold = document.querySelector(".toc-fold");
  if (!fold) return;
  var was = null;
  function apply() {
    var folded = getComputedStyle(fold).getPropertyValue("--toc-fold").trim() === "closed";
    if (folded === was) return;
    was = folded;
    fold.open = !folded;
  }
  apply();
  window.addEventListener("resize", apply);
})();

/* Mark the section the reader is in, in the sticky page contents. */
(function () {
  "use strict";
  var links = document.querySelectorAll(".toc a[href^='#']");
  if (!links.length) return;

  var byId = {};
  var heads = [];
  links.forEach(function (a) {
    var id = decodeURIComponent(a.getAttribute("href").slice(1));
    var h = document.getElementById(id);
    if (!h) return;
    byId[id] = a;
    heads.push(h);
  });
  if (!heads.length) return;

  var currentId = null;
  var raf = 0;

  function readingLine() {
    // Sit below scroll-padding-top so clicking any TOC link puts its heading
    // at or above the reading line.
    var pad = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 108;
    return Math.max(pad + 24, Math.min(240, window.innerHeight * 0.25));
  }

  function mark() {
    raf = 0;
    // The current section is the last heading at or above the reading line.
    var cut = readingLine();
    var best = heads[0];
    for (var i = 0; i < heads.length; i++) {
      if (heads[i].getBoundingClientRect().top <= cut) best = heads[i];
    }
    if (!best || best.id === currentId) return;
    currentId = best.id;
    links.forEach(function (a) { a.classList.remove("here"); });
    var active = byId[currentId];
    if (!active) return;
    active.classList.add("here");
    // Keep the active entry inside a scrollable sticky rail without scrolling
    // the page itself.
    var rail = active.closest(".toc-rail");
    if (rail && rail.scrollHeight > rail.clientHeight &&
        getComputedStyle(rail).position === "sticky") {
      var ar = active.getBoundingClientRect();
      var rr = rail.getBoundingClientRect();
      if (ar.top < rr.top + 8) rail.scrollTop -= (rr.top + 8 - ar.top);
      else if (ar.bottom > rr.bottom - 8) rail.scrollTop += (ar.bottom - rr.bottom + 8);
    }
  }

  function schedule() {
    if (!raf) raf = requestAnimationFrame(mark);
  }

  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule, { passive: true });
  window.addEventListener("hashchange", mark);
  mark();
})();

/* Figure lightbox with pan, zoom and reset.

   Every figure in the prose becomes a button that opens a larger copy. The
   copy is a clone rather than a move, so the page keeps its layout while the
   viewer is open. Diagrams are inlined SVG, which scales without limit;
   photographs are raster and will soften past their natural size, so the
   zoom indicator reports the scale either way. */
(function () {
  "use strict";

  var media = [];
  document.querySelectorAll(".doc figure").forEach(function (fig) {
    var el = fig.querySelector("svg.figsvg, img");
    // An HTML figure has no zoom view (HFIG-2): a copy of its drawing would
    // not follow its controls.
    if (el && !el.closest(".fightml")) media.push({ el: el, fig: fig });
  });
  if (!media.length) return;

  var MIN = 0.15, MAX = 16;
  var box = null, stage = null, canvas = null, zoomLabel = null, capEl = null;
  var scale = 1, tx = 0, ty = 0, natW = 0, natH = 0, baseScale = 1;
  var opener = null, lastFocus = null;
  var pointers = new Map(), pinchDist = 0, pinchMid = null, dragging = false;
  var dragX = 0, dragY = 0, moved = false;

  // ---------------------------------------------------------------- helpers
  function naturalSize(el) {
    if (el.tagName.toLowerCase() === "img") {
      return [el.naturalWidth || el.width || 800, el.naturalHeight || el.height || 600];
    }
    var vb = (el.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
    if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) return [vb[2], vb[3]];
    var r = el.getBoundingClientRect();
    return [r.width || 800, r.height || 600];
  }

  /* A caption may contain MathML, whose textContent includes the LaTeX
     annotation as well as the rendered glyphs. Strip the annotation before
     reading text, and copy markup rather than text where maths should still
     render. */
  function captionText(cap) {
    if (!cap) return "";
    var c = cap.cloneNode(true);
    c.querySelectorAll("annotation, annotation-xml").forEach(function (a) {
      a.parentNode.removeChild(a);
    });
    return c.textContent.replace(/\s+/g, " ").trim();
  }

  function cloneInto(host, el) {
    if (el.tagName.toLowerCase() === "img") {
      var img = el.cloneNode(true);
      img.removeAttribute("style");
      img.className = "lb-media";
      host.appendChild(img);
      return;
    }
    // Re-prefix ids so the clone cannot collide with the original's markers.
    var markup = el.outerHTML
      .replace(/\sid="([^"]+)"/g, ' id="lbx-$1"')
      .replace(/url\(#([^)]+)\)/g, "url(#lbx-$1)");
    host.innerHTML = markup;
    var svg = host.firstElementChild;
    if (svg) {
      svg.removeAttribute("width");
      svg.removeAttribute("height");
      svg.classList.add("lb-media");
      svg.style.width = "100%";
      svg.style.height = "100%";
    }
  }

  function apply() {
    canvas.style.transform =
      "translate(" + tx.toFixed(2) + "px," + ty.toFixed(2) + "px) scale(" + scale.toFixed(4) + ")";
    if (zoomLabel) {
      zoomLabel.textContent = Math.round((scale / baseScale) * 100) + "%";
    }
  }

  function fit() {
    var r = stage.getBoundingClientRect();
    var pad = 24;
    var s = Math.min((r.width - pad * 2) / natW, (r.height - pad * 2) / natH);
    if (!isFinite(s) || s <= 0) s = 1;
    baseScale = s;
    scale = s;
    tx = (r.width - natW * s) / 2;
    ty = (r.height - natH * s) / 2;
    apply();
  }

  function zoomAt(px, py, factor) {
    // A picture much larger than the window fits below MIN; zooming out
    // from there must not jump in to MIN.
    var next = Math.min(MAX, Math.max(Math.min(MIN, baseScale), scale * factor));
    if (next === scale) return;
    var k = next / scale;
    tx = px - (px - tx) * k;
    ty = py - (py - ty) * k;
    scale = next;
    apply();
  }

  function stageCentre() {
    var r = stage.getBoundingClientRect();
    return [r.width / 2, r.height / 2];
  }

  // ------------------------------------------------------------------ build
  function ensureBox() {
    if (box) return;
    box = document.createElement("div");
    box.className = "lb";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Figure viewer");
    box.hidden = true;
    box.innerHTML =
      // A close at the top right, where readers look for it.
      '<button type="button" class="lb-x" aria-label="Close">✕</button>' +
      // Previous and next sit beside the picture, on the scrim, where they
      // show in both themes; over a light picture they would vanish.
      '<div class="lb-row">' +
      '<button type="button" class="lb-nav lb-prev" data-act="prev" aria-label="Previous picture">\u2039</button>' +
      '<div class="lb-stage"><div class="lb-canvas"></div></div>' +
      '<button type="button" class="lb-nav lb-next" data-act="next" aria-label="Next picture">\u203a</button>' +
      "</div>" +
      '<div class="lb-text"><p class="lb-title"></p><div class="lb-cap"></div>' +
      '<button type="button" class="lb-more" hidden>Read more</button></div>' +
      '<div class="lb-bar">' +
      '<button type="button" class="lb-btn" data-act="out" aria-label="Zoom out">−</button>' +
      '<span class="lb-zoom" aria-live="polite">100%</span>' +
      '<button type="button" class="lb-btn" data-act="in" aria-label="Zoom in">+</button>' +
      // Previous and next again beside the counter, so the bar alone holds
      // every control the hand needs.
      '<button type="button" class="lb-btn lb-step" data-act="bar-prev" aria-label="Previous picture">‹</button>' +
      '<span class="lb-count" aria-live="polite"></span>' +
      '<button type="button" class="lb-btn lb-step" data-act="bar-next" aria-label="Next picture">›</button>' +
      '<button type="button" class="lb-btn lb-word" data-act="play" hidden>Play</button>' +
      '<button type="button" class="lb-btn lb-word" data-act="reset">Reset</button>' +
      '<a class="lb-btn lb-word lb-page" href="#">Show on page</a>' +
      '<button type="button" class="lb-btn lb-word" data-act="close">Close</button>' +
      "</div>";
    document.body.appendChild(box);

    stage = box.querySelector(".lb-stage");
    canvas = box.querySelector(".lb-canvas");
    zoomLabel = box.querySelector(".lb-zoom");
    capEl = box.querySelector(".lb-cap");

    /* A long caption shows its first lines; Read more shows the rest
      . */
    var more = box.querySelector(".lb-more");
    more.addEventListener("click", function () {
      var open = capEl.classList.toggle("open");
      more.textContent = open ? "Show less" : "Read more";
    });

    /* Show on page: from the figure index it follows the
       link to the picture's page; on the picture's own page it closes the
       viewer and scrolls to the picture. */
    box.querySelector(".lb-page").addEventListener("click", function (e) {
      var href = this.getAttribute("href") || "";
      if (href.charAt(0) !== "#") return;
      e.preventDefault();
      var target = media[current] && media[current].el;
      close();
      if (target) {
        target.scrollIntoView({ block: "center" });
        if (history.replaceState) history.replaceState(null, "", href);
      }
    });

    /* Previous and next step through the page's pictures in page order
      . A press must not start a drag or close the viewer. */
    box.querySelectorAll(".lb-nav").forEach(function (b) {
      b.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        stepBy(b.dataset.act === "next" ? 1 : -1);
      });
    });

    box.querySelector(".lb-bar").addEventListener("click", function (e) {
      var b = e.target.closest("[data-act]");
      if (!b) return;
      var c = stageCentre();
      if (b.dataset.act === "in") zoomAt(c[0], c[1], 1.3);
      else if (b.dataset.act === "out") zoomAt(c[0], c[1], 1 / 1.3);
      else if (b.dataset.act === "reset") fit();
      else if (b.dataset.act === "play") togglePlay();
      else if (b.dataset.act === "bar-prev") stepBy(-1);
      else if (b.dataset.act === "bar-next") stepBy(1);
      else close();
    });
    box.querySelector(".lb-x").addEventListener("click", close);

    stage.addEventListener("wheel", function (e) {
      e.preventDefault();
      var r = stage.getBoundingClientRect();
      zoomAt(e.clientX - r.left, e.clientY - r.top, e.deltaY < 0 ? 1.12 : 1 / 1.12);
    }, { passive: false });

    stage.addEventListener("dblclick", function (e) {
      var r = stage.getBoundingClientRect();
      var px = e.clientX - r.left, py = e.clientY - r.top;
      if (scale > baseScale * 1.4) fit();
      else zoomAt(px, py, 2.2);
    });

    stage.addEventListener("pointerdown", function (e) {
      stage.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      moved = false;
      if (pointers.size === 1) {
        dragging = true;
        dragX = e.clientX - tx;
        dragY = e.clientY - ty;
        stage.classList.add("grabbing");
      } else if (pointers.size === 2) {
        dragging = false;
        var p = Array.from(pointers.values());
        pinchDist = Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y);
        pinchMid = [(p[0].x + p[1].x) / 2, (p[0].y + p[1].y) / 2];
      }
    });

    stage.addEventListener("pointermove", function (e) {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pointers.size === 2) {
        var p = Array.from(pointers.values());
        var d = Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y);
        if (pinchDist > 0) {
          var r = stage.getBoundingClientRect();
          zoomAt(pinchMid[0] - r.left, pinchMid[1] - r.top, d / pinchDist);
        }
        pinchDist = d;
        pinchMid = [(p[0].x + p[1].x) / 2, (p[0].y + p[1].y) / 2];
        moved = true;
      } else if (dragging) {
        tx = e.clientX - dragX;
        ty = e.clientY - dragY;
        moved = true;
        apply();
      }
    });

    function release(e) {
      pointers.delete(e.pointerId);
      if (pointers.size < 2) pinchDist = 0;
      if (pointers.size === 0) {
        dragging = false;
        stage.classList.remove("grabbing");
      }
    }
    stage.addEventListener("pointerup", release);
    stage.addEventListener("pointercancel", release);

    // A click on the empty stage closes, but not at the end of a drag.
    stage.addEventListener("click", function (e) {
      if (!moved && !e.target.closest(".lb-canvas") && !e.target.closest(".lb-nav")) close();
    });

    box.addEventListener("keydown", function (e) {
      var c = stageCentre();
      if (e.key === "Escape") { e.preventDefault(); close(); }
      else if (e.key === "PageDown") { e.preventDefault(); stepBy(1); }
      else if (e.key === "PageUp") { e.preventDefault(); stepBy(-1); }
      else if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomAt(c[0], c[1], 1.3); }
      else if (e.key === "-" || e.key === "_") { e.preventDefault(); zoomAt(c[0], c[1], 1 / 1.3); }
      else if (e.key === "0") { e.preventDefault(); fit(); }
      else if (e.key.indexOf("Arrow") === 0) {
        e.preventDefault();
        var step = e.shiftKey ? 120 : 40;
        if (e.key === "ArrowLeft") tx += step;
        else if (e.key === "ArrowRight") tx -= step;
        else if (e.key === "ArrowUp") ty += step;
        else ty -= step;
        apply();
      } else if (e.key === "Tab") {
        // Keep focus inside the dialog.
        var f = Array.prototype.filter.call(box.querySelectorAll("button"),
          function (b) { return !b.hidden; });
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });

    window.addEventListener("resize", function () { if (!box.hidden) fit(); });
  }

  /* An animated figure plays in the zoom view too. The copy
     has its own SMIL clock, so it starts from its still frame here whatever
     the page's copy is doing. Nothing is offered under reduced motion. */
  var anims = [], started = false, playing = false;
  function showPlay() {
    var b = box.querySelector('[data-act="play"]');
    b.hidden = !anims.length;
    b.textContent = playing ? "Pause" : "Play";
    b.setAttribute("aria-pressed", playing ? "true" : "false");
  }
  function togglePlay() {
    var svg = canvas.querySelector("svg");
    if (!svg || !anims.length) return;
    if (!started) {
      anims.forEach(function (a) { if (a.beginElement) a.beginElement(); });
      svg.unpauseAnimations();
      started = playing = true;
    } else if (playing) {
      svg.pauseAnimations();
      playing = false;
    } else {
      svg.unpauseAnimations();
      playing = true;
    }
    showPlay();
  }

  // ------------------------------------------------------------ open, close
  var current = -1;
  function stepBy(by) {
    var next = current + by;
    if (next < 0 || next >= media.length) return;
    open(media[next], media[next].btn, true);
  }
  function showNav() {
    // Each pair: beside the picture, and in the bar.
    var pairs = [
      [box.querySelector(".lb-prev"), box.querySelector(".lb-next")],
      [box.querySelector('[data-act="bar-prev"]'), box.querySelector('[data-act="bar-next"]')]
    ];
    // A control that hides while it has focus would drop focus out of the
    // viewer, and the keys would stop working; hand it to the other one of
    // its pair. Read the focus first: hiding an element can blur it at once.
    var had = document.activeElement;
    pairs.forEach(function (pair) {
      var prev = pair[0], next = pair[1];
      prev.hidden = current <= 0;
      next.hidden = current >= media.length - 1;
      var keep = !next.hidden ? next : !prev.hidden ? prev : box.querySelector('[data-act="close"]');
      if ((had === prev && prev.hidden) || (had === next && next.hidden)) keep.focus();
    });
    var c = box.querySelector(".lb-count");
    c.hidden = media.length < 2;
    pairs[1].forEach(function (b) { if (media.length < 2) b.hidden = true; });
    c.textContent = (current + 1) + " / " + media.length;
  }

  function open(item, trigger, stepping) {
    ensureBox();
    opener = trigger;
    if (!stepping) lastFocus = document.activeElement;
    current = media.indexOf(item);
    canvas.innerHTML = "";
    cloneInto(canvas, item.el);

    var size = naturalSize(item.el);
    natW = size[0];
    natH = size[1];
    canvas.style.width = natW + "px";
    canvas.style.height = natH + "px";

    // The caption: the figure's own, or a table row's caption cell, as in
    // the figure index, or else the picture's accessible name.
    var cap = item.fig.querySelector("figcaption");
    var row = item.fig.closest(".figrow");
    var rowCap = row && row.querySelector(".figcap");
    var name = item.el.getAttribute("aria-label") || item.el.getAttribute("alt") || "";
    if (cap) capEl.innerHTML = cap.innerHTML;
    else if (rowCap) capEl.innerHTML = rowCap.innerHTML;
    else capEl.textContent = name;
    capEl.hidden = !cap && !rowCap && !name;
    capEl.classList.remove("open");
    var title = item.el.getAttribute("data-figtitle") || "";
    var titleEl = box.querySelector(".lb-title");
    titleEl.textContent = title;
    titleEl.hidden = !title;
    // The copy must not repeat the page's anchor id.
    var copyTop = canvas.firstElementChild;
    if (copyTop && copyTop.id) copyTop.removeAttribute("id");
    var pageLink = box.querySelector(".lb-page");
    var where = item.el.getAttribute("data-figpage") || (item.el.id ? "#" + item.el.id : "");
    pageLink.setAttribute("href", where || "#");
    pageLink.hidden = !where;

    var copy = canvas.querySelector("svg");
    var still = window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    anims = copy && typeof copy.pauseAnimations === "function" && !still
      ? Array.prototype.slice.call(copy.querySelectorAll("animate, animateTransform, animateMotion, set"))
      : [];
    started = playing = false;
    showPlay();

    showNav();
    box.hidden = false;
    document.body.classList.add("lb-open");
    var moreBtn = box.querySelector(".lb-more");
    moreBtn.textContent = "Read more";
    moreBtn.hidden = capEl.hidden || capEl.scrollHeight <= capEl.clientHeight + 1;
    fit();
    if (!stepping) box.querySelector('[data-act="close"]').focus();
  }

  function close() {
    if (!box || box.hidden) return;
    box.hidden = true;
    canvas.innerHTML = "";
    document.body.classList.remove("lb-open");
    var back = opener || lastFocus;
    if (back && back.focus) back.focus();
    opener = null;
  }

  // ------------------------------------------------------------- the triggers
  media.forEach(function (item) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "figzoom";
    var words = captionText(item.fig.querySelector("figcaption"))
      .split(/\s+/).slice(0, 9).join(" ") || "figure";
    btn.setAttribute("aria-label", "Open larger view: " + words);
    btn.title = "Click to enlarge";
    item.el.parentNode.insertBefore(btn, item.el);
    btn.appendChild(item.el);
    item.btn = btn;
    btn.addEventListener("click", function () { open(item, btn); });
  });
})();

/* ---------------------------------------------------- animated figures ---
   An animated figure plays while most of it is on screen, and a button under
   it pauses it (ANIM-2). A pause by the reader holds until they press Play.
   Under reduced motion there is no button and the still frame stays. */
(function () {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!("IntersectionObserver" in window)) return;
  var MOVES = "animate, animateTransform, animateMotion, set";
  Array.prototype.forEach.call(document.querySelectorAll(".doc svg.figsvg"), function (svg) {
    var parts = svg.querySelectorAll(MOVES);
    if (!parts.length || typeof svg.pauseAnimations !== "function") return;
    var button = document.createElement("button"), started = false, held = false;
    button.type = "button";
    button.className = "figplay";
    // Under the picture, and outside the button that opens the zoom view.
    var frame = svg.closest(".figzoom") || svg;
    frame.parentNode.insertBefore(button, frame.nextSibling);
    function run(on) {
      if (on && !started) {
        Array.prototype.forEach.call(parts, function (a) { if (a.beginElement) a.beginElement(); });
        started = true;
      }
      if (on) svg.unpauseAnimations(); else svg.pauseAnimations();
      button.textContent = on ? "Pause" : "Play";
      button.setAttribute("aria-label", (on ? "Pause" : "Play") + " the animation");
    }
    run(false);
    button.addEventListener("click", function () {
      held = button.textContent === "Pause";
      run(!held);
    });
    new IntersectionObserver(function (entries) {
      var seen = entries[entries.length - 1].intersectionRatio >= 0.6;
      if (!held) run(seen);
    }, { threshold: [0, 0.6] }).observe(svg);
  });
})();

/* ------------------------------------------------------------- search ---
   Its own block, not inside the lightbox above: the lightbox stops early
   on a page with no pictures, and every page needs the search box.
   The site has no server to ask and must open from file://, where fetch()
   of a local file is refused, so the index is a script that assigns one
   global. It is fetched on the first keystroke and never for a reader who
   does not search, which keeps its weight off every other page view.

   The whole control is built here rather than in the template: with no
   JavaScript there is no index to query, and a search box that cannot
   search is worse than none. */

(function () {
  var bar = document.querySelector(".topbar");
  var brand = bar && bar.querySelector(".brand");
  if (!bar || !brand || !window.Promise) return;

  var ROOT = document.body.getAttribute("data-root") || "";
  var MAX = 12;

  var form = document.createElement("form");
  form.className = "search";
  form.setAttribute("role", "search");
  form.addEventListener("submit", function (e) { e.preventDefault(); });

  var input = document.createElement("input");
  input.type = "search";
  input.className = "search-in";
  input.placeholder = "Search";
  input.setAttribute("aria-label", "Search this site");
  input.setAttribute("autocomplete", "off");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", "search-results");

  var panel = document.createElement("div");
  panel.className = "search-panel";
  panel.id = "search-results";
  panel.setAttribute("role", "listbox");
  panel.hidden = true;

  var live = document.createElement("p");
  live.className = "search-live";
  live.setAttribute("aria-live", "polite");

  form.appendChild(input);
  form.appendChild(panel);
  form.appendChild(live);
  brand.parentNode.insertBefore(form, brand.nextSibling);

  // ---- loading the index ------------------------------------------------
  var loading = null;
  function index() {
    if (window.__SEARCH__) return Promise.resolve(window.__SEARCH__);
    if (loading) return loading;
    loading = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = ROOT + "assets/search-index.js";
      s.onload = function () {
        window.__SEARCH__ ? resolve(window.__SEARCH__) : reject();
      };
      s.onerror = reject;
      document.head.appendChild(s);
    });
    return loading;
  }

  // ---- query ------------------------------------------------------------
  function tokenize(s) {
    var out = (s || "").toLowerCase().match(/[\wÀ-ÿΑ-ω]+/g) || [];
    return out.filter(function (w) { return w.length > 1; });
  }

  var cache = {};
  function postings(term, idx) {
    if (cache[term]) return cache[term];
    var out = [], id = 0, parts = idx.t[term].split(" ");
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i], dot = p.indexOf(".");
      var gap = parseInt(dot < 0 ? p : p.slice(0, dot), 36);
      var tf = dot < 0 ? 1 : parseInt(p.slice(dot + 1), 36);
      id += gap;
      out.push([id, tf]);
    }
    cache[term] = out;
    return out;
  }

  var termList = null;
  function candidates(tok, idx) {
    // The exact word, plus anything it begins, so a query answers while it
    // is still being typed and plurals need no stemmer.
    if (!termList) termList = Object.keys(idx.t);
    var hits = [];
    if (idx.t[tok]) hits.push(tok);
    for (var i = 0; i < termList.length && hits.length < 48; i++) {
      var t = termList[i];
      if (t !== tok && t.length > tok.length && t.indexOf(tok) === 0) {
        hits.push(t);
      }
    }
    return hits;
  }

  function run(q, idx) {
    var toks = tokenize(q);
    if (!toks.length) return [];
    var N = idx.r.length;
    var acc = null;

    for (var i = 0; i < toks.length; i++) {
      var got = {}, terms = candidates(toks[i], idx);
      for (var j = 0; j < terms.length; j++) {
        var term = terms[j], ps = postings(term, idx);
        // An exact hit counts for more than a word merely begun by it.
        var boost = term === toks[i] ? 1 : 0.45;
        var idf = Math.log(1 + N / ps.length);
        for (var k = 0; k < ps.length; k++) {
          var id = ps[k][0], sc = ps[k][1] * idf * boost;
          if (!got[id] || got[id] < sc) got[id] = sc;
        }
      }
      // Every word must appear somewhere in the passage.
      if (acc === null) {
        acc = got;
      } else {
        var next = {};
        for (var key in got) {
          if (acc[key] !== undefined) next[key] = acc[key] + got[key];
        }
        acc = next;
      }
      if (!Object.keys(acc).length) return [];
    }

    var rows = [];
    for (var id2 in acc) rows.push([Number(id2), acc[id2]]);
    rows.sort(function (a, b) { return b[1] - a[1] || a[0] - b[0]; });
    return rows.slice(0, MAX).map(function (r) { return idx.r[r[0]]; });
  }

  // ---- rendering --------------------------------------------------------
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function mark(text, toks) {
    var out = esc(text);
    for (var i = 0; i < toks.length; i++) {
      var safe = toks[i].replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      out = out.replace(new RegExp("(" + safe + "\\w*)", "gi"), "$1");
    }
    return out.replace(//g, "<mark>").replace(//g, "</mark>");
  }

  var sel = -1, items = [];
  function render(results, toks) {
    panel.innerHTML = "";
    items = [];
    sel = -1;
    if (!results.length) {
      panel.innerHTML = '<p class="search-none">No match.</p>';
      live.textContent = "No match.";
    } else {
      results.forEach(function (r) {
        var a = document.createElement("a");
        a.className = "search-hit";
        a.setAttribute("role", "option");
        a.href = ROOT + r.u + (r.a ? "#" + r.a : "");
        a.innerHTML =
          '<span class="search-h">' + mark(r.h || r.p, toks) + "</span>" +
          (r.h ? '<span class="search-p">' + esc(r.p) + "</span>" : "") +
          '<span class="search-x">' + mark(r.x, toks) + "</span>";
        panel.appendChild(a);
        items.push(a);
      });
      live.textContent = results.length === MAX
        ? "Showing the first " + MAX + " matches."
        : results.length + (results.length === 1 ? " match." : " matches.");
    }
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function close() {
    panel.hidden = true;
    panel.innerHTML = "";
    items = [];
    sel = -1;
    live.textContent = "";
    input.setAttribute("aria-expanded", "false");
  }

  function choose(n) {
    if (!items.length) return;
    if (sel >= 0) items[sel].classList.remove("is-sel");
    sel = (n + items.length) % items.length;
    items[sel].classList.add("is-sel");
    items[sel].scrollIntoView({ block: "nearest" });
  }

  // ---- events -----------------------------------------------------------
  var timer = null;
  function query() {
    var q = input.value.trim();
    if (q.length < 2) { close(); return; }
    index().then(function (idx) {
      if (input.value.trim() !== q) return;   // a later keystroke won
      render(run(q, idx), tokenize(q));
    }).catch(function () {
      panel.innerHTML = '<p class="search-none">Search is unavailable.</p>';
      panel.hidden = false;
    });
  }
  input.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(query, 90);
  });
  input.addEventListener("focus", function () { index().catch(function () {}); });

  input.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); choose(sel + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); choose(sel - 1); }
    else if (e.key === "Enter" && sel >= 0) { e.preventDefault(); items[sel].click(); }
    else if (e.key === "Escape") { close(); input.blur(); }
  });

  document.addEventListener("click", function (e) {
    if (!form.contains(e.target)) close();
  });

  // A reader with both hands on the keyboard should not have to reach for
  // the pointer to search.
  document.addEventListener("keydown", function (e) {
    var tag = (e.target.tagName || "").toLowerCase();
    var typing = tag === "input" || tag === "textarea" || e.target.isContentEditable;
    if (!typing && (e.key === "/" || ((e.ctrlKey || e.metaKey) && e.key === "k"))) {
      e.preventDefault();
      input.focus();
      input.select();
    }
  });
})();

/* Read more in the figure index: a long caption shows its
   first lines, and the link shows the rest. The link appears only where the
   caption is cut, which is known only once the page has laid out. */
(function () {
  "use strict";
  var caps = document.querySelectorAll(".figcap.clamp");
  if (!caps.length) return;
  function check(cap, btn) {
    btn.hidden = !cap.classList.contains("open") && cap.scrollHeight <= cap.clientHeight + 1;
  }
  caps.forEach(function (cap) {
    var btn = cap.nextElementSibling;
    if (!btn || !btn.classList.contains("figmore")) return;
    btn.addEventListener("click", function () {
      var open = cap.classList.toggle("open");
      btn.textContent = open ? "Show less" : "Read more";
    });
    check(cap, btn);
    window.addEventListener("load", function () { check(cap, btn); });
    window.addEventListener("resize", function () { check(cap, btn); });
  });
})();

/* Topic map: pointing at or focusing a topic lights its curves
   and the topics at their other ends, and dims the rest. Clicking a topic
   keeps it lit until Esc, a click on empty map, or a click on
   another topic; clicking the kept topic again opens its page. Without the
   script the map is still a picture of links, so nothing depends on this. */
(function () {
  "use strict";
  var svg = document.querySelector("svg.tm");
  if (!svg) return;
  var curves = svg.querySelectorAll(".tm-links path");
  var topics = svg.querySelectorAll(".tm-topic");
  var kept = null;
  function show(id) {
    var near = {};
    near[id] = true;
    curves.forEach(function (p) {
      var ends = p.getAttribute("data-ends").split(" ");
      var on = ends.indexOf(id) >= 0;
      p.classList.toggle("on", on);
      if (on) { near[ends[0]] = true; near[ends[1]] = true; }
    });
    topics.forEach(function (t) { t.classList.toggle("on", !!near[t.id]); });
    svg.classList.add("tm-focus");
  }
  function clear() {
    svg.classList.remove("tm-focus");
    curves.forEach(function (p) { p.classList.remove("on"); });
    topics.forEach(function (t) { t.classList.remove("on"); });
  }
  // Back to the kept topic, if there is one, when the pointer or focus leaves.
  function rest() {
    if (kept) show(kept); else clear();
  }
  function keep(id) {
    kept = id;
    topics.forEach(function (t) {
      t.classList.toggle("tm-kept", t.id === id);
      if (t.id === id) t.setAttribute("aria-current", "true");
      else t.removeAttribute("aria-current");
    });
    rest();
  }
  // The threshold: curves carrying fewer links than the slider are hidden,
  // except a lit topic's own.
  var range = document.getElementById("tm-min");
  if (range) {
    var shown = range.parentNode.querySelector("output");
    var apply = function () {
      var min = +range.value;
      shown.textContent = range.value;
      curves.forEach(function (p) {
        p.classList.toggle("tm-off", +p.getAttribute("data-w") < min);
      });
    };
    range.addEventListener("input", apply);
    range.parentNode.hidden = false;
    apply();
  }
  topics.forEach(function (t) {
    t.addEventListener("mouseenter", function () { show(t.id); });
    t.addEventListener("focus", function () { show(t.id); });
    t.addEventListener("mouseleave", rest);
    t.addEventListener("blur", rest);
    // The first click keeps the topic lit; a click on the kept topic, or a
    // click asking for a new tab or window, opens the page as usual.
    t.addEventListener("click", function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button !== 0) return;
      if (kept === t.id) return;
      e.preventDefault();
      keep(t.id);
    });
  });
  svg.addEventListener("click", function (e) {
    if (!e.target.closest(".tm-topic")) keep(null);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && kept) keep(null);
  });
})();
