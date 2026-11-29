# Progress and verification

## Phase 1 — complete
Clear project README, Docker web/api/db stack, Alembic foundation migration, idempotent S001/S002 fictional seed, server-side sessions, role-filtered dashboards, consistent money projections, mobile navigation, batch detail, persistent composer preview and capability registry.

Verified 30 November 2026:
- `python -m pytest backend/tests -q`: 4 passed (one upstream AnyIO deprecation warning).
- Production Next.js build and TypeScript: passed, locally and in Docker.
- `docker compose up -d --build`: passed without `.env` or API keys; PostgreSQL and API healthy, web on port 3000.
- `python scripts/smoke.py`: passed page, health, both accounts, persistence across reads and private-batch denial.
- Browser: worker sign-in, both batches and totals, S001 detail; contractor sign-in sees only S001 and its filtered totals. Mobile layout and sign-out rendered.
- Database: Alembic revision 001, S001 shared and S002 private. API recreation reseeds without duplicates.
- `npm audit`: 0 vulnerabilities after updating PostCSS to 8.5.34.

Limitations: external Wispr Flow and intended-worker usability are not tested. Write workflows remain Pending until their assigned phases. Demo authentication is not public-production account provisioning.

## Phase 2 — implemented; final clean-clone gate in progress

Completed: real worker-owned batches with unique IDs, integer-paise rates, dates, material notes and versioned terms; private/shared visibility; manual form and one LangGraph workflow using the same domain services; bounded Hindi/Hinglish/English commands, one-field clarification, quantity/rate/date corrections, separate haan/nahi/cancel, exact actor/draft/version approval; explicit sharing and exact-version/hash contractor acknowledgement/decline; persisted conversations, append-only PostgreSQL business events, transactional replay protection and opt-in browser readback.

Verified so far on 30 November 2026:
- Fast backend suite: 20 passed, 2 PostgreSQL-only concurrency tests skipped; two upstream deprecation warnings.
- PostgreSQL suite before the four additional LLM/other-actor boundary tests: 18 passed, including concurrent confirmation replay and competing acknowledgement decisions. Final full PostgreSQL run pending below.
- TypeScript passed; production Docker build passed. A final clean-clone build will validate the exact release source.
- Browser at desktop and narrow mobile widths: A104 25 × ₹80 draft, separate nahi, correction/readback and separate haan; B205 10 × ₹100 created privately through manual form; contractor sees only A104/S001, reviews exact snapshot and acknowledges A104. A104 has zero new earned wages. No horizontal overflow in the narrow batch detail view.
- Optional-provider failure and malicious/invalid field tests use mocks; no real API key or provider call was used.

Known limits: user has not named the optional provider/model; real Wispr Flow insertion and device audio are manual checks. Parser is intentionally bounded. No contractor-originated issue proposal, committed-term edit, sharing revocation, real account provisioning or offline draft recovery is claimed. Phases 3–11 stay Pending.

## Phases 3–11 — Pending
No future write workflows implemented.
