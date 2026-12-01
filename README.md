# SwarHaq · स्वर हक़

SwarHaq is a voice-first work and wage record for home-based garment workers and their contractors. A worker can dictate “Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak,” review the terms, and decide whether to keep the record private or share it. Shared batches connect the original terms, inspected returns, and payment receipts in a single timeline.

## Start the prototype

Install Docker Desktop or Docker Engine with Compose v2. Clone the public repository and run:

```sh
git clone --branch docs/prototype-guide https://github.com/ShivanshMandolia/SwarHaq.git
cd SwarHaq
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). Compose exposes the SwarHaq sign-in screen on port **3000**. It starts the web app, API, and PostgreSQL, then applies migrations and loads fictional demo records. The default startup requires no `.env` file, API keys, or external dictation app.

When `GEMINI_API_KEY` is unset, **Ask SwarHaq** shows **Local commands · Gemini key missing** in English. Both demo workspaces, supported local commands, and manual forms and buttons remain available. Broader natural-language interpretation requires a Gemini key.

Choose a role on the sign-in screen to fill its demo credentials, then click **Open my workspace**.

| Role | Email | Demo password |
| --- | --- | --- |
| Worker · Shabana | `worker@swarhaq.demo` | `WorkerDemo123!` |
| Contractor · Aslam | `contractor@swarhaq.demo` | `ContractorDemo123!` |

Use separate browser profiles to keep both sessions open. Run `docker compose down` to stop the app and keep records and photos in local Docker volumes. Start it again with the same command.

## Screenshots

**Worker home** shows confirmed unpaid wages and decisions awaiting the worker.

![SwarHaq worker dashboard with wage summary, pending actions, and voice controls](docs/screenshots/worker-home.png)

**Contractor home** shows shared work and the contractor’s review queue.

![SwarHaq contractor dashboard with shared work, pending acknowledgements, and voice controls](docs/screenshots/contractor-home.png)

## Try the work-to-payment flow

1. As Shabana, send `Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak. Share batch A104.` Review the draft and use **Confirm** or send `haan` in a separate turn. The ₹2,000 shown is the batch’s potential value.
2. As Aslam, open the shared batch and acknowledge the terms. Submit `return A104 accepted 19 rework 4 disputed 2 reason stains` and confirm the proposal. As Shabana, send `review return A104` and confirm. The 19 accepted pieces establish ₹1,520 in confirmed wages.
3. As Aslam, send `payment A104 1520 reference CASH-1` and confirm. Once payment has been received outside the app, Shabana sends `review payment A104` and confirms receipt. The outstanding confirmed balance drops to ₹0.
4. As Shabana, send `why A104` to inspect the timeline or `receipt A104` to preview the receipt. To share through WhatsApp, review the preview, open WhatsApp, and choose the recipient and send the message there.

Each command can be typed or dictated. Batch details also provide forms and buttons. Use a fresh batch ID if A104 already exists. See the [command reference](docs/COMMANDS.md) for evidence and search examples.

## Voice and optional Gemini

- **Live Voice** uses browser speech recognition with microphone permission. Supported browsers can resume listening after each spoken reply. Recognition may use an online browser service. SwarHaq stores no audio recordings.
- **Wispr Flow** inserts dictation into the command field through the desktop app. Use **Send** or opt into auto-send with a short cancellation window.
- **Reply controls** offer Hindi, English, or automatic language selection, plus replay, mute, stop, and speed. Speech uses browser voices and an on-device fallback. Private readback requires an explicit request or session consent and stays on-device.
- **Gemini** is optional for broader natural-language questions, follow-ups, and guidance. Copy `.env.example` to the Git-ignored `.env`, set `GEMINI_API_KEY`, leave `AI_MODE=auto`, and run `docker compose up -d api`. Without a key, supported local commands, forms, and buttons remain available.

## Architecture

```mermaid
flowchart LR
    User["Worker or contractor"] --> Web["Next.js workspace<br/>Port 3000"]
    Web -->|Same-origin /api| API["FastAPI<br/>Session and role checks"]
    API --> Agent["LangGraph<br/>Interpret commands and prepare reviews"]
    Agent -.-> Gemini["Optional Gemini<br/>Intent and guidance"]
    Agent --> Review["Exact version review<br/>Separate user confirmation"]
    Review --> Domain["Domain services<br/>Permissions, versions, idempotency"]
    API -->|Forms and authorized reads| Domain
    Domain --> DB[("PostgreSQL<br/>Records and append-only events")]
    Domain --> Photos[("Local volume<br/>Access-controlled photos")]
```

The same domain services handle manual and conversational actions. The API checks access to records and photos, including private worker records. The backend stores money as integer paise and derives wages from approved returns and payments from confirmed receipts. Gemini proposes supported actions and helps interpret questions. The backend validates the proposed fields and approval against the current record version before writing.

| Path | Contents |
| --- | --- |
| `frontend/` | Next.js and React workspaces, command composer, and browser voice controls |
| `backend/` | FastAPI, LangGraph, authorization, accounting, and tests |
| `db/` | Alembic migrations and fictional demo seed |
| `scripts/` | Startup, smoke checks, and demo workflow verification |

## Current progress

| Area | Available in the prototype | Remaining work |
| --- | --- | --- |
| Work records | Worker-created private or shared batches, exact-version acknowledgement, and dated work search | Contractor-originated issue proposals |
| Returns and wages | Complete return breakdowns, worker approval, and an explainable wage timeline | Partial returns and rework closure |
| Payments | Single-batch declarations, separate receipt confirmation, and WhatsApp receipt previews | Multi-batch allocation and richer receipt exports |
| Evidence and review | Piece-linked photos, selective sharing, photo acknowledgement, possible discrepancy flags, and private review drafts | Formal dispute resolution and assistive vision |
| Access and reliability | Hindi and English guidance, voice and manual input, and local storage | Offline drafts and recovery, more languages, reminders, and target-device usability testing |

## Verify the local build

With the stack running, use Python 3 to check port 3000, API health, both demo sign-ins, and private-record filtering:

```sh
python3 scripts/smoke.py
```

The backend suite runs against isolated schemas in the local PostgreSQL service. Use the Compose defaults for the command below.

```sh
docker compose run --rm --no-deps \
  -e TEST_DATABASE_URL=postgresql+psycopg://swarhaq_demo:local_demo_only@db:5432/swarhaq \
  api python -m pytest -q
```
