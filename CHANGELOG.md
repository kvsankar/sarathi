# Changelog

All notable Sarathi changes should be recorded here.

This project follows a Keep-a-Changelog style format with `Added`, `Changed`,
`Fixed`, `Deprecated`, `Removed`, `Security`, and `Docs` headings as needed.
Release tags use `vMAJOR.MINOR.PATCH` and should match `package.json`.

## Unreleased

### Added

- Add `references/gap-review.md` to `deep-research`. It says how to find what an old corpus got
  wrong or missed, and in which order to correct, research, upgrade, and rewrite it.

### Fixed

- Keep a corpus's own changes to its tools, templates, and guides when `deep-research` upgrades it
  (`new_corpus.py --upgrade`). The upgrade used to replace these files, so it dropped added
  functions, settings, and style rules. It now merges, which needs Git, and marks the lines that the
  corpus and the skill both changed. New corpora have a record of their original files,
  `.skill-base.zip`. When a corpus without one differs from the skill, the upgrade changes nothing
  until `--base` names the version that made it or last upgraded it, or `--replace` gives up its
  changes.

## 0.15.0 - 2027-01-01

### Added

- Add `work-sessions`, an independent skill to pause, resume, and hand over work on Git branches
  across agent sessions, accounts, agents, and machines, and to clean up worktrees and copies.
  Each branch has one short note on the project's Git server.
  It needs Git and Python 3.9 or later, installs with `gh skill install`, and is not part of
  the npm package. Unlike the `sarathi-*` command skills, it can start without being named.
- Add `agent-mail`, an independent skill to send messages between agent sessions on one machine
  through a mailbox folder, also between different agents and between two user accounts on macOS
  and Linux. It needs Python 3.9 or later, installs with `gh skill install`, and is not part of
  the npm package. Like `work-sessions`, it can start without being named.
- Add `deep-research`, an independent skill to build and review a research corpus with graded
  citations, a glossary, figures, case studies, and an offline website. It needs Python 3.10 or
  later and pandoc 3, installs with `gh skill install`, and is not part of the npm package.

### Changed

- Limit the npm bundle to `skills/sarathi`.

## 0.14.0 - 2026-09-15

### Changed

- Keep decomposed and concurrent work connected to the accepted whole: every branch names
  its parent contribution and integration point, every parent obligation is allocated, and
  new user directions must join the connected graph or a separately accepted work target
  before implementation.
- Add `Active Work Items` as the canonical WIP field for concurrent `WORK-*` and `PR-*`
  identifiers, retain `Active Slices` compatibility, and keep `Current Work` as the primary
  status focus.

### Docs

- Add repository-wide documentation lifecycle guidance for purpose-based organisation,
  canonical ownership, evidence-aware archiving, stable names, compatible moves, focused
  navigation, and proportionate coverage checks. Clarify where archived review reports live
  and how WIP represents work controlled by a plan without a slice.

## 0.13.0 - 2026-08-31

### Docs

- Classify delivery documents into intent, knowledge, orienting status, and evidence, each
  with its own discipline, under the rule that gated decisions use checked evidence while
  orienting documents stay minimal, replaced, and stale-tolerant. Superseded standalone
  review reports move to a `reviews/archive/` folder excluded from routine search.
- Add a review-round floor beside the existing three-round cap: a passing review of an
  unchanged target is final; a new round exists only for a changed target or a claimed fix.
- Start work items from a passing complete gate so control drift surfaces at the cheapest
  moment, and record a fact shared by several checkers in one fixture every checker reads
  so cross-tool pins cannot drift apart.

## 0.12.0 - 2026-08-31

### Added

- Add a compact slice contract and `sarathi-sdlc check slice` command for intentional
  observable behavior or protected-contract changes.
- Allow code checks to use an approved compact slice directly with `--slice` when no
  separate implementation plan is needed.
