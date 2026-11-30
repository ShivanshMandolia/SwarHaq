# Progress and verification

## Phase 4.1 conversational agent

- A standalone spoken “isko kar do” confirms the currently reviewed version. Live Voice offers a one-time private readback when automatic private speech is off. The website tour has a role-specific local path when Gemini is unavailable.

- Extended the agent with DB reads for open work, deadlines, prior rates, receipt comparisons, rework, rejected pieces and photo acknowledgement. Help can explain the relevant workflow, clarify its prior answer and guide each role through the appropriate screens.
- Private details and public replies use local voices. Synthesis failures after playback starts leave replay and text available. The microphone pauses briefly after playback before listening again.

- Added Live Voice, retained Wispr Flow Desktop, and kept typed forms on the same LangGraph conversation.
- Added actor-scoped reports for issue, return, acceptance and receipt dates, period comparisons, application guidance, and topic changes. Manual ledger search works without a key.
- Added semantic spoken approvals, exact readback and session consent, Hindi and English pronunciation, and automatic reply language.
- See the [verification report](docs/phase-41-acceptance.md) for test coverage and remaining device checks. Phases 5–11 remain Pending.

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

## Phase 2 — complete

Completed: real worker-owned batches with unique IDs, integer-paise rates, dates, material notes and versioned terms; private/shared visibility; manual form and one LangGraph workflow using the same domain services; bounded Hindi/Hinglish/English commands, one-field clarification, quantity/rate/date corrections, separate haan/nahi/cancel, exact actor/draft/version approval; explicit sharing and exact-version/hash contractor acknowledgement/decline; persisted conversations, append-only PostgreSQL business events, transactional replay protection and opt-in browser readback.

Verified on 30 November 2026:
- Fast backend suite: 20 passed, 2 PostgreSQL-only concurrency tests skipped; two upstream deprecation warnings.
- Full PostgreSQL suite from the clean release clone: **22 passed**, including real row-lock concurrency, provider failure/malformed-field boundaries and other worker/contractor scoping; two upstream deprecation warnings only.
- TypeScript and production Docker build passed on the exact release source in a fresh local Git clone with no `.env`. All web/api/db services became healthy on port 3000. `LLM_API_KEY` was confirmed absent and Alembic revision was 002.
- Browser at desktop and narrow mobile widths: A104 25 × ₹80 draft, separate nahi, correction/readback and separate haan; B205 10 × ₹100 created privately through manual form; contractor sees only A104/S001, reviews exact snapshot and acknowledges A104. A104 has zero new earned wages. No horizontal overflow in the narrow batch detail view.
- Optional-provider failure and malicious/invalid field tests use mocks; no real API key or provider call was used.
- Clean-clone `scripts/smoke.py`: passed both accounts, same-origin proxy, seed reads and private-record filtering.
- Clean-clone `scripts/e2e_phase2.py`: passed real HTTP A104/B205 creation, no/yes, correction, stale denial, exact duplicate replay, private B205 access denial, explicit share, separate decline and acknowledgement, and unchanged zero earned wages for new batches.
- Full isolated stack shutdown/recreation without deleting its volume, then `scripts/e2e_phase2.py --verify` and smoke: passed. Batch quantities, rates, approvals/refusal, money and permissions survived; seed did not duplicate or overwrite data.
- PostgreSQL trigger rejected `UPDATE events SET type=type`, confirming append-only enforcement. No event changed.
- GitHub push access verified with a dry run before publication. Phase 1 and Phase 2 have separate implementation commits; final verification notes are a separate documentation commit. Stable phase tags mark each milestone.

Known limits: live Gemini generation, real Wispr Flow insertion and audible output on a device with both languages remain manual checks. Parser is intentionally bounded. No contractor-originated issue proposal, committed-term edit, sharing revocation, real account provisioning or offline draft recovery is claimed. Phases 3–11 stay Pending.

### Phase 2 accessibility update

- Hindi and English guidance uses bilingual backend templates for clarification, review and confirmation, navigation, corrections and the outcome of committed actions. Hinglish input works with either output language.
- The browser provides language selection, replay, mute and stop. Private details require an explicit playback action and a matching local voice. General guidance can play after the user enables voice. On-screen text stays available and the app starts muted.
- Verified with an isolated no-key Docker stack. The production build and TypeScript passed. All 25 PostgreSQL tests, all 3 speech-engine tests, the HTTP smoke test and the A104/B205 rehearsal passed.
- Browser verification covered a Hinglish command, a Hindi clarification and consent-gated readback, mute/stop/replay, a Hindi save message, and switching guidance to English. Hindi text fallback was verified because the test browser had no Hindi voice. Speech playback logic was tested with simulated browser voices.
- Final SpeechOutput check added slow, normal and fast speeds and separated the browser adapter from the provider-independent player. All five speech tests and TypeScript passed. The production Docker build passed. In the browser, Hindi and slow speed survived a reload, with voice muted and the Hindi text fallback visible.
- Phase 2 workflow audit added Wispr Flow command support for sharing a saved private batch and for the assigned contractor's acknowledgement or decline. A separate confirmation is bound to the reviewed actor, thread, version and snapshot. All 28 PostgreSQL tests passed. The no-key Docker build and smoke test passed. The browser verified private creation, sharing with review recovery after reload, and a separate contractor acknowledgement in Hindi using typed text in the Wispr Flow command field. Real dictation and audible Hindi playback remain device checks. The roadmap order and phase numbers were preserved.

