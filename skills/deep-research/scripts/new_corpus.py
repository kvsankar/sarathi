#!/usr/bin/env python3
"""
Scaffold a research corpus: the build machinery, the conventions file, and an
empty content tree ready for research agents to fill.

    python scripts/new_corpus.py --dir ~/code/my-research \
        --title "Computing Solar Eclipses" \
        --topics 01-foundations 02-catalogs 03-global-circumstances

The corpus is a Markdown tree compiled deterministically to a self-contained
static site. Nothing here fetches anything: the research agents do that.
"""

from __future__ import annotations

import argparse
from datetime import date as calendar_date
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
ASSETS = SKILL / "assets"
GUIDES = SKILL / "references"
TOPIC_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


AGENTS_MD = '''# Working in this repo

Agent-facing guide. Read this before writing anything here.

## What this is

{description}

The deliverable is a static research site built from Markdown: pandoc, graded
citations, glossary explainers, deterministic output. The audience is someone
who will act on the findings and needs to know which sources matter, and why.

## Layout

```
content/
  00-meta/      research plan, method and source policy
  05-primer/    background for a reader new to the subject
  10-raw/       per-topic research notes, one folder per topic
  15-case-studies/  real-world systems traced across the corpus facets (optional)
  20-reports/   the synthesis: summary, design, open questions
references.tsv  GENERATED bibliography, merged from content/**/refs.tsv
links.tsv       hand-kept map of subjects and names to the pages they link
glossary.tsv    GENERATED glossary, merged from content/**/terms.tsv
images.tsv      GENERATED image provenance, merged from content/**/images.tsv
guides/         research, review, figure and interactive operating briefs
normalisations.tsv  corpus-approved literal prose replacements
url-names.tsv   URL names for folders whose name without its number is not enough
tools/build.py  the whole build
templates/      HTML shell, pandoc fragment template, CSS/JS
site/           generated output, gitignored
var/            scratch only: cloned repos, temporary files, gitignored
```

## Research materials

Saved sources, downloads, extracted text and the reports of research agents
go in the project's `docs/research/`, one dated folder per piece of work:
`docs/research/<yyyy-mm-dd>-<topic>/`. The project is the repository or
folder that holds the corpus: `docs/research/` here when the corpus is the
repository, the parent's `docs/research/` when the corpus is a folder inside
a project. A public repository that keeps private
notes in an `engineering/` folder uses `engineering/research/`. Never put them
in `var/`. The corpus `.gitignore` keeps PDF and HTML files out of git, so
the saved documents stay local while the notes and hash lists are committed.

## Commands

```
python tools/merge_refs.py        # fragments -> references.tsv, glossary.tsv, images.tsv
python tools/build.py --clean     # content/ -> site/
python tools/build.py --serve     # build, then localhost:8000
python tools/check_notes.py       # notes against the shape below
python tools/compare_page.py PAGE # what a rewrite of a page lost, against git HEAD
python tools/normalise_prose.py   # apply normalisations.tsv outside protected spans
python tools/fix_math.py          # TeX pandoc's math parser rejects
python tools/autolink.py          # first mentions links.tsv would link; --apply adds them; --move also moves late links
python tools/link_check.py        # broken links, hosts and link floors; --report, --online
python -m unittest discover -s tools -p "test_*.py"   # page addresses and page frame
python tools/case_studies.py      # facets.tsv -> content/15-case-studies/comparison.md (guides/case-studies.md)
python tools/landscape_map.py     # landscape.tsv -> content/landscape.md (guides/landscape-map.md)
python tools/architecture_map.py  # architecture.json and its table -> the diagram page
                                  # (guides/architecture-diagram.md)
python tools/map_pngs.py --check  # the map PNGs match their tables and scripts
```

Requires pandoc 3.x on PATH and Python 3.10+. No pip dependencies.

## Page addresses

A folder's two-digit number orders and identifies it; page addresses leave it
out. `content/10-raw/01-foundations/` is published as
`research-notes/foundations/`: `url-names.tsv` gives `10-raw` that name, and
every other folder takes its name without the number. Write links between
source files as usual; the build points each one at its target's address. The
build fails if two folders would get one address, or if a URL name is also a
source folder's name. Renaming a published folder changes its addresses.

## Invariants: do not break these

1. **Every substantive claim carries a citation.** `[@slug]` resolved from a
   `refs.tsv`. An unknown slug fails the build.
2. **Every source carries an evidence grade**: `primary`, `peer-reviewed`,
   `preprint`, `company`, `survey`, `trade`, `vendor`, `unsourced`. A program's
   own documentation proves what it does, never how good it is.
3. **Jargon carries a `[?slug]` explainer** from a `terms.tsv`.
4. **The build is deterministic.** Same input bytes, same output bytes.
5. **The site states positions, not revisions.** Rewrite a page when a finding
   supersedes it. Never narrate what it used to say.
6. **Formulas are quoted, not paraphrased**, with their constants named. A
   reader must be able to implement from the note.
7. **Never narrate the research process.** No "the brief", no "this session",
   no "search budget", no lists of queries, no tools and no account of how a
   page was fetched. The reader has none of those. A negative finding states
   its scope instead: what does not exist, and over what range that holds.
   Record second-hand facts as evidence, "reported secondhand and
   unconfirmed", not as process, "found in a search summary".

## The required note shape

Each topic folder under `content/10-raw/` holds one or more notes, an
`_index.md`, a `refs.tsv` and optionally `terms.tsv` and `images.tsv`.

Front matter is flat YAML: `title`, `description`, `order`, `status`,
`updated`, `tags`.

Body, in this order:

1. A `::: summary` fenced div: the whole page in small, for a reader who
   reads nothing else. See "Summaries" below.
2. **The lesson,** under `##` headings, for a reader with no background. See
   "The lesson and the reference" below. It starts with `## Start here: ...`
   and ends with **What a developer should do**, the concrete advice.
3. **`## Reference`**, for an expert, with `###` headings: the findings with
   their formulas, tables, test conditions and dataset identifiers. Then:
   - **Sources compared**: a table with what each source gives that others
     do not.
   - **What this changes**, saying "nothing" explicitly if that is the answer.
   - **Open questions**, each naming the artefact to obtain rather than a
     topic to think about.

`refs.tsv` rows: `slug<TAB>grade<TAB>title<TAB>url<TAB>note`. Prefix every slug
with the topic's short prefix so slugs never collide across topics. The note
says what the source is good for and whether it was read or only summarised.

`terms.tsv` rows: `slug<TAB>label<TAB>definition<TAB>url`. The url is
optional and names the term's canonical page, a Wikipedia article or the
owner's own page, which the explainer offers as "Read on Wikipedia".

## The lesson and the reference

Every page teaches a beginner first, and serves an expert after that. Primer
pages, research notes and reports all follow this rule.
`guides/page-writing.md` has the method and an example. Read it before you
write or rewrite a page.

- **Start simple.** One everyday example with small round numbers, and a
  picture of it. The same example runs through the whole lesson. No table,
  formula, study or product name in the first section.
- **One idea in each stage.** Each `##` section adds one idea to the last. It
  says why the idea is needed, explains it in plain words, works it on the
  example, and only then gives the technical term. Its heading states the
  idea.
- **Show it.** The lesson has at least one diagram, and at least one
  animation or figure that the reader operates.
- **Keep the evidence out of the way.** The lesson cites one or two findings
  in each stage. All other findings, tables and formulas go under
  `## Reference`. No sourced fact is lost.
- **Made-up numbers say so.** They lie in the range of the sources and never
  carry a citation.
- **An independent judge reads every page after it is written or rewritten**
  (`guides/review-and-fix.md`, "Judge each page"). A page is finished when a
  judge finds nothing High or Medium.
- `tools/check_notes.py` checks the shape and the limits.
  `tools/compare_page.py` lists what a rewrite lost. A page that is only a
  table to look things up in has `shape: reference` in its front matter.

## Summaries

A summary says what the page is about, what it concludes and what to do about
it. It is not a list of findings. Write it last, from the finished page.

- **Open with a paragraph** of two to four sentences: the question in plain
  words, then the overall answer.
- **Then up to five bullets,** one for each main part of the page, in the
  page's order. Each gives a general conclusion and its reason. The first few
  words are bold.
- **Close with a sentence or two:** what to do, and the main limit of the
  evidence.
- **Leave out** single results, names of studies, part numbers and terms not
  yet explained. Give a number only when the number is the answer.
- **Claim nothing that the page doesn't,** and keep its limits.
- Aim for about 200 words. `tools/check_notes.py` checks the shape, on every
  page that has a summary. It can't check the sense, so test it: a reader who
  sees only the summary can say what the page concludes.

`guides/summaries.md` has the method and an example.

## Writing standards

- In the reference, lead with the finding. In the lesson, lead with the need
  for it.
- One idea per sentence. No em-dashes, no parentheticals longer than three
  words, no semicolons joining clauses.
- Name units every time. Date everything. Record provenance.
- Negative findings state their scope and evidence basis without narrating
  search tools or session history.
- British spelling; one name per thing; symbols consistent across the corpus.
- Maths: `$...$` inline and `$$...$$` display; pandoc renders MathML. Maths
  works in the TSVs too, so write LaTeX rather than transliterating.

## Linking

A reader who meets a subject should be one click from the page of this site
that treats it in depth and from the reference page that defines it.

1. **Link the first mention on each page, once.** The first prose mention of
   a subject another page treats in depth links to that page. The first
   mention of a named organisation, mission, instrument, dataset, program,
   person, place or event links to its canonical page. Later mentions stay
   plain, and a page never links to itself.
2. **Canonical means the reference work or the owner.** A Wikipedia article,
   or the page of the agency, project or company that owns the thing. Never
   a blog, a mirror or a news story. The hosts are listed in
   `CANONICAL_SITES` in `tools/build.py`. Add the subject's own agencies and
   projects there before linking them.
3. **A link is reading, not evidence.** It never replaces a `[@slug]`
   citation.
4. **Give a glossary term its canonical page** in the fourth column of
   `terms.tsv` whenever one exists.
5. **Never link inside** the summary, a heading, an image caption, a quotation, code,
   maths, a citation, a glossary marker or another link.
6. **Floors.** Every research note links at least five other pages of the
   site and three canonical pages outside it, counting its glossary terms.
7. **External links open a new tab, internal links the same tab.** The build
   adds `target="_blank"` and `rel="noopener"` to every link that leaves the
   site, so never add a target by hand.

`links.tsv` maps a pattern, a Python regular expression matched on word
boundaries, to a target: a page relative to `content/` or a canonical URL.
After writing a note, add a row for each subject or named thing it
introduces, run `python tools/autolink.py`, read each proposal in its
sentence, and run it again with `--apply`. Tighten a pattern that links the
wrong sense of a word rather than accepting the link. Text added above an
existing link leaves the link at a later mention: `--move` moves a link up to
the first mention when the link's text is the mapped name. A glossary marker
is the first mention of its term, so a name is not linked again after its
explainer. Named tools and companies stay links in the text; a glossary row
for one, with its canonical page, puts it on the glossary page. `tools/link_check.py`
checks relative links and anchors after a build, the hosts and the floors;
`--online` fetches every external URL once on a machine with network access.

## Formatting

The table of blocks is in `guides/presentation.md`, "Content blocks".

- **Blocks.** Side-by-side panels (`:::: cols` around `::: panel` blocks),
  callouts, numbered steps, a flow of boxes, a legend, inline chips and keys.
  Write them as fenced divs and bracketed spans, for example
  `::: {{.callout .c2}}` and `[Optional]{{.chip .c2}}`. The build fails on
  a class it does not know.
- **Colours for kinds.** `c1` to `c6` and the neutral `n`, the same on pages
  and in figures. Give each a meaning in `content/theme.css`
  (`--software: var(--c1)`) and show it in a legend. Colour never carries a
  distinction alone.
- **The corpus's own look.** `content/theme.css` loads after the skill's
  stylesheet: spacing, fonts and classes of this corpus. Fonts go in
  `content/fonts/` with a licence row in `content/fonts.tsv`.
- **Charts that change shape on a phone** are HTML figures: a script in
  `tools/figures/` that uses `figlib.HtmlFigure` and writes `img/name.html`,
  with an `images.tsv` row like any figure. Drawings stay SVG.

## Things that cost time

- Shell heredocs can lose a level of backslash escaping. Write content through
  the environment's safe file-editing mechanism and put scripts in files.
- Pandoc takes one citation key per bracket: `[@a] [@b]`, never `[@a; @b]`.
- `[@slug]` and `[?slug]` in prose examples must sit inside code spans.
- Do not run two builds at once; `--clean` wipes `site/` under the other.
'''


