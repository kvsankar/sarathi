# Presentation: design, controls and pictures

Part 1 of the skill produces content a reader can trust. This part governs how
the reader meets it: the look of the pages, the controls, and how pictures are
named, shown, zoomed and found. `figures.md` covers drawing a figure;
`interactive.md` covers navigation, typography and search. Each rule here was
built and tested on a published corpus first, and most were added after a
reader found the gap by looking.

## Design tokens

Keep every raw design value in one tokens stylesheet: colours, tints, corner
radii, font weights, shadows, type sizes, spacing and control sizes. Other
stylesheets use only `var(--…)`. Derive the scales from design reasoning, not
from existing pixel values: spacing on a 4 px base with steps about 1.5 times
apart (4, 8, 12, 16, 24, 32, 48), named for what they separate, and control
heights on an 8 px grid with nothing under 24 px. Enforce it with stylelint's
built-in rules (`color-no-hex`, `color-named`, `function-disallowed-list`,
`declaration-property-value-allowed-list`), exempting only the tokens file.

Figures follow the theme the same way: the build inlines drawn SVGs so their
classes resolve against theme tokens (`--fig-ink`, `--fig-sun` and so on).
A colour that must read the same in both themes, such as a bright source or a
dark silhouette, gets its own token per theme rather than a reused accent.

## Category colours

A corpus often sorts things into kinds: layers, owners, make or buy. The
theme gives it seven colours for that, the same on pages and in figures.

- **PAL-1.** Six hues, `c1` to `c6`, and a neutral, `n`, each with four
  tokens per theme: `--c1` (solid: bars, swatches, edges), `--c1-tint` (a
  background), `--c1-ink` (text on the tint or on the page) and `--c1-line`
  (a border on the tint).
- **PAL-2.** Contrast in both themes, checked by `tools/test_theme.py`: a
  solid against the page and a surface at least 3:1; ink against its tint,
  the page and a surface at least 4.5:1; body text, dimmed text and links
  against every tint at least 4.5:1.
- **PAL-3.** A class names a colour by its number, never by its meaning:
  `.c2`, not `.software`. The meaning lives in the corpus's own theme
  (below) and in a legend on the page.
- **PAL-4.** Colour never carries a distinction alone. Every coloured mark
  has a label, a pattern or a legend entry beside it.

## Site theme

- **THEME-1.** If `content/theme.css` exists, the build copies it to
  `site/assets/theme.css` and links it on every page after `site.css`. A
  corpus sets its own values there: spacing, fonts, accent colours, and
  names for the category colours (`--software: var(--c1)`). It may also
  define classes of its own for content blocks.
- **THEME-2.** Fonts ship inside the site, so it still works offline. Put
  each font file in `content/fonts/` and give it a row in
  `content/fonts.tsv`: file, family, licence, source URL. The build copies
  the files to `site/assets/fonts/`, so `theme.css` names them as
  `url("fonts/<file>")`. The build fails on a font file with no row, or a
  row with no file.
- **THEME-3.** `theme.css` is the corpus's tokens file, so colour values may
  appear there.

## Content blocks

Markdown gets a small set of blocks, written as pandoc fenced divs and
bracketed spans, and styled in `site.css`.

| Block | Markdown | Shows |
|---|---|---|
| Columns | `:::: cols` around two or three `::: panel` blocks | Panels side by side; one above the other below 640 px |
| Panel | `::: panel`, or with a colour, `::: {.panel .c2}` | A bordered box. A `####` heading at its top is its title |
| Callout | `::: callout`, `::: {.callout .note}`, `::: {.callout .warn}`, or with a colour class | A tinted box with a coloured left edge |
| Steps | `::: steps` around a numbered list | Numbered circles joined by a line |
| Flow | `::: flow` around a bullet list | The items as boxes in a row, with arrows between; a column below 640 px |
| Legend | `::: legend` around keys | Keys in one wrapping line, in small type |
| Chip | `[Optional]{.chip .c2}` | A small tinted label inside a line |
| Key | `[Software]{.key .c1}` | A colour swatch and its label |

