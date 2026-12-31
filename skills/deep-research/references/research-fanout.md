# Fanning the research out

When parallel agents are available and the approved scope warrants them,
assign one topic folder per agent and launch the bounded set together. Each
gets its own folder and its own citation-slug prefix. Otherwise use the same
brief one topic at a time.

## The brief to give each agent

Adapt the template below. The parts that carry the weight are the depth
target, the named starting sources, and the page's two parts. Without a
depth target agents write encyclopaedia entries. Without named sources they
rediscover the same three web pages. Without the lesson they publish their
findings in the order they found them, and a beginner learns nothing.

```text
You are a research sub-agent on a deep-research project about <SUBJECT>.
First read <CORPUS>/AGENTS.md and follow it exactly: note shape, front matter,
::: summary block, refs.tsv and terms.tsv fragments, evidence grades, writing
standards, LaTeX maths in $...$.

Use the environment's available search, browsing and fetch capabilities to
read primary documents rather than search summaries. Size the effort to the
topic instead of meeting a fetch quota. Stop when the named starting sources
and relevant source classes have been checked, important disagreements are
resolved or stated, and further searching is no longer changing the findings.
Save PDFs and other source copies to the project's research folder, as
AGENTS.md "Research materials" states:
<PROJECT>/docs/research/<yyyy-mm-dd>-<topic>/<prefix>/. When a shell is
available, extract them with `pdftotext -layout file.pdf out.txt`. Write Markdown through the
environment's safe file-editing mechanism, not shell heredocs.

YOUR TOPIC: <one sentence>. Folder: <CORPUS>/content/10-raw/<NN-topic>/
Slug prefix: `<pre>-`.

THE READER'S QUESTION: <what a beginner wants to be able to explain>.
THE EXAMPLE that runs through the lesson: <one everyday case, or "propose
one">.

Find out, with quoted formulas, named constants and dataset identifiers:
1. <question>
2. <question>
...
7. <a worked structure: the ordered steps a practitioner needs>

The questions guide your research. They are not the outline of the page.
When the research is done, read guides/page-writing.md and write the page in
its two parts:
- The lesson, for a reader with no background: an easy example, a diagram,
  an animation or a figure the reader operates, and one idea in each stage,
  simple to complex. It ends with "What a developer should do".
- `## Reference`, for an expert: the evidence at the depth the questions
  require, then "Sources compared", "What this changes" and "Open questions".

Write: `_index.md`, a main note, any supporting notes, plus `refs.tsv`,
`terms.tsv`, `images.tsv` and the figure scripts. Every substantive claim
cites a `[@<pre>-...]` slug that exists in your refs.tsv.

Write the ::: summary block last, from the finished note, as AGENTS.md
"Summaries" and guides/summaries.md describe. It opens with a paragraph that
says what the note is about and what it concludes. It is not a list of your
findings: single results and their numbers stay in the body.

Link as AGENTS.md "Linking" requires. Give each term in terms.tsv its
canonical page in the fourth column when one exists: the Wikipedia article,
or the owning agency's or project's page, never a blog or a mirror. Link
your own notes to each other at first mention. Do not edit links.tsv.

When finished, reply with: files written, a 200-word summary of key findings,
the 5 most important sources with URLs, and proposed links.tsv rows: each
subject your notes treat in depth with the note that treats it, and each
named organisation, mission, dataset, program, person or event with its
canonical URL, which you have opened.
```

## Set the depth by example

Name a real artefact as the standard: "the depth of <paper>", "as detailed as
<reference work>". Agents calibrate to a named example far better than to an
adjective.

## Tell them where to look

List the venues before they start: the field's primary archives, the standards
or almanac bodies, the code hosts, the preprint servers, the society journals.
Also list the search vocabularies, because a field usually has three or four
names for the same idea and a single phrasing misses most of the literature.

## Unreachable sources

Expect official sites to be down or to refuse automated fetches. Tell agents
up front to retry through an archive rather than give up:

```text
<HOST> has been intermittently unreachable. If a fetch fails or times out,
retry through an archive before giving up: https://web.archive.org/web/2025/<url>
or https://archive.ph/<url>. Record in the reference note when a page was read
from a snapshot, with the snapshot date.
```

Some hosts refuse the fetch tool but answer `curl`. That is worth trying and
worth recording.

## Fragment files, not one shared file

Each topic writes its own `refs.tsv`, `terms.tsv` and `images.tsv`, merged by
`tools/merge_refs.py`. Agents appending to one shared file collide.

Glossary slugs will still collide across topics, because several topics define
the same term. The merger keeps the first definition and warns. Reference
slugs that collide with *different* content are an error, which is why the
prefix matters.

## When an agent is interrupted

A rate limit or a crash usually leaves the notes written and the fragment rows
missing. Check the artefacts rather than the transcripts:

```bash
python tools/merge_refs.py --check
python tools/check_notes.py
find content -name '*.md' -newermt '-2 hours'
```

Relaunching a finished agent wastes a lot of tokens. Read what is on disk
first, then resume only what is genuinely missing.

## What to check when they report

- `python tools/check_notes.py` passes for every folder.
- An independent judge has read each page (`review-and-fix.md`, "Judge each
  page"), and no High or Medium finding is open.
- Each summary, read on its own, says what the note concludes and what to do.
  Send back a summary that lists findings; the check can't see that.
- Every `[@slug]` resolves; the build fails on unknown ones.
- The note reaches the agreed depth. A short note is acceptable when the
  evidence is narrow; unexplained gaps against the brief are not.
- The open questions name artefacts, not topics.
- The proposed `links.tsv` rows are in, and `python tools/link_check.py`
  passes after `tools/autolink.py --apply`.
- The note distinguishes sources read directly from facts reported at second
  hand, and says so in evidential language rather than procedural.