- Add explicit `--baseline` code verification for defect repairs, refactors, and mechanical
  work that preserves observable behavior and protected contracts.

### Changed

- Start delivery from an accepted baseline plus a focused delta. Create separate design and
  plan documents only when complexity or risk makes their independent review useful.
- Define each planned PR as a delivery unit represented by a pull request or exact Git
  commit/range, while preserving focused checks, independent assessment, and one replacement
  WIP position at every genuine boundary.
- Replace named profile-driven document paths with risk-based evidence, review timing, and
  protected gates. Existing projects choose how to interpret their own prior Sarathi files;
  this release adds no compatibility workflow or process-state migration.
- Reconcile accumulated deltas only through an approved product-intent decision at a
  meaningful release, feature-family, interdependency, contradiction, or staleness boundary.
- Keep focused assessment results in the current report and replacement WIP position; read
  existing delivery-record ledgers only as historical status input.
- Preserve UI-mock and separate-design approval gates when a compact slice controls code
  directly, and accept protected-constraint-only slices with measurable acceptance coverage.

## 0.11.1 - 2026-08-27

### Fixed

- Preserve the relocated status imports when installing from a built source checkout on
  Windows, macOS, Linux, or WSL.
- Always install the checker runtime inside Sarathi skills even when `--no-checkers` skips
  the separate project-local checker copy.

## 0.11.0 - 2026-08-27

### Added

- Expose bundled specification, design, plan, and code checkers plus read-only status,
  freshness checking, and explicit HTML generation through the `sarathi-sdlc` CLI.

### Changed

- Keep every planned PR as an identifiable Git change with focused checks, independent
  assessment, and a short WIP update, while allowing a passing PR to continue in the same
  agent session without unrelated status, roadmap, approval, or document-review work.
- Use one rolling code-assessment report per Implementation plan and add focused integration
  assessment at the review points declared by the plan.
- Reduce `.sdlc/wip.md` to a current resume bookmark instead of a status-history ledger.
- Make status read-only by default. `status --check` verifies existing HTML and
  `status --write` generates deterministic status and process-guide pages.
- Discover status documents through Git's tracked and nonignored files plus configured
  paths, with a tolerant fallback for non-Git directories.
- Remove the first-release npm token fallback now that the package uses GitHub Actions
  Trusted Publishing through OIDC.

### Fixed

- Resolve child-plan parents from configured document paths and name `--parent` directly
  when the parent is missing or ambiguous.
- Separate malformed or policy-ineligible approvals from well-formed historical approvals so
  an older hash does not obscure a valid current approval.
- Accept the current PR and correction state in the short WIP bookmark without failing stage
  checks, and keep embedded code reviewers from writing a second report or WIP update.
- Ignore deleted tracked documents during status discovery and preserve structured checker
  diagnostics when parent configuration is malformed.

## 0.10.0 - 2026-08-21

### Added

- License Sarathi under the MIT License and include the license in package metadata.
- Add the Node 22/24 TypeScript runtime, npm CLI and package, deterministic checkers, status
  renderer, update check, and Python-free installed bundles.

### Changed

- Run repository checks, coverage, packaging, installers, and browser layout through npm.
- Publish release candidates as provenance-backed npm packages after protected tag approval.
- Give re-reviewers the earlier review context, treat proposed remedies as advice, limit one
  stage assessment target to three review rounds, and route the final decision through an
  eligible automatic-approval policy or the user.
- Choose assessment-report boundaries by coherent review units rather than approval policy or
  pauses, and update the same report across correction rounds.

### Fixed

- Restore Python-era validation parity for breakdown work fields and workflow command values,
  and preserve complete classification diagnostics.
- Restore deterministic code-point ordering, ID-derived title casing, multiline field parsing,
  source-file deduplication, empty verification-command handling, and explicit update-check
  feedback in the TypeScript runtime.
- Restore Python-compatible JSON reports, duplicate and field ordering, path expansion,
  status parsing, CLI argument and message behavior, and artifact-file validation.