- **BLK-1.** Each block renders as the table says, in both themes, and at
  390 px wide without overflow.
- **BLK-2.** The build fails on a fenced div or bracketed span whose class
  is not a block class above, a colour class, `summary`, or a class that
  `content/theme.css` defines. A misspelt class would otherwise show as
  plain text with no warning.

## Controls

Keep every control subtle: on pictures, in the zoom view and in any 3D
viewer. Use a short word or an icon in muted colour, with no fill and no
border at rest; darken and underline on hover and focus, and mark a pressed
control by colour and underline rather than a filled shape. Keep every target
at least 24 px square. `border: 1px solid transparent` still reports a 1 px
border, so a check for "no border" needs `border: 0`. A class-level
`display` rule beats the browser's `[hidden]` rule, so restate
`[hidden] { display: none }` for every control that sets `display`.

## Pictures: title, caption and anchor

Every picture has three names, each for a different reader:

- **A short title**, at most six words and unique on the site, in the sixth
  column of its `images.tsv` row. The zoom view and the figure index show
  it. The merge and the build refuse a picture without one.
- **A caption**, the full explanation, on the page under the picture. It may
  be long; the zoom view and the index cut it and offer "Read more".
- **An accessible name**, from the image's alt text, carried onto the
  inlined SVG as `aria-label`. Pandoc writes alt text already escaped, so
  unescape it before escaping it again, or a screen reader reads "&#39;".

The build gives every picture a stable anchor, `#fig-` and its file name
without the extension, with `data-figpath` and `data-figtitle` beside it, on
drawings and photographs alike.

## Zoom view

Every figure becomes a button, keyboard reachable with an accessible name,
that opens a zoom view: drag and arrow-key panning, wheel and pinch zoom,
`+` and `-`, reset with `0` or double-click, and close by button, `Esc` or the
backdrop. A drag that ends on the backdrop must not close it. Trap focus and
return it to the picture last shown. Copy captions as markup, not text:
MathML holds both glyphs and a LaTeX annotation.

- **Every picture, every page.** Diagrams, photographs and animations alike.
  A headless pass that counts pictures outside a zoom button on every page
  finds the ones the script missed.
- **A visible way in.** Show the maximize icon at all times, faintly (about
  55 % opacity), not only on hover: a touch screen has no hover. Put it just
  above the picture's top right corner, because figures often draw a label
  in that corner.
- **Title and caption.** The title in bold over the caption. Cut a long
  caption to two lines with a subtle "Read more" that shows the whole text
  and then reads "Show less"; show the link only when the text is cut,
  which is known only after layout. A picture with no caption of its own,
  as in a table, takes the row's caption cell, or else its accessible name.
- **Controls where readers expect them, and all in the bar.** A faint ✕ at
  the top right corner, where readers look for close, as well as Close in the
  bar; ‹ and › beside the picture and again either side of the bar's counter
  ("‹ 3 / 43 ›"). A hand can stay on the bar, and each control is also in its
  usual place.
- **Stepping.** A faint ‹ and › beside the picture, on the scrim (over a
  light picture they vanish), the bar's pair, PageUp and PageDown (the arrow
  keys pan), and a "3 / 43" counter. Hide the first picture's previous control and the last
  one's next with `visibility: hidden`, so neither the picture nor the bar
  shifts. Two
  traps: hiding the focused control drops focus out of the dialog, so read
  `activeElement` before hiding and move focus to the other control; and a
  `var step` inside the key handler shadows a `step()` function, so give the
  stepping function a unique name.
- **Show on page.** A link like a media browser's "show in chat": from the
  figure index it opens the picture's page at its anchor; on the picture's
  own page it closes the view and scrolls to the picture. Strip the anchor
  id from the zoom view's copy, or the page has two elements with one id.
- **Animations play.** On the page, an animated figure plays while it is in
  view and has a Pause button (`figures.md`, ANIM-2). In the zoom view, the
  copy has its own SMIL clock, so the bar offers
  Play/Pause when the copy has animations, never under reduced motion.

