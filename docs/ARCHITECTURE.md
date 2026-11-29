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
