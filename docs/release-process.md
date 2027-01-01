# Release Process

Sarathi releases publish one coherent npm package containing the CLI, prompts, skill,
compiled checkers, status renderer, installers, and documentation. The tag is also the version
from which `gh skill install` takes the independent skills `work-sessions`, `agent-mail`, and
`deep-research`, which are not in the npm package.

## Versioning

- Use `vMAJOR.MINOR.PATCH` Git tags, for example `v0.10.0`.
- Keep the version aligned in `package.json`, `package-lock.json`,
  `skills/sarathi/manifest.json`, and `CHANGELOG.md`.
- `VERSION` in `skills/work-sessions/scripts/work.py` is the version of that program. Raise it
  when the program changes; projects compare it with the oldest version that they accept.
- Before `1.0.0`, use patch releases for compatible fixes and minor releases for meaningful
  new behavior or incompatible tuning changes. Publish `1.0.0` only after an explicit
  stability decision. After `1.0.0`, incompatible command, document, checker, or install
  contracts require a major release.

## Changelog

- Record every user-visible prompt, skill, checker, installer, CLI, or documentation change.
- Keep unreleased work under `## Unreleased`.
- Before tagging, move release entries under `## X.Y.Z - YYYY-MM-DD` and leave a new empty
  `## Unreleased` section above it.

## Preparation

1. Confirm the working tree is clean.

   ```sh
   git status --short --branch
   ```

2. Set the version without creating a tag, then update the skill manifest and changelog.

   ```sh
   npm version X.Y.Z --no-git-tag-version
   ```

3. Run the complete local gate.

   ```sh
   npm ci
   npm run check
   python3 tests-python/test_work_sessions.py
   python3 tests-python/test_agent_mail.py
   ```

4. Build and inspect the exact package.

   ```sh
   npm pack --dry-run --json
   mkdir -p artifacts
   npm pack --json --pack-destination artifacts
   ```

   The archive must contain no Python runtime, TypeScript loader, build-only source, local
   review files, or production dependency.

5. Run source installer dry runs on available platforms.

   ```powershell
   .\scripts\install.ps1 -DryRun
   ```

   ```sh
   bash scripts/install.sh --dry-run
   ```

6. Verify metadata with the intended tag.

   ```sh
   npm run verify:release -- vX.Y.Z
   ```

7. Commit the release preparation and merge it through a reviewed PR.

8. After explicit authorization, create and push the annotated tag from the merged `master`
   commit.

   ```sh
   git tag -a vX.Y.Z -m "sarathi vX.Y.Z"
   git push origin vX.Y.Z
   ```

The tag workflow reruns the Node and browser checks, builds the `.tgz`, publishes it through
the protected `npm` environment and npm Trusted Publishing with provenance, then creates the
GitHub Release and attaches the package. Keep the npm trusted publisher bound to
`kvsankar/sarathi`, `release.yml`, and the `npm` environment. Do not configure an npm token;
the workflow authenticates through OIDC.

## Verification

Confirm the version on npm and GitHub, then install the exact approved version:

```sh
npx --yes sarathi-sdlc@X.Y.Z install --dry-run
npx --yes sarathi-sdlc@X.Y.Z install
```

Avoid rewriting a published tag or package version. Correct a bad release with a new patch
version.
