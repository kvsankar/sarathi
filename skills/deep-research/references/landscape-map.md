# Landscape map: the whole corpus as one mind map

A landscape map is one page that shows the concepts of the corpus as a mind
map. Each concept has a short label, one sentence that says what the corpus
finds about it, and a link to the section that explains it with its sources.
A reader uses it to see the whole subject before reading. It also finds the
section for a concept without the navigation tree.

The topic map (`presentation.md`, "Topic map") is a different page. The build
draws it from the folder tree, so it shows how the corpus is filed. The
landscape map shows how the subject is built, and a person writes it.

Make a landscape map when the corpus has a primer or a series of parts in
reading order. It also needs about 60 or more concepts worth naming.
A small corpus does not need one: its contents page is already the map.

## The files

| File | What it is |
|---|---|
| `landscape.tsv` | The outline, one row per concept. Written by hand. |
| `tools/landscape_map.py` | Checks the outline and writes `content/landscape.md`. |
| `tools/landscape_map.js` | Draws the map. The tool puts it inline in the page. |
| `templates/static/site.css` | The `.mm-*` rules. |
| `tools/test_landscape_map.py` | Tests of the checks, the page and the text sizes. |

```bash
python tools/landscape_map.py --check   # check the outline only
python tools/landscape_map.py           # check, then write content/landscape.md
python tools/build.py --clean
```

`content/landscape.md` is generated. Change the outline and run the tool
again. Never edit the page. The page has `order: 1`, so it comes first in its
folder. The tool gives it today's date; `--updated` sets another.

## The outline

`landscape.tsv` has six columns, separated by tabs:

```tsv
id	parent	label	line	link	related
```

- **id:** lower-case kebab-case, unique. Use a prefix per part, for example
  `p3-` for the concepts of Part 3, so that two writers cannot choose the
  same id.
- **parent:** the id of the concept above. One row, the root, has none.
- **label:** at most four words. It is the name on the map.
- **line:** one sentence of at most 25 words. It says what the corpus finds,
  not what the section is about: "A rain gauge counts tips of 0.2 mm", not
  "This section covers rain gauges".
- **link:** a page under `content/` and a heading, as
  `05-primer/instruments.md#rain-gauge`. The root and the themes may have no link.
  Every other row must have one.
- **related:** at most three ids, separated by commas. The map shows each
  relation in both directions, so write it once.

The check fails on each of these:

- a duplicate or badly formed id;
- an unknown parent or related id, or a cycle;
- no root, or more than one;
- a label or line that is too long;
- a missing link, or a page or heading that does not exist;
- `[@` or `[?` in a label or line.

Headings are found as pandoc names them, with `-1`, `-2` for
repeated headings and the explicit `{#id}` when a heading has one.

### The shape

Build the outline from the top down, in four levels below the root:

1. **Themes:** three to five. Each theme is a question a reader asks about
   the subject, for example "What runs on the station?". The map opens on
   the themes, so they are the first thing a reader sees.
2. **Parts:** the parts of the primer, or the main topics, each under one
   theme.
3. **Facets:** what each part divides into. Usually the `##` sections of the
   part's page.
4. **Details:** the concepts a reader must know by name. Usually `###`
   sections, or a named item in a list.

Keep each level mutually exclusive: a concept has one parent. Use `related`
for the other places where it matters, not a second row. A concept that a
reader would look for in two places goes where the corpus explains it.

Keep the branching even. A parent with more than about nine children is hard
to read on the map; group them under a facet. A part with one facet does not
need the facet.

### The line carries no citation

The line sits on the map without its sources, so it must make no claim that
the linked section does not make with its citations. Write each line from the
section, not from memory, and keep the section's numbers and units. When the
section hedges, the line hedges too.

## Writing the rows

For a corpus of several parts, give the rows of each part to one agent.
Give it the part's page, the theme it sits under, the id prefix and the
rules above.
One person or agent writes the root and the themes, and merges the rows.

Then review. An independent reviewer, who did not write the rows, reads each
line against its linked section. The reviewer reports, for each row:

- **High:** the line states something the section does not say, or says the
  opposite; a number or unit differs; the link goes to the wrong section.
- **Medium:** the line is true but misses what the section finds; the
  concept has the wrong parent; a related id that does not help.
- **Low:** wording.

