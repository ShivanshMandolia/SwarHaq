# Architecture

The browser talks only to `/api` on Next.js. Its server forwards those requests inside Compose to FastAPI. PostgreSQL is the authoritative store; no browser role parameter grants permission.

## Foundation

- `users`: fictional worker/contractor identities, salted PBKDF2 password hashes.
- `sessions`: SHA-256 hashes of opaque session tokens, actor and 12-hour expiry. Cookie is HttpOnly and SameSite Strict. Browser writes enforce matching Origin.
- `batches`: worker-owned records, assigned contractor, quantity, integer-paise rate, deadline, material notes, visibility, acknowledgement, record and terms versions.
- `events`: immutable-by-service business history with actor, batch, payload and unique request ID. Later phases extend event types rather than rewriting agreed terms.
- `domain.projection`: one deterministic calculation used by both dashboards. It filters authorized batches before aggregation.

S001 has fictional historical acceptance and receipt events to explain the money view; S002 is worker-private. These read-only seed events do not implement return or payment workflows. Live A104/B205 records start with zero confirmed wages.

## Boundaries for the next phases

Manual forms and agent commands must call the same domain functions. An LLM may return structured proposed fields only. Validation, arithmetic, authorization, exact-version approval and writes belong to deterministic services. Contractor acknowledgement of issue terms cannot confirm returned work or wages.

Use Alembic revisions for schema changes. Keep seed scripts idempotent. Append future returns, acceptance and payment events transactionally and derive balances from their confirmed scope; do not set arbitrary balance columns from the client or model.

The local demo uses HTTP. Secure public hosting, non-demo account provisioning, login abuse controls, retention policy and deployment secrets are outside this two-phase release. Set `COOKIE_SECURE=true` only behind HTTPS.

## Phase 2 writes

Actor-owned drafts and conversation rows keep proposed terms separate from batches. Corrections and denial increment draft version; only a complete ready version can be approved. A batch begins as private or shared-pending. Explicit sharing snapshots the displayed terms; contractor acknowledgement/decline binds assigned actor, record version and SHA-256 snapshot hash. Acknowledgement advances the record version, retains terms version and changes no wage amount. Refusal retains the worker's original record.

`transactions.write_once` locks the actor row, checks the exact request fingerprint, calls a deterministic operation and commits the event/state/result together. Shared operations additionally lock the batch. PostgreSQL rejects updates/deletes on events. Schema-isolated PostgreSQL tests exercise real competing writes; the SQLite suite is a fast validation path, not a substitute for row-lock tests.

The one LangGraph has explicit context, interpretation, resolution, extraction, validation, clarification, readback, waiting, execution, query and response nodes. Only lexical yes/no/cancel can reach draft decision execution. Optional LLM JSON fields are separately validated; errors fall back to the parser. No LLM receives database access or approves a command. See HANDOVER.md for endpoint and extension details.
