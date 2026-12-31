# Figures

A research corpus with no figures is harder to use than it needs to be, and a
corpus with borrowed figures is a licence problem. Do both properly: draw what
you can, source the rest from public domain or openly licensed material, and
record provenance for everything.

Plan the lesson's figures with its stages, and draw them once the stage's
text is settled. A figure drawn against a paragraph that later changes is
wasted work.

## The machinery

`tools/figures/figlib.py` is the shared drawing library. A figure is a Python
script in `tools/figures/` that imports it and emits one SVG into
`content/<topic>/img/`.

The build **inlines** our SVGs into the page. This is what makes them
theme-aware: an SVG loaded through `<img>` is a separate document and cannot
see the page's custom properties, so it would ignore the theme toggle.
Inlined, `var(--fig-ink)` resolves against the reader's theme. The build also
re-prefixes ids in each inlined figure so two figures on a page cannot collide.

Reference a figure from Markdown as `![caption](img/name.svg)`.

### Animated figures

An animation shows a process over time. `page-writing.md` says when a page
needs one.

- **ANIM-1.** An animated figure is an SVG figure with motion added by
  figlib. Draw a shape, then animate it:
  `f.rect(...); f.animate(change("width", [10, 80], dur=8))`. The helpers are
  `change` (an attribute through its values), `turn` (rotate about a point),
  `shift` (move) and `shown` (visible only between given seconds, for
  step-by-step labels). Give every animation in one figure the same `dur`.
- **ANIM-2.** Nothing starts by itself. The page plays the figure while most
  of it is on screen, and puts a Play or Pause button under it. A pause by
  the reader holds. The zoom view has its own Play.
- **ANIM-3.** Under reduced motion, in print and without scripts, the reader
  sees the shapes as drawn, before any motion. Draw the state that tells the
  story, with its labels. Never draw everything at its start position with
  the labels hidden.
- **ANIM-4.** One loop takes 6 to 15 seconds and holds its final state for
  at least two, so that the reader can read it. A label stays for at least
  two seconds. Nothing flashes.
- **ANIM-5.** The motion is true. Two gears turn at the ratio the label
  says, and times on one clock keep their proportions. Where the motion is
  slowed or the ratio is reduced to be visible, the caption says so.

A figure that the reader operates is an HTML figure with a script of its
own: a slider or a few buttons, and the result. The script goes inside the
fragment, in a function that touches only that fragment. It uses native
`<input>` and `<button>` elements with labels, works from the keyboard and by
touch, takes colours from the site's tokens, loads nothing and needs no
network. Without the script the fragment still shows its starting state. The
result is also text, not only a drawing (`aria-live="polite"`).

Review the motion as well as the frame: capture the figure at four or more
moments of the loop, and at both ends of each slider.

### HTML figures

An SVG scales as one picture: at 390 px wide a 680-unit figure shows its
labels at about half size, and its parts cannot be links. A chart that must
change shape on a phone, or whose rows lead to sections, is drawn as HTML
instead.

- **HFIG-1.** A figure script may write an HTML fragment (`img/name.html`)
  with figlib's `HtmlFigure`, in place of an SVG. It needs the same
  `images.tsv` row, and it is referenced the same way:
  `![caption](img/name.html)`.
- **HFIG-2.** The build inlines the fragment in place of the image, inside a
  `<div class="fightml" role="group">` with the caption as its accessible
  name and the same anchor and data attributes as an SVG (`#fig-name`,
  `data-figpath`, `data-figtitle`). The figure index lists it as a
  "chart". It has no zoom view.
- **HFIG-3.** Links in a fragment are in-page anchors (`#section-id`). In
  the figure index they point at the figure's own page.
- **HFIG-4.** `HtmlFigure.range_chart()` draws labelled rows of bars on a
  linear or logarithmic axis: for example how often each part of a system works. Each row
  may carry a colour class, a pattern and a link. When the chart's own box
  is under 560 px wide, each row's label sits above its bar. The rule is a
  container query, so a chart in a narrow table cell, such as the figure
  index, also changes shape.
  In a narrow box the value moves beside the label, so that every bar and
  the axis keep one width and one scale. The layout is in `site.css`: a
  figure script doesn't write its own, because two rules for one chart drift
  apart.
- **HFIG-5.** Fragments follow the house style: no colour literals (classes
  and tokens only), deterministic output, and the same review as any
  figure.

Use SVG for drawings, and HTML for charts made of rows, bars and labels.

## Provenance is not optional

Every image under `content/` needs a row or the build fails:

```text
path <TAB> kind <TAB> licence <TAB> source <TAB> note
```

`kind` is `own` or `third-party`. An `own` figure names its generating script.
A third-party image names the licence **as the file page states it** and the
URL of that page, not of the image. Rows live in per-folder `images.tsv`
fragments so several agents can add figures at once.

An image with no provenance is the same defect as an uncited claim.

## Schematic or data figure

Every figure is one or the other, and must say which.

- A **schematic** says so on its face, and says what it exaggerates. Drawing
  the Moon ten times too large is fine; not saying so is not.
