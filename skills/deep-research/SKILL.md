---
name: deep-research
description: Build and review a project-scale research corpus, with parallel topic research when available, graded citations, synthesis, figures, and an offline static site. Use for explicitly in-depth, multi-source investigations that need persistent notes or a publishable research handbook. Do not use for ordinary fact-finding, a single-paper lookup, or a concise summary.
license: MIT
compatibility: Needs Python 3.10 or later and pandoc 3. The browser checks and the map pictures also need Playwright for Python with Chromium.
---

# Deep Research

## Overview

Produce a research corpus in six phases: **scaffold**, **fan out**,
**case studies** (when real-world systems ground the subject), **review**,
**synthesise**, **link**. Each phase has a template in `references/`. The
build machinery and operating guides ship with the skill and are copied into
the new corpus by `scripts/new_corpus.py`, so the scaffold has no dependency
on the installed skill after creation.

The output is a Markdown tree compiled deterministically to a static site that
opens from `file://`. Its discipline is the point: every substantive claim
carries a graded citation, every term of art carries an explainer, every
figure is either drawn here or has recorded provenance, formulas are quoted
with their constants rather than described, and every subject is one click
from the page that treats it and from its canonical reference page.

Use this when the ask is *research*, not when it is a summary. A corpus is
worth building when the answer must survive scrutiny, when the sources
disagree, or when someone will implement from it.

