# Case study: computing solar eclipses

[Computing Eclipses and Occultations](https://github.com/kvsankar/solar-eclipse-research),
the corpus this skill was extracted from (a process record of building the
skill; for writing domain case studies inside a corpus, see
`case-studies.md`). Useful as a sense of scale, and for the specific
failures, which recur.

## The ask

Research how solar eclipse computational products are computed, from
enumerating the eclipses in a period through global circumstances to the
contact times at one observer, at the depth of a named reference paper. Dig
out papers, public repositories and blog posts. Use sub-agents. Save raw
research as Markdown. Synthesise a report. Publish it with an existing static
site technique.

Naming a reference paper as the depth target did more for quality than any
other instruction.

## Shape and cost

| | |
|---|---|
| Topics | 11, researched in parallel |
| Notes | 43, about 150,000 words |
| References | 678, each graded, merged from 11 fragments |
| Glossary | 141 terms |
| Figures | 19: 16 drawn here, 3 public domain |
| Pages built | 56 |
| Research agents | 11, then 4 reviewers, then 4 fixers, then 4 figure agents |

Roughly 300,000 tokens per research agent. This records the scale of that
unusually large case, not a default budget. The review phase cost about as much
as a quarter of the research and was worth more per token than any of it.

## What the review phase caught

These are the findings that justify the phase. None was visible to the agent
that wrote the note.

- **A constant three notes had wrong.** The penumbral lunar-radius ratio
  attributed to a catalogue was the value from a different publication by the
  same author. Two other notes quoted the catalogue's own text correctly, so
  the corpus contradicted itself, and the synthesis had inherited the wrong
  one and then told the reader to use it to reproduce that catalogue's tables.
- **A design error in the synthesis worth 32 km.** The pipeline applied a time
  correction twice, once inside a tabulated quantity and again at the
  observer. A developer implementing from the page would have put a 32 km
  error into every longitude. The raw notes had the convention right; the
  coordinator's summary did not.
- **A false claim of what was done.** Three pages said nothing had been run
  when one agent had implemented and tested an enumeration method against a
  published catalogue, a result the executive summary was itself relying on.
- **Three sources listed as unread** had been read, by other agents, in other
  folders.
- **79 citations rendering as literal text**, because pandoc takes one key per
  bracket and the build cannot tell the difference.
- **A whole discrepancy credited to one cause.** The front page attributed a
  65-second prediction error to the solar radius; the validation note showed
  two thirds of it was the lunar limb.

## What the figures phase caught

A figure agent found a genuine bug in the build: captions were passed to a
regular-expression substitution as a replacement template, so any backslash
was read as an escape and LaTeX in a caption crashed the build. It correctly
refused to edit a file outside its assigned folders and reported it instead,
which is the behaviour to ask for.

## The figure that was wrong

A four-panel schematic of the eclipse types passed every check the build
makes: provenance recorded, deterministic output, labels legible, caption
cited. The fourth panel was still wrong, and stayed wrong until a reader
looked at it.

It named the middle of the path total and the ends annular, which is correct,
and then drew the cone's vertex above the surface everywhere, which is the
annular condition. The letters asserted an outcome the geometry contradicted.
The panel looked plausible, which is why it survived.

Two things fixed it, and both generalise:

- **Solve the drawing instead of placing it.** The Moon's distance in that
  panel had been chosen by eye. Deriving it from the condition being
  illustrated made the case drawn provably the case named, and a five-line
  numerical check printed which regime each part of the panel was in.
- **Draw the criterion.** Instead of labelling the regions, the panel now
  draws the surface of constant vertex distance and lets it cut the ground.
  The reader sees which side each stretch falls on. An assertion became a
  demonstration, and a wrong one could no longer hide.

## Failures worth planning around

- **Rate limits killed four agents mid-run.** They had written their notes but
  not their fragment rows. Checking the artefacts rather than the transcripts
  found this in one command.
- **Concurrent builds race.** Four agents each running `build.py --clean`
  wiped `site/` under each other, producing transient 404s and one file-lock
  crash. Build without `--clean` while agents are working.
- **Agents are over-cautious about cross-folder citations.** One avoided
  citing another topic's slug, thinking it would not resolve, and weakened an
  attribution as a result. The merged bibliography makes them resolve; say so
  in the brief.
- **A search-and-replace through a heredoc** mangled a CSS escape into a
  control character that sat invisibly in the stylesheet. A written guide
  warned about this and it still happened.

## Reusable judgements

- **A corpus should state positions, not revisions.** Rewrite a page when a
  finding supersedes it. Process history belongs in version control.
- **Never narrate the research.** "The brief", "this session", "search budget"
  all appeared in the first draft. A reader has none of those. This is the
  hardest rule to hold, because the discipline that makes a corpus
  trustworthy, recording what was and was not established, reaches for
  procedural words. It survived a whole review round here and was caught only
  when a reader asked why the site was explaining how a paper had been found.
  Write the evidence, not the search: "no preprint exists", not "an arXiv
  query returned nothing"; "reported secondhand and unconfirmed", not "from a
  search summary"; "the page serves no content in its body", not "the fetch
  tool could not read it".
- **Distinguish the algorithm from the implementation.** In any field with
  competing tools, the interesting disagreements are in the constants and the
  data, not the mathematics. Make the corpus say which is which.
- **An error budget is the most useful single artefact** for a subject where
  several sources disagree. Ranking every input by its effect turns a
  literature into a decision.
