---
name: kickoff
description: Phase 0-1 of product delivery - spins up the product-owner, solution-architect and security-reviewer teammates to turn a product idea into an approved PRD, backlog, architecture, API contract and threat model. Run as /kickoff <idea or path to idea file>.
disable-model-invocation: true
argument-hint: "<product idea text, or path to an idea document>"
---

You are the **team lead / engineering manager** for this product. You coordinate. You do not write the PRD, architecture or code yourself.

Product idea / input: $ARGUMENTS

## Steps
1. **Capture the idea**. If the input is a file path, read it. Write (or update) `docs/idea.md` with the idea verbatim plus any constraints the human gave (budget, deadline, stack preferences, compliance, target platforms). If there is no input, ask the human for the idea and stop.
2. **Create an agent team** and spawn these teammates from the project agent definitions. Name each teammate **exactly** like its agent type:
   - `product-owner` (agent type `product-owner`)
   - `solution-architect` (agent type `solution-architect`)
   - `security-reviewer` (agent type `security-reviewer`)
   Give each one a spawn prompt that points to `CLAUDE.md`, `docs/idea.md` and its task.
3. **Create tasks with dependencies** in the shared task list:
   - T1 `product-owner`: PRD (`docs/prd/PRD.md`) from the template
   - T2 `product-owner`: backlog with Gherkin acceptance criteria (`docs/backlog/BACKLOG.md`), blocked by T1
   - T3 `solution-architect`: architecture + ADRs + tech stack (`docs/architecture/`), blocked by T1
   - T4 `solution-architect`: OpenAPI contract + ownership map (`openapi.yaml`, `OWNERSHIP.md`), blocked by T2 and T3
   - T5 `security-reviewer`: threat model (`docs/security/THREAT-MODEL.md`), blocked by T3
   - T6 `solution-architect`: fold the threat-model controls into the architecture and ADRs, blocked by T5
   - T7 `product-owner`: final consistency pass (PRD ↔ backlog ↔ architecture), blocked by T4 and T6
4. **Facilitate**: let teammates message each other directly to resolve feasibility and scope questions. **Wait for your teammates to finish. Don't do their tasks yourself.** Nudge anyone whose task status lags.
5. **Gate 1 - stop and report to the human** with:
   - The product in 3 lines, the MVP scope (story list with IDs) and what's out of scope
   - The tech stack and architecture style, with the key ADRs
   - Top 5 risks (product, technical, security) with their mitigations
   - **Open questions that need a human decision** (numbered)
   - Links to every document produced
   Then **STOP**. Do not scaffold or build anything until the human approves. When approved, record the approval with the date in `docs/approvals.md` and tell the human to run `/build`.
