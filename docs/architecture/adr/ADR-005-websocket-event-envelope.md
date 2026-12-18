# ADR-005: WebSocket event envelope, topics and snapshot-on-connect; commands via REST
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
REQ §3 fixes "WebSocket backend → frontend events". US-004 requires:
- event delivery ≤ 200 ms on the device;
- a state snapshot as the first message after every connect;
- reconnect within 5 s of the backend becoming healthy, without a page reload;
- fan-out to multiple clients;
- malformed client frames ignored safely.

The kiosk must never show stale state (for example, a reminder already acknowledged with the physical button). The voice IPC (ADR-002) also needs a message format.

## Options considered
1. **Bidirectional WS RPC for everything.** Pros: one channel. Cons: auth, validation and contract testing are split from REST, and it is harder to document.
2. **Server → client events over WS; commands over REST; snapshot on connect.** Pros: commands are validated, authorised and contract-tested in one place (OpenAPI); WS stays simple; reconnect is trivially correct. Cons: two mechanisms.
3. **Durable replay** (per-client buffers / acks). Pros: no missed events. Cons: server state per client, which is unnecessary when the UI is a projection of server state.

## Decision
Option 2.

**Envelope**: `{v, type, id (ULID), seq, boot_id, ts, correlation_id, payload}`, used on both `/ws` and `/internal/voice`. Type names are `<topic>.<event>` (catalogue in ARCHITECTURE §6.2).

**Connection lifecycle**:
- The first message on every connection is `state.snapshot`.
- On a `seq` gap or a new `boot_id`, the client replaces its state with the fresh snapshot.
- The server pings every 20 s; the client treats 45 s of silence as a dead socket.
- After a close, the client reconnects with backoff from 250 ms up to a **2 s cap** (± 20 % jitter), which meets the 5 s target.

**Client → server traffic** on `/ws` is limited to `hello`, `pong` and throttled `ui.activity`. Malformed frames are dropped with a WARNING log.

**Inside the backend**, the same typed events flow on an in-process async pub/sub. The WS hub and the voice bridge are subscribers.

**Schemas and versioning**:
- Payload schemas are published as `components.schemas.Ws*` in `openapi.yaml` (T4), so the frontend generates its types from one file.
- `v` versions the envelope. Incompatible changes bump `v` and need an ADR.

## Consequences
- At-most-once delivery is acceptable because the snapshot carries all active alerts plus the mode, mic and night state.
- There is slight duplication: a UI change produces both a REST response and a broadcast event. The UI treats the event as authoritative.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **Handshake trust (SEC-01, SEC-02; P1-B).** Every `/ws` upgrade passes the Host allow-list (400) and an `Origin` check against the **configured constant** allowed-origin set, never derived from `Host` (403); then kiosk = loopback peer + `?client=kiosk` (a non-loopback peer sending it gets 403) or admin = valid `fc_admin` cookie. Nothing else gets in. See ADR-017 and `api/websocket-events.md` §1.
- **Limits (SEC-18; P1-B).** `ws_max_size=65536`; at most 8 concurrent `/ws` clients; per-client bounded send queue (256 frames); > 20 invalid frames per minute closes the socket (1008).
- **Session end.** When the admin session behind a socket ends, the server closes it with 4401 (ADR-021).
- **Data minimisation (SEC-35e).** Admin clients never receive `voice.state.text`.