README_MD = '''# {title}

{description}

Markdown in `content/`, compiled deterministically to a self-contained HTML
tree in `site/`. No backend, no build-time network access; the output opens
directly from `file://`.

Read **AGENTS.md** first for the conventions and invariants.
The reusable operating briefs are under **guides/**.

## Build

```
python tools/merge_refs.py
python tools/build.py --clean
python tools/build.py --serve      # then http://localhost:8000
```

Requires pandoc 3.x and Python 3.10+.

Project-specific literal prose replacements belong in `normalisations.tsv`.
The normaliser ships with no subject-specific substitutions.

## What the build gives you

- Graded `[@slug]` citations, numbered per page, colour-coded by evidence
  grade, with a per-page reference list.
- `[?slug]` glossary explainers that open on hover, tap, click or focus, and a
  full A to Z listing wherever a page contains `<!--GLOSSARY-->`.
- MathML from `$...$`, including inside glossary definitions and reference
  titles.
- Breadcrumbs, a single linear Prev/Next reading order, and a sticky page
  contents rail beside the prose with the current section marked.
- Figures: our own SVGs inlined so they follow the theme, third-party images
  gated behind a provenance file, and a lightbox with pan, zoom and reset.
  Charts made of rows and bars can be HTML figures that reflow on a phone.
- Content blocks (panels side by side, callouts, steps, flows, legends, chips)
  and seven category colours, in both themes.
- `content/theme.css`, if present, for this corpus's own spacing, fonts and
  colour meanings.

To bring the tools up to a newer version of the skill, run the skill's
`scripts/new_corpus.py --upgrade <this folder>`, then again with `--apply`.
It keeps this corpus's own changes to them. `.skill-base.zip` holds the files
as the skill shipped them, which the upgrade needs: commit it, and don't edit it.
'''


