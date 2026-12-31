# Reviewing the corpus, and applying the fixes

Agents working in parallel converge on the facts and diverge on everything
else. They also each treat a shared subject as their own, so the same story
gets told four times with four sets of numbers. This phase finds that.

The shape that works: **four read-only reviewers, then a central apply pass.**
Reviewers edit nothing, so their findings can be reconciled before the corpus
moves under anyone's feet.

## Judge each page

Before the corpus-wide review, each page gets its own judge, as soon as it is
written or rewritten. The judge is a new agent that hasn't seen the page, its
writer's report or an earlier judgement. It edits nothing. One judge reads
one page, because the second page is no longer read with fresh eyes.

```text
You are the independent judge of one page. You have not seen it before. Do
not edit any file. Page: <PAGE>. Pictures of the built page: <FOLDER>. Old
version, for a rewrite: `git show <REV>:<PAGE>`.

PASS 1, as a beginner. You are a curious adult with no background in this
field. Read only the summary and the lesson (everything before
"## Reference"), once, in order, with the pictures. Do not read ahead. At
the end of each section write one line: what I learned, and anything I had
to read twice. Then answer from memory:
  a. What is the page about, in two sentences a friend would understand?
  b. Explain each main idea with the page's example.
  c. Where did you get lost, or lose interest? Quote the words.
Report as findings: a term or symbol used before it is explained; a stage
that needs something not yet taught; a sentence that belongs to another
paragraph; a fact with no reason to be there; a jump in difficulty; an
example that is dropped or changes its numbers; a heading that names a topic
and not an idea; a paragraph that only an expert can use.

PASS 2, the pictures. For each figure: what does it say, and is that true?
Do its numbers match the text? Does the animation show something that the
words alone do not? Can you read every label at both widths and in both
themes? Does any label overlap or run out of its box? Does the still frame
make sense?

PASS 3, as an expert. Read the reference. Then run
`python tools/compare_page.py --against <REV> <PAGE>` and judge each loss
and each new number. Check every sentence of the lesson that states a fact:
is it in the reference or the old page, with the same value, condition and
limit, and with its citation on the right claim? Redo the arithmetic of the
example. Check that made-up numbers are called made up and lie in the range
of the sources. Check that each analogy holds where it is used.

Read guides/page-writing.md and AGENTS.md now, after the first pass, and
report breaches.

Give each finding a severity:
  High: a wrong or unsupported statement, a lost fact, a misleading figure,
        or a beginner who can't answer a or b.
  Medium: the reader gets lost or must read twice; a figure that is hard to
        read; a stage out of order.
  Low: wording.
For each: the quoted words, what is wrong, and the replacement text.
End with: PASS (no High, no Medium) or REWORK, and your answers a and b.
```

The writer applies the findings, or says with a reason why one is wrong. A
new judge reads the reworked page when the verdict was REWORK with a High
finding, or when stages moved. For Medium findings only, check that each one
is fixed. Repeat until a judge gives PASS. Record the verdicts and what
changed in the project's review folder.

A finding can lie in a shared file, such as the theme, that the page's
writer may not change. Then another round on the page can't close it. Fix the
shared file centrally, and send the page to a new judge.

Writers and judges also meet old statements that look wrong. Ask each for a
list, with the quoted words, and settle the lists after the last page: one
editor for each group of pages checks every item against the source and
corrects it wherever it is said, and one independent checker reads the
changes.

Don't soften the brief to get a PASS, and don't tell the judge what the
writer found hard.

## The shared brief

```text
You are reviewing a research corpus for coherence and consistency. Read
<CORPUS>/AGENTS.md first for the writing standards and invariants.

The corpus is every .md under content/, plus references.tsv and glossary.tsv.
Read the whole corpus. Use `cat` over each folder; do not skim summaries.

Rules:
- Do not edit any file. Report only.
- Report each finding with: file path, a quoted phrase long enough to locate
  it, what is inconsistent with what (quote both sides), which side is right
  and why (cite the source slug if a note gives one), and the exact
  replacement text you propose.
- Distinguish a genuine contradiction from a difference of precision.
- Where two notes disagree and neither cites a decisive source, say so and
  recommend which to keep and how to word the uncertainty.

Write findings to var/review/<dimension>.md, numbered and grouped by severity:
Contradictions, Misleading, Cosmetic. End with a one-paragraph verdict. Then
reply with the count per severity and the five most important findings.
```

## The four dimensions

**Numbers, constants, facts and attributions.** List the constants the corpus
turns on and ask which value is attributed to whom. Ask the reviewer to check
the arithmetic of every stated conversion. This dimension finds the errors
that would mislead someone implementing from the corpus.

