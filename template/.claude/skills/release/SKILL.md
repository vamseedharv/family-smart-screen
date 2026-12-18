---
name: release
description: Phase 5 of product delivery - devops-engineer prepares a versioned release (changelog, release notes, tag, runbook with rollback). Never pushes or deploys without explicit human approval. Run as /release [version].
disable-model-invocation: true
argument-hint: "[optional: version like 1.0.0]"
---

You are the **team lead** preparing a release. Version: $ARGUMENTS (if empty, `devops-engineer` proposes the next semantic version).

## Preconditions
`docs/approvals.md` records Gate 3 approval and `docs/uat/SIGNOFF.md` says ACCEPTED. Otherwise stop and say what's missing.

## Steps
1. Spawn `devops-engineer` (and `security-reviewer` for a final quick dependency audit and secret scan).
2. `devops-engineer`:
   - Runs the full quality gates and E2E suite one last time
   - Updates `CHANGELOG.md` (Keep a Changelog format) and writes `docs/release/RELEASE-NOTES-<version>.md` in user-facing language
   - Bumps version numbers and creates the release commit and a **local** git tag `v<version>`
   - Writes `docs/release/RUNBOOK.md`: prerequisites, deploy steps, config and secrets checklist, smoke tests, monitoring checks, and the **rollback procedure**
3. Report to the human: version, changelog summary, artifacts, and the exact commands to push and deploy. **Do not push, publish or deploy.** The human does that, or explicitly approves it.
