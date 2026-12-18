# Test Plan: <Product / release>
Owner: qa-engineer · Status: Draft | Approved

## 1. Scope
In scope: <stories, features> · Out of scope: <...>

## 2. Test levels and tools
| Level | What | Tool | Where it runs |
|---|---|---|---|
| Unit | Business rules, components | | quality gate |
| Integration / API | Endpoints vs OpenAPI contract | | quality gate |
| E2E | Critical user journeys | Playwright | CI + pre-UAT |
| Accessibility | WCAG 2.2 AA | axe + keyboard | pre-UAT |
| Performance (smoke) | NFR latency targets | | pre-UAT |
| Security | Delegated to security-reviewer | | |

## 3. Test data and environments
## 4. Risk-based priorities
| Area | Risk | Test depth |
|---|---|---|

## 5. Entry criteria
## 6. Exit criteria (GO)
- 100% of MVP acceptance criteria covered by passing automated tests
- 0 open Critical/High bugs
- Quality gates green; no serious/critical a11y violations

## 7. Defect management
Severity definitions, the `docs/qa/bugs/BUG-###.md` format, re-test policy.
