# Developer handover

Phases 1–2 are implemented. Stop here. Developer 2 owns Phases 3–4; read PROJECT_SPEC.md and ROADMAP.md before extending the product. See PROGRESS.md for the final verification results.

## Architecture and structure

Next.js 16 / React 19 / TypeScript / Tailwind / local shadcn-style Button and Radix Slot. FastAPI / SQLAlchemy / Alembic / Pydantic. One modular LangGraph routes completed text turns into deterministic batch services. PostgreSQL 16 is authoritative. The frontend calls same-origin `/api`; Next.js forwards to `api:8000` inside Compose.

- `frontend/app/page.tsx`: account sign-in, role navigation, dashboard and batch details.
- `frontend/components/batch-workflow.tsx`: manual fields, exact draft readback, correction, sharing, contractor review and composer.
- `frontend/lib/workflow.ts`: actor-thread pointer, persisted draft recovery, stable request IDs across uncertain retries and explicit submissions.
- `frontend/components/speech-output.tsx` and `frontend/lib/speech.ts` provide bilingual guidance, replay, mute, stop, speed control and fallback. Language and speed persist per account in browser storage. Audio starts muted on each sign-in.
- `frontend/lib/speech-engine.ts` enforces one active utterance through `SpeechProvider`. `frontend/lib/browser-speech.ts` is the default adapter. It detects voices on startup and on `voiceschanged`, prefers matching local voices, and needs no API key.
- `backend/app/guidance.py` provides bilingual templates with a general `text` prompt and optional consent-gated `details`.
- `backend/app/main.py`: authenticated API boundary and idempotency wrappers.
- `backend/app/batches.py`: sole write service for draft/issue/share/acknowledge operations.
- `backend/app/domain.py`: authorized batch reads and central integer-paise projection.
- `backend/app/agent/`: graph, bounded parser and optional untrusted LLM field extractor.
- `backend/app/capabilities.py`: one registry. Phases 4–11 are Pending.
- `db/`: migrations and idempotent fictional seed. `scripts/`: startup, smoke and intentional demo reset.

## Schema and migrations

Revision `001`: users, hashed server sessions, batches and business events. Revision `002`: drafts, actor/thread conversations and actor/request idempotency results; PostgreSQL trigger forbids UPDATE/DELETE of business events.

Phase 2 follow-up migration `002b` adds the pending saved-batch voice review to the actor's conversation. It binds a review ID to a batch version, snapshot hash and action. Phase 3 migration `003` adds `settlement_proposals` for actor-separated return and payment approvals. Its parent is `002b`.

`batches` stores worker/contractor IDs, item, positive quantity, integer `rate_paise`, due date, material notes, visibility, acknowledgement, record `version`, `terms_version` and demo label. `drafts` stores private proposed fields, actor, version, status and committed batch reference. `events` stores actor, type, immutable payload/snapshot and unique request key. No return/payment/evidence schema is invented yet.

Startup waits for PostgreSQL, runs `alembic upgrade head` and `db/seed.py`, then starts Uvicorn. Inside the API container run `alembic current` to see the active revision. Migrations live in `/app/db/migrations`. The named volume persists data. Use `Base.metadata.create_all` only in isolated test schemas.

All current writes serialize on the actor's user row. Shared batch operations also lock the batch row. A request fingerprint binds route, payload and actor/request ID. Exact replays return the original result before version checks. Different payload with the same ID returns 409. The event, state and idempotency result commit atomically. Business-event request keys are digests of actor/request pairs.

## API reference

All paths below have `/api` in the browser. API container itself serves unprefixed routes on 8000, not exposed to the host by Compose.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Database readiness |
| POST | `/auth/login`, `/auth/logout` | Real server session / revoke session |
| GET | `/auth/me` | Authenticated identity |
| GET | `/capabilities` | Working/Pending/optional-key states |
| GET | `/dashboard`, `/batches`, `/batches/{id}` | Actor-filtered projections and snapshots |
| GET | `/parties` | Worker-selectable fictional contractors |
| POST | `/drafts` | Prepare fields; optional thread ID attaches voice context |
| GET / PATCH | `/drafts/{id}` | Own draft / exact-version correction |
| POST | `/drafts/{id}/confirm` | yes/no/cancel with version and request ID |
| POST | `/batches/{id}/share` | Explicit private-to-shared snapshot |
| GET | `/pending` | Actor-scoped shared pending records |
| POST | `/batches/{id}/acknowledge` | Assigned contractor acknowledges/declines exact version/hash |
| POST | `/voice/turn` | Completed text + thread/request + draft/version tokens |
| GET | `/voice/threads/{id}` | Actor-scoped pending draft recovery |
| GET | `/guidance/navigation/{section}` | Bilingual navigation guidance scoped to the signed-in role |

Writes require a request ID; confirmations/corrections require expected version; contractor decisions also require snapshot hash. UI uses one shared domain path for manual and text actions. Private data is filtered before aggregate totals are computed; unauthorized objects return a uniform 404.

## Graph and supported commands

`load_context → interpret → resolve_references → extract_fields → validate → clarify OR readback → wait_confirmation → execute (only explicit approval/denial/cancel) → respond`. Queries branch to scoped read tools. The graph ends while awaiting user input; PostgreSQL drafts/conversation rows resume the next turn. No process-memory checkpointer is the ledger.