Fix the findings and review again until no High findings remain. Review the
new rows each time a part is added or a section changes its meaning. A
renamed heading breaks the link, and the check fails, so rename the heading
and the row together.

## What the reader gets

The tool writes the outline as nested lists of links, so the page works with
no script and is readable by a screen reader. The script hides the lists and
draws the map in their place.

- **Focus and expand.** The map opens on the root and the themes. Selecting
  a concept opens its children and closes the branches that are not on its
  path. The view moves to the selected concept, its parent and its children.
- **The panel** beside the map shows the path, the concept's name, its
  line, a "Read" link to the section, the children and the related
  concepts. On a narrow screen it goes below the map.
- **The callout.** Hovering on a concept, or moving focus to it with the
  keyboard, shows its name and line in a small box beside it.
- **Whole map** opens every concept in a dialog that fills the window, to
  pan and zoom. Selecting a concept there closes the dialog and opens the
  concept on the page.
- **List** shows the outline as text again.
- **Links.** `landscape.html#mm-<id>` opens the page with that concept
  selected. The panel updates the address, so a reader can copy it.
- **Keyboard.** Tab moves between concepts. Enter or Space selects. Up and
  Down move to the siblings. The arrow that points away from the root moves
  to the first child. The arrow that points back moves to the parent. The
  map has branches on both sides, so "away" is Right on one side and Left
  on the other. Escape hides the callout and closes the whole map.

## Rules that are not obvious

- **No SVG `<title>` on the concepts.** A browser shows a title as a tooltip
  on one long line, which is hard to read and cannot be styled. The callout
  replaces it.
- **The callout sits in `<body>`, or in the dialog for the whole map.** The
  map box is a size container (`container-type: inline-size`), and a
  `position: fixed` element inside a container is placed from the container,
  not from the window. Outside the box, fixed is fixed.
- **The callout shows on `pointermove`, not `pointerover`.** After a click
  the map redraws under a still mouse, and `pointerover` fires on whatever
  is under it. A callout then appears that the reader did not ask for.
- **The box is wider than the text column.** On windows of 861 px and
  wider, the script sets its width from where the box starts to 24 px
  short of the window's right edge, at most 1600 px. A CSS width alone
  cannot do this, because the columns are centred and the navigation width
  changes.
- **The box is sized again on four events:**
  - a window resize;
  - a change to the `html` element's `class` or `style`, which is how the
    site records a hidden or resized navigation;
  - a page width that differs from the width the box was sized for. The
    script runs before the rest of the page is parsed. The scroll bar
    appears later and narrows the page without a resize event;
  - the box's own new width. The columns are centred on their content, so
    a wider box moves its own left edge. The script measures again until
    the width holds.
- **The fit rule.** When the selected concept and everything open around it
  fit at a scale of 0.78 or more, the view shows all of it. When they do
  not, the view keeps the selected concept, its parent and its children, and
  the panel's path names the rest. The overview fits everything down to the
  minimum scale. Without this rule, the view either clips the open branches
  in a wide window or shrinks the text below reading size.
- **The text sizes are in two places.** The script measures each label with
  `SIZES` and `WEIGHTS` in `landscape_map.js` before it places it. The CSS
  draws it with the `.mm-node.dN .mm-text` rules. When they differ, labels
  overlap their boxes. The test checks that they match.
- **No category colours.** A corpus gives `c1`, `c2` and the rest its own
  meanings. The map uses only the accent, for the selection and the open
  path.

## Check it by looking

Build, serve, and open the page. Check each of these:

- Window widths of 1600, 1280, 1024 and 390 px, with the navigation shown and
  hidden. The box reaches the right edge less 24 px, and the page does not
  scroll sideways.
- Select a theme, a part, a facet and a detail. Nothing that is open is cut
  off at the edge of the map, unless the scale would go below 0.78.
- Hover on a concept and move focus to one with Tab. The callout is narrow
  and sits beside the concept, inside the window.
- Light and dark themes. The lines keep a contrast of 3:1 with the surface.
- Reduced motion: the view moves without animation.
- A link with `#mm-<id>` opens that concept.

The map animates with `requestAnimationFrame`. A browser pane that runs the
page in the background pauses animation frames, so a measurement taken there
reads a view that stopped half way. Measure after a fresh load (add a new
`?v=` to the address) with the concept in the hash, not after a click.