- A **data figure** plots only numbers already in the corpus with a citation,
  or a curve computed from a formula the corpus quotes. The caption says which
  and repeats the citation.

Never fit a curve through points a source did not give. Where a source gives a
range rather than a value, draw the range; do not invent an error bar.

## Captions

A caption states the finding, not the subject. "The umbral cone narrows to a
vertex, and an eclipse is total wherever that vertex falls beyond the Earth's
surface" beats "Diagram of the shadow cones". Put it where the reader needs
it, at the point in the argument it settles.

Captions may carry maths and citations like any other prose.

## House style for drawn figures

- Colour never carries a distinction alone: add a shape, a dash pattern or a
  label. Check both themes.
- No colour literals. Everything through the `figlib` classes. For kinds,
  use the category colours (`c1-fill`, `c1-tint`, `c1` for a stroke,
  `c1-label`) and say what each means in a legend.
- No background fill. The figure sits on the page.
- Deterministic: round through `n()`, no timestamps, no randomness. Verify by
  running the script twice and comparing hashes.
- A real `<title>` and `<desc>`; the `desc` describes the drawing for a reader
  who cannot see it rather than repeating the caption.
- **FIG-1.** Every label can be read on a phone, 390 px wide. Draw each
  figure of a lesson with `Figure(..., compact=True)`: at most 480 units
  wide, with larger text. Stack panels or fold a long row of boxes instead of
  making the drawing wider. Keep to about a dozen labels.

## Review every figure you draw

A figure that builds, validates and renders deterministically can still be
wrong, and nothing else in this skill will catch it. Provenance checks say
where an image came from, not whether it tells the truth. So after generating
an image, **look at the rendered result and review it against the subject**
before you move on. Treat it exactly as you would treat an uncited claim.

Do this per figure, while the reasoning that produced it is still at hand.
Reviewing a batch of figures at the end is how a wrong one ships.

Work through the drawing element by element:

- **Does the case drawn match the case named?** A panel labelled with one
  regime must satisfy that regime's condition geometrically. Check the
  defining quantity, the one the caption says separates the cases, and confirm
  the drawing puts it on the right side of its threshold. This is the most
  common serious error, and it survives because the panel still looks
  plausible.
- **Is every label on the feature it names?** A label placed where the drawn
  construction never reaches asserts something the figure does not show.
- **Are the panels consistent with each other?** In a multi-panel figure the
  cases are usually distinguished by one varying quantity. Confirm it is the
  only thing that varies, and that it varies in the stated direction.
- **Does anything simultaneous in the drawing happen at different times in
  reality?** A static frame showing two states at once needs a construction
  that makes the relation visible, not two labels side by side.
- **Does the exaggeration change the conclusion?** Schematics may exaggerate
  scale. They may not exaggerate so far that a reader would draw a false
  inference about which case obtains.
- **Are the numbers on the drawing the corpus's numbers?** Axis ranges, tick
  values and annotated quantities must match the cited source.
- **Does the caption claim more than the drawing shows?**

When a figure illustrates a threshold or a classification, the strongest fix
is usually to **draw the criterion itself** rather than assert its outcome.
Constructing the dividing line and letting the reader see which side each
region falls on turns an assertion into a demonstration, and it makes the
error impossible to hide: if the construction is wrong, the regions come out
visibly wrong too.

Record what you checked. A figure that has been reviewed against the physics
and a figure that has merely been rendered look identical in the repository.

## The defect that will cost you time

Overlapping labels. Compute label positions from the geometry, not by eye, and
leave a margin. Expect two or three passes: the first draft of a dense figure
almost always collides somewhere, and it is obvious only once rendered at the
column width.

## Sourcing third-party images

Give the agent doing this narrow instructions, because the failure mode is a
plausible-looking licence claim:

```text
Use only images that are unambiguously public domain or openly licensed:
government agencies whose work is public domain, or Wikimedia Commons files
whose file page states an explicit licence. Verify each licence by reading the
file's own page, not a search summary. Reading the raw wikitext
(?action=raw) shows the licence template exactly.

Download into content/<topic>/img/. Keep each file modest in size.

Every image needs a row with kind `third-party`, the exact licence wording as
stated on the page, and the URL of the page you read it from.

If a licence cannot be confirmed, do not use the image, and report the
negative finding with the searches you ran. Two well-sourced images beat five
of doubtful provenance.
```

Verify at least one claim yourself afterwards. Publishing a copyrighted image
is a real harm, and it is cheap to re-fetch the file page and confirm the
template.

## Audit

```bash
python - <<'EOF'
# every image declared, every declaration real, every figure referenced
EOF
```

Check: images on disk against provenance rows in both directions; no colour
literals in own SVGs; `<title>` and `<desc>` present; the generating script
named in the row actually exists; and every image referenced from some note.

When writing that audit, match the image path directly rather than parsing
`![...](...)`: captions contain `[@slug]` citations, and a naive alt-text
pattern stops at the first bracket and reports every captioned figure as
unreferenced.
