# Case studies: real systems traced across every facet

A research note slices a field horizontally, one topic at a time. A case
study slices it vertically. It takes one real product, system, project or
deployment. It then traces how every facet of the corpus meets inside that
single artefact.

Add case studies when the corpus models a domain, compares designs, or
supports build-versus-buy decisions. Real systems test whether the corpus's
categories hold in practice and expose gaps that topic-by-topic research
hides.

## Choosing a portfolio of cases

Pick three to six real subjects that span the domain's main axes of
variation. Avoid picking near-duplicates. Good contrast axes include:

- **Scope:** a component or subsystem beside a complete system.
- **Openness:** an open or developer platform beside a closed commercial
  product.
- **Maturity:** a research or developer release beside a paid commercial
  deployment.
- **Geography and rules:** different supply chains or regulatory regimes.

Prefer subjects with primary public artefacts: datasheets, manuals, source
repositories, regulatory filings, teardowns, or audited disclosures. Where a vital market leader publishes little, check third-party and
regulatory records first. Include it only when verified sources let you
state what is documented and what is not disclosed.

## Layout

Case studies live under `content/15-case-studies/` (published at
`case-studies/`), between raw research (`10-raw/`) and synthesis reports
(`20-reports/`):

```text
content/15-case-studies/
  _index.md              introduces the portfolio and links the comparison page
  facets.tsv             the corpus's facets, each linked to its home page
  comparison.md          GENERATED cross-case matrix (tools/case_studies.py)
  01-<case>/
    _index.md
    <case>.md            summary, staged lesson, Reference (by facet)
    facets.tsv           one row per corpus facet for this case
    refs.tsv             graded citations, unique slug prefix (e.g. cs-<pre>-)
    terms.tsv            glossary terms with canonical URLs
    images.tsv           figure provenance
    img/                 drawn SVG/HTML figures and credited third-party media
```

Per-case folders keep fragment TSVs isolated so parallel agents never collide.
`tools/merge_refs.py` merges `refs.tsv`, `terms.tsv` and `images.tsv`
automatically, and the topic map draws each case study as a node linked to
every facet page it cites.

## Defining the corpus facets

Write `content/15-case-studies/facets.tsv` before researching any case. It
names the questions every case study must answer:

```tsv
id	label	page	question
```

- **id:** lower-case kebab-case, unique (for example `hardware-compute`).
- **label:** short display name (two to five words).
- **page:** path relative to `content/` (with optional `#anchor`) to the
  primer part or research note that treats this facet in depth.
- **question:** one plain sentence stating what the case study must settle
  for this facet.

Aim for five to ten facets matching the main themes or parts of the corpus.

## Writing each case study

Every case study follows the corpus's two-part page structure
(`page-writing.md`) plus explicit facet mapping:

1. **Front matter:** `title`, `description`, `category`, `order`, `status`,
   `updated`, `tags`. `category` groups cases on the comparison matrix (for
   example `actuator`, `drone`, `humanoid`).
2. **`::: summary`:** write this last. State what the case tests, the main
   findings across facets, what a practitioner should do, and the main limit
   of public evidence.
3. **The lesson:** starts with `## Start here: <one concrete event>` on this
   real system (or an everyday scenario using it, with round numbers clearly
   labelled if illustrative). Builds in stages from simple to complex, with
   at least one diagram and one animation or interactive figure, ending with
   `## What a developer should do`.
4. **`## Reference`:**
   - **System profile:** dated version, release or configuration covered.
   - **One `###` section per corpus facet** in the order of `facets.tsv`.
     Link to the corpus's facet page on first mention, and cite every claim
     with `[@slug]`. Where a maker does not disclose a detail, state what
     public documents omit.
   - **`### Where reality departs from the model`:** the core analytical
     payoff. Name every place where the real artefact breaks the corpus's
     clean boundaries, exposes a missing category, or contradicts a rule of
     thumb.
   - **`### Sources compared`:** table of what each source gives that others
     do not.
   - **`### What this changes`:** what this case study confirms, refines or
     revises in the corpus's raw notes, architecture or synthesis reports
     (say "nothing" explicitly if that is true).
   - **`### Open questions`:** specific artefacts to obtain (certificates,
     teardowns, test-bench measurements, firmware files), not vague topics.

## Recording the per-case facet table

Each case study writes its own `facets.tsv` with four tab-separated columns:

```tsv
facet	status	summary	section
```

- **facet:** must match an `id` in `content/15-case-studies/facets.tsv`.
  Every corpus facet must appear once.
- **status:** one of four values, calibrated consistently across all cases:
  - `documented`: primary or verified public artefacts establish the core
    facts with no major undisclosed gaps.
  - `partial`: public sources establish real facts, while important figures,
    chip models, compliance certificates, margins, headcount or export
    classifications stay closed or secondhand.
  - `not-disclosed`: public documentation was checked and the maker
    publishes nothing substantive on this facet.
  - `not-applicable`: the facet does not apply to this kind of artefact. The
    summary explains why.
- **summary:** one plain sentence of at most 25 words stating what this case
  shows for this facet. Carry no `[@slug]`, `[?slug]`, em-dash or semicolon.
- **section:** the distinct heading anchor (without `#`) in this case
  study's Markdown page that holds the cited evidence for this facet.

