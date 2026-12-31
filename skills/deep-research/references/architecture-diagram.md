# Reference-architecture map: a kind of system as one zoomable drawing

A reference-architecture map is one page that draws a kind of system from
its top groups down to its components. Each box has a short label and one
line that says what it does. It can have examples, and it links to the
section of the corpus that explains it. The reader picks a depth with a
tab and a view with a button. Text appears as the boxes grow on the
screen, like the labels of a map. Its files use the word `architecture`
in their names. It is not a diagram of one software system.

Make one when the corpus describes a kind of system at three depths. The
synthesis report gives its layers or blocks and their parts. The research
notes name what the parts are made of. A corpus about a market or a method
usually has no system to draw; its landscape map (`landscape-map.md`) is
the right picture.

**What it is not.** The map places parts in layers and groups. It draws
flows between groups only: no relations between boxes, no people and no
outside systems. Readers who know C4 or UML read a layered drawing of one
software system as "a box uses the box below it", which a map does not
promise. For one software
system, such as a repository and its services, draw C4 views instead, for
example from a LikeC4 model in that repository, checked against the code.
Name the system and the scope in the page title, and write a
`legend` for every view in the config, the logical view included, so that
no colour or position is left unexplained.

One config file (`architecture.json`) and one table (`architecture.tsv`)
describe the diagram. The tools are the same for every corpus.
`tools/examples/architecture/` holds a small complete example: a weather
station network with a stack, a loop, a band, two flows and three facets.
Copy it to start.

## The files

| File | What it is |
|---|---|
| `architecture.json` | The config: groups, depths, facets, the report to check names against, the page text. Written by hand. |
| `architecture.tsv` | The table, one row per box. Written by hand. |
| `tools/architecture_map.py` | Checks the config and the table and writes the page (`content/architecture.md` by default). |
| `tools/architecture_map.js` | Draws the diagram. The tool puts it inline in the page. |
| `templates/static/site.css` | The `.ad-*` rules. The page adds one colour rule per facet value. |
| `tools/map_pngs.py` | The PNG manifest, the staleness check and the Download section. |
| `tools/figures/render_map_pngs.py` | Draws every tab and view as a PNG in headless Chromium. |
| `tools/test_architecture_map.py`, `tools/test_map_pngs.py` | Tests of the checks, the page, the PNGs and the drawing. |

```bash
python tools/architecture_map.py --check   # check the config and the table
python tools/architecture_map.py           # check, then write the page
python tools/build.py --clean
uv run --with playwright==1.58.0 python tools/figures/render_map_pngs.py
python tools/build.py                      # again, for the Download section
python tools/map_pngs.py --check           # the PNGs match their sources
```

The page is generated. Change the config or the table and run the tool
again. Never edit the page. `--updated` sets the page's date (default
today).

## The method

### 1. Take the groups from the synthesis report

The report (`20-reports/`) states the system's structure first, as tables
with one row per layer or block and its parts:

```text
| Layer | Parts | Basis |
|---|---|---|
| Applications | missions, skills, user interface, integrations | ... |
```

The diagram draws the report; it does not invent a structure. If the report
has no such table, write it first. Each group of the diagram is one of
these roles:

- **stack:** layers one above the other, such as the software on a machine.
- **loop:** blocks that feed each other in a cycle, such as a learning loop
  off the machine. The diagram draws it as a column, like a stack.
- **band:** concerns that apply across every layer and block, such as
  safety or security. The diagram draws it as one bar under the columns.
- **flows:** what passes between two columns. The diagram draws each as an
  arrow between them. When other columns are between the two, the arrow
  runs in a lane of its own under all the columns.

A diagram needs at least one stack or loop. Stacks and loops are drawn as
columns from left to right in the config's order.

### 2. Make the layers MECE, and record each boundary

The boxes in a group are mutually exclusive and collectively exhaustive
(MECE). Every part of the system has one box. No two boxes claim the same
part. Two rules settle most disputes:

- **A box goes where it decides, not where its speed puts it.** Motion
  control can run as fast as the real-time core; what puts it in the
  autonomy layer is what it decides. Speed is a facet, not a layer.
- **A shared thing has one owner.** Two layers can both seem to own a box,
  such as logging on the machine and data collection in the loop. Give it
  to one, and make the other row say what is different.