GITIGNORE = """# Generated output
site/

# Scratch, and copies of source documents saved under docs/research/
var/
*.pdf
*.html
!templates/*.html
!templates/**/*.html
# HTML figures written by tools/figures/ scripts
!content/**/*.html

# Files an upgrade replaced (scripts/new_corpus.py --upgrade --apply)
.upgrade-backup/

# Python
__pycache__/
*.pyc

# OS
.DS_Store
Thumbs.db

# Browser automation scratch
.playwright-mcp/
"""


NORMALISATIONS_TSV = """# source<TAB>replacement
# Add only replacements approved for this corpus. They are case-sensitive and
# are applied outside code, maths, URLs, citations, link targets and quotations.
"""


INDEX_MD = """---
title: {title}
description: One sentence describing the corpus.
status: working
updated: {date}
---

::: summary
Placeholder. Rewrite once the raw research lands, as `AGENTS.md` "Summaries"
describes.
:::

{description}
"""


SECTION_INDEX = """---
title: {title}
description: {description}
order: {order}
updated: {date}
---

{body}
"""


LINKS_TSV = """# pattern\ttarget
# Hand-kept map for tools/autolink.py. A pattern is a Python regular
# expression, matched case-sensitively on word boundaries; a target is a page
# relative to content/, or a canonical page on a host in CANONICAL_SITES in
# tools/build.py. Each target is linked once per page, at its first mention.
# Example rows:
# [Gg]lossary\t05-primer/glossary.md
# Wikipedia\thttps://en.wikipedia.org/wiki/Wikipedia
"""


