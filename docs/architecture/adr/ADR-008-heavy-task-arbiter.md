# ADR-008: Single heavy-model-task arbiter across processes
Date: 2026-12-09 · Status: Proposed (pending Gate 1) · Deciders: solution-architect

## Context
REQ §8 requires that only one heavy model task runs at a time, that models are lazy-loaded, and that swap is configured on 4 GB devices. The heavy tasks span three processes:
- STT runs in voice.service.
- LLM inference runs in Ollama, called by the backend.
- Face detection and image batches run in the backend.

Reminders must never be delayed (NFR-02).

## Options considered
1. **OS file lock** (`fcntl`/`msvcrt`). Pros: no server. Cons: platform differences, no priorities, stale locks after crashes.
2. **A backend-owned arbiter with leases over the existing IPC.** Pros: priorities, pre-emption, TTL, observability, same code on Windows. Cons: voice depends on the backend (it already does).
3. **No lock; rely on the OS scheduler.** Rejected: violates REQ §8 and risks running out of memory on 4 GB.

## Decision
Option 2.
- **Leases**: `HeavyTaskArbiter` grants one lease at a time, with priority `stt > llm > image`.
- **Pre-emption**: an `stt` request cancels an in-flight LLM stream. Image batches check for cancellation between items.
- **TTLs**: stt 30 s, llm 60 s, image 10 s per item. A lease is also revoked when its holder's IPC connection drops.
- **Outside the lock**: the wake word, Piper TTS, the DB and the scheduler.
- **Ollama settings**: `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, and `OLLAMA_KEEP_ALIVE` set by RAM profile.
- **Whisper** unloads after an idle period on 4 GB devices.

## Consequences
- Memory and CPU use on the Pi are predictable, and interactive speech wins over background work.
- A cancelled answer is lost when the user starts a new question, which is acceptable UX.
