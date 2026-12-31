# Writing a page that teaches

A page has two readers. A beginner wants to understand the subject. An
expert wants a number, a formula or a source. One text can't serve both in
the same paragraph. So a page has two parts, in this order:

1. **The lesson.** It starts from nothing and explains the subject in
   stages. A beginner reads it from top to bottom.
2. **The reference.** It holds the evidence: tables, formulas, test results,
   catalogue data, sources and open questions. An expert goes straight to it.

Research produces findings. A page made by grouping findings under headings
is a reference with no lesson. Each paragraph may be true and well sourced,
and the beginner still learns nothing, because nothing told them why the next
fact matters.

## Plan the lesson before you write it

Close the research notes. Answer these on paper, in this order:

1. **What does the reader know already?** Assume a curious adult with no
   background in the field.
2. **What must they understand at the end?** Write three to six ideas, each
   as one plain sentence. "A low gear makes a hill easier" is an idea.
   "Gearing considerations" is a topic.
3. **In which order do the ideas depend on each other?** An idea comes after
   everything it needs. This order is the outline. It is seldom the order of
   the research questions.
4. **Which one example can carry all of them?** Choose something the reader
   has seen or done, with small round numbers: a bicycle that climbs
   a hill, a stall that sells one kind of soup, one parcel sent to a friend
   in the next town. The same example runs through the whole lesson.
5. **What moves or changes?** That is the animation.

Findings that support none of the ideas go to the reference.

## The lesson

### Start here

The first section, `## Start here: <the example in a few words>`, is the
easiest text on the page. It shows the example, says what is puzzling or
hard about it, and says what the reader will be able to explain at the end.
It has a picture of the example. It has no table, no formula, no study and
no product name.

### One idea in each stage

Each following `##` section is one stage. Its heading states the idea in
plain words: "A low gear makes a hill easier", not "Gear model". Each
stage goes through the same steps:

1. **Why we need it.** What the last stage left open. "The low gear solved
   the hill. It brings a new problem."
2. **The plain idea,** from something the reader knows.
3. **The example again,** with the idea worked through on it. Show each
   step of the arithmetic, with units.
4. **The name.** Give the technical term after the reader has the idea, with
   its glossary marker. One or two new terms in a paragraph is the limit.
5. **What real cases show.** One or two sourced findings that confirm the
   idea or set its limits, with their citations. The rest go to the
   reference, with a link: `The [measured values](#gears-in-numbers) are in
   the reference.`
6. **What we have now.** A last sentence that says what the reader can
   explain, or what is still open. It leads to the next stage.

These are steps for the thought, not headings or labels to print.

A stage adds one difficulty to the last one. Do not start with the general
case and its exceptions. Start with the case that has none, then add them.

### Put it together

The last teaching section works the example from beginning to end with
everything the lesson introduced, as a short numbered list. Then **What a
developer should do** (or the reader the corpus serves) gives the advice in
plain words. Every item follows from something the lesson explained.

### Limits

`check_notes.py` refuses a page whose lesson breaks these. They are limits,
not targets.

- At most 3,000 words. Most lessons need 1,200 to 2,200.
- At least one diagram, and at least one animation or figure that the reader
  operates.
- No table and no display formula in the first section.
- No table over six rows.
- No paragraph with more than eight numbers or three citations.

A formula may appear in a later stage, once the words have said the same
thing. Say it in words first, then write it, then use it on the example.

## Numbers in the example

The example uses made-up round numbers, so that the reader can do the sums.
Say so once, where they first appear: "The numbers in this example are round
ones, chosen for easy sums." Keep each one inside the range that the cited
sources show. Never cite a source for a made-up number, and never let one
read as a finding. A sourced finding keeps its value, its conditions and its
citation. "It lasts 1,500 km" is wrong without "on wet roads", if the
figure changes with the weather. A test in a laboratory says that it was in
a laboratory. When a simple story and a condition collide, change the story.