## Figure index

A Meta page lists every picture in one table, so a reviewer sees them all at
once. The build fills it where the page holds `<!--FIGURES-->`, from the
pages' image references and `images.tsv`, so a new picture appears without
editing the page. Use two columns, picture and details, so the table fits the
text column and stacks on a phone: the picture drawn as on its page (theme
colours, Play, zoom), then the title, the whole caption rendered as on its
page and cut to three lines with "Read more", and one line of kind, page link
and provenance. List the pictures only the build uses, such as a social card,
in a second table. Keep every inlined figure's ids scoped by its file name, so
forty figures on one page cannot collide.

## Topic map

A Meta page draws the whole corpus as one picture, so a reader sees what is
there and what connects to what before opening a page. The build fills it
where the page holds `<!--TOPICMAP-->`, from `tools/topic_map.py`: the
contents tree gives the rings, and the Markdown links between pages give the
cross-links, so nothing is kept by hand and a new link shows at the next
build. Link it from the home page.

- **A radial mind map with cross-links, not a force-directed graph.** The
  home page is the centre, sections and groups are the inner rings, and the
  topics sit on the outer ring in reading order. A force layout, as in an
  Obsidian or Quartz graph view, becomes a hairball past a few dozen nodes,
  moves between builds and needs randomness, which breaks determinism. The
  tree places every node the same way every time.
- **Bundle the cross-links along the tree.** Hierarchical edge bundling
  (Holten 2006) runs each curve through its topics' common sections, pulled
  towards a straight line (beta about 0.7), so links between two groups run
  together and read as one strand.
- **A node is a topic, not a page.** A topic is a folder of notes two levels
  down, or a page of a first-level section such as the reports. Sixty page
  nodes are unreadable. The pages go in the table under the map.
- **Weight and threshold.** A curve's width grows with the log of its link
  count, and its tooltip names both topics and the count. On a crowded map,
  more than forty curves, hide those of fewer than three links behind a slider that goes down to one. Pointing at
  or focusing a topic lights its own curves, whatever the slider says, and
  dims every other topic. A click keeps it lit and marked once the pointer
  leaves, a second click opens its page, and Esc clears it; on a touch
  screen there is no hover, so the click is the only way to look.
- **Labels stay level and apart.** Write names horizontally outside the
  ring, wrapped at about 26 characters. Leave an empty wedge at the top and
  bottom of the ring, make the ring taller than wide, sweep each side's
  names apart from the top down, keep each name clear of every node beside
  it, and give a moved name a thin leader to its node.
- **It works with no script.** Inline SVG coloured by the `--fig-*`
  properties, so it follows the theme, each node an `<a>` reachable by Tab.
  The script only adds the slider and the lighting. At phone width the map
  keeps a legible size and scrolls sideways.
- **A table is its text equivalent**: each topic with its section, its pages
  as links, and the topics it links to with their counts.

Check it with a test that recounts the links between topics from the
Markdown independently and compares them with the map's curves, and with a
headless pass that points at a topic, tabs to one and presses Enter.

## Drawn figures: labels and views

- **Labels are subtle and stay off the drawing.** Plain small text, role over
  name, no box, set beside the thing it names on a thin callout line. Place
  each label where it covers no body, no shadow and no other label, and where
  its line crosses no other body and no other line; fall back only when
  nothing fits. Check it by measuring, not by eye: a headless pass over every
  state of an interactive figure catches the overlaps.