URL_NAMES_TSV = """# folder<TAB>url
# A folder under content/ is published under the name given here, or else
# under its own name without the two-digit prefix (tools/url_names.py).
# Name a folder only when that default does not read well.
folder\turl
10-raw\tresearch-notes
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- #
# upgrade an existing corpus (UPG-1 to UPG-5, in SKILL.md)
# --------------------------------------------------------------------------- #

# Settings in tools/build.py that belong to the corpus, not to the skill.
CORPUS_SETTINGS = ("SITE_TITLE", "SOURCE_NOTE", "CANONICAL_SITES")
# Lines an upgrade adds to an existing .gitignore when they are missing.
GITIGNORE_LINES = ("!content/**/*.html", ".upgrade-backup/")
SKIP_PARTS = {"__pycache__"}


# The shipped files as the skill wrote them into the corpus, before the corpus
# changed any. Comparing with them tells the corpus's changes from the skill's.
RECORD = ".skill-base.zip"


def shipped_files(skill: Path = SKILL) -> dict[str, bytes]:
    """Each file the skill copies into a corpus, by its path in the corpus.
    Line ends are LF, so an install on Windows gives the same bytes."""
    out: dict[str, bytes] = {}
    for src_root, dest in ((skill / "assets" / "tools", "tools"),
                           (skill / "assets" / "templates", "templates"),
                           (skill / "references", "guides")):
        for src in sorted(src_root.rglob("*")):
            if src.is_file() and not SKIP_PARTS & set(src.parts) and src.suffix != ".pyc":
                out[f"{dest}/{src.relative_to(src_root).as_posix()}"] = read_lf(src)
    return out


def read_lf(path: Path) -> bytes:
    """A text file with LF line ends. The skill ships text files only."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def read_record(root: Path) -> dict[str, bytes] | None:
    if not (root / RECORD).is_file():
        return None
    with zipfile.ZipFile(root / RECORD) as z:
        return {name: z.read(name) for name in z.namelist()}


