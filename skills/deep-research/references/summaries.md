# Writing a page summary

A summary is the whole page in small. A reader who stops after it can tell a
colleague what the page is about, what it concludes, why, and what to do
about it. A list of the page's most striking findings is not a summary: each
item may be true and well sourced, and the reader still can't say what the
page says.

Write it last, from the finished page. Don't collect facts from the page and
shorten them. Close the page, answer the four questions below from memory in
plain words, then check each sentence against the page.

1. What question does this page answer, and why does the reader care?
2. What is the answer, in one or two sentences?
3. What are the three to five main reasons or parts of that answer?
4. What should the reader do, and what is still not known?

## The shape

- **An opening paragraph, two to four sentences.** It says what the page is
  about and gives the overall answer. Someone who reads only this paragraph
  has the point.
- **Up to five bullets, one for each main part of the page.** Each states a
  conclusion in general terms and gives its reason. Together they support
  the opening answer and cover the whole page, in the page's order. The
  first few words are bold and state the point.
- **A closing sentence or two.** What to do with this, and the most
  important limit of the evidence.

Aim for about 200 words. `check_notes.py` refuses a summary over 250 words,
over five bullets, over eight numbers, or one that opens with a list. A short
page may need the opening paragraph only.

## What to leave out

- **Single results.** "One chain lasted 1,500 km on wet roads" is
  evidence. The summary carries what it shows: dirt and water shorten the
  life of a chain. The number stays in the body with its citation.
- **Numbers, unless the number is the answer.** A page on costs gives the
  cost. A page on how something works seldom needs a number.
- **Terms that the reader meets for the first time further down the page,**
  names of studies, part numbers, version numbers and lists of products.
- **Anything the page doesn't say.** A general statement must not go further
  than the evidence. Keep the page's own limits: "in the few tests
  published", "on one type of bicycle", "in our judgement".

## Example

The numbers in this example are invented.

Not a summary. These are findings, in no order, and they answer no question:

```markdown
::: summary
- **Dirt sets how long a chain lasts.** A chain reached its wear limit after
  1,500 km on wet roads, and a second one after 5,000 km on dry roads. On four bicycles on
  the same route, it lasted from 1,400 to 2,100 km.
- **Riding feel alone is a poor measure of wear.** A chain loses about 2% of
  the rider's effort when it is clean and about 6% when it is dirty.
- **Two faults give opposite signs.** A dry chain squeaked in one test. A
  stretched chain stayed silent.
:::
```

A summary of the same page:

```markdown
::: summary
A bicycle's drive is the chain, the chainrings and the sprockets that carry
the rider's effort to the rear wheel. This page explains how the drive works,
what wears it out and how to notice that in time. Two things matter most.
Dirt limits how long the chain lasts. A worn chain hides its state, because
the bicycle still rides well.

- **No single drive suits every rider.** A commuter needs little care, a
  racer wants low weight, and a loaded touring bicycle needs low gears.
- **The distance ridden says little about wear.** The same chain can last
  three times as long on dry roads. Cleaning matters more than the price.
- **Riding feel is a poor measure of wear,** because the loss grows slowly
  and the rider gets used to it.
- **Wear spreads.** A stretched chain also wears the sprockets, and then a
  new chain slips on them. No single sign shows every fault.
- **Belt drives have a simpler life, with no oil.** The one long test found
  covers a few bicycles of one type, so it doesn't settle the question.

Measure the chain with a gauge every month, and write the distance down.
Don't promise a fixed distance to a new chain, because very little wear data
is public.
:::
```

## Test it

Give the summary alone to a reader who hasn't seen the page, and ask three
questions. What is the page about? What does it conclude? What should I do?
If an answer is missing, rewrite. Then two checks of your own:

- **Remove each bullet in turn.** If the opening answer loses nothing, the
  bullet is a detail.
- **Read the headings of the page.** If a main part is missing from the
  summary, or the summary dwells on one small section, rebalance it.
