# SwarHaq · स्वर हक़

**Your work. Your record. Your rightful pay.**

SwarHaq is a voice-first work and wage record for home-based garment workers. A spoken handover such as “Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak” becomes a clear, reviewable work record. The worker owns the record and chooses whether to share it with the contractor.

The idea is to connect each batch's terms to its later returns, acceptance and payments, so a worker can understand what was agreed, what is confirmed, and what is still unresolved. A private note is not proof of another person's agreement. Contractor acknowledgement is always a separate authenticated action.

## This release: Phases 1–4 and the Phase 4.1 voice upgrade

- Separate worker and contractor sign-in and dashboards, backed by one PostgreSQL database.
- Batch details and a consistent breakdown of potential value, confirmed wages, received payments and outstanding balance.
- Private or shared batch creation with quantity, integer-paise rate, deadline, material notes and versioned terms.
- Live Voice through supported browsers, Wispr Flow Desktop dictation, and manual typing and forms.
- Hindi and English spoken guidance for navigation, missing details, draft confirmation, corrections and completed actions. Hinglish commands work with either output language.
- A bounded English/Hinglish parser, clarification, corrections and a separate yes/no confirmation turn.
- Exact-version contractor acknowledgement or decline, retaining the worker's record.
- LangGraph orchestration, server-side authorization, append-only business events and idempotent writes.

- Exact-quantity returns and worker approval of accepted work. The contractor proposes a single-batch payment and the worker confirms receipt separately.
- Confirmed outstanding wages, rework and disputed amounts, a financial timeline and a reviewable WhatsApp receipt. Issuing or acknowledging a batch leaves earned wages at zero.

- Worker-controlled handover photos, stable piece labels and separate acknowledgement of shared photos.
- Possible discrepancy flags, comparisons with prior rates, repeated rejection-reason observations and private review drafts. Phases 5–11 are visibly Pending.

### Return and payment commands

On an acknowledged demo batch A104, the contractor can type or dictate `return A104 accepted 19 rework 4 disputed 2 reason stains` and separately send `haan` to submit. The worker sends `review return A104` and separately confirms. For a 25-piece batch at ₹80, this establishes ₹1,520 payable.

The contractor sends `payment A104 1520 reference CASH-1` and separately confirms the proposal. The worker sends `review payment A104` followed by a separate confirmation after receiving it. Use `balance A104`, `why A104` and `receipt A104` to open the balance, timeline and share preview. Forms and buttons are available in batch details. `nahi` cancels a contractor preview or declines a pending worker proposal. `cancel` leaves a pending proposal for later review. WhatsApp opens only after explicit review, and the user chooses the recipient and sends it.

## Start locally

Install Docker Desktop with its Linux engine running, then:

```sh
docker compose up --build
```