- Resolve executable entry points by filesystem identity so checker, status, update, and
  package CLIs run correctly across Linux, macOS symlinks, and Windows drive paths.
- Publish the generated npm tarball through an explicit local path so npm does not interpret
  it as a Git repository package spec.
- Raise Node checker and status coverage gates to require both 80% line and branch coverage.
- Restore installer regression coverage for legacy-skill archival and bundle replacement.
- Keep local research documents ignored and out of assembled or installed bundles.

### Removed

- Remove the Python runtime, PyPI packaging, and Python-only test infrastructure after
  behavior and package parity moved to the Node suites.

### Docs

- Add a centered chariot hero image and repository status badges to the README.
- Replace Python/PyPI installation guidance with `npx` and npm commands.

## 0.9.0 - 2026-08-21

### Changed

- Limit required earlier-document revisions to wrong or incomplete accepted obligations,
  keep code defects as fixes against correct documents, and block only dependent work.
- Require positive, per-finding closure evidence for claimed corrections and keep partial or
  missing fixes open without creating another report or ledger.
- Re-review only reported fixes after correction, repeat that check for incomplete fixes,
  and run another full review only after a material change.
- Before re-review, sweep relevant documents and code for other occurrences of corrected
  statements or behavior and confirm every intended addition is present.
- Use lighter evidence while work is disposable and isolated, then increase assurance when
  it reaches real data, shared writes, multiple users, access control, durable audit meaning,
  irreversible migration, or production deployment.
- Rewrite documentation, prompts, status output, checker messages, and installer text in
  simpler language without changing machine contracts, workflow policy, or safety rules.

## 0.8.0 - 2026-08-20

### Changed

- Consolidate artifact path choices into `process-decisions.yaml` and code-assessment and
  work-group checkpoint entries into `delivery-records.yaml`. Continue reading legacy state
  files and keep migration guidance on demand.
- Standardize new specs, designs, and plans on document format version 3 while continuing to
  accept version-2 and unmarked documents.
- Allow meaningful digit-first identifier tokens such as `2FA` and `3DS` while continuing
  to reject numeric-only placeholders and preserving `KIND-AREA-NAME` structure.
- Reduce `.sdlc/wip.md` to the current work, working result, relevant files, blockers,
  feedback, and next action. Keep project choices in `process-decisions.yaml`, keep
  change-specific choices in their source document, and continue reading older WIP notes.
- Define material revisions once in the always-loaded Sarathi router, distinguish material
  re-review from non-material approval refresh, and make directly invoked stage skills load
  those global operating rules before following their selected stage prompt.
- Bound embedded spec, design, and plan creation assessments to one cycle, one safe fix set,
  and one focused recheck; make the embedded run own the revision's assessment report and
  reuse unchanged checker evidence instead of repeating it.
- Define work target, scope, stage, action, command, work item, artifact, current activity,
  and workflow status through one canonical worked example; route the always-loaded skill
  and progressive-disclosure guidance through those terms.
- Replace combined command values stored as `Current Stage` with `Work Target`, `Work Scope`,
  and `Current Command`; derive stage and action in workflow status while continuing to read
  legacy WIP state. Rename stage-action prompt and skill language to command terminology.

### Fixed

- Keep release distributions on Core Metadata 2.4 until the locked publishing toolchain
  supports Metadata 2.5.
- Reject malformed machine-readable values in current-work and project-choice files from
  every stage checker, and show the same concrete errors in workflow status. Optional fields,
  legacy names, and free-form prose remain outside the gate.
- Make checker tests use a platform-neutral success command, gate the Bash-only installer
  test to POSIX environments, and keep local `docs/reviews/` working documents out of
  installed skill bundles.
- Keep local commit hooks fast by reserving the full Python suite for explicit publication
  checks and CI. Run branch CI only for pull requests and `master`, validate Sarathi skill
  metadata in the Python suite, and install Chromium only for layout-related changes.
