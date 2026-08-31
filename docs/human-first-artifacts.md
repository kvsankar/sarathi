# Human-first documents

Specifications, designs, and plans are technical communication for engineers. Traceability
supports that communication; it must not interrupt it.

## Explanation first, mappings last

Put the technical explanation first. Put IDs and mappings last in `## Traceability`, or use
structured HTML comments to connect descriptive sections to stable identifiers.

Do not add a separate summary or metadata file, another approval step, a traceability
service, a new document hierarchy, a writing framework, or a readability score. These hidden
markers enable the human-first checks:

```markdown
<!-- New specifications -->
<!-- sarathi:artifact-format version="3" -->

<!-- New designs -->
<!-- sarathi:artifact-format version="3" -->

<!-- New plans, including baseline-reuse classification -->
<!-- sarathi:artifact-format version="3" -->
```

Existing version-2 specs remain valid without the complete version-3 section check,
version-2 designs retain their existing design contract, and version-2 plans remain valid
without the newer baseline classification. Unmarked documents use the legacy checker rules
and remain parseable. When an agent
substantially revises one, it adds the marker and converts the document without changing the
approved requirements merely for formatting. A checker cannot infer edit history from file
contents, so creation and review instructions enforce that transition.

Existing documents that use `Product Crux`, `Technical Crux`, or `Implementation Crux`
remain valid. New and substantially revised documents use the clearer headings below.

Visible headings use descriptive language. A heading made only from a process identifier is
invalid in a versioned document. IDs may appear in the final appendix or in comments such as:

```markdown
### Sign in using an enabled method
<!-- sarathi:requirement id="FR-AUTH-METHOD" -->

A consumer can sign in using any authentication method enabled for the deployment. A
disabled method must not create a session.
```

Appendix tables may map human labels to IDs. When a table defines an item without an adjacent
annotation, put the ID in its first column so deterministic parsers can recognize it.
Human-first placement does not change ID grammar: spec/plan/test IDs remain
`KIND-AREA-NAME`, while design entities remain `KIND-SLUG` with no extra hyphenated token.

## Specifications

A specification starts with `## Product Overview`, before machine-oriented sections. Without
using Sarathi identifiers, it explains:

- the problem and who experiences it;
- what users must be able to do;
- explicit non-goals;
- the observable result that means success;
- important failures and constraints.

Requirement and acceptance headings are descriptive. Natural language owns the meaning;
annotations and the final appendix own stable mapping. Requirements remain atomic and
testable, acceptance scenarios remain black-box, and high-assurance work retains the extra
failure and evidence detail its risk needs.

The readable body still follows the requirements model in
`docs/requirements-model.md`: stakeholder needs lead to features, use cases explain main,
alternate, and failure behavior, functional and supplementary requirements make it
precise, and acceptance tests and journeys define observable proof. Moving IDs to the
appendix must not flatten that reasoning into a generic summary.

## Designs

A design starts with `## Technical Approach`. Its opening page explains what shapes the
design, how the important parts work together, who owns what, important interfaces and data,
key choices, trade-offs, tests, and likely future change. Cover only the parts that matter
for this system, as listed in `docs/artifact-contracts.md`. For backend work, state applicable
API and database changes. For a change to an existing system, explain the current state,
target state, what stays unchanged, compatibility, and migration. Use a small diagram when
it is clearer than prose.

Component and interface headings describe their role, such as `Address lookup service`
or `Order page compatibility adapter`. Stable component, interface, decision, risk, and test
obligation IDs live in annotations or `## Traceability`.

## Plans

A plan starts with `## Implementation Approach`. It explains what will change, how much will
change, in what order, what depends on what, how pieces will be combined, how failure will
be handled, and how success will be checked. It says why `Plan Type: Breakdown |
Implementation` fits. A Breakdown plan splits broad work into useful child outcomes. An
Implementation plan describes one code-ready outcome as one or more reviewable PRs. A small
change may use one PR.

Follow with a short `## Impact Map`. List what is added, changed, removed, or deliberately
left alone. Name affected users, owners, and compatibility concerns only when relevant, and
assign each change to child work or a PR. Do not use line counts or list irrelevant areas.
Headings must remain clear without decoding process IDs.

Follow with a short `## Baseline Reuse` section. Explain what already works in the current
or sibling system, what is reusable now, what must be extracted, what remains target-owned,
what is genuinely new, and what is deferred. Each delivery item has one compact `Work
Classification:` line using the values defined in `docs/work-decomposition.md`.

The final appendix keeps compact assignment tables. Refer to approved earlier documents and
include only the IDs actually assigned to the change; do not copy a complete parent
inventory into narrative prose.

## Production and test source

Production code and tests remain normal software. Never insert Sarathi process IDs merely
for traceability in:

- function, class, or test names;
- comments or docstrings;
- decorators, annotations, or generated source blocks;
- runtime constants, mappings, logs, metrics, or API responses.

Tests use names that describe behavior. Requirement-to-test mapping belongs in the plan,
assessment, or an optional external test-traceability record, not source files. Code checks may inspect
the production and test paths supplied to them and reject process IDs. Explicit generated
external traceability files are outside those source paths or must be named as generated
exclusions; this does not permit traceability blocks in ordinary source.

## Review stop condition

Reviewers judge what automatic checks cannot:

- Can I explain the problem and proposed approach after reading the first page?
- Are the important parts, responsibilities, interfaces, decisions, and trade-offs clear?
- For an existing-system change, are current state, target state, compatibility, migration,
  and unchanged boundaries clear?
- For a plan, can I understand what changes, the child or PR dependencies, sequence,
  integration, safety, and proof without decoding identifiers?
- Are identifiers supporting traceability rather than interrupting the explanation?
- Could process metadata move to the appendix without losing technical meaning?

If any answer is no, the verdict is `Needs rework` even when deterministic checks pass.

> If an engineer must decode Sarathi identifiers before understanding the product,
> architecture, or implementation, rewrite the document in plain technical language.

Automatic checks stay narrow: versioned documents have the required overview or approach first,
descriptive visible headings, a final traceability section, and mechanically resolvable
IDs. They do not score prose quality.

## Example: an address book

The following example is invented. A small online garden shop keeps one delivery address
in each customer record. The target model is Customer -> Address Book -> Address, with a
compatibility adapter for the existing order pages.

### Design before: jargon first

```markdown
## COMP-ADDRESS

COMP-ADDRESS implements IFACE-ADDRESS for FR-ADDRESS-BOOK and TEST-ADDRESS-COMPAT.
DEC-ADDRESSADAPTER keeps the order pages compatible while COMP-BOOK owns the new model.
```

The IDs are traceable, but the architecture is not apparent without decoding them.

### Design after: technical model first

```markdown
## Technical Approach

### Current state

The garden shop stores one address on its customer record.

### Target state

A customer owns an address book. The book holds one or more addresses, and one of them is
the default.

### Shared code and deployment boundary

The order pages and the account page use the same address module. They are parts of one
application with one database.

### Order page change

The order pages read the address through a compatibility adapter. The first increment
changes no database schema or public API.

### Account page change

The account page starts with the new address book model.

### Hard part and order

An order keeps the address that it was placed with. A later change in the address book must
not change it. Implement and verify the adapter before adding the address book tables.
```

### Plan before: allocation first

```markdown
## PR-ADDRESS-COMPAT

Implements FR-ADDRESS-BOOK with COMP-ADDRESS and TEST-ADDRESS-COMPAT, then PR-ADDRESS-BOOK
implements COMP-BOOK.
```

### Plan after: implementation first

```markdown
## Implementation Approach

Route the address reads of the order pages through the compatibility adapter without
changing the schema or public API. Verify existing checkout, invoice, and delivery behavior.
Then add the address book tables. Stop if compatibility tests show a change on the order
pages or if an old order can change its address.

## Traceability

| Human delivery item | Machine ID | Verification |
| --- | --- | --- |
| Route address reads through the adapter | PR-ADDRESS-COMPAT | Order page compatibility suite |
| Add the address book tables | PR-ADDRESS-BOOK | Address book model tests |
```

### Test naming before and after

Forbidden ID-polluted naming:

```python
def test_at_auth_reset_replay():
    ...
```

Behavioral naming:

```python
def test_replayed_reset_token_cannot_change_password():
    ...
```

The external mapping remains in the plan or assessment:

```markdown
| Password-reset replay protection | test_replayed_reset_token_cannot_change_password |
```

## Regression scenarios

### Address book feature

The opening design explains the current and target models, the address module, the small
change on the order pages, and the risk for old orders before showing any process ID. The
final appendix retains detailed mappings.

### Small behavior change

Use one compact slice with a plain delta, delivery boundary, checks, and a minimal
traceability section. Do not inflate the change with process vocabulary.

### Risk-sensitive migration

Explain data ownership, migration order, rollback, failure behavior, and evidence in human
technical language. Material risk adds realistic proof and independent review, not
identifier-heavy prose or a mandatory document chain.

### Existing legacy document

Keep unmarked legacy documents parseable. On material revision, preserve approved requirements,
add the version marker, move process mappings to `## Traceability`, and rewrite affected
visible sections in plain language.

### Code traceability

Accept behavioral code and test names. Reject identifiers added to source names, comments,
docstrings, annotations, runtime values, or logs merely for process traceability. Keep the
mapping external to code.
