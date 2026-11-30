# Phase 4.1 verification

The recovery tag is `phase-04-1-agent-baseline` at `dbbc095`.

## Baseline inventory

| Existing implementation | Entry points |
| --- | --- |
| Authenticated worker and contractor dashboards | Same-origin session and dashboard endpoints |
| Private draft, shared batch, contractor acknowledgement or refusal | Draft and batch forms and existing LangGraph tools |
| Return classifications, accepted work, payment proposal and receipt | Settlement services, role-specific panels, versioned reviews |
| Integer-paise balances, financial timeline, WhatsApp receipt preview | Dashboard projections, batch panels, command tools |
| Private photo upload and camera, piece labels, evidence sharing and acknowledgement | Evidence panel, protected photo endpoint and command tools |
| Material-condition notes, discrepancy, historical rates, repeated rejection, private review draft | Evidence analysis and private worker panels |
| Wispr Flow dictation, typed input, Hindi and English speech, replay and manual controls | Shared composer, speech providers and optional Gemini adapter |

Baseline gaps include continuous browser microphone recognition, dated work and
payment queries, grounded conversational phrasing, and semantic approval
handling after a topic change. Regression and device results are recorded below.

## Workflow coverage

| Workflow | Conversational path | Manual path | Verification and physical steps |
| --- | --- | --- | --- |
| Sign-in and role-scoped dashboards | Spoken navigation after sign-in | Demo sign-in and navigation | Both dashboards rendered in separate authenticated browser sessions. Sign-in remains explicit. |
| Register, correct, save or share a batch | Draft, missing terms, readback and separate approval | Batch form, correction and approval buttons | Live Gemini prepared a fictional 30-piece draft, corrected it to 25, answered an intervening payment question, restored the exact preview and interpreted a distinct natural-language approval. This test submitted transcripts through HTTP. |
| Acknowledge or refuse shared work | Contractor review and separate approval | Dashboard review buttons | HTTP rehearsal and PostgreSQL concurrency checks passed. |
| Historical work, wages, rates, and help | Gemini chooses reports, comparisons, or guidance | Work search and batch panels | Live Gemini returned a two-period comparison, a dated ledger answer and evidence guidance. Browser verified manual search. |
| Photo capture, upload, labelling, sharing and acknowledgement | Agent opens capture, takes and saves a frame, retrieves and labels evidence, prepares separate reviews | Camera or file input, label and share controls | Private photos and role filtering passed through HTTP. Camera permission and file selection remain user actions. Physical camera capture is a device check. |
| Returns, discrepancy and private review | Contractor proposes quantities, worker separately confirms acceptance, agent explains evidence matches and prepares a private draft | Settlement and evidence panels | Fictional A104 journey passed using marked pieces 04 and 09. Neither the flags nor private review settled a dispute or changed wages. |
| Payment, wage timeline and WhatsApp receipt | Separate proposal and worker receipt approval, financial explanation and prepared receipt | Payment and receipt controls | A104 recorded ₹2,000 potential, ₹1,520 confirmed payable and received, ₹0 unpaid, ₹320 rework and ₹160 disputed. An unrelated batch was unchanged. Opening WhatsApp, recipient selection and sending remain explicit. |

Unless a row cites live Gemini, conversation coverage refers to the shared
text-turn contract and server tests. Controlled provider proposals also cover
approval mixed with correction, clarification during approval, and provider
timeouts. Voice-enabled responses go
through shared speech playback. Browser checks observed completed built-in
English and Hindi playback and automated tests checked numeric text, fallback
and cancellation. A successful playback event cannot establish that the
device speakers were audible.

## Runtime checks

- Live `gemini-3.1-flash-lite` reported `active` for interpretation and
  wording on the payment comparison, evidence guidance and the interrupted
  draft journey. A timeout on another turn fell back locally. The wording
  client uses an API-supported deadline after the shorter deadline was
  rejected by Gemini.
- A fresh source-only copy started with no `.env` file. Web, API and
  PostgreSQL became healthy and reported `missing_key`. The test copy used
  port 3002 because the regular application was running on port 3000.
- The same-origin smoke test and Phase 2 and Phase 4 HTTP rehearsals passed.
  The named-volume restart preserved A104's wages and photos, including the
  contractor's inability to retrieve the worker's private photo.
- All 50 PostgreSQL tests passed, including the competing approval test and
  the evidence regression that simulates a backward clock adjustment.
- Twenty frontend tests passed. They cover recognition restarts and permission
  errors with simulated microphone events, transcript stability, TTS fallback,
  cancellation and Hindi/English formatting.

## Device acceptance checklist

1. In a supported browser, sign in with a fictional worker. Start Live Voice,
   grant microphone access for the demo and speak a request. Listen to the
   answer and verify the microphone comes back automatically. Interrupt the
   session with the Stop control, then test a spoken stop. Deny permission in
   a fresh browser profile and verify the visible recovery guidance.
2. Enable private readback for the session. Ask for a fictional batch,
   interrupt the preview with a dated ledger question, then resume and
   confirm the exact proposal in a separate turn. Verify quantity, rate, due
   date and currency by ear in both Hindi and English.
3. Repeat a read and an approval with the configured Wispr Flow Desktop
   shortcut. Test normal completion, then disable auto-send and finish with
   `bhejo`. Verify textarea focus returns after playback.
4. Use a separate contractor profile, a fictional fabric swatch and a
   temporary demo batch for camera permission, capture and evidence
   acknowledgement. Run manual controls on both accounts. Keep external
   WhatsApp sending under direct user control.

The physical microphone, Wispr Flow Desktop, camera and audible pronunciation
checks remain open. Browser recognition availability and Hinglish
transcription vary by device and selected recognition locale.

## Conversational follow-up

- Live Gemini understood Hindi and Hinglish greetings, how to use voice, the
  damaged-fabric question, current open work, the earliest deadline, payment
  comparisons, and a request for a simpler follow-up. A day-only question
  prompted for clarification. Typed transcripts sent to live Gemini advanced
  the guided tour through Work, Money and Records with differently worded
  requests. The browser also verified that the tour changed the visible
  section and started speech.
- Each natural-language turn uses one Gemini request. The model chooses a
  typed query or navigation action and can compose public help. PostgreSQL
  supplies authorized record values and integer-paise results. An unavailable
  provider keeps local search and commands usable without interpreting an
  incomplete record question as a new draft.
- Normal replies and private details use the same local voice selection.
  Browser audio that has begun is never replayed automatically in the
  fallback voice, and late events from a cancelled reply cannot stop the
  next one. Live Voice waits briefly for the audio to settle before
  restarting the recognizer.