## Phase 3 — complete

- Contractor proposes one complete return with accepted, rework, rejected and disputed counts. The worker's separate decision on that exact proposal establishes accepted wages. Rework, rejected and disputed values stay separate.
- A contractor records a single-batch payment with a reference. The worker independently confirms receipt. The confirmed balance uses only confirmed return and receipt events in integer paise. The timeline explains each event and the receipt preview requires review before offering WhatsApp.
- No-key production Compose build and migration from revision `002b`: passed. The HTTP rehearsal against the migrated database verified A104 at 25 × ₹80, with ₹1,520 payable, ₹320 rework and ₹160 disputed. The confirmed receipt brought outstanding wages to ₹0. Incorrect quantities, unauthorized action, duplicate confirmation and reference, and B205 isolation were checked.
- PostgreSQL regression: 30 passed. SQLite regression: 28 passed, 2 PostgreSQL-only checks skipped. TypeScript, HTTP smoke and all five speech engine tests passed.

## Phase 4 — complete

- Worker-controlled photos and handover notes, optional stable piece labels, versioned sharing, and independent contractor acknowledgement. Private images and drafts are filtered server-side. Compare earlier labelled conditions, rates and repeated rejection reasons. Evidence leaves the wage ledger unchanged.
- Clean staged-source Compose build started all three services on port 3000 without `.env` or an API key. Alembic reported `004 (head)`. HTTP smoke and both the Phase 2 and Phase 4 scripts passed against this stack.
- The MVP rehearsal issued A104, acknowledged terms, uploaded handover evidence for pieces 04 and 09, proposed the matching rejection, displayed both possible discrepancies, confirmed ₹1,520 payable, recorded a separate receipt, and showed ₹0 outstanding. It kept the ₹320 rework and ₹160 rejected values separate. The worker's full view and contractor's selectively shared view had the same confirmed ledger.
- After full container recreation with both data volumes kept, the read-only rehearsal recovered the JPEG bytes, role permissions, discrepancy links, private draft and confirmed receipt.
- PostgreSQL regression: 34 passed. SQLite regression: 32 passed, 2 PostgreSQL-only checks skipped. TypeScript, production Next.js, and all five speech-engine tests passed.
- Two independent browser sign-ins verified the worker and contractor photo views, a fictional private file upload, a Hinglish command and Hindi text fallback, financial timeline, and the consent-gated `wa.me` URL with a receipt preview. The test stopped at the link. Real Wispr Flow dictation, audible playback in both languages and physical camera capture remain device checks. Gemini stayed disabled for the rehearsal.

## Phase 4.1 — Voice-first experience

- The persistent composer focuses the command field when voice mode starts and between turns. It pauses browser input while speech or a request is active. A trusted paste with the terminal `bhejo` or `भेजो` marker can submit in voice mode. Keyboard text, unmarked inserts and multiline pastes stay unsubmitted. Manual Send uses the same LangGraph turn and approval checks.
- New deterministic commands cover Back, language, replay, consented readback, camera opening, capture and private save, and receipt preparation. Camera permission, the external Wispr Flow shortcut and external WhatsApp sending remain user steps. The manually controlled forms and file upload remain available.
- Clean no-key Docker startup, TypeScript, the HTTP smoke test and the Phase 2 and Phase 4 HTTP rehearsals passed. PostgreSQL regression passed all 37 tests. The SQLite run passed 35 and skipped two PostgreSQL concurrency checks. All nine voice-input and speech unit tests passed, including the marker rules, local-only details, and playback lifecycle.
- The in-app browser verified focus restoration, inert typing and unmarked insertion, manual Send, Hindi language selection and visible fallback, camera correction without a frame, Back, and receipt preparation before a manual WhatsApp link. The browser clipboard bridge did not exercise the trusted native paste path. Windows Chrome automation ended before establishing a test session. The user deferred live Wispr Flow, audible playback and physical camera checks to the device.
- The developer diagnostics are off by default. They show recent speech submissions, starts, completions, stops, errors and unavailable voices without including transcripts or guidance text.

### Phase 4.1 spoken reply repair