Keep the example's model the same from stage to stage. If one stage adds
friction, a later stage uses it, or says why it may leave it out.

An analogy must be true at the point where you use it. Say where it stops.

## Figures in the lesson

Draw each figure for one stage. The reader should be able to say what
changed since the last figure. Use the example's own objects and numbers.

- **The diagram** shows the parts and how they connect: what is where, what
  passes from one to the next.
- **The animation** shows what words handle badly: motion, a process over
  time, a cause and its delayed effect, a case that passes through a series
  of decisions. It has one point, a loop of 6 to 15 seconds, and labels that
  appear at the moment they matter. Its still frame makes sense alone.
  The caption, the labels and the motion describe the same event: a caption
  about a climb needs a rider who climbs.
- **A figure that the reader operates** is often better than an animation:
  a slider or a few buttons that change one quantity of the example and show
  the result. It has a useful starting state and a sentence that says what
  to try.

Every subject has one. A regulation is a product that passes gates. A cost is
a sum that grows as units are added. A market is a buyer who chooses. An
organisation is work that moves between people. Motion that shows nothing
(a pulsing box, a moving dashed line with no meaning) is worse than none.

`figures.md` has the drawing rules and the animation helpers.

## The reference

Everything under `## Reference` is for lookup, and may be dense. Open it with
one or two sentences that say what is in it. Use `###` sections, one per
subject, with headings that an expert would search for. Lead each section
with its main finding.

It holds, in this order:

1. The evidence for each stage, in the order of the lesson: tables, formulas
   with their constants, test conditions, studies that disagree.
2. **Sources compared:** what each source gives that others do not.
3. **What this changes** for the project, saying "nothing" if that is so.
4. **Open questions,** each naming the artefact to obtain.

A page that is only a table to look things up in, such as a generated map or
a list of names, has no lesson. Its front matter says `shape: reference`.

## Rewriting an existing page

1. Read the whole page. List its sourced facts.
2. Plan the lesson as above, from the subject, not from the old headings.
3. Move the old sections under `## Reference`, one heading level down. Keep
   their heading text, because other pages link to it. Tidy the order. Keep
   each fact, condition, citation and formula.
4. Write the lesson new. Don't assemble it from old paragraphs.
5. Where the lesson now states a finding fully, the reference may shorten.
   It may not lose the value, the condition or the source.
6. Draw the figures. Look at each one, light and dark, wide and at 390 px.
7. Rewrite the summary if the page's main points changed
   (`summaries.md`).
8. Run `python tools/compare_page.py <page>` and `check_notes.py`. Explain
   every loss that the comparison lists, or restore it.
9. Give the page to an independent judge (`review-and-fix.md`, "Judge each
   page").

## Example

Findings under a heading. True, sourced, and no use to a beginner:

```markdown
## Gears: what each choice changes for the rider

A drive turns cadence into wheel speed. Two numbers capture this. The gear
ratio $i$ is the teeth of the chainring divided by those of the sprocket. The
development $d$ is the distance for one turn of the pedals:
$d = \pi D i$, where $D$ is the wheel's diameter [@gear-tables].
```

The same subject as the first two stages of a lesson:

```markdown
## Start here: a bicycle climbs a hill

Ride a bicycle up a steep street in its highest gear. Each turn of the pedals
takes all your weight, and soon you must get off. Now change to the lowest
gear. The hill is as steep as before, yet you can ride up sitting down.

Two facts are at work. How hard you push depends on the hill *and* on how far
one turn of the pedals takes you. And what you save in force, you pay in
turns. This page explains why.

![One turn of the pedals goes a short way in a low gear and a long way in a high one.](img/hill.svg)

## Effort is force times distance

Pushing the bicycle up the hill takes a force of about 50 N. In the high gear,
one turn goes 6 m, so it takes 50 × 6 = 300 J. This effort is called [?work].
Change to a gear that goes 2 m in one turn, and the effort for one turn drops
to 100 J.
```
