# Architecture: <Product name>
Owner: solution-architect · Status: Draft | Approved · Related: PRD vX, ADR-001..n

## 1. Context (C4 level 1)
```mermaid
flowchart LR
  user[User] --> app[<System>]
  app --> ext[(External system)]
```

## 2. Containers (C4 level 2)
```mermaid
flowchart LR
  web[Web app] --> api[API]
  api --> db[(Database)]
```

## 3. Tech stack
| Layer | Choice (version) | Why | Alternatives considered |
|---|---|---|---|
| Frontend | | | |
| Backend | | | |
| Database | | | |
| Auth | | | |
| Testing | unit / integration / E2E | | |
| CI/CD | | | |
| Hosting | | | |

## 4. Domain model and data
```mermaid
erDiagram
  USER ||--o{ ORDER : places
```
Migrations strategy, data retention, backups.

## 5. API design
Contract: `api/openapi.yaml`. Conventions: resource naming, versioning, pagination, filtering, error envelope, idempotency, auth scheme.

## 6. Cross-cutting concerns
- AuthN / AuthZ model (roles, object-level checks)
- Validation, error handling
- Logging, metrics, tracing (correlation IDs)
- Configuration and secrets
- Caching, rate limiting
- i18n, accessibility

## 7. NFR mapping
| NFR | Design decision | Verification |
|---|---|---|

## 8. Repository layout and ownership
See `OWNERSHIP.md`.

## 9. Local development and deployment view
## 10. Risks and technical debt
