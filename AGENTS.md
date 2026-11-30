# SwarHaq developer instructions

Implement only the phases assigned by the user. This checkpoint ends at Phase 4.1. Begin Phase 5 only when the user assigns it. Read PROJECT_SPEC.md, ROADMAP.md, PROGRESS.md and HANDOVER.md before changing the app.

- One authoritative PostgreSQL database. SQLAlchemy and Alembic; no hosted dependency for startup.
- Keep `docker compose up --build` working without `.env` or secrets, on port 3000, with services web/api/db.
- Browser API calls are same-origin `/api`; role checks and data filtering are server-side.
- Private worker records must never appear in contractor responses, including aggregates and errors.
- Store money as integer paise. Potential value is not earned wages. Later operations use the same deterministic domain layer as commands.
- All writes validate actors, exact versions and idempotency. Business history is append-only.
- From Phase 2 onward, every implemented workflow must accept Wispr Flow Desktop input through the standard command textarea and use the shared multilingual `SpeechOutput` module. Phase 4.1 permits explicit Send or a deliberate terminal `bhejo` / `भेजो` marker in opt-in voice mode. Leave unmarked insertion and ordinary typing in the field. Keep the same validation, authorization and separate confirmation for voice and UI actions.
- Use Wispr Flow Desktop as the sole STT source for this checkpoint. Do not infer dictation completion from arbitrary text events. Execute only allowlisted frontend actions from validated turns. Browser camera access is video-only and requires permission. Keep external WhatsApp opening and sending under direct user control.
- Return validated Hindi and English `guidance` for clarification, navigation, confirmation, corrections, errors and operation summaries. Display and speak the user's persisted language regardless of input language, including Hinglish. Introduce additional languages in Phase 10. Keep the original phase numbering, development sequence and roadmap requirements.
- Keep browser SpeechSynthesis as the default TTS provider. Detect language voices dynamically, show text when no suitable voice is available, and keep replay, mute, stop, and speed controls. Put sensitive data in the consent-gated details field and keep one active utterance. Any future provider, including Sarvam AI, plugs into `SpeechProvider` as an optional adapter and honors the local-only requirement for sensitive details. Default startup and speech must need no API key.
- LLM output is untrusted field extraction, never authority to approve, calculate balances or execute SQL.
- No real data or credentials in Git. Optional keys belong in ignored `.env` files.
- Mark unbuilt features Pending with their phase in the centralized capability registry.
- Test and record each phase before advancing, including voice commands, shared speech guidance, and typed or button paths. Separate phase commits and tags. Preserve remote history; never force-push.
- Ask before publishing Phases 3–4 to https://github.com/ShivanshMandolia/SwarHaq.git.