- **What someone sees goes in a framed panel**, titled ("What the observer
  sees"), set apart from the main drawing, with no leader line into it.
- **An observer never floats.** Draw the world or craft they stand on, with
  the marker on its edge.
- **Totality is a dark disc with a soft corona**, never a bright ring, which
  reads as an annular eclipse.

These came from one corpus about shadows; the general rule under each is that
a reviewer reads a figure literally, so draw what is true and nothing that
suggests otherwise.

## 3D viewer full screen

If the corpus adds a WebGL viewer, give it a maximize icon in the corner of
its picture. Use the Fullscreen API on the viewer element where
`document.fullscreenEnabled` is true, and otherwise fill the window with a
fixed-position class: iPhone Safari has no element full screen, so a button
that only calls `requestFullscreen` is hidden or dead there. Resize the
canvas when the mode changes, keep every control working inside, restore on
the icon and on `Esc`, and stop the icon's pointer-down from starting an orbit
drag. Test both modes headless, the second by defining
`document.fullscreenEnabled` as false in an init script.

## Reading comfort: general rules for the page frame

These came from a reader using a published corpus on a large monitor, and
they hold for any generated site. Treat a layout complaint about one corpus
as a defect in the skill, and fix it here and in the shipped assets.

- **The reader sets the width, not the stylesheet.** A fixed reading measure
  suits prose, but tables, equations and maps need more. The page itself
  never scrolls sideways; wide content scrolls inside its own box, and the
  reader can widen the column or hide the navigation to give it room.
- **Put the text where the eye is.** On a wide window, centre the whole
  frame rather than hugging the left edge with empty space on the right.
  Check at 2560 px, not only at a laptop width.
- **Sticky chrome is a height budget.** Each sticky row (top bar,
  breadcrumbs) has a fixed height token, and every sticky offset, rail
  position and `scroll-padding-top` is computed from the sum. A row added
  without updating the sum hides every anchor target under it. A
  `scrollIntoView` honours `scroll-padding`, so script that scrolls to a
  target needs no offset of its own.
- **Keep the reader oriented.** On a desktop, where am I (breadcrumbs) and
  what is on this page (contents rail) stay in view while reading. On a phone,
  give that height back to the text.
- **Choices persist, defaults work.** Remember a reader's layout choices in
  `localStorage`, wrapped in try/catch, and apply them on every page. With no
  script or no storage the page must lay out at the defaults.
- **Every control has a keyboard path.** A drag handle is a focusable
  `role="separator"` with arrow keys and a reset; a toggle reports its state
  with `aria-expanded`.
- **Review at the edges:** 390 px, either side of each breakpoint, 1600 and
  2560 px; on the page with the widest table; scrolled deep into a long page;
  and after clicking a citation near the end of a page. At 390 px, no page
  is wider than the window: a wide table or a display formula scrolls in its
  own box, and the text keeps the width of the window. A long formula in a
  line of text can't scroll, so write it as a display formula.

## Page layout: three columns the reader can size

A desktop page has three columns: navigation, text and the page's contents.
A wide table in a 76ch text column forces sideways scrolling, so let the
reader size the columns, as "Reading comfort" above requires. The shipped `site.css` and `site.js` do all of this;
keep it when restyling.

- **Hide the navigation.** On a desktop the Menu button hides and shows the
  navigation and the text moves over; on a phone it opens and closes it.
  `aria-expanded` follows. Hide it with a class on `<html>` that sets the
  layout's columns, not by zeroing the width variable, which a width the
  reader dragged (set inline on `<html>`) would override.
- **Two drag handles**, on the line between navigation and text and the line
  between text and contents. The script inserts them as `role="separator"`
  elements with a tab stop: drag, arrow keys (16 px, 64 with Shift), Home or
  a double click to reset. The grids use named areas and a zero-width track
  for each handle, so the page lays out the same with no script.
- **The navigation handle widens the column it moves away from.** Dragged
  left (or with the left arrow key), it widens the text column. The
  navigation keeps its width and moves left into the free margin. It
  narrows only when it reaches the window's left edge, and the text column
  takes that room too. Dragged right, it widens the navigation, and the
  text column keeps its width. Dragging the navigation nearly shut hides
  it. A drag that narrowed the navigation to make room for the text must
  never leave empty margin beside it.
- **Every measure follows the text column.** Widths are `--side-w`,
  `--doc-w` and `--toc-w`; anything that used the reading measure (`.doc`,
  figures, references, footer, prev/next) uses `--doc-w`, so a wider column
  widens them together. Keep the widths and the hidden state in
  localStorage so they hold across pages.
- **Centre on a wide window.** The layout's `max-width` is the sum of its
  columns, with `margin: 0 auto`. The text's right padding matches the
  navigation's left so it looks centred. A centred layout grows on both
  sides, so a handle moves half as far as its column grows: the drag code
  grows the column by twice the pointer's travel until the layout fills the
  window, which keeps the handle under the pointer. `tools/test_layout.py`
  drags the navigation handle both ways on a 2200 px window and checks the
  widths, the handle's place under the pointer and the widths after a
  reload.
- **Anchors land below the sticky bar.** Set `html { scroll-padding-top }`
  a little over the top bar's height, so a citation, footnote or contents
  link does not leave its target under the bar, and mark the cited reference
  with `:target`.
- **Sticky breadcrumbs.** On a desktop the trail sticks under the top bar
  in the page colour, spanning the column's padding so text scrolls out of
  sight under it, on one line with the current title cut short. Fix both
  rows' heights as tokens (`--bar-h`, `--crumbs-h`) and derive every sticky
  `top`, the contents rail's offset and `scroll-padding-top` from them. On a
  phone the trail scrolls away.
- **The phone top bar grows with its rows.** Below 861 px the bar's
  contents wrap (a two-line title, the search box), so the bar there has
  `height: auto` with `min-height: var(--bar-h)`. A fixed desktop height
  lets the second row hang out below the bar, over the page.
- **The contents fold on a phone.** The build writes the page contents into
  a `<details class="toc-fold">` whose `<summary>` reads "On this page".
  At 1180 px wide and below the rail moves above the title. There the
  contents show as that one closed line, and a click, a tap, Enter or Space
  opens and closes the list. So the title starts in a phone's first screen,
  however long the contents are. On a wider window the contents stay open
  in the rail beside the text, with no line.
- **The stylesheet owns the breakpoint.** `site.js` reads `--toc-fold`
  (`open` or `closed`) from the stylesheet to learn the state for the
  width. It sets that state on load and when the window crosses the
  breakpoint; between those the reader's choice holds. A site with another
  breakpoint changes only its media query. With no script the line shows
  closed at every width and opens the list.
- **Search on every page.** Each feature in `site.js` is its own top-level
  block, and a block that does not apply returns early. Never nest one
  feature in another: the search box once sat inside the zoom view's block,
  which returns on a page with no pictures, so most pages had no search.
- **Check it in a browser:** both handles keep under the pointer, the
  widths and hidden state survive a reload, the side gaps match on a
  2560 px window, a clicked citation rests below the breadcrumbs, the breadcrumbs stay put when scrolled, and at 390 px there
  are no handles, no sideways scroll and nothing below the top bar's edge.
  Every page, with or without pictures, has the search box.
  `tools/test_layout.py` checks the last two rules in the shipped files,
  and the folding contents by mouse, keyboard, resize and with no script.

## Spacing properties: density per site

The theme's vertical spacing is set by custom properties on `:root` in
`site.css`. A site built from the theme picks its own density: it sets
other values on `:root` in a stylesheet loaded after `site.css`, and
changes no rule. The defaults are the values the theme had before the
properties existed, so with them a page lays out as before.

| Property | Default | What it sets |
|---|---|---|
| `--line-height` | `1.65` | Line height of the body text |
| `--content-top` | `6px` | Space between the breadcrumbs and the content, above 860 px wide |
| `--content-top-narrow` | `14px` | The same, at 860 px wide and below |
| `--h1-margin-bottom` | `6px` | Below the page title |
| `--meta-margin-bottom` | `22px` | Below the line of page facts (status, date, tags) |
| `--h2-margin-top`, `--h2-margin-bottom` | `36px`, `10px` | Above and below a second-level heading |
| `--h3-margin-top`, `--h3-margin-bottom` | `26px`, `8px` | Above and below a third-level heading |
| `--h4-margin-top`, `--h4-margin-bottom` | `20px`, `6px` | Above and below a fourth-level heading |
| `--p-margin-top`, `--p-margin-bottom` | `1em`, `1em` | Above and below a paragraph |
| `--list-margin-top`, `--list-margin-bottom` | `1em`, `1em` | Above and below a list that is not inside another list |
| `--li-margin` | `4px` | Above and below each list item |
| `--summary-margin-bottom` | `28px` | Below the summary box |
| `--blockquote-margin` | `18px` | Above and below a quotation |
| `--pre-margin` | `16px` | Above and below a code block |
| `--math-margin` | `14px` | Above and below a display equation |
| `--table-margin` | `18px` | Above and below a table |
| `--table-line-height` | `var(--line-height)` | Line height in table cells |
| `--cell-padding` | `7px 11px` | Table cell padding, vertical then horizontal |
| `--figure-margin` | `28px` | Above and below a figure |
| `--hr-margin` | `32px` | Above and below a horizontal rule |
| `--toc-margin-bottom` | `26px` | Below the page contents when they sit above the title |
| `--block-margin` | `18px` | Above and below a content block: columns, panel, callout, steps, flow |

A denser site, for example:

```css
/* content/theme.css, which the build links after site.css */
:root {
  --line-height: 1.55;
  --h2-margin-top: 28px; --h2-margin-bottom: 8px;
  --h3-margin-top: 20px; --h3-margin-bottom: 6px;
  --p-margin-top: 0; --p-margin-bottom: 12px;
  --list-margin-top: 0; --list-margin-bottom: 12px;
  --li-margin: 2px;
  --cell-padding: 4px 8px; --table-line-height: 1.45;
  --content-top: 16px; --content-top-narrow: 12px;
}
```

- **Existing rules still win.** Paragraph and list margins are set by
  `:where(...)` rules, which have no specificity, as the browser's own
  margins have none. So every other rule for a paragraph or a list, such
  as the summary box's list or a caption's paragraph, keeps its value. A
  list inside a list keeps a margin of 0, as in the browser.
- **A new spacing value gets a property**, with today's value as its
  default, rather than a literal in a rule. `tools/test_layout.py` checks
  that `:root` declares each property with its default and that a rule
  uses it. It also builds a corpus from the template, and checks that each
  element the properties set has the default's computed value and follows
  an override.
- **Prove a theme change keeps the layout.** Build the site before and
  after the change, then run
  `python tools/compare_layout.py BASE_SITE HEAD_SITE`. It compares every
  element's box, margins, padding, line height and font size on every page
  at 1400, 1000 and 390 px wide, and must report nothing. For a change
  that is meant to alter one part, leave that part out with
  `--hide WIDTH:SELECTOR`. It needs Playwright for Python with Chromium.

## Page addresses

A folder's two-digit number (`10-raw/01-foundations/`) orders and
identifies a topic. It means nothing to a reader, so page addresses leave
it out. The source tree keeps its numbers.

- **The rule.** Each folder under `content/` is published under the name
  `url-names.tsv` gives it, or else under its own name without the number:
  `10-raw/01-foundations/` becomes `research-notes/foundations/` with the
  scaffold's one row (`10-raw` to `research-notes`), and `05-primer/`
  becomes `primer/`. File names do not change.
- **Links follow.** `tools/url_names.py` maps a source path to its
  address. The build writes each page and copied picture at its address,
  and rewrites every relative `href` and `src` in the page body from the
  source page's folder to the target's address. Navigation the build
  writes is already in address space and maps to itself. Tools that find a
  built page from its source, such as `link_check.py`, map it the same way.
- **Clashes fail the build:** two folders with one address, a URL name
  that is also a source folder's name (a link would then be ambiguous), or
  a row for a folder that does not exist.
- **Renaming moves pages.** Renaming a published folder, or changing its
  row, changes its addresses; give the old ones a permanent redirect on
  the server.
- `tools/test_url_names.py` tests the mapping on made-up folders, then
  builds the corpus into a temporary folder and checks that no output
  folder carries a number and that every relative link resolves.

## Review it by looking

Serve the site and step through every state at several widths and in both
themes, headless, through the URL a reviewer will use, with caching off.
Record console errors and failed requests. A successful build does not show
that a control works or that a label is legible.