- Define explicit YOLO as authorization for autonomous end-to-end execution and automatic
  internal gates, while preserving auditable approval records, declared restrictions,
  evidence requirements, and separately authorized protected external boundaries.
- Make `progressive-disclosure.md` the exhaustive shared-reference map, shrink the
  always-loaded router to pre-command references, and fail content-integrity tests when a
  canonical shared document is unmapped or duplicated.
- Remove duplicated runtime policy from `README.md` and `AGENTS.md`; keep README focused on
  installation and orientation, keep AGENTS focused on repository maintenance, and ratchet
  their size budgets so canonical policy remains in prompts, the runtime skill, and `docs/`.
- Make assurance profiles choose the path and review cadence rather than review quality:
  Lean combines design decisions with an assessed Implementation plan, Standard retains
  separate spec/design/plan/code stages, and High-assurance adds risk-boundary breakdown and
  assessed code slices.
- Run deterministic verification inline while preserving fresh-context independence for
  review judgment. Keep non-blocking code-marker scans as private reviewer context and
  publish only candidates that become actionable findings.
- Keep Security and Resilience Extra Checks concise: test credible abuse through changed
  enforcement boundaries, force material failure and recovery paths, and state remaining
  risk without adding a stage or dedicated guidance artifact.
- Prefer reproducible property-based or fuzz testing when example cases cannot credibly
  cover a parser, decoder, protocol handler, or highly variable untrusted-input boundary.
- Keep Sarathi bookkeeping out of ordinary conversation: show IDs, hashes, record names,
  and internal verdicts only when requested or when they change the user's next action.
- Review runtime and build dependency changes for necessity, resolved lockfile impact, and
  relevant security or license findings without requiring a new scanner or process option.
- Judge performance, capacity, and cost across relevant outcomes and workload conditions so
  an improvement in one dimension cannot hide an unacceptable regression in another.
- Test concurrency-sensitive changes against correctness invariants, and default to
  synthetic test data with explicit safeguards for necessary production-derived data.
- Verify changed user-facing flows in the running interface across relevant states,
  responsive conditions, input methods, and accessibility behavior.
- Route production incidents, support reports, and monitoring results back into development
  without expanding Sarathi into incident response or continuous product operations.
- Require consumer impact, compatibility, migration, notification, and removal decisions
  when a design or Lean plan changes a consumer-facing contract.
- Remove prose substring tests that pinned policy wording without proving agent behavior.
  Retain tests for executable checkers, parsers, renderers, installers, metadata, links, and
  runtime instruction budgets.

## 0.7.0 - 2026-07-24

### Changed

- Lead specification, design, plan, code, verification, review, assessment, workflow-status,
  and handoff responses with one plain-language engineering result. Separate product/code
  problems, missing verification, and process/documentation problems; interpret checker
  results; explain specialized terms; and keep exact internal verdicts as secondary process
  status.
- Rename standalone stage skills from generic names such as `code-create` to explicit
  `sarathi-*` names, make them agent-neutral and explicit-only, and leave only the top-level
  `sarathi` router eligible for implicit invocation. Upgrades archive recognizable
  installer-owned unprefixed stage skills outside skill discovery without changing their
  contents; unrelated generic skills remain untouched.

### Fixed

- Recognize legacy unprefixed stage aliases with LF or CRLF line endings during upgrade,
  compose assessment passes through canonical prompts without implicitly invoking public
  explicit-only skills, preserve unprefixed internal stage values, and require verification
  responses to put their plain-language result first. Run legacy-alias migration for every
  installer tool selection, and keep canonical handoffs host-neutral by rendering stage IDs
  through the current host's installed invocation form.

## 0.6.1 - 2026-07-23

### Fixed

