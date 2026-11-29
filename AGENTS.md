# SwarHaq developer instructions

Implement only the phases assigned by the user. Current scope: Phases 1–2; next developer: Phases 3–4. Read PROJECT_SPEC.md, ROADMAP.md, PROGRESS.md and HANDOVER.md before changing the app.

- One authoritative PostgreSQL database. SQLAlchemy and Alembic; no hosted dependency for startup.
- Keep `docker compose up --build` working without `.env` or secrets, on port 3000, with services web/api/db.
- Browser API calls are same-origin `/api`; role checks and data filtering are server-side.
- Private worker records must never appear in contractor responses, including aggregates and errors.
- Store money as integer paise. Potential value is not earned wages. Later operations use the same deterministic domain layer as commands.
- All writes validate actors, exact versions and idempotency. Business history is append-only.
- Wispr Flow is external dictation into a textarea, never an assumed SDK. Submit only on explicit Send.
- LLM output is untrusted field extraction, never authority to approve, calculate balances or execute SQL.
- No real data or credentials in Git. Optional keys belong in ignored `.env` files.
- Mark unbuilt features Pending with their phase in the centralized capability registry.
- Test and record each phase before advancing. Separate phase commits and tags. Preserve remote history; never force-push.
- The user has explicitly authorized pushing the completed Phases 1–2 to https://github.com/ShivanshMandolia/SwarHaq.git.
