# ADR-010: LLM gateway with provider adapters and hard quota enforcement
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
- Ollama + Gemma on 127.0.0.1 is the default (REQ §3, §5.7, §9; idea.md #6).
- The Claude API is optional and disabled by default. It has daily and monthly hard caps and a graceful message on exhaustion.
- Usage is recorded in `llm_usage(date, provider, requests, tokens)`.
- All fixed commands work without any LLM (NFR-08).
- Claude is a gated cloud integration (C8).

## Options considered
1. **Call Ollama directly from the intent handler.** Cons: no policy point, and adding Claude later spreads conditionals.
2. **Gateway + `LLMProvider` protocol + policy + quota ledger.** Pros: one choke point for policy, quotas, timeouts, profiles and streaming.
3. **A generic LLM framework (LangChain, LiteLLM).** Cons: a large dependency for two providers, and LiteLLM pulls in cloud SDK surface we must not ship before approval.

## Decision
Option 2.

**Providers**:
- The protocol is `LLMProvider.stream_chat(messages, max_tokens, lang, profile)`.
- `OllamaProvider` uses httpx streaming to `FC_OLLAMA_URL`, which must resolve to a loopback address; otherwise startup fails.
- `ClaudeProvider` is **not written** until C8 is approved. When it is added, it is disabled by default.

**Quotas**:
- Check-and-increment happens in one `BEGIN IMMEDIATE` transaction before the call, covering daily requests, monthly requests and monthly tokens.
- Tokens are added after the call, so any overshoot is bounded by `max_tokens`.
- Enabling a cloud provider with a missing or zero cap is a config validation error.
- On exhaustion or provider failure, the user gets a localised local message and no call is made.

**Prompts and profiles**:
- Profiles are `child_safe`, `adult` and `elder`.
- The profile follows the member selected on screen. With no adult selected it is `child_safe` (PRD A-17).
- Prompts, including "answer in <lang>, 1–3 sentences", live in `config/personalities.yaml`.

**Streaming**: a sentence splitter streams the first sentence to the speech queue.

**Arbiter**: LLM calls hold the `llm` lease (ADR-008).

## Consequences
- Claude can be added later as one adapter plus config, behind approval.
- Quota correctness does not depend on in-memory counters, so it survives restarts.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
Superseded in part by **ADR-024** (Gate-P6): the `adult` profile now needs an active admin session or a PIN-confirmed adult selection and reverts to `child_safe` after the interaction or 5 min (PRD A-23 replaces the A-17 rule above); `elder` = child-safe content + slow speech; LLM output is data only (SEC-28a); untrusted context is delimited and capped; a local output filter runs before TTS and display; red-team set per language; ≤ 6 questions per minute and one in flight (SEC-29); quota increases need step-up; `child_safe`/`elder` questions never go to a cloud provider. Ollama hardening (SEC-30, P1-B) is in ADR-018.
