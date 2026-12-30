# Work In Progress

Keep `.sdlc/wip.md` as a short bookmark for the next agent. It exists so work can resume
without the previous chat context. It is not an approval, assessment, roadmap, or history.
The linked baseline, slice, optional design or plan, code, tests, approvals, and assessment
report remain authoritative.

The file belongs to one branch. When the separate skill `work-sessions` is in use, its note for the
branch says if the work is going on, paused, or done, and can hold files without a commit. That
note points to `.sdlc/wip.md` and does not repeat it.

## Read And Resume

At the start of Sarathi work:

1. Read the repository instructions and `.sdlc/wip.md`.
2. Open the active slice or plan and assessment named there.
3. Inspect the current Git state and diff.
4. Check the recorded blocker and next action against those sources.

The user's latest instruction and the source files win when WIP is stale. Replace the stale
bookmark before continuing.

## When To Update

Create the file when Sarathi work starts. Replace its current bookmark:

- after each planned delivery unit is independently assessed;
- when a real blocker appears;
- when the accepted baseline, slice, design, or plan becomes invalid;
- when entering a planned integration review point;
- before ending or handing off unfinished work; and
- when switching to another slice, plan, or independently resumable work item.

Beginning the next planned delivery unit in the same session needs no additional update
beyond the completed-unit bookmark. Do not update WIP after every test, fix, internal commit,
review-fix amendment, or unchanged document check.

Do not store secrets, raw sensitive data, copied command logs, approval inventories, roadmap
history, old PR history, or document hashes. A readable commit or range is enough to identify
reviewed code. Link to the assessment instead of copying it.

## Current Format

Keep the file small enough to understand immediately:

```markdown
# Current Work

Goal: the useful result being delivered
Active Slice: repository-relative path to the controlling slice, or none when no slice controls the work
Active Plan: repository-relative path when a separate plan exists, otherwise none
Last Completed: PR-AREA-NAME — exact commit or range, assessment result
Current Work: primary WORK-AREA-NAME or PR-AREA-NAME and its current state
Active Work Items: optional comma-separated WORK-/PR- identifiers when several items are active
Parallel Limit: optional positive integer when several items are active
Next Action: one executable action
Blockers: none, or the exact blocker
Planned Review Point: the next integration or feedback review
Latest Checks: short result and link to the rolling assessment
```

A documentation reorganisation, release, or other plan-level unit may name an active plan
and use `Active Slice: none`. Between delivery units, `Current Work: none` is accurate; keep
the controlling slice or plan only when it still determines the next action. Otherwise set
both document lines to `none`.

`Current Work` is the primary focus, not the complete inventory. When several items are
active, `Active Work Items` records the full bounded set and `Parallel Limit` records the
agreed limit. Every listed item must belong to the connected controlling plan and contribute
to the WIP goal. The plan remains the authoritative graph; WIP does not duplicate its
dependencies, coverage, or backlog. Older WIP files may use `Active Slices` for the same
list.

If the current PR needs correction, do not call it complete:

```text
Last Completed: PR-INVOICE-EVALUATION — commit abc1234, assessment passed
Current Work: PR-INVOICE-FACETS — correction required
Next Action: Correct the coverage defect and rerun the focused tests
Blockers: none; the correction is understood
```

`Status Result`, `Status Summary`, and `Working Result` may be added when the project records
a formal engineering status. Keep scope and explanation in the summary. Do not infer product
completion from a passing PR, approval, commit, or test command.

Project-wide delivery choices remain in `.sdlc/process-decisions.yaml`. Feedback details,
review rounds, findings, and command evidence remain in the controlling slice or plan's
rolling assessment report, or the task-slug report for baseline-only maintenance.
Coordinated work may add the current `WORK-*` or `WAVE-*` only when it is needed to enforce an
actual dependency or parallel-work limit.

When adopting this model in an existing project, let the project agent interpret its current
documents and replace only the bookmark needed to resume. Sarathi does not add a compatibility
workflow or migrate old process history.
