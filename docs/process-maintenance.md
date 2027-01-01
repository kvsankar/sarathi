# Process Maintenance

Sarathi should stay usable under real delivery pressure. Additions to the process
must improve judgment without turning every prompt into a checklist wall.

## Prompt Budget

- Keep command prompts focused on their action, gates, and stop conditions.
- Keep Sarathi's identity anchored in [enduring-model.md](enduring-model.md). Treat status
  formats, identifier placement, compatibility rules, and checker fixes as supporting
  guidance rather than the top-level process story.
- Put repeated policy in its owning shared document. The routing map in
  [progressive-disclosure.md](progressive-disclosure.md) lists those owners. Reference the
  owning document from prompts instead of copying its rules.
- Prefer one crisp command instruction plus one shared reference over copying a concern into
  every create, verify, review, and assess prompt.
- Keep `SKILL.md` as the short instruction file that is always loaded. It should select the project entry
  mode and command, then load the selected command prompt and triggered shared docs on demand.
- Enforce repository prompt budgets in tests. A budget increase requires an explicit
  rationale and removal or consolidation elsewhere; do not make the threshold advisory.
- Keep the routing skill and repository agent instructions below their tested budgets.
- Prefer short core instructions plus only the extra checks required by
  [assurance-profiles.md](assurance-profiles.md) over universal concern lists.
- Apply [simplicity-first.md](simplicity-first.md): process requirements stay outside
  product architecture, and new generic machinery requires a concrete need.

## Test Executable Contracts, Not Policy Prose

Automate only behavior a program or host can observe. Appropriate tests cover checkers,
parsers, renderers, installers, bundle contents, schemas/frontmatter, file and link
integrity, and instruction sizes that consume runtime context.

Do not add substring or exact-wording assertions merely to preserve a policy decision,
example, heading, recommendation, or prompt sentence. Such tests neither prove that the
guidance is correct nor that an agent follows it. Protect prose policy through focused
review. When wording is also a machine-consumed field or grammar, test the parser or
generated behavior instead of the surrounding prose.

## Plain Language

- Write for a capable software practitioner who has not learned Sarathi's vocabulary.
- Use ordinary language for discussion, questions, maintenance updates, and brief progress
  reports. Keep internal IDs, hashes, record names, verdicts, and workflow terms out of chat
  unless the user asks or the detail changes what can happen next.
- Follow [result-reporting.md](result-reporting.md) for completed stage-command results and
  saved review or assessment reports.
- Prefer `document`, `check`, `review`, `parent`, `child`, `existing system`, and
  `pass/fail result` over `artifact`, `mechanical verification`, `qualitative judgment`,
  `ancestor`, `descendant`, `brownfield`, and `oracle` in explanatory prose.
- Keep exact machine-readable field names and values when checkers depend on them. Explain
  an unfamiliar field in ordinary words where it first appears.
- Use one term for one idea. Do not create a synonym merely to sound formal.
- Never soften `must`, `block`, `stop`, approval boundaries, evidence limits, or safety
  rules while simplifying the wording.

## Command Skill Exposure

- Keep `sarathi` as the only delivery skill eligible for implicit invocation. The independent
  skill `work-sessions` may also start by itself, because saved work must be found before the
  user names a skill. The independent skill `agent-mail` may start when a session exchanges
  messages with another one, and `deep-research` for a request that asks for in-depth research.
  None of them starts Sarathi's delivery process.
- Limit implicit `sarathi` selection to Sarathi or managed delivery-workflow intent; an
  ordinary code-generation request is not enough.
- Name standalone command skills `sarathi-<stage>-<action>` and require explicit invocation
  through agent metadata. Never install generic skill names such as `code-create`.
- Compose commands internally by loading canonical `prompts/*.prompt.md` instructions. Do not
  invoke another public explicit-only command skill unless the user named it.
- Keep generated command skill instructions agent-neutral. Host-specific installation and
  reload guidance belongs in installer output or user documentation, not inside the skill.
- Preserve internal prompt filenames and command values such as `code-create`; the
  prefix distinguishes public skills without migrating process records.

## Adding A Risk Check

Before adding a new concern, decide:

- Which scope owns it first: product/system, feature/component, or slice/change.
- Which document or code owns each decision: spec, design/ADR, plan, code/tests,
  deployment, or docs.
- Which checks are repeatable program checks and which require independent judgment.
- Which evidence is an agent-authored claim, and which evidence comes from an independent
  command, real system, file hash, or observed output.
- Whether the concern needs explicit approval, an approval record, or just a review
  finding.

## Sub-Agent Independence

- Verification prompts run deterministic checkers directly in the active context. A fresh
  context adds no independence to repeatable command execution.
- Review prompts require a fresh reviewer sub-agent when the host exposes sub-agent
  capability. Assessments and create-stage assessment loops run their check pass inline and
  their judgment pass in a fresh reviewer context.
- If a host lacks sub-agent capability, prompts may allow a same-agent review only with
  explicit disclosure that the judgment was not independent.
- Keep the canonical details in [review-verification-checklist.md](review-verification-checklist.md)
  and reference that shared rule instead of copying long sub-agent policy into every prompt.

Deterministic verification reports pass, fail, and evidence limits. Non-blocking scans that
need interpretation, such as TODO or skipped-test candidates, are private reviewer input;
they are not a public warning category. A reviewer reports only candidates that become
actionable findings.

## Language About Results

Use precise language:

- "Automatic checks passed" means shape, references, hashes, and declared evidence are
  internally consistent.
- "Claim" means an agent/project-authored file or field such as
  `.sdlc/wip.md`, `.sdlc/process-decisions.yaml`, `.sdlc/test-traceability.yaml`,
  `.sdlc/approvals.yaml`, or `real_boundary: true`.
- "Verified" should be reserved for a result backed by a command, observed output, real
  dependency, generated file, matching approval record, or independent review.

Do not let a green checker result imply correct meaning, human consent, or a test against
the real dependency unless the result actually proves that.

## Change And Release Records

- Update top-level `CHANGELOG.md` for user-visible prompt, skill, checker, installer, and
  documentation changes.
- Use [release-process.md](release-process.md) when preparing a version bump, release
  commit, or Git tag.
- Keep release notes focused on behavior, compatibility, install impact, checker policy,
  and maintainer workflow. Avoid burying important process changes in generic refactor
  wording.
- Do not tag a release until `package.json`, `package-lock.json`,
  `skills/sarathi/manifest.json`, `CHANGELOG.md`, the packed npm archive, bundled skill docs,
  and installer dry runs are
  consistent.
