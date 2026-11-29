# SwarHaq · स्वर हक़

**Your work. Your record. Your rightful pay.**

SwarHaq is a voice-first work and wage record for home-based garment workers. A spoken handover such as “Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak” becomes a clear, reviewable work record. The worker owns the record and chooses whether to share it with the contractor.

The idea is to connect each batch's terms to its later returns, acceptance and payments, so a worker can understand what was agreed, what is confirmed, and what is still unresolved. A private note is not proof of another person's agreement. Contractor acknowledgement is always a separate authenticated action.

## This release: Phases 1–2

- Separate worker and contractor sign-in and dashboards, backed by one PostgreSQL database.
- Batch details and a consistent breakdown of potential value, confirmed wages, received payments and outstanding balance.
- Private or shared batch creation with quantity, integer-paise rate, deadline, material notes and versioned terms.
- A standard command field for Wispr Flow dictation or typing. Review the completed text and press Send.
- A bounded English/Hinglish parser, clarification, corrections and a separate yes/no confirmation turn.
- Exact-version contractor acknowledgement or decline, retaining the worker's record.
- LangGraph orchestration, server-side authorization, append-only business events and idempotent writes.

Returns, actual wage acceptance and payment entry begin in Phase 3. Evidence begins in Phase 4. Later features are visibly Pending; issuing or acknowledging a batch never creates earned wages.

## Start locally

Install Docker Desktop with its Linux engine running, then:

```sh
docker compose up --build
```

Open [localhost:3000](http://localhost:3000). No `.env`, hosted account, API key or installed dictation app is required. Services are `web`, `api` and `db`; database records persist in the `swarhaq_postgres` named volume. Startup waits for PostgreSQL, applies Alembic migrations and runs the idempotent fictional seed.

| Demo account | Email | Password |
| --- | --- | --- |
| Worker · Shabana | worker@swarhaq.demo | WorkerDemo123! |
| Contractor · Aslam | contractor@swarhaq.demo | ContractorDemo123! |

Use separate browser profiles for simultaneous roles. All names, records and credentials above are fictional and demo-only. S001 and S002 are seeded examples; A104 and B205 are reserved for live creation.

## Voice and optional AI

Wispr Flow runs externally: focus the command field, dictate, wait for insertion, review, then Send. Typing follows the identical backend workflow. There is no invented Flow SDK, raw audio integration or Whisper API dependency. Browser speech playback is optional and starts only when requested.

No-key commands are documented in [docs/COMMANDS.md](docs/COMMANDS.md). An optional OpenAI-compatible provider may improve field extraction. Set secrets only in your local ignored `.env` after choosing a provider; never put real keys in Git or chat. The supported parser remains available without a key.

## Architecture

```text
Browser → Next.js :3000 → same-origin /api → FastAPI → domain services → PostgreSQL
                                                  ↑
                           LangGraph → validated draft → explicit confirmation
```

The agent proposes fields. Deterministic services enforce permissions, versions and accounting. Potential value is quantity × agreed rate; confirmed payable and received money come only from confirmed business events. Money is stored in integer paise.

| Directory | Purpose |
| --- | --- |
| frontend/ | Next.js, React, TypeScript, Tailwind and accessible UI primitives |
| backend/ | FastAPI, domain services, LangGraph and tests |
| db/ | Alembic migrations and fictional seed |
| docs/ | Commands, architecture and verification notes |
| scripts/ | Startup and smoke checks |

See [PROJECT_SPEC.md](PROJECT_SPEC.md), [ROADMAP.md](ROADMAP.md), [PROGRESS.md](PROGRESS.md) and [HANDOVER.md](HANDOVER.md) for scope and developer handover. This repository is a hackathon prototype, not a deployed wage or payment service.