Read docs/COMMANDS.md. Supported English, Hinglish and Hindi commands cover issue, draft corrections, navigation, queries, sharing a saved batch, and the assigned contractor's acknowledgement or decline. A saved-batch command prepares a review. It takes a separate confirmation with the current review ID and unchanged snapshot to apply the action. Voice and buttons use the same domain services. A confirmed issue or acknowledgement creates no earned wages. A104 and B205 are live demo aliases.

LLM extraction is optional and Pydantic-validated. Agent reply templates are generated from validated backend state and require no LLM provider. The live Google Gemini account is a separate optional integration. Wispr Flow supplies external dictation and real device audio remains a manual check.

From Phase 2 onward, implement every workflow with Wispr Flow input and reuse `SpeechOutput` for spoken guidance, including payments, evidence, rework and disputes when their phases begin. Return `guidance` alongside existing data for clarification, confirmation, navigation, errors and successful operations. Set `text.en` and `text.hi` to prompts safe to speak in public. Put amounts, dates, notes and other sensitive values in `details.en` and `details.hi`. Send completion guidance after the mutation has committed. The shared UI selects the persisted response language independently of input, including Hinglish. It announces general prompts after the user turns voice on and speaks details only on an explicit click with a matching local voice. All guidance can also be read on screen. Additional languages may be introduced in Phase 10. Follow the original roadmap phase order and requirements.

Add a future provider such as Sarvam AI as an optional `SpeechProvider` adapter. It must report language availability, respect playback speed, cancel on `AbortSignal`, and refuse `localOnly` requests if it sends text off-device. Keep browser speech available without external credentials. Test the adapter boundary and retain the text fallback in both languages.

## Environment and accounts

Compose starts without `.env`. Defaults: demo PostgreSQL database `swarhaq`, user `swarhaq_demo`, password `local_demo_only`. API internally receives DATABASE_URL. Configurable: POSTGRES_DB/USER/PASSWORD, APP_MODE (demo label), AI_MODE (`auto` / `disabled`), LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, COOKIE_SECURE. The Docker web build embeds `http://api:8000` for its rewrite; local frontend builds default to `127.0.0.1:8000`. API_INTERNAL_URL must be present at web build time if changing that destination.

Worker `worker@swarhaq.demo` / `WorkerDemo123!`; contractor `contractor@swarhaq.demo` / `ContractorDemo123!`. Fictional Shabana and Aslam. Separate browser profiles keep simultaneous role sessions. Sign-out revokes the server token and clears that user's browser thread pointer. Browser text is not persisted offline.

## Run and test

Use the exact commands in README.md. Docker: `docker compose up --build`, main app http://localhost:3000. Smoke: `python scripts/smoke.py`. PostgreSQL suite: `docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://swarhaq_demo:local_demo_only@db:5432/swarhaq api python -m pytest -q`. Tests use isolated generated schemas and remove only those schemas. Fast local tests use a disposable SQLite file per test and skip PostgreSQL concurrency checks. Frontend: npm ci, npm run typecheck, npm run build.

## Developer 2: Phases 3–4

Phase 3 is implemented in `settlement.py`, the original LangGraph workflow and the batch settlement panel. The API contracts are `POST /batches/{id}/settlement/prepare` with `thread_id`, `request_id`, `expected_version`, `action` and `fields`; `GET /batches/{id}/timeline`; and `GET /batches/{id}/receipt`. Confirm through a separate `/voice/turn` containing the review ID. One pending proposal per batch is enforced under its row lock. The immutable events establish wages and receipts. `scripts/e2e_phase3.py` checks the real HTTP workflow on the acknowledged A104 produced by the Phase 2 rehearsal. See README for command examples.

1. Keep Phase 2 regression tests, privacy and no-key Docker startup passing. Add separate phase commits/tags.
2. Phase 3: versioned return proposal with disjoint accepted/rework/disputed quantities, worker confirmation of undisputed work, full-return count conservation, one-batch payment proposal and separate worker receipt confirmation. Model entities/events in migration 003. Extend the central projection from confirmed events; never turn issue acknowledgement into payable wages.
3. For A104 at 25 × ₹80: return 19 accepted, 4 rework, 2 disputed; confirmed payable ₹1,520. Only confirmed receipt adds ₹1,520 received. Rework ₹320 and disputed ₹160 remain separate. B205 is independent.
4. Add the why-timeline and receipt preview/WhatsApp URL with explicit user send. Do not build rework closure or dispute resolution yet.
5. Phase 4: private persistent file storage, piece labels A104/04 and /09, authorized evidence access, reported vs receipt timestamps, separate shared evidence acknowledgement, neutral linked discrepancy/pattern rules. Labels/photos do not decide fault. Formal resolution stays Pending · Phase 6.
6. Extend graph tools through the same services, preserve exact snapshot consent and stable retry IDs, update capabilities and docs. Public production provisioning, offline recovery, sharing revocation and broader language coverage remain outside Phases 3–4 unless explicitly reassigned.

## Git handover

Local branch: `codex/phases-1-2`. Milestones: `phase-01` and `phase-02`. The user authorized pushing completed phases to origin. The repository was empty at initial inspection; no existing history was replaced.

```sh
git clone https://github.com/ShivanshMandolia/SwarHaq.git
cd SwarHaq
git switch -c codex/phases-3-4
docker compose up --build
```

Start from the published default branch, inspect PROGRESS.md, then implement only Phases 3–4. Never force-push or commit `.env`, keys or real worker data.