- Rebuild the installer-owned `sarathi` documentation, prompt, and checker subdirectories on
  upgrade. Remove the retired Sarathi-owned `srs-authoring` skill only when its exact historical
  file tree and hashes match; preserve unrelated user files.

## 0.6.0 - 2026-07-23

### Changed

- Default newly created Sarathi specs, designs, plans, and saved review/assessment reports to
  the context-appropriate `docs/` area instead of repository-root files. Require persistent
  Markdown review records in the matching `reviews/` folder. Product/system work uses
  `spec.md`, `design.md`, and `plan.md`; smaller work uses one descriptive shared work slug
  in every filename, including review records.
- Replace the ambiguous review-level framing with three independent delivery decisions:
  assurance profile (Lean, Standard, or High-assurance), approval policy, and work outcome.
  Remove Exploratory as a separate delivery track; decision/evidence work now uses the same
  assurance and approval choices with an evidence-based definition of done.
- Lead the installed `sarathi` skill with its delivery model and an explicit map of every
  direct stage skill, moving update-check mechanics after that orientation.
- Assemble installed skill bundles from canonical docs, prompts, and checkers instead of
  storing source mirrors; remove the unused standalone SRS-authoring skill.

## 0.5.1 - 2026-07-21

### Changed

- Position sarathi as a production software engineering workflow for AI coding agents, and
  use the lowercase product name consistently in titles and the process diagram. Explain
  the name through Krishna's role as Arjuna's _sarathi_: guidance that preserves human
  agency and judgment.

## 0.5.0 - 2026-07-21

### Changed

- Restore project guardrails that require each Sarathi-guided production repository to
  provide a committed, documented local quality gate and pre-commit hook or ecosystem
  equivalent, with language-appropriate formatting, linting, type/static checks, and tests.
- Restore explicit design principles including functional core/imperative shell, cohesion,
  coupling, interface-first contracts, testability, operability, and decision rationale;
  make DDD, Clean/Hexagonal Architecture, BDD, vertical slices, CQRS, event sourcing, and
  SOLID conditional tools rather than default architecture.
- Nudge designs toward the smallest useful set of context, component, dependency, sequence,
  state, data-flow, or deployment diagrams when visual explanation materially improves
  review, without requiring a catalogue of diagram types.
- Replace prompt-prose substring tests with structural frontmatter, link, bundle, budget,
  checker, installer, and rendered-behavior coverage; remove wording-freezing foundation
  suites and their prose fixtures.

### Removed

- Remove repository-local `.sdlc` plans, approvals, decisions, and WIP records, and clarify
  that ordinary Sarathi maintenance uses repository tests and review rather than running
  Sarathi's product-stage workflow on itself.

### Docs

- Show the enduring process diagram near the beginning of the README.

## 0.4.0 - 2026-07-21

### Changed

- Recenter Sarathi's overview, routing skill, static guide, and process diagram on its
  enduring model: the learning loop, decomposition when useful, independent quality checks,
  continuity, risk-proportionate assurance, and supporting authoring rules.
- Make decomposition a simple human judgment: split work when a competent engineer cannot
  understand and review it safely as one coherent unit, then stop when each part is clear,
  testable, and safe to integrate. Keep extra documents independent from that decision.
- Treat product-first status, reuse classification, and identifier placement as supporting
  safeguards rather than the identity or headline of the delivery process.
- Restore design as an implementable, evolvable technical model rather than merely a
  current-to-target change description. Require designs to select consequential boundaries
  for their context, including applicable database-schema and API boundaries in backends.
- Restore planning as executable delivery structure rather than only the next safe
  increment. Distinguish Breakdown child-outcome graphs from Implementation PR graphs, and
  require proportionate impact, dependency, sequencing, integration, safety, and proof.
- Restore explicit Red-Green-Refactor for behavior-changing code, including observation of
  the expected failing test before the minimum implementation, and make test evidence plus
  independent review visible across every stage of the enduring model and process diagram.
