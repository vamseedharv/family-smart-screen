# Human approval gates
The lead records each human approval here. The phase commands check this file before they start.

| Gate | Meaning | Status | Date | Notes |
|---|---|---|---|---|
| Gate 1 | Scope, PRD, architecture approved → build may start | **Approved** | 2026-12-10 | Approved by the human in chat. Approved baseline: PRD v0.5, BACKLOG v0.4, ARCHITECTURE v0.2.1 + ADR-001..026, openapi.yaml 0.2.1 (contract frozen; changes need an ADR), websocket-events.md v0.2.1, OWNERSHIP v0.2.1, THREAT-MODEL v1.2. Open questions Q1–Q29 were **not answered** with this approval: every cloud integration C1–C8 stays disabled, and the build must ask the human for Q2/Q4/Q24/Q25/Q29 before work that depends on them. Pending doc fixes: PRD Q29 wording (five users incl. `fc-decode`), Q19 wording (one-time code replaces A-18), story references for operations moved to P3/P7. |
| Gate 2 | Build verified (QA GO) → UAT may start | **Approved** | 2026-12-13 | Approved by the human in chat for Phase 1 (US-001..US-011). Evidence: docs/qa/QA-REPORT.md (GO; BUG-001..004 verified, none open), docs/security/SECURITY-REVIEW.md (PASS code; C0 H0 M0; product Lows fixed; SEC-112/113 dev tooling open), docs/architecture/reviews/P1-REVIEW.md (approved; M-1 fixed), all 8 quality gates green (lead re-run 2026-12-13). Carried: 11 on-device scenarios + RUNBOOK §4 checks 1–25 (no Pi yet); Ollama SHA in scripts/models.lock PENDING; CI never run on GitHub; nothing committed or pushed. |
| Gate 3 | UAT accepted → release may be prepared | **Approved (Go)** | 2026-12-18 | Go given by the human in chat for Phase 1 (US-001..US-011), PC-accepted. Evidence: docs/uat/UAT-REPORT.md (19/19 passed, 0 defects), docs/uat/SIGNOFF.md (ACCEPTED, PC-accepted; C1 cursor fix BUG-005 met and verified: E2E 68/68, UAT-17 recheck pass), docs/qa/QA-REPORT.md (BUG-001..005 verified, none open). The human acknowledges the carried on-device risk (SIGNOFF C2): 11 Pi-only scenarios and RUNBOOK §4 checks 1–25 to run on the first available Pi (C3); a Critical/High failure there reopens sign-off. Still open: Ollama SHA in scripts/models.lock PENDING; usability backlog US-095 (P3) and notes on US-035/091/094; nothing committed or pushed. |

# Human decisions on open questions
| Date | Question | Decision |
|---|---|---|
| 2026-12-10 | Q25 (H-1) OS release | **Bookworm** (Raspberry Pi OS Bookworm 64-bit), as the requirements specify. |
| 2026-12-10 | Q4 (H-4) schema extensions | **Architect's minimum approved: X3, X5, X6, X8, X9.** X1, X2, X4, X7, X10, X11, X12 declined → interim storage in `settings`/config (A-14). |
| 2026-12-10 | Q29 (H-SEC-11) device users | **Five service users approved**: `fc`, `fc-voice`, `fc-kiosk`, `fc-decode`, `ollama`; no service runs as the Pi OS first user. |
| 2026-12-10 | Q24 (H-SEC-9) SSH | **SSH disabled** on the device. |
| 2026-12-10 | Dev toolchain | Install Node.js LTS and uv on the dev PC via winget. |