Record each boundary decision with its reason, in the report ("Boundaries
between the layers") or in the review note. A later writer who moves a box
must read it first.

### 3. Three depths, each with a source

| Depth | Tab | Source |
|---|---|---|
| 0 | none | the groups, one row each |
| 1 | first tab | the report's layers and blocks, and the band's concerns |
| 2 | second tab | the report's parts of each layer and block |
| 3 | third tab | the components the research notes describe |

A deeper level would have no source behind most boxes. The config names the
tabs (`"depths"`); one or two depths are allowed for a small system.

### 4. One row per box, linked to its section

Each row links to the section that supports it, as
`10-raw/07-machine-software/machine-software.md#open-stacks`. The line
states what that section finds, in at most 25 words, without a citation:
the link is the evidence. Do not repeat a fact of the parent or a sibling
row; each row says something of its own.

### 5. Facets from the questions readers ask

A facet is a view that answers one question about every box. List the
questions the readers ask of the system, such as "where does it run?",
"how fast does it loop?" and "who supplies it?". Make each one a facet,
with one column in the table. There are two kinds:

- **placement:** regroups the boxes by a place. A box can be in several
  places, so the cell holds codes separated by commas. The view draws one
  band per place, in the value order, and puts each box in every band where
  it runs. Band rows have no placement, because they apply everywhere.

  A parent's places are the union of its children's. Leave a parent's cell
  blank and the tool fills it, in the value order. A filled cell must equal
  the union.
- **colour:** colours each box by one value and puts a short tag at its
  top right. The legend lists the values in order.

### 6. The name check

The config names the report and the table header for each group. The check
fails when the rows under a group differ from the report's rows in name or
order. It also fails when a row's parts differ from the report's parts. The diagram
then stays in step with the report: change the report first, then the
table.

### 7. Independent reviews until no High findings remain

`--check` covers the structure, not the truth of each line. After the table
is complete, run independent reviewers (sub-agents that have not seen
earlier reviews). Split the table among them by group. Each reads every row
against its linked section and reports:

- a row in the wrong layer, or a boundary that breaks MECE;
- a wrong place, rate or supplier;
- a line that its section does not state, or that drops a qualifier;
- a row that repeats a fact of another row.

Record each round in a dated review note with a table of findings,
severity and action. Fix, then run a new reviewer on the changed rows and a
scan of the whole table for repeats. Repeat until no High findings remain.

## The config

`architecture.json` is read with the standard library. Keys:

| Key | Meaning |
|---|---|
| `table` | The table file, relative to the corpus root. Default `architecture.tsv`. |
| `page` | `file` (under `content/`, default `architecture.md`), `title`, `description`, `order`, and `intro`: the Markdown above the diagram. |
| `depths` | One to three tab names, such as `["Layers", "Parts", "Components"]`. They also name the PNG files (`layers`, `parts`, `components`). |
| `limits` | `label_words` (4), `line_words` (25), `examples` (4). |
| `groups` | In order: `{"id", "role"}`. A `band` group takes `applies_to`, the panel's "Applies to" text. A `flows` group takes `between`, the ids of two columns, left first, and optionally `directions`: `{"row-id": "forward" or "back"}`. Without it the flows alternate, the first forward. |
| `logical` | The first view: `label`, `legend`, `caption` (for PNG captions). |
| `facets` | In order, one per view after the logical one. See below. |
| `names` | Optional. `report` (under `content/`), `parts_header` (default `Parts`), and `tables`: `{"group-id": "first header of its report table"}`. |
| `repos` | Optional, for a corpus about a code repository: `{"name": {"path", "url"}}`. `path` is the checkout, from the corpus root. `url` ends with `/`; a file's address is `url` + its path. Pin it to a commit. |

Each facet:

| Key | Meaning |
|---|---|
| `id` | The view's id, used in PNG names and colour classes. |
| `kind` | `placement` or `colour`. |
| `column` | The table column that holds the value. |
| `label` | The view's button. |
| `fact` | The panel's name for the value, such as "Runs on". |
| `legend`, `caption` | The legend under the drawing, and the end of the PNG caption. |
| `values` | In order: `{"code", "label"}`. A colour facet adds `tag` and `colour`. |
| `title` | Placement only: the title above the bands. |
| `one_at_deepest` | Placement only: a row at the deepest depth has exactly one place. |
| `parent` | Colour only. `first-of-children` makes a parent's value the first, in the value order, of its children's values (the fastest loop). `same-or-mixed` makes it the children's value when they all have the same value, and the value that `mixed` names when they differ. Leave a parent's cell blank and the tool fills it. |
| `mixed` | With `same-or-mixed` only: the code of the value for a parent whose children differ, such as "Several packages". |
| `legend_tags` | Colour only, default true: the legend writes "tag: label" unless the label starts with the tag. |

A `colour` has one of three forms:

- a category colour, `c1` to `c6` or `n`, drawn with its tint and line;
- a hue and a share, such as `c3 40%`, mixed with the surface. Use it for an
  ordered scale;
- `plain`: the surface with a dashed edge, for "none" or "all".

The page writes these as CSS rules from the site's tokens, so both themes
apply.

## The table

Columns, separated by tabs: `id parent label line examples link`, then one
column per facet, in the config's order.

- **id:** lower-case kebab-case, unique. Prefix a row with its parent's id
  (`autonomy-planning-arm`), so two writers cannot choose the same id.
- **parent:** the row above. A group row has none.
- **label:** at most four words. **line:** one sentence of at most 25 words.
- **examples:** at most four, separated by semicolons.
- **link:** a page under `content/` and a heading. Group rows and flows may
  have none; every other row needs one.
- **A link into a repository:** `name:path#anchor`, where `name` is a key
  of `repos`. The check reads the file in the checkout. A Markdown file
  takes a heading anchor as GitHub writes it. A code file takes a line
  anchor, `#L12` or `#L12-L30`, or none. The page links to the address
  under `url`, so a reader without the checkout can follow it.

A malformed config fails first, with the key named. Then the check fails
on each of these:

- a duplicate or bad id, an unknown parent, a cycle, or a row deeper than
  the last depth;
- a missing group row;
- a missing or long label or line, `[@` or `[?` in a text, or too many
  examples;
- a value outside its list, a missing placement, or a placement on a band
  row;
- a component in two places, when `one_at_deepest` is set;
- a child in a place its parent is not, or a parent in a place none of its
  children is;
- a parent whose value is not the first of its children's, when the facet
  sets `parent`;
- a name that differs from the report;
- a broken link or heading;
- an unknown repository, a missing checkout or file, or a code link with an
  anchor that is not a line anchor.

## What the reader gets

- **A tab per depth.** Each tab draws the whole system at that depth. A
  part with no components shows as a box on the third tab too.
- **Semantic zoom.** A box shows its name first, then its line, then its
  examples, as the reader zooms in. Each text size has a scale below which
  it is hidden, so the overview has no unreadable small text.
  A title wraps at spaces. When one word of a title is wider than its box,
  that title gets a smaller font, down to the size of the box names.
- **The panel.** Selecting a box shows its path, name, line, facts, examples,
  a "Read" link to its section and its children. A child at a deeper depth
  opens its tab.
- **Views.** The logical view groups by layer and block. A placement view
  draws one band per place. A colour view colours and tags each box.
- **Full screen, Fit, + and −, List.** List shows the table as nested links
  again. `architecture.html#ad-<id>` opens the page with that box selected.
- **PNG.** When the PNGs exist, the toolbar links to the PNG of the view on
  the screen, and the page ends with a Download section.

## PNG export

`render_map_pngs.py` opens the built page in headless Chromium, in the light
theme, once per tab and view. It copies the drawing at scale 1 with every
text level shown and the legend under it, and captures it at twice the
drawing's scale. At 2× the smallest text, the examples on the third tab, is
about 20 px high.

A browser captures at most 16,384 px along either side of one image. A
drawing can be wider or taller than 8,192 CSS px. Then the script lowers the
scale until the longest side fits, and prints the scale it used.

`content/img/maps/manifest.tsv` lists each PNG with its size and a SHA-256
over the table, the config and the script. `map_pngs.py --check` fails when
any of them changed after the PNGs were drawn. The Download section shows
each PNG as a picture that opens in the site's zoom view. Its size and a
download link are under it. The figure index loads each picture only when
it is scrolled into view.

## Worked example: a weather station network

`tools/examples/architecture/` has the smallest complete example. Its report
describes a network of weather stations.

- **Groups:** `station` (stack), `service` (loop), `concerns` (band) and
  `flows` between the station and the service.
- **Depths:** the layers and blocks, their parts, and the components of some
  parts.
- **Facets:**
  - Deployment: placement over three places, the cloud service, the station
    board and the sensor heads, with one place per component.
  - Timing: colour over the loop rates. Darker is faster, and a parent takes
    its fastest child's rate.
  - Owner: colour over who maintains the box.
- **Boundaries:** the radio link is part of the firmware, because the
  firmware decides when to send. The queue is part of the service, although
  the readings come from the station.

A real corpus has several hundred rows, so plan more than one review round.
A frequent finding is a row that repeats another row's fact.

## Check it by looking

Build, serve, and open the page. Check each of these:

- Every tab in every view: no box text spills out of its box, and the
  flows point the right way.
- Zoom in on the third tab: the lines and examples appear in turn.
- Select a box on the first tab, then a child in the panel: the tab changes.
- A placement view: a box that runs in two places appears in both bands.
- A colour view: the legend matches the boxes, in both themes.
- Full screen, then Escape. A link with `#ad-<id>` opens that box.
- The Download section: a wide PNG opens in the zoom view at its fitted
  size, and zooming out does not zoom in.
