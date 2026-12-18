# ADR-013: Frontend architecture: React + TypeScript, Zustand, React Router, served by FastAPI, bundled fonts
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
REQ §3 fixes React + Vite + Tailwind + Framer Motion. REQ §10 fixes the layout: `src/modes/{...}`, `components`, `hooks/useWebSocket`. Still open:
- the language;
- state management;
- routing;
- how the kiosk and the phone admin share code;
- how the SPA is served;
- i18n and offline fonts.

The UI must stay smooth on a Pi GPU and render Tamil/Telugu offline. US-003 requires a full-screen "Starting..." state while the backend is unreachable, recovering within 5 s.

## Options considered
1. **JavaScript vs TypeScript.** TypeScript chosen: types generated from `openapi.yaml` catch contract drift at compile time.
2. **State: Context only / Redux Toolkit / Zustand.** Zustand chosen: tiny, selector-based (fewer re-renders), and easy to feed from WS events. TanStack Query handles REST server state (admin CRUD, lists).
3. **Serving: a separate web server (nginx) vs FastAPI static files.** FastAPI chosen: same origin (no CORS, simple CSP and cookies) and one less service.

## Decision
- **App structure**: TypeScript strict. One SPA with React Router:
  - `/` is the kiosk, a mode renderer driven by `state.mode`.
  - `/admin` is mobile-first and uses a PIN session.
- **Live state**: `useWebSocket` maintains the connection, applies `state.snapshot` and events into a Zustand store, handles backoff, and shows the "Starting..." clock state while disconnected.
- **REST**: a small typed fetch wrapper over `openapi-typescript` types. The kiosk sends `X-FC-Client: kiosk`.
- **Styling and motion**:
  - Tailwind 4 with design tokens for the normal and elder themes (NFR-11).
  - Motion (`motion/react`) for transitions, animating only `transform`/`opacity` and honouring `prefers-reduced-motion`.
- **i18n and fonts**: react-i18next with `en/ta/te` JSON. Noto Sans, Noto Sans Tamil and Noto Sans Telugu are bundled via `@fontsource`.
- **Serving**: production serves `frontend/dist` from FastAPI. Dev runs Vite on 5173, proxying `/api`, `/ws` and `/media`.
- **Dev tools**: the dev simulator route exists only in dev builds.

## Consequences
- Contract changes surface as TypeScript errors.
- Node is only a build-time dependency. The Pi needs no Node at runtime if devops ships the built `dist` artefact.
- A cold page load with the backend down depends on `kiosk.sh` waiting for health (US-008), because the SPA is served by the backend.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **XSS (SEC-19; P1-B).** No `dangerouslySetInnerHTML`/`innerHTML` (ESLint `react/no-danger` as an error); LLM output, captions, names and titles are plain text; i18n strings use no HTML interpolation.
- **CSP-compatible build (SEC-20; P1-B).** No inline scripts; local fonts only; verify whether Tailwind 4 or Motion need `style-src 'unsafe-inline'` and drop it if not (ADR-017).
- **Kiosk SPA hardening (SEC-26; P1-B).** Disable the context menu, long-press selection and drag; never open windows; no external links (ADR-019).
- **Requests.** Kiosk REST calls send `X-FC-Client: kiosk` and `Content-Type: application/json`; admin calls send `X-FC-Client: admin`. Media is loaded only from server-provided URLs that carry the `h` hash (ADR-020); the client never builds media URLs.
- **Dev server (SEC-03; P1-B).** Vite binds to `localhost` only and its proxy keeps the browser `Origin`. The `/dev` route is absent from production builds (a test checks `frontend/dist`).