- Playback diagnostics reproduced a reply being cancelled before start when the voice provider's UI effect was torn down. Playback now survives listener reattachment. Ordinary typing can continue while a reply finishes.
- Added same-language on-device Hindi and English synthesis as a fallback for missing browser voices or playback failure. Test voice exercises the built-in path. Private readback can be requested per reply or explicitly enabled for the current session.
- The production browser reported started and completed playback for a Hindi and an English sample, a Hindi command reply, and a consented English financial readback. Both built-in voices generated non-silent audio samples. Physical speaker output could not be confirmed from the test session. TypeScript, the production Docker build, the same-origin smoke test and all 13 frontend speech and input tests passed.

### Phase 4.1 voice conversation setup

- The larger Start voice conversation button asks for Hindi or English. Reply language is held until the user changes it. The command field receives focus after the opening prompt.
- Opt-in auto-send accepts trusted single-line paste into the empty, ready voice field. It waits 1.2 seconds, allowing cancellation, and preserves the same separate confirmation and backend checks. Typing and insertions the browser does not expose as native paste stay manual.
- The production build, smoke test, TypeScript, all 15 frontend tests and all 37 PostgreSQL tests passed. The browser verified both language choices, restored focus, retained manual Send and reset auto-send between conversations. The browser automation did not reproduce Wispr Flow's native paste event, so the desktop finish control needs a live check.

### Phase 4.1 contextual deadline replies

- `ikkis June 2027` and `इक्कीस जून २०२७` now answer the deadline question without a model call. Invalid, incomplete or ambiguous dates get a targeted clarification and leave the draft unchanged.
- The optional Gemini prompt interprets short Hindi, Hinglish and English replies using the question's field name. Tests use mocked provider replies. Existing draft and approval checks stay in place.
- The local API was rebuilt and passed the smoke test. All 42 PostgreSQL tests passed, including deadline corrections and contextual model isolation.

### Phase 4.1 contextual conversation upgrade

- Gemini now proposes typed operations using actor- and thread-scoped context. The local parser handles explicit decisions and provider fallback. Existing services validate and apply authorized operations. Older batch snapshot hashes and request replays are compatible with migration `004b`.
- Continuous voice mode sends eligible native dictation pastes after a cancellation window and speaks each response in the selected language. The command field regains focus between turns, including while a draft is ready. The user ends the conversation when finished. Standalone review decisions wait for Send or a confirmation button.
- Verified on 30 November 2026 with a no-key production Compose build, TypeScript, migration `004b`, all 44 PostgreSQL tests, all 15 frontend speech and input tests, and HTTP smoke and Phase 2–4 rehearsals. All eleven requested utterances were exercised through the application with mocked Gemini outputs. Tests covered prior-record references, rate deltas, quantity corrections, distinct issue and due dates, payment confirmation boundaries, recorded rejection reasons, private photos, and timelines.
- The in-app browser reported completed automatic replies in English and Hindi. The clipboard bridge did not reproduce native Wispr Flow paste, and the desktop browser check timed out. Live Gemini checks confirmed draft creation, the 30-to-35-piece correction, the overall wage question, and the B205 summary. The updated production build, 16 speech and input tests, and 9 agent boundary tests passed. Real Wispr Flow dictation and physical audio remain device checks.

### Phase 4.1 one-command photo capture

- A spoken request to take a photo opens the selected batch's camera, waits for the first frame, then shows and announces the local preview. Opening the camera shows a live preview. Saving evidence remains a separate action.
- PostgreSQL regression passed 62 tests. TypeScript, all 23 frontend tests, the production Docker rebuild and the HTTP smoke check passed. The camera regression covers batch authorization, Gemini routing, Hindi and Hinglish variants, cancellation and frame readiness.
- An isolated Chrome session with a simulated camera produced a JPEG preview from `photo kheeche S001` while the camera was closed. `open camera S001` showed only the live preview. Neither command saved evidence. Live Gemini routed a natural English paraphrase to the shutter. Physical camera and live dictation still need a device check.

### Phase 4.1 database answers and proposal edits

- Record questions use authorized PostgreSQL reports, including counts for work, pending batch acknowledgements, workers, settlement proposals and evidence. The active screen helps resolve short follow-ups. Shared acknowledgement counts are included in spoken guidance, and private readback remains consent-gated.
- The `edit_draft` and `edit_settlement` tools update an exact open draft or unsent proposal and require approval of the new preview. Tests cover stale approvals, permission scopes, a zero-count acknowledgement reply and recovery from a navigation misroute.
- The rebuilt app returned live Gemini-guided counts matching PostgreSQL for acknowledgements, workers and pending payment proposals. A natural Gemini draft edit changed 25 pieces to 30, kept the rate and requested fresh confirmation. The temporary draft was cancelled after testing. The HTTP smoke check, 66-test backend regression run and 23 frontend tests passed.

### Phase 4.1 guided photo capture

