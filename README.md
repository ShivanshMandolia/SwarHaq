# SwarHaq · स्वर हक़

**Your work. Your record. Your rightful pay.**

SwarHaq is a voice-first work and wage record for home-based garment workers. A spoken handover such as “Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak” becomes a clear, reviewable work record. The worker owns the record and chooses whether to share it with the contractor.

The idea is to connect each batch's terms to its later returns, acceptance and payments, so a worker can understand what was agreed, what is confirmed, and what is still unresolved. A private note is not proof of another person's agreement. Contractor acknowledgement is always a separate authenticated action.

## This release: Phases 1–4 and the Phase 4.1 voice upgrade

- Separate worker and contractor sign-in and dashboards, backed by one PostgreSQL database.
- Batch details and a consistent breakdown of potential value, confirmed wages, received payments and outstanding balance.
- Private or shared batch creation with quantity, integer-paise rate, deadline, material notes and versioned terms.
- A persistent voice panel for Wispr Flow Desktop dictation and typed commands, with an explicit spoken Send option.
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

1. Sign in and select **Start voice mode**. Wait for **Your turn**, then use your configured Wispr Flow Desktop shortcut.
2. Finish each command with **bhejo** or **भेजो**, for example `show S001, bhejo`. If the transcript was inserted without the marker, dictate `bhejo` in a separate insertion or use **Send**.
3. Confirm in a separate turn, for example `haan, bhejo`, `nahi, bhejo`, or `cancel, bhejo`. Voice mode restores focus for the next turn after the reply.

SwarHaq recognizes the explicit marker in the focused field while voice mode is on. The page cannot identify a pasted insertion as coming from Wispr Flow. Ordinary typing and inserts without the marker stay in the field. Turn off voice mode to paste text literally. Conventional Send, navigation and forms stay available.

Choose **English** or **हिन्दी**, or say `language Hindi, bhejo`. Language and speed are remembered on this device. Say `replay, bhejo` or press **Replay** to hear the last general response. **Stop** interrupts playback and **Mute** turns it off. Use **Read details aloud** or say `read details aloud, bhejo` each time you want sensitive quantities, rates, dates or balances spoken. These details use a matching local voice. The text stays visible whenever a voice is unavailable.

For camera capture, say `open camera A104, bhejo`, grant browser permission, and wait for the preview. Say `take photo, bhejo`, then `save photo piece 04 condition stain, bhejo`. A file upload and the manual capture form are available. To share a receipt, say `receipt A104, bhejo`, review the preview, then say `prepare WhatsApp A104, bhejo`. Open WhatsApp, choose the recipient and send it yourself.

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
node --experimental-strip-types --test tests/speech-engine.test.mjs tests/voice-input.test.mjs
```

The tests cover the no-key parser, Hindi and English guidance, private speech, actor scoping, missing fields, exact approval, duplicate requests, ledger arithmetic, private photo access, and discrepancy and pattern rules. In an isolated clean demo stack, run `python scripts/e2e_phase2.py` followed by either `python scripts/e2e_phase3.py` or `python scripts/e2e_phase4.py`. Each path uses the same fresh A104. Run `python scripts/e2e_phase4.py --verify` after restarting the evidence stack to check the stored photos and wages. Real Wispr Flow dictation, physical camera capture and audible Hindi guidance require supported devices. See [PROGRESS.md](PROGRESS.md) for recorded results.

## Optional provider configuration

No provider account is needed. After choosing a provider and model, copy `.env.example` to `.env` locally and edit these values yourself:

```dotenv
AI_MODE=auto
LLM_API_KEY=
LLM_BASE_URL=https://YOUR-PROVIDER-HOST/v1
LLM_MODEL=YOUR-MODEL-NAME
```

Obtain a key from that provider's own developer console; availability of a free tier depends on the provider. The adapter expects an HTTPS OpenAI-compatible Chat Completions endpoint with JSON output. Other APIs need an adapter before use. Restart the API with `docker compose up -d --force-recreate api`. Use `AI_MODE=disabled` to prevent provider calls even when a key is present. Failed or malformed responses fall back to supported deterministic commands, with a visible message. Only the submitted command text is sent for optional extraction; the ledger is not sent to the model.

## Stop, restart or reset

`docker compose down` stops the stack and keeps both data volumes. Run `docker compose up --build` again to resume with the same records. The demo seed preserves existing records.

To deliberately delete **all local SwarHaq demo records** and start fresh on Windows, run `./scripts/reset-demo.ps1`; it asks for confirmation before removing this Compose project's volume. A clean clone in a different directory uses a separate default Compose project/volume.

Local HTTP and demo passwords are intended for fictional hackathon data. Public production hosting, real account registration/recovery, login abuse protection, retention and sharing revocation require later deployment work. No production-readiness or measured worker impact is claimed.