Open [localhost:3000](http://localhost:3000). No `.env`, hosted account, API key or installed dictation app is required. Services are `web`, `api` and `db`. PostgreSQL records persist in the `swarhaq_postgres` named volume and authorized photos in the `swarhaq_evidence` named volume. Startup waits for PostgreSQL, applies Alembic migrations and runs the idempotent fictional seed.

| Demo account | Email | Password |
| --- | --- | --- |
| Worker · Shabana | worker@swarhaq.demo | WorkerDemo123! |
| Contractor · Aslam | contractor@swarhaq.demo | ContractorDemo123! |

Use separate browser profiles for simultaneous roles. All names, records and credentials above are fictional and demo-only. S001 and S002 are seeded examples; A104 and B205 are reserved for live creation.

## Voice and optional AI

1. Select **Start Live Voice** and grant browser microphone permission if prompted. Wait for **Listening**, speak naturally and pause at the end of each turn. SwarHaq submits the final transcript, speaks and returns to listening. Browser recognition can use an online service. SwarHaq stores no audio recordings.
2. Select **Start Wispr Flow** for Desktop dictation. Choose a reply language and whether to auto-send. Wait for **Your turn**, use your configured shortcut and finish dictation as usual.
3. Type and select **Send**, or use a form or button. **Search work and payments** on the Work screen supports dates, garment and counterparty filters without an AI key.

When Wispr Flow delivers completed dictation as a native single-line paste, SwarHaq sends it after a short cancellation window and focuses the field again after each spoken reply. Press Escape, edit the transcript, or select **Cancel auto-send** to keep the text in the field. Use **Send** for ordinary typing or if your Wispr Flow setup inserts text differently. The optional `bhejo` marker still works in voice mode.

To approve, review the terms on screen and answer the agent’s confirmation question in a separate turn. “Yes” or “haanji” is enough when the exact proposal is open. The Confirm button works independently. Ask to hear the details when you want them read aloud. After an unrelated question, return to the preview before confirming. Say “stop the conversation” or use **End voice conversation** to finish.

Choose **Automatic**, **English** or **हिन्दी**, or ask “Hindi mein samjhao.” Language and speed are remembered on this device. The microphone uses the current Hindi or Indian English locale, and mixed-language recognition depends on the browser. **Voice options** contains the speed, voice source and **Test voice** controls. Browser speech is tried first, with a same-language on-device fallback.

Say `replay` or press **Replay** for the last general response. **Stop** interrupts playback and **Mute** turns it off. Use **Read details aloud** for private quantities, rates, dates or balances, or enable **Speak private details aloud in this session** in Voice options. Private details stay on the device. The built-in voice runs in the browser and needs no API key. The text remains visible.

Say `take a photo A104` or `photo kheecho` for the selected batch. The browser opens the camera, asks for permission if needed, and takes the photo when the first frame is ready. Say `open camera A104` to see a live preview. Review the captured photo before saying `save photo piece 04 condition stain`. A file upload and the manual capture form are available. To share a receipt, say `receipt A104`, review the preview, then say `prepare WhatsApp A104`. Open WhatsApp, choose the recipient and send it yourself.

With Gemini configured, ask in your own words about open work, upcoming deadlines, earlier rates, receipts, rework, rejected pieces, or photo acknowledgement. You can compare periods or ask for a simpler explanation or a fictional example. Ask for a tour to open and explain each section in turn. Continue by voice or with **Next section**. See [local commands](docs/COMMANDS.md) and the [Phase 4.1 verification report](docs/phase-41-acceptance.md).

### Workspaces and payments

- Workers can open Home, My Work, My Money, My Records, and Help & Review. Home highlights confirmed unpaid wages, receipts and decisions that need the worker.
- Contractors can open Home, Workers, Issued Work, Returns, and Payments. The inbox links to exact shared work or evidence reviews, inspections and payment declarations.
- When a contractor reports a payment in their own words, Gemini can interpret it as a declaration. SwarHaq asks for the batch, amount and reference if missing. The contractor confirms the declaration, then the worker independently confirms receipt. A payment declaration leaves confirmed unpaid wages unchanged until receipt is confirmed.
- Batch timelines show recorded actors and dates. Shared evidence has its own acknowledgement. Workers can review linked photos and return records and save a private draft from a possible discrepancy. The WhatsApp preview includes the accepted count and separate confirmed and unresolved amounts. The user chooses whether to open WhatsApp, chooses the recipient and sends the message.

In Live Voice, turn on **Speak private replies aloud in this session** if it is safe to speak wage and evidence details. For a single answer, ask the agent to read the details aloud or use the details button.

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

## Try the Phase 2 demo

1. Sign in as Shabana. Send `Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak. Share batch A104.`
2. Check the draft: 25 pieces × ₹80 = ₹2,000 **potential**, with the exact deadline and visibility. Send `nahi` separately: nothing is saved.
3. Send `quantity 25 rate 80`, review again, then send `haan` separately.
4. Use New batch to prepare B205: 10 blouse at ₹100, a chosen deadline and private visibility. Confirm the readback. It has ₹1,000 potential and zero earned wages.
5. Sign in as Aslam in another browser profile, or sign out and switch accounts. B205 is hidden. Try `acknowledge batch A104` or `decline batch A104`, review the current terms and send `haan` separately. The pending queue also offers buttons. A refusal retains the worker's record.
6. As Shabana, try `share batch B205`, review the saved terms and send `haan` to share them for contractor review. Send `nahi` to cancel.

On an existing database use unused IDs. A104/B205 are intentionally not preseeded. In this release workers record received work; contractors review shared issue terms. Contractor-originated issue proposals are not implemented.

### Continue through the Phase 4 MVP

1. Use a fresh acknowledged A104. Before recording the return, send `capture evidence A104` as the worker. Choose Camera or Upload a photo, select Stain, enter piece 04 and a note, and save privately. Repeat for 09. The optional capture time is user-reported. The record time comes from the server.
2. To share only piece 04, send `share evidence A104/04` and separately confirm. The contractor can send `acknowledge evidence A104/04` and independently confirm. Use `evidence A104/04` to open a photo. If more than one photo has a piece label, choose the photo on screen or use its ID.
3. As contractor, send `return A104 accepted 19 rework 4 rejected 2 reason stains; pieces 04,09 rejected stain`. Submit the reviewed proposal with a separate confirmation. The return form also accepts piece numbers and conditions.
4. As worker, send `discrepancies A104` to compare the return with the earlier labels. Open the linked photos, or send `draft dispute review A104/09` and confirm to save a private review draft. Labels indicate an association. The worker decides how to respond to the return through `review return A104`.
5. Follow the payment commands above and then open `why A104` and `receipt A104`. The receipt preview lets you choose whether to open WhatsApp. Send the message inside WhatsApp.

To correct a label, use the photo's form or send `label evidence A104 09 as 04` and review separately. A corrected version becomes private and can be shared again. Photos may be posted later for reference. A possible discrepancy requires both the photo and matching label to have been recorded before the return proposal. Repeated-reason observations require at least three prior comparable confirmed returns with the same reason. Photos and observations leave confirmed wages unchanged.

## Tests

From the repository root, with Docker running:

```sh
docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://swarhaq_demo:local_demo_only@db:5432/swarhaq api python -m pytest -q
python scripts/smoke.py
```

The PostgreSQL suite creates and removes isolated random test schemas; it does not reset your workspace records. It includes row-lock concurrency checks. If database defaults were changed, adjust `TEST_DATABASE_URL` accordingly.

For fast backend tests on Windows (SQLite test files only):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Frontend checks:

```sh
cd frontend
npm ci
npm run typecheck
npm run build
node --experimental-strip-types --test tests/speech-engine.test.mjs tests/speech-fallback.test.mjs tests/voice-input.test.mjs
```

The tests cover the no-key parser, Hindi and English guidance, private speech, actor scoping, missing fields, exact approval, duplicate requests, ledger arithmetic, private photo access, and discrepancy and pattern rules. In an isolated clean demo stack, run `python scripts/e2e_phase2.py` followed by either `python scripts/e2e_phase3.py` or `python scripts/e2e_phase4.py`. Each path uses the same fresh A104. Run `python scripts/e2e_phase4.py --verify` after restarting the evidence stack to check the stored photos and wages. Real Wispr Flow dictation, physical camera capture and audible Hindi guidance require supported devices. See [PROGRESS.md](PROGRESS.md) for recorded results.

## Optional Gemini configuration

Docker starts without a key and uses the deterministic command fallback. To enable Gemini, copy `.env.example` to the Git-ignored `.env` in the **SwarHaq** repository and set:

```dotenv
AI_MODE=auto
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.1-flash-lite
```

Restart the API with `docker compose up -d --build api`. On a deployment set these same variables on the API service using the host’s secret settings. Sign in and submit a fictional natural-language turn. The composer and `GET /api/capabilities` show **Gemini active** after the backend accepts a validated response. The turn response also reports `ai_status: active`. Missing configuration, timeouts, quota, authentication and invalid responses are visible as fallback states. Set `AI_MODE=disabled` for local commands only.

Gemini interprets submitted text using recent conversation turns, the last question, the active draft, and a bounded set of authorized record references. The application resolves rates from stored terms, derives balances and checks exact approvals locally. The provider receives no photo files, authentication tokens, or saved ledger balances. Use fictional data with Google's unpaid service. [Gemini API data terms](https://ai.google.dev/gemini-api/terms)

SwarHaq has its own Git history. Run Git commands inside `SwarHaq` or use `git -C SwarHaq …` from the parent workspace. Preserve `SwarHaq/.git`.

## Stop, restart or reset

`docker compose down` stops the stack and keeps both data volumes. Run `docker compose up --build` again to resume with the same records. The demo seed preserves existing records.

To deliberately delete **all local SwarHaq demo records** and start fresh on Windows, run `./scripts/reset-demo.ps1`; it asks for confirmation before removing this Compose project's volume. A clean clone in a different directory uses a separate default Compose project/volume.

Local HTTP and demo passwords are intended for fictional hackathon data. Public production hosting, real account registration/recovery, login abuse protection, retention and sharing revocation require later deployment work. No production-readiness or measured worker impact is claimed.