- The capture panel asks for a count, then guides the worker through a camera capture or file upload, optional piece label, condition and private review for each photo. An upload failure keeps the preview and the current position. A successful save advances to the next photo.
- Photo answers are scoped to the current batch and browser step. Short answers have a deterministic path, and a constrained Gemini parser handles natural descriptions. Live Voice ignores recognized echoes of the current photo prompt.
- An isolated Chrome session verified the two-photo flow with a simulated camera, a fictional file, a mocked upload failure and successful retry, correct labels and conditions, and navigation back to the evidence and wage panels. The 67-test PostgreSQL regression run, TypeScript and all 24 frontend tests passed. Live Wispr Flow dictation and the physical camera remain device checks.

### Phase 4.1 grouped evidence and contractor return review

- Workers can share the two recent photos or select an exact group for one versioned confirmation. A stale member blocks the whole group. Contractors acknowledge each shared version independently. Evidence lookup reads piece numbers and conditions through the existing private readback controls.
- A contractor's guided return review collects approved, rework, rejected and disputed counts, rework instructions, and the reason for exceptions. The form and preview show separate values, and the existing worker decision establishes payable wages.
- Live Gemini opened the review from a natural request to assess good pieces and pieces needing rework. It captured the dictated instructions and reason, and produced the preview before any ledger change.
- PostgreSQL passed 69 regression tests and all 8 focused return and evidence tests on rerun. One earlier focused run hit an intermittent historical timestamp-order assertion. TypeScript, all 24 frontend tests, the production Docker build and HTTP smoke check passed. An isolated Chrome check with fictional fixtures verified the group confirmation and the contractor form's counts, amounts and separate preview.

### Phase 4.1 Gemini latency repair

- The full provider-side proposal schema still timed out at 30 seconds in a controlled probe. The API now uses JSON mode with the compact schema in the prompt, then validates the full typed proposal and response language locally before dispatch. The 12-second provider deadline and the deterministic fallback were retained.
- The deployed `/api/voice/turn` returned live Gemini responses with the configured key for English help in 4.83 seconds, a contractor payment count in 3.80 seconds, and Hindi help in 4.23 seconds. The count matched the dashboard and capabilities reported Gemini active. All 69 PostgreSQL tests and the HTTP smoke check passed.
- A separate live test on a fictional batch verified that a natural contractor request still opens the guided return review, captures the rework instructions and reason, and prepares a preview before wages change.

### Phase 4.1 workspace and receipt presentation

- Worker Home shows unpaid wages, confirmed receipts and actions for the worker. Contractor Home links to shared terms and evidence acknowledgements, inspections and payment declarations. Status panels distinguish who can act and who is waiting.
- The royal-blue and white interface has a smaller voice composer with Live Voice, Wispr Flow and typing. A separate “yes” approves the current versioned review. Approval details play on request. Gemini interprets natural payment declarations and the application asks for missing batch, amount and reference fields.
- Batch detail shows scoped actors, timestamps, payment state, shared evidence and sources for potential discrepancies. Worker review drafts stay private. The WhatsApp preview includes accepted quantity and separate confirmed and unresolved values.
- PostgreSQL regression passed all 71 tests. TypeScript and all 24 frontend tests passed. The full A104 regression verified ₹2,000 potential, ₹1,520 payable, ₹320 conditional rework and ₹160 disputed. A declaration left ₹1,520 unpaid until worker receipt confirmation. The same fixture verified separate evidence acknowledgements, private data, receipt scope and duplicate-receipt protection.
- A clean Compose source directory without `.env` opened both dashboards and reported `missing_key`. The Phase 2 and Phase 4 HTTP rehearsals passed, and the photos and ledger survived a restart of the isolated stack. Chrome verified the desktop worker’s typed draft and independent spoken confirmation with simulated Web Speech. A separate mobile-sized Chrome session verified the contractor’s Hindi layout and Returns navigation. Physical audio, microphone and Wispr Flow dictation are device checks.
- With the configured key, the local app returned live Gemini answers in English and Hindi and matched the contractor’s payment count to PostgreSQL. The real Gemini payment rehearsal asked each missing-field question and reconciled the fictional payment after independent approvals. All eight conversational acceptance questions routed to the expected records or review.

### Phase 4.1 graphite and lime interface

- The sign-in and workspace screens use a graphite palette with lime actions and emerald ambient lighting. The Home composer sits alongside live wage totals, and the two main totals open the money view. Confirmation and voice surfaces use restrained glass effects, and evidence and payment cards use solid surfaces.
- Chrome verified desktop and Hindi mobile layouts, role navigation, the ledger figures, simulated listening animation and reduced-motion behavior. The composer remained active as the worker opened My Money. TypeScript, all 24 frontend tests and the isolated no-key Docker smoke check passed.

## Phases 5–11 — Pending