def record_bytes(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in sorted(files):
            # A fixed date, so the same files give the same archive.
            z.writestr(zipfile.ZipInfo(name), files[name], zipfile.ZIP_DEFLATED)
    return out.getvalue()


def write_whole(path: Path, data: bytes) -> None:
    """Replace a file in one step, so an interrupted upgrade leaves no half file."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        part.write_bytes(data)
        if path.exists():
            shutil.copymode(path, part)
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


# The lines that Git puts around the two versions of a conflict.
MARKER_RE = re.compile(rb"^(?:<{7} .*|={7}|>{7} .*)$", re.M)


def merge(mine: bytes, base: bytes, new: bytes) -> tuple[bytes, bool]:
    """The skill's new file with the corpus's changes to `base` in it, and
    whether both changed the same lines."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, data in (("mine", mine), ("base", base), ("new", new)):
            paths.append(str(Path(tmp) / name))
            Path(paths[-1]).write_bytes(data)
        try:
            proc = subprocess.run(["git", "-c", "merge.conflictStyle=merge", "merge-file", "-p",
                                   "-L", "this corpus", "-L", "the original", "-L", "the skill",
                                   *paths], capture_output=True)
        except OSError as e:
            raise RuntimeError(f"Git is needed to merge the corpus's own changes ({e})") from e
    conflict = MARKER_RE.search(proc.stdout) is not None
    # The status is the number of conflicts, or an error.
    if (proc.returncode != 0) != conflict:
        raise RuntimeError("Git could not merge the corpus's own changes: "
                           + proc.stderr.decode("utf-8", "replace").strip())
    return proc.stdout, conflict


def assignments(source: str) -> dict[str, tuple[int, int]]:
    """The line span (start, end, 0-based, end exclusive) of each module-level
    assignment to a corpus setting."""
    import ast
    spans = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in CORPUS_SETTINGS:
            spans[node.targets[0].id] = (node.lineno - 1, node.end_lineno)
    return spans


def carry_settings(new_source: str, old_source: str) -> str:
    """The skill's build.py with the corpus's own settings put back."""
    old_lines = old_source.splitlines(keepends=True)
    new_lines = new_source.splitlines(keepends=True)
    old_spans, new_spans = assignments(old_source), assignments(new_source)
    # Replace from the bottom up, so earlier spans keep their line numbers.
    for name in sorted(new_spans, key=lambda k: new_spans[k][0], reverse=True):
        if name not in old_spans:
            continue
        a, b = new_spans[name]
        c, d = old_spans[name]
        new_lines[a:b] = old_lines[c:d]
    return "".join(new_lines)


def plan_upgrade(root: Path, new_files: dict[str, bytes], base_files: dict[str, bytes] | None,
                 replace: bool) -> list[tuple[str, str, bytes]]:
    """(state, path in corpus, new bytes) of each file that differs from the skill's."""
    plan = []
    for rel, new in new_files.items():
        if not (root / rel).exists():
            plan.append(("new", rel, new))
            continue
        mine = read_lf(root / rel)
        # A name that the record lacks is the corpus's own file: merging it
        # with an empty original makes a conflict, so neither side is lost.
        base = (base_files or {}).get(rel, b"")
        if rel == "tools/build.py":
            own = mine.decode("utf-8")
            new = carry_settings(new.decode("utf-8"), own).encode("utf-8")
            base = carry_settings(base.decode("utf-8"), own).encode("utf-8")
        if mine == new:
            continue
        if replace or mine == base:
            plan.append(("changed", rel, new))
        elif base_files is None:
            plan.append(("unknown", rel, new))
        else:
            merged, conflict = (mine, False) if new == base else merge(mine, base, new)
            plan.append(("conflict" if conflict else "kept" if merged == mine else "merged",
                         rel, merged))
    return plan


def upgrade(root: Path, apply: bool, base_skill: Path | None = None, replace: bool = False) -> int:
    def stop(message: str) -> int:
        print(f"error: {message}", file=sys.stderr)
        return 2

    if not (root / "tools" / "build.py").is_file() or not (root / "content").is_dir():
        return stop(f"{root} is not a corpus (no tools/build.py and content/)")
    try:
        new_files = shipped_files()
        marked = [rel for rel in new_files if (root / rel).is_file()
                  and MARKER_RE.search(read_lf(root / rel))]
        if marked and not replace:
            return stop("these files have conflict markers. Choose the right text and remove "
                        "the markers first: " + ", ".join(marked))
        record = read_record(root)
        base_files = record
        if base_skill:
            if record is not None:
                return stop(f"the corpus has a record of its original files, {RECORD}, so it "
                            "needs no --base")
            if not (base_skill / "assets" / "tools" / "build.py").is_file():
                return stop(f"{base_skill} is not a copy of this skill (no assets/tools/build.py)")
            base_files = shipped_files(base_skill)
            if base_files == new_files:
                return stop(f"{base_skill} is the same version as this skill. --base names the "
                            "older one that made the corpus or last upgraded it. If that is this "
                            f"version, restore {RECORD} from the corpus's Git history.")
        plan = plan_upgrade(root, new_files, base_files, replace)
    except (zipfile.BadZipFile, zlib.error):
        return stop(f"{RECORD} is damaged. Restore it from the corpus's Git history.")
    except (SyntaxError, UnicodeDecodeError) as e:
        return stop(f"nothing was changed. tools/build.py is not valid Python: {e}")
    except (OSError, RuntimeError) as e:
        return stop(f"nothing was changed. {e}")
    kept = [rel for state, rel, _ in plan if state == "kept"]
    plan = [item for item in plan if item[0] != "kept"]
    retired = [rel for rel in base_files or {} if rel not in new_files and (root / rel).exists()]
    gitignore = root / ".gitignore"
    missing = []
    if gitignore.exists():
        have = gitignore.read_text(encoding="utf-8").splitlines()
        missing = [line for line in GITIGNORE_LINES if line not in have]
    for rel in kept:
        print(f"kept     {rel}")
    if not plan and not missing and record == new_files:
        print("up to date")
        return 0
    for state, rel, _ in plan:
        print(f"{state:<8} {rel}")
    for rel in retired:
        print(f"retired  {rel}")
    for line in missing:
        print(f"add      .gitignore: {line}")
    if record != new_files:
        print(f"record   {RECORD}")
    unknown = any(state == "unknown" for state, _, _ in plan)
    if unknown:
        print(f"This corpus has no {RECORD}, so its own changes to the files marked \"unknown\" "
              "cannot be told from older text of the skill.", file=sys.stderr)
    if not apply:
        print(f"{len(plan)} shipped file(s) would change. Run again with --apply to change them.")
        return 0
    if unknown:
        return stop("nothing was changed. Name the version of the skill that made this corpus "
                    "or last upgraded it with --base <folder>, or give up its own changes with --replace.")
    from datetime import datetime, timezone
    backup = root / ".upgrade-backup" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    try:
        # The record goes with the files: old files beside a new record would
        # pass as the corpus's own changes.
        for rel in [rel for state, rel, _ in plan if state != "new"] + [RECORD]:
            if (root / rel).exists():
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / rel, backup / rel)
        for _, rel, data in plan:
            write_whole(root / rel, data)
        if missing:
            text = gitignore.read_text(encoding="utf-8")
            if text and not text.endswith("\n"):
                text += "\n"
            write_whole(gitignore, (text + "".join(line + "\n" for line in missing)).encode("utf-8"))
        # Last, so an interrupted upgrade starts again from the old record.
        write_whole(root / RECORD, record_bytes(new_files))
    except OSError as e:
        return stop(f"the upgrade stopped before its end: {e}. Run it again.")
    print(f"{len(plan)} shipped file(s) changed.")
    if backup.exists():
        print(f"The replaced files are in {backup}. To undo the upgrade, put back all of them, "
              f"delete the files listed as new, and delete {RECORD} if it is not among them.")
    conflicts = [rel for state, rel, _ in plan if state == "conflict"]
    if conflicts:
        print("The corpus and the skill changed the same or neighbouring lines. Choose the right "
              "text between <<<<<<< and >>>>>>>, and remove the marker lines, in: " + ", ".join(conflicts), file=sys.stderr)
        return 1
    print("Rebuild, and run the tests: python -m unittest discover -s tools -p \"test_*.py\"")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upgrade", metavar="DIR",
                    help="bring an existing corpus up to the skill's tools, templates and guides")
    ap.add_argument("--apply", action="store_true",
                    help="with --upgrade: make the changes, not only list them")
    ap.add_argument("--base", metavar="DIR",
                    help="with --upgrade: the version of the skill that made the corpus or last upgraded it")
    ap.add_argument("--replace", action="store_true",
                    help="with --upgrade: give up the corpus's own changes to shipped files")
    ap.add_argument("--dir", help="target directory")
    ap.add_argument("--title", help="site title")
    ap.add_argument("--description", default="Research towards a decision.",
                    help="one-line description of the corpus")
    ap.add_argument("--topics", nargs="*", default=[],
                    help="topic folder names under content/10-raw, e.g. 01-foundations")
    ap.add_argument("--cases", nargs="*", default=[],
                    help="case-study folder names under content/15-case-studies, e.g. 01-example-system")
    ap.add_argument("--date", default="",
                    help="ISO date for front matter (defaults to today's local date)")
    args = ap.parse_args()

    if (args.base or args.replace) and not args.upgrade:
        ap.error("--base and --replace need --upgrade")
    if args.base and args.replace:
        ap.error("--replace gives up the corpus's own changes, so it takes no --base")
    if args.upgrade:
        return upgrade(Path(args.upgrade).expanduser().resolve(), args.apply,
                       Path(args.base).expanduser().resolve() if args.base else None, args.replace)
    if not args.dir or not args.title:
        ap.error("--dir and --title are required to create a corpus")
    root = Path(args.dir).expanduser().resolve()
    invalid_topics = [topic for topic in args.topics if not TOPIC_RE.fullmatch(topic)]
    if invalid_topics:
        print("error: topic names must be 1-64 lowercase letters, digits or hyphens "
              "and must not contain path separators: " + ", ".join(invalid_topics),
              file=sys.stderr)
        return 2
    if len(set(args.topics)) != len(args.topics):
        print("error: topic names must be unique", file=sys.stderr)
        return 2
    invalid_cases = [case for case in args.cases if not TOPIC_RE.fullmatch(case)]
    if invalid_cases:
        print("error: case-study names must be 1-64 lowercase letters, digits or hyphens "
              "and must not contain path separators: " + ", ".join(invalid_cases),
              file=sys.stderr)
        return 2
    if len(set(args.cases)) != len(args.cases):
        print("error: case-study names must be unique", file=sys.stderr)
        return 2
    if root.exists() and not root.is_dir():
        print(f"error: {root} exists and is not a directory", file=sys.stderr)
        return 2
    if root.exists() and any(root.iterdir()):
        print(f"error: {root} exists and is not empty", file=sys.stderr)
        return 2
    run_date = args.date or calendar_date.today().isoformat()
    try:
        calendar_date.fromisoformat(run_date)
    except ValueError:
        print(f"error: --date must be an ISO date (YYYY-MM-DD), got {run_date!r}",
              file=sys.stderr)
        return 2

    # machinery
    shutil.copytree(ASSETS / "tools", root / "tools")
    shutil.copytree(ASSETS / "templates", root / "templates")
    shutil.copytree(GUIDES, root / "guides")
    write_whole(root / RECORD, record_bytes(shipped_files()))
    build = root / "tools" / "build.py"
    build_source = build.read_text(encoding="utf-8")
    marker = 'SITE_TITLE = "{{SITE_TITLE}}"'
    if build_source.count(marker) != 1:
        print("error: build template has an unexpected site-title marker", file=sys.stderr)
        return 2
    build.write_text(build_source.replace(
        marker, f"SITE_TITLE = {args.title!r}", 1), encoding="utf-8", newline="\n")

    # docs
    write(root / "AGENTS.md", AGENTS_MD.format(description=args.description))
    write(root / "README.md",
          README_MD.format(title=args.title, description=args.description))
    write(root / "CLAUDE.md",
          "# CLAUDE.md\n\nRead **AGENTS.md** for the conventions and "
          "invariants, and **README.md** for the build.\n")
    write(root / ".gitignore", GITIGNORE)
    write(root / "normalisations.tsv", NORMALISATIONS_TSV)
    write(root / "links.tsv", LINKS_TSV)
    write(root / "url-names.tsv", URL_NAMES_TSV)

    # content tree
    write(root / "content" / "_index.md",
          INDEX_MD.format(title=args.title, description=args.description, date=run_date))
    write(root / "content/00-meta/_index.md", SECTION_INDEX.format(
        title="Meta", order=0, date=run_date,
        description="The research plan, the source policy, and what would change the conclusions.",
        body="How this research is conducted and what it treats as evidence."))
    write(root / "content/05-primer/_index.md", SECTION_INDEX.format(
        title="Primer", order=5, date=run_date,
        description="Background for a reader new to the subject.",
        body="Start here if the subject is new to you."))
    write(root / "content/10-raw/_index.md", SECTION_INDEX.format(
        title="Raw research", order=10, date=run_date,
        description="Per-topic notes, one folder per topic.",
        body=("Working notes, one topic per folder. Each note ends with what it "
              "changes, saying so explicitly when the answer is nothing, and "
              "the questions it could not close.")))
    write(root / "content/20-reports/_index.md", SECTION_INDEX.format(
        title="Reports", order=20, date=run_date,
        description="The synthesis, written to stand without the raw notes.",
        body="Every claim here is carried from a raw note with its citation."))
    write(root / "content/05-primer/glossary.md",
          "---\ntitle: Glossary\ndescription: Every term the site explains "
          f"inline, A to Z.\norder: 2\nupdated: {run_date}\ntoc: false\n---\n\n"
          "<!--GLOSSARY-->\n")
    # Every picture in one table, generated by the build from the pages and
    # images.tsv, to review them all at once.
    write(root / "content/00-meta/figure-index.md",
          "---\ntitle: Figure index\ndescription: Every picture on this site in one "
          f"table, with its title, caption, kind, page and provenance.\norder: 3\nupdated: {run_date}\n"
          "toc: false\n---\n\nEvery picture on this site, in one table. Press a picture "
          "for the zoom view; its \"Show on page\" link leads to the page that carries it.\n\n"
          "<!--FIGURES-->\n")
    # Every topic in one picture, joined where their pages link, drawn by
    # the build from the contents tree and the links (tools/topic_map.py).
    write(root / "content/00-meta/topic-map.md",
          "---\ntitle: Topic map\ndescription: Every topic on this site in one "
          f"picture, joined where their pages link to each other.\norder: 4\nupdated: {run_date}\n"
          "toc: false\n---\n\nEvery topic of this site on one ring, grouped by section, with "
          "a curve joining two topics when a page in one links to a page in the other. Point at "
          "a topic to light its links. Each name opens its page.\n\n"
          "<!--TOPICMAP-->\n")

    header = "# slug\tgrade\ttitle\turl\tnote\n"
    for topic in args.topics:
        d = root / "content/10-raw" / topic
        label = topic.split("-", 1)[-1].replace("-", " ").capitalize()
        write(d / "_index.md", SECTION_INDEX.format(
            title=label, order=1, date=run_date,
            description=f"{label}: what this topic settles.",
            body=f"Notes on {label.lower()}."))
        write(d / "refs.tsv", header)
        write(d / "terms.tsv", "# slug\tlabel\tdefinition\turl\n")
        write(d / "images.tsv", "# path\tkind\tlicence\tsource\tnote\ttitle\n")

    if args.cases:
        write(root / "content/15-case-studies/_index.md", SECTION_INDEX.format(
            title="Case studies", order=15, date=run_date,
            description="Real-world systems traced across every facet of this corpus.",
            body=("Each case study tests the corpus's model against one real artefact "
                  "across every facet. See the [comparison matrix](comparison.md) "
                  "for all cases side by side.")))
        write(root / "content/15-case-studies/comparison.md",
              "---\n"
              "title: Case study comparison\n"
              "description: Every case study mapped side by side against the facets of this corpus.\n"
              "order: 0\n"
              "status: working\n"
              f"updated: {run_date}\n"
              "shape: reference\n"
              "toc: false\n"
              "---\n\n"
              "Run `python tools/case_studies.py` after filling `facets.tsv` to generate this matrix.\n")
        write(root / "content/15-case-studies/facets.tsv",
              "# id\tlabel\tpage\tquestion\n")
        for idx, case in enumerate(args.cases, 1):
            d = root / "content/15-case-studies" / case
            label = case.split("-", 1)[-1].replace("-", " ").capitalize()
            write(d / "_index.md",
                  "---\n"
                  f"title: {label}\n"
                  f"description: {label}: traced across the facets of this corpus.\n"
                  f"order: {idx}\n"
                  "status: working\n"
                  f"updated: {run_date}\n"
                  "---\n\n"
                  f"Case study of {label.lower()}. See the [comparison matrix](../comparison.md).\n")
            write(d / "refs.tsv", header)
            write(d / "terms.tsv", "# slug\tlabel\tdefinition\turl\n")
            write(d / "images.tsv", "# path\tkind\tlicence\tsource\tnote\ttitle\n")
            write(d / "facets.tsv", "# facet\tstatus\tsummary\tsection\n")

    print(f"scaffolded {root}")
    print("next: run the research fan-out, one agent per topic folder")
    print("      see guides/research-fanout.md in the scaffold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
