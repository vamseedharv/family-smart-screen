# ADR-023: Reminder safety rules for no-PIN callers and the intent privilege ceiling
Date: 2026-12-10 · Status: Proposed (pending Gate 1; reminder rules **accepted by product-owner** as PRD v0.4 A-22 = H-SEC-3) · Deciders: solution-architect, security-reviewer, product-owner
Threat model: DF-10, DF-21, AC-05, AC-06, AC-20 · Controls: SEC-07 (P1-B rule in the contract and mode API; Gate-P5 intent tests), SEC-08 (Gate-P3 a, b, d, e, f; Gate-P5 c, voice), SEC-19 (per-caller DTOs)

## Context
PRD A-09 lets anyone at the kiosk act without a PIN, and REQ §7 includes voice commands such as "cancel reminder". Elder medication reminders are a **safety** asset (A1). The threat model found:
- A kid at the kiosk could create a `critical` 3 AM reminder that overrides DND every night (AC-06); the T4 `POST /reminders` accepted the full `ReminderCreate` schema from `kioskClient` (DF-21).
- A kid or the TV could cancel, delete or "Done" Amma's medication reminder by voice, touch or button (AC-05, AC-20).
- Nothing stopped a voice or typed intent (or LLM output) from reaching admin-level effects.

## Options considered
1. **Require the PIN for every reminder action.** Safe, but breaks the elder's one-button Snooze/Done and the no-PIN kiosk flows the PRD wants.
2. **Rules by caller type and reminder ownership, enforced in the service layer, with separate DTOs per caller.**
3. **Rely on UI hiding.** Not a control; the API stays open.

## Decision
Option 2.

**Intent privilege ceiling (SEC-07).** Voice intents, typed intents and LLM output can perform **kiosk-level actions only**. No intent may change settings, the PIN, quotas, integrations, content-safety flags, playlist approval, unrestricted search, photo approval, or delete members. The rule is enforced in the **service layer** (each service method takes a `Caller` value: `kiosk`, `voice`, `admin`, `system`, and checks it), not only in the intent router's config. LLM output is never parsed into intents (ADR-024).

**Reminder rules (SEC-08) — accepted by product-owner as PRD A-22 (H-SEC-3)**
| Rule | What | Phase |
|---|---|---|
| a | Reminders created from the kiosk or by voice have priority **at most `high`**. `critical` needs `adminSession` (`POST /api/v1/admin/reminders`). | Gate-P3 |
| b | Kiosk- or voice-created reminders cannot sound during Night/DND (`night_mode_enabled` is forced false) unless an admin enables it. | Gate-P3 |
| c | **Cancel or delete** of an admin-created or `critical` reminder by voice or kiosk is refused (409 `reminder.protected`); without the PIN it can only be snoozed, done or dismissed. Kiosk/voice-created non-critical reminders can be cancelled by voice. | Gate-P5 |
| d | Touch "Done" on a `critical` reminder needs a confirm step (`AckRequest.confirm=true`, else 409 `reminder.confirm_required`). The physical long-press stays a one-step Done (A-15). | Gate-P3 |
| e | At most 20 active kiosk- or voice-created reminders (409 `reminder.kiosk_limit_reached`). | Gate-P3 |
| f | Every acknowledgement (audit log) is logged at INFO with reminder id, action and source (touch/voice/button/admin), **never** the title text. | Gate-P3 |
| g | **Contract:** `KioskReminderCreate` (no `critical`, no `night_mode_enabled`, no `status`, `created_by`, snooze fields or paths) for `POST /reminders`, and `AdminReminderCreate` (full REQ §6 settable fields) for `POST /admin/reminders`. `created_by` is always set by the server. | P1-B (contract, done in openapi 0.2.0) |

The product-owner accepted all rules (A-22). If one is ever relaxed, that stays cheap: rules a, b, c, d and e are each a single service-layer check plus one 409 code, so each can be switched off by a config flag (`reminders.safety.<rule>`, not admin-editable) without a contract change. Rule g (DTO split) stays regardless, because it is the mass-assignment fix (SEC-19).

**Voice and TV audio.** Beyond rules c and SEC-07, wake word suppression during device media playback (SEC-35d, ADR-002) cuts the most likely accidental path (AC-20).

## Consequences
- An elder's medication reminder can only be removed or downgraded by an adult with the PIN.
- The kiosk "new reminder" flow loses the `critical` option; the UI shows "Ask an adult to make this critical".
- Every service method that mutates state now carries a `Caller`. Tests assert the ceiling for every intent (Gate-P5).

## Verification
Contract test: `POST /reminders` with `priority: critical` or `night_mode_enabled` → 422. Gate-P3: rules a, b, d, e, f tests. Gate-P5: voice cancel of an admin/critical reminder → refused with a spoken explanation; intent ceiling tests for every intent in `config/intents.yaml`.