- Restore a needs-to-evidence specification model, principally influenced by
  Leffingwell/Widrig, as a core stage definition:
  problem and stakeholder needs lead to features, use cases, functional and supplementary
  requirements, black-box acceptance tests, journeys, and traceability to observable
  evidence. New and materially revised specs use format version 3 so the checker requires
  that complete product-spec hierarchy; existing version-2 specs retain their earlier
  human-first contract.

### Fixed

- Keep existing version-2 plans with the documented `Implementation Crux` heading
  readable while new plans use `Implementation Approach`.
- Keep existing version-2 specifications and designs with the documented
  `Product Crux` and `Technical Crux` headings readable.
- Accept the documented `Required child documents` wording in Breakdown-plan
  allocations while retaining the legacy `Required child artifacts` field.

## 0.3.2 - 2026-07-19

### Changed

- Lead WIP files, status answers, handoffs, and generated workflow pages with a short,
  scope-qualified engineering snapshot; show document and approval state afterward, and
  never promote assessed or handed-off child slices into parent-feature completion.
- Require new plans to inspect existing and sibling systems, explain the shared-versus-target
  boundary, and classify each delivery item as reuse, extraction, target-owned work, new
  behavior, or deferred cleanup.
- Replace stale WIP narrative on update and keep historical approvals, assessments, hashes,
  and checker details as secondary linked evidence.

### Fixed

- Report TODO/FIXME/XXX and skip/skipif/xfail markers without failing solely because they
  appear in source; review still treats unexplained skips and expected failures as evidence
  gaps.
- Restrict source process-ID detection to canonical uppercase IDs and declared IDs
  normalized into test names, avoiding ordinary values such as `test-client-id` and
  behavioral `test_*` names while still rejecting `test_at_auth_reset_replay` when that
  obligation exists.
- Let repeated `--src` and `--tests-dir` inputs name files or recursive directories, and
  fail visibly for missing or unsupported inputs.
- Use `timezone.utc` so standalone checkers remain usable with Python 3.9.

## 0.3.1 - 2026-07-19

### Removed

- Remove the required Complexity Budget, Ceremony Budget, Direct-To-Code form, special
  complexity approval, PR-count limit, keyword triggers, and code-marker approval.

### Changed

- Rewrite the main instructions, reviews, checker messages, and project-status page in
  ordinary engineering language. New files say `Ready To Implement`, `Extra Checks`,
  `Expected Result`, and `Work Groups`; older field names remain parseable.
- Let new human-first documents choose descriptive sections instead of reproducing the
  legacy template. Existing documents remain readable by the checkers.
- Report TODO/FIXME/XXX entries as warnings, while skipped and expected-failure tests remain
  a failing code check without requiring a separate approval form.
- Make installers report compact summaries by default, move expected dogfooding and
  checker-scope messages to verbose notes, and add `-v`/`--verbose` detail output to both
  source-checkout scripts and the packaged CLI.

## 0.3.0 - 2026-07-19

### Changed

- Make new and materially revised specifications, designs, and plans human-first: a plain
  language crux leads each document, descriptive headings remain visible, and process IDs
  move to structured comments and a final traceability appendix.
- Preserve unmarked legacy artifact parsing while adding narrow versioned structure checks,
  hidden-ID delivery/wave rendering, and external source-ID cleanliness checks.
- Require independent reviews to reject documents whose product, architecture, or
  implementation cannot be understood without decoding Sarathi identifiers.

## 0.2.0 - 2026-07-18

### Changed

- Make direct-to-code readiness the default when accepted parent intent and architecture
  plus a bounded Implementation plan safely authorize the next reviewable increment.
- Replace recursive child-document defaults with inherited-intent delta records, a ceremony
  budget for exceptional decomposition, prototype-driven UI slices, and focused re-review.
- Plan schema migration: existing plans must add the compact `Direct-To-Code Decision`
  before their first 0.2 plan check. Breakdown plans also add an allowed decomposition
  reason and Ceremony Budget. Legacy Lean markers remain recognized but do not bypass this
  decision.