Run one cross-case calibration pass after parallel writers finish so two
cases with the same disclosure gap receive the same status.

## Source verification and style discipline

- **Read primary artefacts directly.** Never grade an unread search summary
  as `primary`. If a source cannot be fetched, state the claim as reported
  secondhand and unconfirmed, never as "search excerpt" or "was found".
- **Use one convention across every case.** Give every case a
  `"<Product>: <short descriptor>"` title, `status: working` on `_index.md`,
  one currency format (`USD <amount>`), and plain reader prose free of
  internal TSV keys or repository paths.
- **Reuse existing glossary slugs.** Check root `glossary.tsv` before adding
  rows to a case's `terms.tsv`, so near-duplicate terms never split naming.
- **Check figure contrast in both themes.** Never place dark or light body
  text on solid bar fills (such as `.accent-2-fill`), and include a legend
  for every category colour used.

## Fanning out case-study research

Assign one case study per sub-agent, each working exclusively in its own
folder under `content/15-case-studies/<NN-case>/`:

```text
You are a case-study sub-agent on a deep-research project about <SUBJECT>.
Read <CORPUS>/AGENTS.md, guides/case-studies.md and guides/page-writing.md
first. Follow every invariant, writing standard, citation grade and lesson
rule.

YOUR CASE: <Product / system name>, category `<category>`.
Folder: <CORPUS>/content/15-case-studies/<NN-case>/
Slug prefix: `<pre>-`.

Master facets to cover: read <CORPUS>/content/15-case-studies/facets.tsv.
Every facet id in that file must have a `###` section in `## Reference` and
one row in your `facets.tsv`.

Research primary sources first (official datasheets, manuals, GitHub/GitLab
repositories, regulatory filings, security advisories, peer-reviewed papers,
audited reports). Never guess undisclosed numbers: state what public
documentation omits and mark the facet `partial` or `not-disclosed`.

Write: `_index.md`, `<case>.md`, `facets.tsv`, `refs.tsv`, `terms.tsv`,
`images.tsv`, and Python figure scripts in `<CORPUS>/tools/figures/` (at
least one static SVG diagram and one animated SVG or interactive HTML figure
for the lesson, plus any reference diagrams). Link to the corpus's facet
pages and canonical external pages. Do not edit shared root files
(`links.tsv`, `references.tsv`, `build.py`).

When finished, run `python tools/check_notes.py 15-case-studies/<NN-case>`
and report: files written, key findings across facets, where reality departs
from the corpus model, any contradictions with existing corpus notes, and
proposed `links.tsv` / `CANONICAL_SITES` additions.
```

## Building and checking the comparison matrix

```bash
python tools/case_studies.py --check   # validate master and per-case facets.tsv
python tools/case_studies.py           # validate and write comparison.md
python tools/merge_refs.py
python tools/build.py --clean
python tools/check_notes.py
python tools/link_check.py --report
```

`tools/case_studies.py` checks every facet table before writing the matrix.
It fails on missing, duplicate or unknown facets, or on invalid status codes.
It also rejects summaries over 25 words, em-dashes, semicolons or markup
inside matrix cells. Finally, it rejects missing `category` front matter,
`category: all`, duplicate section anchors, missing facet links or broken
anchors.
With `--check`, it also fails when `comparison.md` is missing or stale.

`comparison.md` is generated (`shape: reference`, `toc: false`). Never edit
it by hand. It renders an offline, theme-aware table filterable by category
and evidence status. On wide screens it widens past the text column, and on phones it stacks
into readable cards. Without JavaScript it degrades to a plain accessible
HTML table.

## Coordinator checklist after fan-out

After all case-study sub-agents finish, the coordinator completes five steps:

1. Calibrate `documented` versus `partial` statuses uniformly across all
   cases, then run `python tools/case_studies.py`.
2. Add new official vendor or agency hosts to `CANONICAL_SITES` in
   `tools/build.py` and add inbound case-study rows to `links.tsv`.
3. Run `python tools/autolink.py` across the corpus, inspect proposals, and
   apply them.
4. Link `content/15-case-studies/` from `content/_index.md`, `landscape.tsv`,
   and any overlapping primer or research pages.
5. Fold verified updates from each case's `### What this changes` section
   back into affected raw notes, synthesis reports and architecture tables.

## Reviewing and iterating back into the corpus

Every case study passes two gates:

1. **Page judge (`review-and-fix.md`, "Judge each page"):** a fresh agent
   reads the summary and lesson as a beginner and checks every figure. It
   then audits `## Reference`, every `facets.tsv` row against its linked
   section, and every claim against its source. Repeat until zero High and
   zero Medium findings remain.
2. **Cross-case and corpus coherence review:** a fresh reviewer reads
   `comparison.md`, all case studies, and the linked raw notes and reports.
   Check:
   - Do case-study facts contradict any existing raw note, primer page,
     synthesis report, landscape row or architecture row?
   - Are `not-disclosed` claims actually absent from public primary sources,
     and stated as evidence rather than search process?
   - Are numbers, dates, versions and status badges consistent across cases?
   - A case study can expose a gap or error in the corpus model. When it
     does, update the affected note, report, landscape map or architecture
     diagram so the corpus stays coherent.
