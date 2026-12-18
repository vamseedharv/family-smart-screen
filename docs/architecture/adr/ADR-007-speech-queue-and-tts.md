# ADR-007: Speech queue with priority classes, pre-emption, DND filter and TTS cache
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
- FR-069: announcements never overlap, and critical reminders can interrupt.
- FR-084: DND suppresses non-critical sounds.
- NFR-04: cache TTS for repeat phrases.
- PRD NFR-17: a critical reminder interrupts within ≤ 1 s.
- PRD NFR-02: TTS starts ≤ 3 s after a reminder is due.
- FR-096: "Stop" interrupts speech.
- REQ §3 fixes Piper, with a pluggable cloud TTS (gated).

## Options considered
1. **Fire-and-forget playback per caller.** Utterances overlap; rejected.
2. **Single queue, single consumer, priority classes, explicit pre-emption rules.** Simple and testable.
3. **Audio mixer with ducking between streams.** Overkill; voices would still overlap.

## Decision
Option 2, in the backend.

**Priority classes**: P0 critical reminder > P1 reminder > P2 interactive reply > P3 ambient. FIFO within a class.

**Pre-emption and Stop**:
- Only P0 interrupts playback. An interrupted P1 is re-queued; interrupted P2/P3 items are dropped.
- P2 items expire after 15 s in the queue.
- "Stop" stops the current utterance and clears queued P2/P3. It does not acknowledge reminders.

**DND/Night filter**, applied at enqueue: only P0, and P1 with `night_mode_enabled=1`, are spoken.

**Synthesis and cache**:
- Synthesis goes through a `TtsEngine` interface: the Piper adapter now, and a cloud adapter only if C7 is approved. It runs in a worker thread.
- Cache key = SHA-256(engine, voice, speed, normalised text). Cached WAV files live in the data dir, LRU with a size cap.
- Reminder audio is pre-rendered before it is due.

**Playback** goes through the `AudioOutput` port (ADR-012), so tests use a fake sink and a fake clock. Recorded voice messages play through the same queue.

## Consequences
- Overlaps are impossible by construction, and the latency budget is met from the cache.
- Synthesised speech (not mic audio) is cached on disk. Question H-9/PO-6 confirms this is acceptable under "no audio retention". A reminder's entries are purged when the reminder is deleted.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
**TTS cache and voice messages (SEC-36, Gate-P3) — H-SEC-5 (= H-9/PO-6) pending human decision; designed for the recommended "yes".**
- Cache **only** template and reminder phrases; **never** LLM answers or transcripts.
- Files 0600 under the data dir (`UMask=0077`, ADR-018); LRU cap 200 MB; entries purged when the reminder or member is deleted; excluded from backups (regenerable, ADR-026).
- Recorded voice messages: only by an explicit adult action, ≤ 60 s and ≤ 2 MB, 0600, deleted with the reminder.
- Alternative kept viable (if the human says no): `tts.cache.enabled=false` keeps synthesis in memory only. Reminder audio is then rendered at the T-120 s pre-render job into memory (not disk) and held until the alert ends. NFR-02 (TTS ≤ 3 s) still holds for reminders; interactive phrases lose the cache speed-up (about 0.3–1 s more on a Pi 5).
- Reminder text in logs: never at INFO or above (SEC-22).