## 0.1.1 - 2026-07-18

### Changed

- Lead installation guidance with a one-command `uvx` path and make implicit user-scoped
  package installs skip the redundant project-local checker copy unless requested.
- Require an available Sarathi update to be reported and explicitly approved before an
  agent installs the exact version, verifies its manifest, and asks for an agent reload.

### Fixed

- Give post-PyPI GitHub Release commands an explicit repository so finalization works in a
  job that intentionally does not check out the source tree.
- Scope duplicate-heading linting to sibling sections so Keep-a-Changelog categories can
  repeat across version sections.

## 0.1.0 - 2026-07-18

### Added

- Distribute Sarathi as the `sarathi-sdlc` Python package with a CLI that installs the
  existing cross-platform skill, prompt, and checker targets from a wheel.
- Give installed skills explicit version metadata and a cached, fail-open PyPI update check
  with an environment-variable opt-out.
- Publish tagged releases through a gated GitHub Actions Trusted Publisher workflow, then
  create a GitHub Release with the verified wheel and source distribution attached.
- Show ordered `Wave N` labels beside scheduled child work in the workflow tree, show each
  slice's PR state directly beneath its document chain, and let the compact parent-approval
  status open a dialog with each approval record, stale hash prefixes, and the exact next
  approval needed. Keep wave detail in the expanded tree row instead of a second page section.
- Add a delivery-progress status summary and feature, slice, wave, and text filters that
  retain enough hierarchy to navigate from product progress to the detailed allocation tree.

- Add Lean, Standard, and High-assurance delivery profiles with context-triggered assurance
  modules while preserving one feedback-driven lifecycle.
- Add a hard simplicity policy: process/product architecture separation, brownfield oracle
  reuse, evidence-before-generalization, deletion-first review, conceptual complexity
  budgets, and a three-PR default for bounded implementation slices.
- Add deterministic instruction budgets and a package-extraction regression example that
  collapses speculative machinery into current contracts, consumer integration, and real
  compatibility evidence.
- Add ordered wave declarations and a workflow-status projection: Breakdown plans assign
  `WORK-*` members to `WAVE-*` sequences, while hash-current wave checkpoints preserve
  completed feedback and parent-document impact evidence.
- Add an iterative feedback-and-learning policy: code-ready slices declare learning and
  feedback targets, code assessment records honest feedback status and ancestor impact, and
  the static process guide shows the inspect/adapt loop.
- Add bounded learning-wave guidance for agent parallelism, distinguishing preferred
  intra-slice work, independent concurrent slices, and exceptional speculative downstream
  work through execution, learning, and integration dependencies.
- Show the current learning target, feedback state, active wave and slices, WIP limit,
  invalidation result, ancestor impact, and stop/replan triggers in workflow-status HTML;
  preserve completed-slice learning evidence in hash-current code assessments.
- Add the top-level changelog and maintainer release/tagging process.
- Add a deterministic workflow-status HTML renderer and `/workflow-status` command that
  visualize real artifact gates, known-unknown decomposition, PR slices, and mapped test
  evidence as the same branching Spec/Design/Plan/Code tree used by the linked static process
  guide.

### Fixed

- Resolve transitive verify/review prompts from the sibling Sarathi bundle in direct stage
  aliases, with project-install regression coverage.
- Install complete executable checker bundles, including shared parser/support modules.
- Require every delivery plan to declare complete ordered learning waves instead of
  allowing an absent wave section to pass structurally.
- Separate four-plus-PR exception approval into `plan.complexity-approved`, allowing draft
  verification before the targeted approval and reserving `plan.approved` for code entry.
- Match complexity approvals to Slice/change Plan artifacts, reject auto-approval, and let
  later valid reapprovals supersede stale or ineligible earlier records.
