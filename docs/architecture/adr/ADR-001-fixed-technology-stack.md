# ADR-001: Fixed technology stack (REQ §3) and version baseline
Date: 2026-12-09 · Status: Proposed (pending Gate 1) · Deciders: solution-architect (+ human, via REQ)

## Context
REQ §3 fixes the stack: Raspberry Pi OS Bookworm 64-bit + Chromium kiosk; Python 3.11+, FastAPI, APScheduler, SQLite; React + Vite + Tailwind + Framer Motion; WebSocket; openWakeWord; faster-whisper (int8, CPU); Ollama + Gemma (gemma3:1b default, gemma3:4b on 4 GB+) bound to 127.0.0.1; optional Claude API; Piper TTS with a pluggable cloud TTS adapter; YouTube IFrame, Spotify, mpv; Pillow and OpenCV; systemd + journald. The human asked for REQ to be implemented exactly (`docs/idea.md`). This ADR records the stack and the version facts checked on 2026-12-09, so nobody re-decides it.

## Options considered
1. **Adopt REQ §3 as is; choose only the version lines and the sub-variants REQ leaves open.** Pros: fidelity. Cons: inherits some ageing choices (see Consequences).
2. **Re-evaluate the stack.** Rejected: outside the mandate.

## Decision
Adopt REQ §3. Version lines (exact pins come from `uv.lock` / `package-lock.json` at scaffold):
- **Python 3.11** as the floor (the Bookworm system Python); CI on 3.11 and 3.13. FastAPI 0.16x, Pydantic v2, uvicorn[standard].
- **APScheduler 3.11.x**: 4.0 is still a pre-release with breaking changes (ADR-004).
- **openWakeWord with the ONNX Runtime inference path on every platform.** The tflite runtime is fragile on recent Python and has no Windows wheels; ONNX gives one code path for Windows dev and the Pi.
- **faster-whisper 1.2.x** (CTranslate2 4.x, aarch64 wheels available), int8, model size set by config.
- **Ollama** latest stable; `gemma3:1b` default, `gemma3:4b` on 8 GB.
- **Piper** = `piper-tts` from OHF-Voice/piper1-gpl (the original rhasspy/piper was archived in Oct 2025). License **GPL-3.0**.
- **React 19, Vite 8, Tailwind CSS 4 (`@tailwindcss/vite`), Motion.** Framer Motion was renamed Motion; it is the same library, imported from `motion/react`. Node.js 24 LTS (or 26 LTS) for building only.
- Pillow and `opencv-python-headless` (YuNet face detection).

## Consequences
- Bookworm is now the previous Pi OS release. Trixie (Python 3.13) has been current since Oct 2025, and Bookworm gets critical updates only. We stay on Bookworm per REQ but keep the code 3.11–3.13 compatible so a move is cheap (human question H-1).
- Python 3.11 reaches end of life in Oct 2027; revisit with H-1.
- Piper is GPL-3.0. That is no issue for private household use and matters only if the software is distributed. Piper sits behind a `TtsEngine` interface (ADR-007).
- "Hey Family" has no pre-trained openWakeWord model; a custom model must be trained (spike in P5, risk R-A2).
- Revisit if a REQ §13 spike shows a component cannot meet its NFR on the target Pi.