The skill has two parts. **Part 1, research** (scaffold, fan out, case
studies, review, synthesise, link) produces the content and its evidence.
**Part 2, presentation**
(figures, search, design and the reader's experience) governs how a reader
meets it. Presentation rules live in `references/presentation.md`, with
`references/figures.md` for drawing figures and `references/interactive.md`
for navigation, typography and search.

## Part 1: Research

## Scaffold

```bash
python scripts/new_corpus.py --dir ~/code/my-research \
    --title "Computing Solar Eclipses" \
    --description "How eclipse computational products are computed." \
    --topics 01-foundations 02-catalogs 03-global-circumstances \
    --cases 01-example-system
```

This writes the tools, templates, `AGENTS.md`, `README.md`, an empty content
tree and per-topic fragment files. Verify before going further:

```bash
cd ~/code/my-research && python tools/merge_refs.py && python tools/build.py --clean
```

Requires pandoc 3.x and Python 3.10+. Nothing else.

A corpus keeps the tools it was created with. To bring an existing corpus up
to the skill's current tools, templates and guides:

```bash
python scripts/new_corpus.py --upgrade ~/code/my-research          # list what would change
python scripts/new_corpus.py --upgrade ~/code/my-research --apply  # change it
```

- **UPG-1.** Without `--apply` it changes nothing and lists the files in
  `tools/`, `templates/` and `guides/` that differ from the skill's:

  | State | Meaning |
  |---|---|
  | `new` | The corpus lacks the file and gets it |
  | `changed` | The corpus gets the skill's copy |
  | `merged` | The corpus gets the skill's copy with its own changes in it |
  | `kept` | Only the corpus changed the file, so it stays |
  | `conflict` | The corpus and the skill changed the same lines. A person chooses |
  | `unknown` | The corpus has no record of the original (UPG-5) |
  | `retired` | The skill no longer ships the file. It stays, and is listed this once |
  | `add` | A line that `.gitignore` lacks |
  | `record` | The record of the original files is written (UPG-4) |

- **UPG-2.** With `--apply` it makes these changes. It keeps the corpus's
  own `SITE_TITLE`, `SOURCE_NOTE` and `CANONICAL_SITES` in
  `tools/build.py`, keeps files the skill does not ship (such as the
  corpus's figure scripts), and saves each file it replaces under
  `.upgrade-backup/<UTC time>/`. It adds `!content/**/*.html` and
  `.upgrade-backup/` to `.gitignore` when they are missing.
- **UPG-3.** It never changes `content/`, the TSV files, `AGENTS.md` or
  `README.md`. Rebuild and run the tests afterwards.
- **UPG-4.** It keeps every change that the corpus made to a shipped file,
  such as an added function or a style rule. Only a deleted file comes back.
  `.skill-base.zip` in the corpus holds the files as the skill shipped them,
  so the upgrade can tell the corpus's changes from the skill's. Commit it,
  and do not edit it. Merging needs Git. When the corpus and the skill
  changed the same or neighbouring lines, `--apply` leaves both versions in
  the file between `<<<<<<<` and `>>>>>>>`, names the file and ends with
  status 1. Choose the right text and remove the marker lines. The next
  upgrade does not start before that.
- **UPG-5.** An older corpus has no `.skill-base.zip`. If one of its files
  differs from the skill's, `--apply` changes nothing and ends with status 2,
  until you say what the corpus started from. `--base <folder>` names a copy
  of the skill at the version that made the corpus or last upgraded it. Old
  text of the skill passes as the corpus's own when this version is wrong, so
  read the `kept` and `merged` files. `--replace` gives up the corpus's own
  changes to shipped files. Look at the differences before you use it.

An upgrade brings tools and looks, not content. Pages written for an older
version can fail the newer `check_notes.py`, and the rules for writing in the
corpus's `AGENTS.md` stay the old ones until you update them. To bring old
research up to date as well, follow `references/gap-review.md`.

Pick the topics before fanning out. Use only as many as the subject needs:
three to six is a useful starting range, while a broad field may justify more.
Each topic is a question a reader would ask, ordered coarse to fine. Topics
are the unit of parallelism, so they must not overlap: two agents writing the
same subject produce two answers, which the review phase then has to reconcile.

## Fan out

When sub-agents are available and the user-approved scope justifies them,
assign one non-overlapping topic per agent and launch the bounded set together.
Otherwise research the topics sequentially. Give each worker the brief in
`references/research-fanout.md`, its own folder, and a slug prefix so citation
keys cannot collide.

Rules that matter more than they look:

- **Read the artefact, not the coverage.** Fetch the PDF; extract it with
  `pdftotext -layout`. Code is a primary source for what a program does.
- **Keep saved sources in the project's `docs/research/`**, one dated
  folder per piece of work (`engineering/research/` in a public
  repository that keeps private notes in `engineering/`). `var/` is scratch only. The scaffold's AGENTS.md has the
  rule under "Research materials".
- **Fall back to an archive** when a host is unreachable, and record the
  snapshot date in the reference note. Expect official sites to be down.
- **Negative findings are findings**, provided their scope is stated. Write
  them as claims about the world, not about searching: "no public
  implementation exists, under any of these terms", never "a search returned
  nothing".
- Write notes through the environment's safe file-editing mechanism, never
  through shell heredocs.
- **Teach, then document.** Each page has a lesson for a beginner, then a
  `## Reference` part for an expert. See "Write each page as a lesson".
- **Link as you write.** Each agent gives every glossary term it defines a
  canonical page in the fourth column of `terms.tsv` where one exists, and
  reports the subjects and named things its notes introduce, with the page
  or canonical URL each should link to, as rows for `links.tsv`. One agent
  owns `links.tsv`, so the coordinator merges those rows.

Agents will report separately. Check every one finished: an interrupted run
usually leaves the notes written but the fragment rows missing, so
`python tools/merge_refs.py --check` and `python tools/check_notes.py` tell
you the truth faster than the transcripts do.

## Write each page as a lesson

Research gives findings, and a page of findings in the order they were found
teaches nobody. So every page (primer, note or report) has two parts:

- **The lesson** starts with one easy everyday example and a picture of it.
  Each section then adds one idea, on the same example, from simple to
  complex. A term comes after the idea it names. The lesson has at least one
  diagram and one animation or figure that the reader operates.
- **`## Reference`** holds the tables, formulas, test conditions, sources and
  open questions, for the reader who looks something up. No sourced fact is
  dropped to make the lesson simple. It moves here.

`references/page-writing.md` has the method, the limits and an example. Read
it before you write or rewrite a page. `check_notes.py` checks the shape, and
`compare_page.py` lists what a rewrite lost.

**Give every page to an independent judge when it is written or rewritten.**
The judge is a new agent. It reads the lesson as a beginner, then the
pictures, then checks the facts. `references/review-and-fix.md`, "Judge each
page", has the brief. A page is finished when a judge reports nothing High or
Medium. For a rewrite of a whole corpus, finish and judge one page first, and
show it to the user as the model for the others.

## Case studies

Research notes slice a subject horizontally, one topic at a time. Case
studies slice it vertically: each takes one concrete real-world product,
system, project or deployment and traces how every facet of the corpus meets
inside that single artefact.

Add case studies under `content/15-case-studies/` (published at
`case-studies/`) whenever the corpus models a domain, compares architectures
or informs build-versus-buy decisions. Pick three to six contrasting real
subjects (for example a component beside a full system, an open developer
platform beside a closed commercial product, or different regulatory
regimes) that have verifiable primary documentation.

1. **Define the corpus facets** in `content/15-case-studies/facets.tsv`
   (`id`, `label`, `page`, `question`), linking each facet to the primer or
   research note that treats it in depth.
2. **Fan out one case study per folder** (`content/15-case-studies/<NN-case>/`),
   with its own `refs.tsv`, `terms.tsv`, `images.tsv` and `facets.tsv`. Each
   case study follows the lesson-then-reference shape, includes `category` in
   front matter, covers every corpus facet in `## Reference`, and has a
   `### Where reality departs from the model` section.
3. **Record every facet's evidence status** in the case's `facets.tsv`
   (`documented`, `partial`, `not-disclosed` or `not-applicable`), a concise
   uncited summary (at most 25 words), and its section anchor.
4. **Check and build the cross-case comparison matrix:**

```bash
python tools/case_studies.py --check
python tools/case_studies.py
```

`tools/case_studies.py` verifies complete facet coverage, valid statuses and
anchors, and generates `content/15-case-studies/comparison.md` (an offline,
filterable side-by-side table). `check_notes.py` and `link_check.py` check
case studies with the same standards as raw research notes. Feed any
real-world contradictions or gaps discovered by a case study back into the
affected notes, synthesis reports and maps. `references/case-studies.md` has
the method, fan-out brief and review checklist.

## Review

Do not skip this. Parallel agents converge on facts and diverge on everything
else. Run four read-only reviewers, one per dimension, then apply their
findings centrally. `references/review-and-fix.md` has the briefs.

The dimensions: **numbers and attributions**, **fidelity of the synthesis to
the raw notes**, **structure and overlap**, **terminology and style**.
Reviewers report with exact replacement text and edit nothing, so findings can
be reconciled before anything changes.

Apply mechanical fixes centrally by script (spelling, notation, glossary
merges, reference grades) and hand judgement fixes to one agent per folder
group, so no two agents touch the same file.

In practice this phase finds the errors that matter. On the corpus this skill
came from (`references/case-study.md`) it caught a constant that three notes had wrong, a claim that
nothing had been run when two things had, and a design error in the synthesis
worth 32 km on the ground.

## Synthesise

The reports layer is written last, from the raw notes, and must stand without
them. Lead with the findings that carry the most weight. Carry the citation
whenever you carry the claim: paraphrasing a sourced passage and leaving its
`[@slug]` behind breaks the corpus quietly, because a missing citation is not
an unknown one and the build cannot catch it.

Every page's `::: summary` block is written after the page, not before it.
It is the whole page in small: what the page is about, its overall answer,
the few main parts of that answer, and what to do. A list of striking
findings with their numbers is the usual failure, and it reads as random
facts. `references/summaries.md` has the method, an example and the test.

## Link

Linking is a phase of its own because parallel agents cannot cross-link
pages that do not exist yet, and because the corpus this skill came from
ended its research phase with about 430 links between its 87 pages and two
to anything outside them. A reader met "Kaguya", "ΔT" or "Baily's beads"
and had no way to the page that explains it.

The standard, in `AGENTS.md` under Linking:

- **First mention per page, once.** The first prose mention of a subject
  another page treats in depth links to that page. The first mention of a
  named organisation, mission, instrument, dataset, program, person, body or
  event links to its canonical page. A page never links to itself.
- **Canonical means the reference work or the owner**: a Wikipedia article,
  or the agency's, project's or company's own page. The hosts live in
  `CANONICAL_SITES` in `tools/build.py`. Add the subject's own agencies
  there. Never link a blog, a mirror or a news story.
- **A link is reading, not evidence.** It never stands in for a citation.
- **Glossary terms carry their canonical page** in the fourth column of
  `terms.tsv`, and the explainer ends with "Read on Wikipedia".
- **Never inside** the summary, a heading, a caption, a quotation, code, maths, a
  citation, a glossary marker or another link.
- **Floors**: five site pages and three canonical pages per research note.
- **External links open a new tab. Internal links stay in the reader's
  tab.** The build adds `target="_blank"` and `rel="noopener"` to every
  link that leaves the site, so Markdown never carries a target.

The mechanics:

```bash
python tools/autolink.py            # what links.tsv would link, per page
python tools/autolink.py --apply    # add those links
python tools/autolink.py --move --apply  # also move links up to the first mention
python tools/link_check.py --report # broken links, anchors, hosts, floors
python tools/link_check.py --online # fetch every external URL once
```

Build `links.tsv` from the topics' `_index.md` pages and the agents'
reports: one row per subject that has a home page, one per named thing that
has a canonical page. Read every proposal in its sentence before applying.
A word can carry another sense ("the axis grazes the ellipsoid" is not a
graze), a surname can sit inside a concept ("Baily's beads" is not Francis
Baily), and an acronym can follow its own expansion. Fix such cases by
tightening the pattern, with a lookahead where needed, and rerun from the
unlinked text. `autolink.py` is idempotent, so a second run that proposes
nothing confirms the pass.

Text written above a link later leaves the link at a later mention, and a
reader meets the name unlinked first. `--move` moves such a link up to the
first prose mention when the link's text is the mapped name. A glossary
marker counts as the first mention of its term, and so does an existing
link with the same words to another page, so neither is followed by a
second link. A bold label that opens a paragraph or list item acts as a
heading and is never linked. Named tools and companies stay links in the
text; give each a glossary row with its canonical page too, so the
glossary page lists it. Verify canonical URLs before adding them. When
the network is closed, keep to titles the corpus already cites or that a
search confirms, and run `--online` later from a workstation.

## Part 2: Presentation

## Figures

A lesson needs a diagram and an animation or a figure that the reader
operates. Plan them with the lesson's stages, and draw them once the text of
the stage is settled. `figlib` has helpers for motion, and the page plays an
animated figure while it is in view (`references/figures.md`, "Animated
figures"). Every figure, drawn here or not, needs provenance:

- **Drawn here**: a Python script in `tools/figures/` importing `figlib.py`,
  emitting one SVG. The build inlines our SVGs so they follow the theme
  toggle. A chart made of rows and bars that must reflow on a phone, or
  whose rows link to sections, is an HTML figure instead:
  `figlib.HtmlFigure` writes `img/name.html`, and the build inlines it the
  same way (`references/figures.md`, "HTML figures").
- **Third party**: public domain or openly licensed only, with the licence
  confirmed on the file's own page and quoted in the provenance row.

Every image needs a row in a `content/<topic>/images.tsv` or the build fails.
An image with no provenance is the same defect as an uncited claim. The row's
sixth column is the picture's short title, at most six words and unique; the
merge and the build refuse a picture without one.

A figure is either a **schematic**, which says so on its face, or a **data
figure**, whose numbers already appear in the corpus with a citation the
caption repeats. Never fit a curve through points a source did not give.

**Render every figure and check it against the physics before moving on.** A
figure that builds is not a figure that is right. Read the rendered image back
and ask whether each element says what the caption claims: whether the case
being illustrated is actually the case drawn, whether labels sit on the
features they name, whether anything drawn contradicts a neighbouring panel.
A wrong diagram is worse than no diagram, because it is believed. This is the
defect class that survives every other check in this skill, since the build
validates provenance and determinism but cannot know what the drawing means.
`references/figures.md` has the brief and a checklist.

## Search

A corpus of any size is unusable without it. A reader arrives knowing a term,
not a folder, and the navigation tree cannot answer "where is the umbral
radius defined". **The build ships search already**: it writes a section-level
index at the end of every build and `site.js` builds the control. There is
nothing to add, but three things are worth knowing, because they are what
makes it work offline and what you must not undo.

- **The index is a script, not data.** The site must open from `file://`,
  where `fetch()` of a local file is refused. So the index is written as
  `assets/search-index.js` assigning one global, and is loaded by inserting a
  `<script>` on the first keystroke. Never convert it to a JSON fetch; it will
  work on your server and fail for every reader who opens the folder.
- **Records are sections, not pages.** A hit lands on the passage, with its
  own heading and anchor. Page-level hits send a reader to the top of six
  thousand words to hunt.
- **Ranking is BM25 over the section text**, with the page title and heading
  folded in at extra weight. Length normalisation matters more than it sounds:
  without it the glossary, one very long passage, outranks the prose for every
  word it happens to define.

Check it by searching for a term you know is in one place, and confirm the
first hit is that place. `references/interactive.md` has the rest.

## Design and the reader's experience

The build provides a sticky page contents rail, breadcrumbs, a linear
Prev/Next order, offline search, and a zoom view for every picture. The zoom
view shows each picture's title and caption (long captions behind a subtle
"Read more"), steps through the page's pictures with faint ‹ ›, plays
animations, and has a "Show on page" link. A generated Figure index page
lists every picture in one table for review, and a generated Topic map
draws every topic as a radial mind map with its cross-links bundled, each
node a link to its page. On a desktop the reader can hide the navigation
and drag the column lines to fit a wide table, and the columns sit centred
in a wide window. On a phone the page contents fold to one "On this page"
line above the title. Custom properties on `:root` set the vertical
spacing, so a site sets its own values in `content/theme.css`, which the
build links after `site.css`, to make its pages denser. The same file gives
the seven category colours (`c1` to `c6` and `n`) their meanings, and sets
fonts and classes of the corpus's own. Markdown has content blocks for what
prose and tables show badly: panels side by side, callouts, numbered steps,
a flow of boxes, legends, chips and keys; the build refuses a block class it
does not know. Page addresses leave out the folders' two-digit numbers
(`10-raw/01-foundations/` is published as `research-notes/foundations/`),
and the build points every link at its target's address.
`references/presentation.md`
holds the rules: design tokens, category colours, the site theme, content
blocks, subtle controls, reading comfort and the resizable page layout, spacing properties, page addresses, picture titles and
anchors, the zoom view, the figure index, the topic map, labels and view panels in drawn
figures, and full screen for any 3D viewer. `references/interactive.md`
covers navigation, typography and search.

## Landscape map

A landscape map is one page that shows the concepts of the corpus as an
interactive mind map: a label, one sentence of what the corpus finds, and a
link to the section that explains it. A reader sees the whole subject before
reading, and finds a concept's section without the navigation tree. Make one
when the corpus has a primer or a series of parts and about 60 or more
concepts worth naming.

A person writes the outline in `landscape.tsv`, one row per concept, in four
levels: three to five themes, the parts, their facets and the details.
`python tools/landscape_map.py` checks it and writes `content/landscape.md`.
Each line carries no citation, so it must make no claim that its section
does not make. Give each part's rows to one agent, then have an independent
reviewer read every line against its section, and repeat until no High
findings remain. `references/landscape-map.md` has the outline rules, the
review, what the reader gets, the layout rules that are not obvious and a
check list.

## Reference-architecture map

When the corpus describes a kind of system, draw its reference
architecture as one zoomable map: a tab per depth (layers, parts,
components), text that appears as the boxes grow, and one view per
question a reader asks, such as where each box runs or who supplies it.
Make one when the synthesis report has a table of layers or blocks with
their parts. Its files keep the word "architecture" in their names
(`architecture.tsv`, `tools/architecture_map.py`,
`references/architecture-diagram.md`). They have
nothing to do with diagrams of one software system.

This map places parts in layers. It draws flows between groups only,
not which box uses which.
For one software system that readers build or run, such as a repository
and its services, draw C4 views instead, with typed elements, labelled
relations, people and outside systems.

`architecture.json` describes the diagram: its groups by role (stack,
loop, band across all, flows between), its depths, its facets (placement
views that regroup the boxes, colour views that colour and tag them), the
report to check names against, and the page text. `architecture.tsv` has
one row per box, linked to its section, with one column per facet.
`python tools/architecture_map.py` checks both and writes the page, and
`tools/figures/render_map_pngs.py` draws every tab and view as a PNG for
download. Copy `tools/examples/architecture/` to start.

Take the groups from the report, keep each group MECE (a box goes where it
decides, not where its speed puts it), and record each boundary decision
with its reason. Then run independent reviewers over the table until no
High findings remain. `references/architecture-diagram.md` has the
method, the config keys, the checks, the PNG export and the worked
example.

## Review it yourself

```bash
python -m unittest discover -s tools -p "test_*.py"   # addresses, page frame
python tools/build.py --serve      # http://localhost:8000
```

Look at the pages. Every defect this skill documents was found by looking,
not by reading the build output.
Look on a wide monitor as well as a laptop and a phone: scroll deep into a
long page, open the page with the widest table, and click a citation near
the end (`references/presentation.md` "Reading comfort").

## Licence before publishing

A public corpus with no licence is all rights reserved: readers can look but
may not reuse it. So before the first publish (a push to a public repository
or a deploy of the site), check for `LICENSE` and `LICENSE-CONTENT`. If the
user has set no licence, ask them once, with one short line per option:

- **CC BY 4.0 for text and figures, MIT for code** (recommended): any reuse,
  commercial included, with credit.
- **CC BY-SA 4.0 and MIT**: reusers must share alike, which deters textbooks
  and papers.
- **CC0 and MIT**: no credit required.

Third-party images keep their own licences whichever is chosen; the
`images.tsv` rows already record them, so the notice says "third-party images
as credited". Take the copyright holder from `git config user.name` and confirm
it in the same question. Then write `LICENSE` (MIT), `LICENSE-CONTENT` (the
full CC legal text, with a header saying what it covers), a Licence section in
`README.md`, and the notice in `SOURCE_NOTE` in `tools/build.py`, so every page
footer carries it. Rebuild before deploying.

## Traps

- **Heredocs lose a level of backslash escaping.** A CSS or regex escape
  written through one arrives mangled. Put scripts in a file.
- **A backslash in a replacement string** is a regex escape. Use a function
  replacement when substituting text you did not write.
- **Pandoc takes one citation key per bracket.** `[@a; @b]` renders as literal
  text and the build cannot tell.
- **Two builds at once race.** `--clean` wipes `site/` under the other agent.
  Build without `--clean` while agents work.
- **Inline code with a border changes line height**, leaving paragraphs
  ragged. Use an inset shadow.
- **Don't ship dead CSS.** If a rule changes nothing when tested, the
  diagnosis was wrong; find the real cause.