- Validate an exact structured complexity budget and declared PR count instead of accepting
  any non-empty one-line mention.
- Restore explicit TDD-exception categories, scope, replacement evidence, and qualitative
  safety boundaries while replacing lexical Red/Green matching with labeled contracts.
- Ignore fenced Markdown examples when parsing complexity budgets, learning waves, and TDD
  fields; require exact TDD-exception category values.
- Use one canonical `MILE|WORK|PR-AREA-NAME` grammar in plan verification and workflow
  rendering; reject one-token and extra-token IDs, avoid valid-prefix matches, and display
  malformed allocations as excluded repair warnings.
- Prevent status and process-guide nodes from collapsing below their content height in
  mobile column layouts; add Chromium assertions for clipping, overlap, and horizontal
  overflow at mobile and desktop viewports.

### Changed

- Move wave scheduling to Breakdown plans: they group `WORK-*` children, while an
  Implementation plan contains the PRs for one child. Plan and status checks enforce that
  separation.
- Show feature-owned and product-owned slices separately in workflow status, including
  nested allocation paths and external artifact links where configured.

- Rewrite the routing skill, stage prompts, core process docs, static guide, and workflow
  status copy in plain language while preserving checker fields, approval boundaries,
  independent assessment, TDD, feedback, and safety rules.
- Consolidate shared policy into triggered references and reduce the canonical stage prompt
  surface from roughly 5,000 lines to about 1,000 lines.
- Make simplify passes capable of requiring upstream spec/design/plan revision when an
  accepted artifact is itself overbuilt.
- Distinguish mapped test evidence from assessed or completed code: hash-current passing
  code-assessment entries display `Assessed`, while hash-current `code_slice.approved`
  records display `Completed`.
- Publish installed skill manifests by atomic replacement so agents cannot observe a
  truncated YAML frontmatter block while an installation is running.
- Avoid treating `.sdlc/test-traceability.yaml` path references as malformed
  `TEST-*` IDs during plan/code structural checks.
- Define approval as permission for the next learning step rather than artifact freeze;
  require post-slice revision decisions for affected specs, designs, plans, integration
  work, and process tools before learning-dependent work continues.
- Rework live workflow status around a compact executive summary and progressively
  disclosed allocation tree: the active branch opens by default, inactive branches remain
  collapsed, and green/amber/gray icon states distinguish approval, work in progress, and
  work not started without implying percentage complete.
- Clarify cross-scope test ownership: ancestor product/feature acceptance and integration
  obligations must be allocated to code-ready descendant leaves instead of disappearing
  during decomposition or becoming a final big-bang test phase.
- Define `WORK-*` as a parent Breakdown-plan allocation to an explicit child scope and
  artifact chain; distinguish product-to-feature, feature-to-slice, and justified
  product-to-integration-slice decomposition in prompts, docs, status views, and mechanical
  plan checks.
- Replace the verbose static process guide with concise PR-sized and decomposable-product
  trees that show feature, slice, and product-integration test leaves and their statuses;
  encode artifact type by node background and work scope by explicit level tags, with
  legend swatches that display the full node fill and accent edge.

### Removed

- Remove source-hash snapshot and provenance-table UI from workflow status; hashes remain
  available to deterministic checks without becoming status-page content.
- Remove the workflow-and-learning diagnostics disclosure; delivery status is conveyed by the
  progress summary, workflow tree, approval dialog, and only real plan-check warnings.
- Remove all PR, diff, module, and source-file line-count options, metrics, warnings,
  reports, tests, and planning guidance. Reviewability now uses cohesion, conceptual
  complexity, touch scope, evidence, rollback, and learning boundaries.
- Remove superseded private critical-review snapshots from active documentation.

## Pre-Changelog History

Sarathi existed before this changelog was introduced. Earlier history is
available in Git, including the prompt, skill, checker, installer, brownfield
adoption, SRS authoring, cleanup, simplify, and process-quality gate changes.
