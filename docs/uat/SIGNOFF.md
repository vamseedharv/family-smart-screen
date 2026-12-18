# Business Sign-off: Family Companion, Phase 1 (US-001 to US-011)
Owner: product-owner · Date: 2026-12-13 · Build: branch `feat/phase-1-scaffold` (uncommitted working tree, as tested)
Measured against: PRD v0.7 (section 8.2 Phase 1 exit criteria), BACKLOG v0.7 (US-001 to US-011), UAT-PLAN v0.1 with the PO answers (UAT-PLAN section 10)

## Decision: **ACCEPTED (PC-accepted), conditional**
Phase 1 is accepted as a business increment **on the Windows PC with mocked hardware**, on two conditions:

1. **Fix-now item U-4 is fixed and re-verified before release** (see section 3). If U-4 is not fixed, the decision is REJECTED for release, because a P1 acceptance criterion would be knowingly unmet.
2. **The human acknowledges the carried on-device risk at Gate 3** (see section 4). "PC-accepted" is not acceptance on the Raspberry Pi. It becomes full Phase 1 acceptance only when the on-device checks pass.

## 1. Evidence reviewed
| Source | Result |
|---|---|
| `docs/qa/QA-REPORT.md` (2026-12-13) + `docs/qa/TRACEABILITY.md` | GO for Gate 2. Every off-device P1 criterion has a passing automated test, with 0 open Critical or High bugs. BUG-001 to BUG-004 are verified. QA has since confirmed **T-005-F07** (reminder-alert priority) and **T-006-F03** (alert exempt from the timeout), which was the condition of PO answer 7. |
| `docs/security/SECURITY-REVIEW.md` v1.0 (2026-12-11) | PASS (code review), not blocking. Findings: C:0 H:0 M:0 L:13, plus 6 informational notes. Section 5 accepts the maintenance boot (no SSH) with conditions owned by devops-engineer. On-device verification is still pending. |
| `docs/uat/UAT-REPORT.md` (2026-12-13) + `docs/uat/evidence/` | GO (PC-accepted). 19 of 19 scenarios passed: 11 PASS and 8 PASS WITH ISSUES. 0 defects were logged; 9 usability issues were found (4 Minor, 5 Suggestion). UAT-06 passed 9 of 9 re-runs in a quiet environment; N-1 is closed as interference from other clients on the shared backend. |

## 2. PRD section 8.2 exit criteria
| Exit criterion | Verdict | Basis |
|---|---|---|
| Backend starts, health responds; REQ §6 tables plus X3, X5, X6, X8, X9 after migration; migration idempotent | Met on the PC | QA-REPORT and TRACEABILITY (US-001, US-002). Not visible to users, so accepted on QA evidence. The Pi start is in section 4. |
| Kiosk shows the Photo Frame placeholder, switches mode within 1 s on `mode.changed`, reconnects after a backend restart | Met in the browser | UAT-01, 02, 08, 09, 18. The Chromium kiosk mode on the Pi is in section 4. |
| Inactivity auto-return, configurable (default 30 min) | Met | UAT-05, 06, 07, plus QA's real-time 1-minute smoke run (A-16). |
| systemd units install with `install.sh`, killed service restarts, `kiosk.sh` flags | **Not yet shown** | On-device only. Carried (section 4). |
| Hardware mocks selectable; no outbound internet calls | Met on the PC | UAT-10, 11, 13, 19; QA offline suite. A zero-egress tcpdump on the Pi is carried. |
| Ollama bound to 127.0.0.1 if installed; not required | Partly met | "Not required" is shown by UAT-19 and the QA `@offline` suite. UAT could not stop Ollama itself (UAT N-4). The 127.0.0.1 bind is on-device and carried. |

Other P1 outcomes accepted on automated evidence: the reminder-alert behaviours (US-005, US-006), with end-to-end UAT moved to P3 (US-023, US-024, US-029). Night-window targets move to P4. The 404 on API docs under `FC_ENV=prod` (UAT N-3) is accepted on QA evidence (US-001).

