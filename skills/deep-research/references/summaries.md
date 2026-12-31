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

- **Single results.** "One arm actuator gave 40 N·m for 20 minutes" is
  evidence. The summary carries what it shows: a joint can hold only a part
  of its peak load for long. The number stays in the body with its citation.
- **Numbers, unless the number is the answer.** A page on costs gives the
  cost. A page on how something works seldom needs a number.
- **Terms that the reader meets for the first time further down the page,**
  names of studies, part numbers, version numbers and lists of products.
- **Anything the page doesn't say.** A general statement must not go further
  than the evidence. Keep the page's own limits: "in the few tests
  published", "on one drone type", "in our judgement".

## Example

The numbers in this example are invented.

Not a summary. These are findings, in no order, and they answer no question:

```markdown
::: summary
- **Heat sets how long a joint can hold a load.** One humanoid arm actuator
  gives 100 N·m for 30 s and 40 N·m for 20 minutes. Mounted in four places
  on the same arm, it had four continuous limits, from 35 to 45 N·m.
- **Current alone is a weak torque sensor behind a high-ratio gear.** A
  strain-wave gear's efficiency at 2,000 rpm runs from about 60% at 0 °C to
  about 80% at 40 °C.
- **Two strain-wave failures leave opposite signals.** Loss of lubricant
  raised friction in one test. Fatigue left friction flat.
:::
```

A summary of the same page:

```markdown
::: summary
An actuator is the motor, gear, sensors and electronics that move a robot's
joint or spin a drone's propeller. This page explains how actuators work,
what limits them and how they fail. In a robot joint, two things matter
most. Heat limits how long the joint can hold a load. The gear hides both
the real force at the joint and its own wear.

- **No single design suits every joint.** Legs move fast and take impacts,
  arms need precise holding, and hands need little force in a small space.
- **The peak rating says little about useful strength.** A joint can hold
  its peak for seconds, not minutes. Its long-term limit depends on how the
  robot around it carries heat away.
- **Motor current is a poor measure of joint force when the gear slows the
  motor many times,** because friction in such a gear changes with
  temperature, speed and load.
- **Wear is easy to miss.** The controller adds current to make up for a
  worn gear, so the robot still moves correctly. No single signal shows
  every fault.
- **Drones have a simpler chain, with no gear.** The one accident record
  found, for one drone series, blames motors and their speed controllers for
  half the accidents. Many of the rest have no known cause.

Measure heat limits on the assembled robot, and keep a record of every joint
from the first unit. Don't promise to predict failures yet, because very
little failure data is public.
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
