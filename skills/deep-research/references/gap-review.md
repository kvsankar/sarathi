# Bringing an old corpus up to date

A corpus ages in two ways. The world moves on, and the skill improves. An
upgrade of the tools (the skill's `SKILL.md`, "Scaffold") changes how the pages look and
what the checks ask for. It doesn't tell you what the research missed. This
guide finds that, and puts the work in an order in which no page becomes a
lesson twice.

| Step | Who | Result |
|---|---|---|
| 1. Gap review | Agents, read-only | One report: corrections, and ranked gaps |
| 2. Corrections | One editor | Wrong statements put right, before anything new |
| 3. Choice | The user | The gaps to research, and the case studies to add |
| 4. Research | One agent for each gap | New or extended notes, with sources, and then the reports brought in line |
| 5. Review | Independent reviewers | The findings of `review-and-fix.md`, applied |
| 6. Upgrade | One agent | The current tools and looks, and the current writing rules in `AGENTS.md` |
| 7. Lessons | One writer and one judge for each page | Pages that teach first |

Steps 1 to 5 don't need the upgrade. Step 7 comes last, because research
changes what a page has to say. Do one corpus from start to end before the
next one.

## The gap review

Give each reviewer a part of the corpus, and one reviewer the reports against
the notes. Nobody edits a file.

```text
Review the research of <CORPUS>, part <PART>. Do not edit any file. Read
AGENTS.md, then every page of your part in full. The corpus was last updated
on <DATE>. Today is <TODAY>.

Report five lists. Quote the words of the corpus and name the file each time.

1. WRONG: statements that were wrong when written. Open the cited source and
   compare. Check each number, date, name and limit that a conclusion needs.
2. OVERTAKEN: statements that were right and are not any more: laws, prices,
   versions, products, dates that have passed, "no one has yet".
3. MISSING: questions that the reader needs answered and the corpus does not
   ask. Start from the reader's decision, not from the corpus's own list of
   topics. Say who needs the answer, what it would change, and where to start.
4. THIN: conclusions that rest on one source, on a seller's own words, on an
   abstract, or on a source marked as not read directly.
5. OPEN: each open question of the corpus. Is there an answer now?

For each item give its evidence: a source you opened (address and date), a
passage of the corpus, or only a search result. Say which. Say what you could
not open and what you did not check.
```

Also compare the corpus with what the skill asks for now. For example, look
for a "Sources compared" section in each note, for case studies of real
systems, and for a landscape map.

**Check the findings yourself before you report them.** Open the source of
each correction again. Reviewers can be wrong, and a wrong correction is worse
than an old statement.

## The report

Write one dated report in the project's own review folder, with five parts:

1. **Correct first.** What the corpus says, what is right, and how far that
   was checked. This needs no new research.
2. **Gaps, ranked.** For each: whose question it is, why it matters, and the
   first sources. Rank by what the answer would change, not by how easy it is.
3. **Case studies.** Three to six real subjects that differ from each other.
4. **The corpus's own open questions,** with any answers found.
5. **Limits.** What was not opened, and what was not checked.

Then ask the user which gaps to fill. Do not start research that the user has
not chosen.

## Example

A corpus on home weather stations is two years old. Its review finds:

- **Wrong:** a note gives a rain gauge's error as 2%. Its source says 2% in
  light rain and 10% in heavy rain.
- **Overtaken:** a page tells the reader to use a phone app that its maker
  has since withdrawn.
- **Missing:** no page says how often to clean the rain gauge, although leaves
  block it.
- **Thin:** the battery life comes from the sellers only.

The first two are corrected at once. The user chooses the third gap and leaves
the fourth. One agent researches the cleaning of the gauge, a reviewer checks
the note, the tools are upgraded, and the pages are then rewritten as lessons.