## 3. Usability triage (UAT-REPORT section 4)
| ID | Finding | Decision | Reason / where tracked |
|---|---|---|---|
| **U-4** | The mouse cursor shows (arrow) over the Mode, Home and Settings buttons | **Defect (Low) against US-003, fix now** | US-003 "Default screen is Photo Frame" requires no cursor to be visible, and that applies over the controls too. Most kiosks are touch-only, but a USB mouse is a supported way to use the screen. The fix is small. Owner: frontend-engineer. Done when no cursor is visible anywhere on any of the 8 mode screens, the Starting screen or the locked Admin screen, at both binding viewports, with a mouse moving over every control. QA adds this to the automated US-003 check, and uat-specialist re-runs the UAT-17 step. |
| U-1 | Rapid Mode taps are dropped while the previous change is still pending. The end mode is unpredictable, though screen and backend still agree | Backlog: **US-095 (P3, Should)** | No P1 criterion requires queued taps. The behaviour matters when the physical MODE button arrives in P3 (US-029), so it is fixed together with it. |
| U-5 | Mode changes are not announced to screen readers (no `aria-live`) | Backlog: **US-095 (P3, Should)** | Not a P1 criterion. No P1 screen has content beyond the name and time. It is planned before reminders make announcements matter. |
| U-7 | (a) Dev-only console warning that the WebSocket closed before connecting. (b) A contrived partial failure shows the error text over the mode name | (a) **No action**. (b) Backlog: **US-095 (P3)** | (a) It comes from the development double-mount and does not occur in the production build. (b) It is only reachable when REST fails while the socket stays up. |
| U-8 | No on-screen hint for the 3-second hold on Settings | **By design; note on US-094 (P3)** | A-21 keeps the admin entry hidden so a child cannot find it. The adult learns it from the setup instructions, which P3 must provide. |
| U-10 | A keyboard hold (Enter or Space for 3 s) works, but there is no hint | **Closed; same note as U-8** | PO answer 5: no keyboard route is required in P1. It works anyway, and UAT confirmed it. |
| U-2 | Night has no Home button; Mode leads to Photo Frame | Backlog: **note on US-035 (P4)** | Night is a base mode by design. The way out of the real Night screen is decided when that screen ships. |
| U-3 | The clock is 86 px at 1080p, below the 96 px elder target | **Already covered by US-091 (P11)** | PO answer 6: the elder sizes are advisory until P11. The non-elder rules (contrast at least 4.5:1, touch targets at least 48 px) are met: contrast measured 9.8 to 17.2:1, controls 80 px tall. |
| U-9 | The label "Mode" may not be clear to an elder | Backlog: **note on US-091 (P11)** | The label matches the physical MODE button (REQ §2). The elder-mode wording review revisits it. |

**Fix-now:** U-4 only. **Backlogged:** U-1, U-5 and U-7b as US-095 (P3); U-8/U-10 on US-094 (P3); U-2 on US-035 (P4); U-3 and U-9 on US-091 (P11). **No action:** U-7a.

## 4. Carried risk: needs the human's acknowledgement at Gate 3
These items have **not been run**, because no Raspberry Pi was available. They are the open part of US-007, US-008 and US-011 (and parts of US-009 and US-010) and are listed in `docs/qa/ONDEVICE-P1.md` and `docs/release/RUNBOOK.md` section 4, checks 1 to 25:
- install.sh on a clean Bookworm 64-bit image and its re-run; secret files `backend.env` (root:fc 0640) and `voice.env` (root:fc-voice 0640) per ADR-018 and SEC-101; five service users; unit hardening (exposure of 4.5 or less)
- kill-restart within 15 s, watchdog restart, boot to Photo Frame within 60 s on a Pi 5 (90 s on a Pi 4)
- the Chromium kiosk: flags, policy, USB-keyboard escape test, no blanking over 60 minutes, Chromium running as `fc-kiosk`
- nftables, SSH masked, nothing listening on port 22, LAN/IPv6 port scan, tcpdump showing zero egress, Ollama on 127.0.0.1 only
- the maintenance boot with SSH kept masked (check 25), and the SECURITY-REVIEW section 5 conditions
- GPIO failure and absent optional sensors on real hardware

If any of these fails on the device, a Critical or High failure reopens this sign-off.

## 5. Conditions summary
| # | Condition | Owner | Due |
|---|---|---|---|
| C1 | Fix U-4 (cursor) and get QA plus UAT re-verification | frontend-engineer, qa-engineer, uat-specialist | Before release |
| C2 | Human acknowledges section 4 at Gate 3 | Human (via lead) | Gate 3 |
| C3 | Run ONDEVICE-P1 / RUNBOOK checks 1 to 25 on a Pi and record the results in `docs/qa/` | qa-engineer, devops-engineer | First Pi available, and before P2 ships to the device |
| C4 | The 13 Low security findings and the section 5 maintenance-boot conditions are tracked by their owners | per SECURITY-REVIEW section 6 | Next iteration |

---
### Changelog
- 2026-12-13 - initial Phase 1 sign-off: ACCEPTED (PC-accepted), conditional on C1 and C2 (product-owner, PO-SIGNOFF).