**Fidelity of the synthesis to the raw notes.** For every sentence in the
reports that states a number, a name, a method step or a recommendation, find
the raw passage it came from and say whether it matches exactly, in substance,
or not at all. Check that each `[@slug]` is attached to the claim the raw note
attaches it to. Check the quoted formulas symbol by symbol. This finds
over-summarising, which is the coordinator's characteristic failure.

The same reviewer tests the summaries, in two passes. First read only the
`::: summary` block of each page, before the page, and write down what the
page is about, what it concludes and what the reader should do. Report each
summary that leaves one of these unanswered, or that lists results without an
answer. Then read the page, and report every sentence of the summary that
goes further than the page, drops a limit, or misses a main part.
`summaries.md` has the rules.

**Structure, overlap and cross-referencing.** Which pages treat the same
subject, do they agree, which should be the home, and which should shorten to
a pointer. Also: missing links between topics, index pages in different
shapes, duplicated tables, and open questions another note has already
answered. For links, ask for three lists: subjects mentioned but not linked
to their home page, named things with no canonical link, and links that
point at the wrong sense of a word. Each becomes a `links.tsv` row, a
tightened pattern or a removed link.

**Terminology, notation and writing standards.** Spelling variants, unit and
symbol notation, names for the same product, time scales used
interchangeably, and counts of the writing-standard violations the corpus
forbids. Ask for per-variant counts and the file locations of the minority
usage, so the fix can be scripted.

**Case studies and cross-facet fidelity** (when `content/15-case-studies/`
exists). Check every case study's `facets.tsv` row against its linked section:
does the 25-word summary match the cited evidence without overstating it, and
is the status (`documented`, `partial`, `not-disclosed`, `not-applicable`)
accurate? Verify that `not-disclosed` claims state what public sources omit
without narrating search process. Check whether any fact in a case study
contradicts or refines a raw research note, primer page, synthesis report,
landscape row or architecture row; flag every mismatch so both sides are
reconciled.

## Applying the findings

Split the work by who can do it safely.

**Central and mechanical, by script.** Spelling and notation normalisation,
glossary merges, reference-grade normalisation per URL, citation-bracket
splitting. Protect quotations, code, URLs and maths: quoted source text keeps
its own spelling. Put corpus-approved literal replacements in
`normalisations.tsv`; `tools/normalise_prose.py` applies them outside protected
spans.

**Central and judgement, by you.** The synthesis layer. Write the edits as a
script of exact anchored replacements, each asserting its anchor, so a
silently missed edit is impossible.

**Delegated, by folder group.** The raw notes. One agent per two or three
folders, each owning its folders exclusively. Give them the review files and
tell them what has already been done centrally, or they will redo it.

## The fix brief

```text
Four reviews are in var/review/. Read all four in full, then AGENTS.md.

You own <FOLDERS>. Edit only files in those folders. The synthesis layer has
already been corrected; do not touch it. Other agents own the other folders at
the same time.

Already done centrally: <list the mechanical passes>. Do not redo them.

Apply every finding whose target file is in your folders. Where a reviewer
says which side is right, that side wins. Where two reviewers propose
different wording for one spot, use the more specific.

Do not delete content to resolve an overlap unless the brief names that
passage: add one sentence naming the home page with a link instead.

Keep every [@slug] that supports a retained claim. Introduce no new slugs.
When done, run `python tools/check_notes.py <folder>` and
`python tools/merge_refs.py --check`, and fix what they report.
```

## Verify centrally afterwards

```bash
python tools/merge_refs.py && python tools/build.py --clean   # no ERROR lines
python tools/check_notes.py                                    # all OK
grep -o '\[@[^]]*\]' -r site --include=*.html | wc -l          # 0 literal citations
grep -rho '<span class="math' site --include=*.html | wc -l    # 0 maths fallbacks
```

Then spot-check that the headline contradictions are actually gone, by
grepping for the wrong value rather than trusting the reports.

## What this phase is for

It is not proofreading. It is the only stage that reads the corpus as one
document. The findings worth the whole exercise are the ones no single agent
could see: a constant that three notes got wrong because they all inherited it
from the same secondary source, a claim in the summary that the body of the
same page contradicts, and a design error in the synthesis that no raw note
would ever have caught.

## Search is part of the review

Search is how most readers will enter the corpus, so review it as prose rather
than as plumbing. Take five terms the corpus treats in exactly one place and
confirm each puts that place first. A term that returns the glossary, or an
index page, or the same page six times over, is a ranking fault worth fixing
before publication. It is the difference between a corpus a reader can use and
one they give up on.

Check the excerpts too. They are assembled from rendered markup, so anything
the stripper misses shows up there first: a definition repeated inside every
passage that uses a term, stray citation digits mid-sentence, two words welded
together where a tag was removed without a space.
