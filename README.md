# Brévane 2.0 — the office that keeps running when nobody can pick up

> **Pitch:** the court administrator refused the two hires Brévane asked for. So the employees' app now does the work they had no time for. An AI answers the overflow phone line when every advisor is busy and leaves a ready-to-use call-back card. It drafts replies to customer e-mails. Every morning, a rules engine builds the sales-admin queues on Brévane's real Paris and Lyon data: invoices to issue, payment reminders, contract renewals, quotes to send. Payment reminders go out on their own. **The AI understands and writes; every amount, date and contract status comes from the engine.**

| | |
|---|---|
| **Team name** | _to be filled_ |
| **Builders** | Rémi Brenaut ([@remicku](https://github.com/remicku)) · Quentin Lauret ([@quentin-lauret](https://github.com/quentin-lauret)) |
| **Live app (1 click, no login)** | **[https://brevane-production.up.railway.app](https://brevane-production.up.railway.app)** |
| **Demo link** | _to be added once recorded against the live URL_ |
| **AI workflow chart** | [Section 5](#5-ai-workflow-how-we-built-it-and-how-ai-runs-in-the-product) (Mermaid, renders on GitHub) |

> **Judge access:** no login. The app opens on **Call-backs**, with a sidebar: **Call-backs**, **Inbox**, **Customer file**, **Planning**, **Checks & warranties**, then the morning work: **Morning brief**, **Invoices to issue**, **Collections**, **Renewals**, **Quotes to send**, and **Sent**. The green phone button (bottom left) calls the overflow line from the browser (allow the microphone). Demo mode is always on: no message ever reaches a real customer; every e-mail goes to the team's demo inbox.

---

## 1. The problem, and who it is for

**Users:** the advisors and sales-admin staff left in Brévane's Paris and Lyon offices. Customers keep calling and e-mailing as they do today; they never use a web page. The company is under court safeguard: **no hiring, no firing, cash needed in H1 2027**.

**What the data shows** (figures from [`research/KNOWLEDGE_BASE.md`](research/KNOWLEDGE_BASE.md), reproducible with [`research/audit_brevane.py`](research/audit_brevane.py)):

| Flow | Verified in the raw files |
|---|---|
| Calls | 93,113 calls, 13,795 never picked up (14.8%); at least 25% are "when is the technician coming?"; 42.5% of callers are not identified |
| Collection | 966 overdue invoices never reminded (€800,434); real payment delay 72 days, while the CFO believes 50 |
| Quotes | sent in 5–7 days (median); accepted 42% of the time when sent within 2 days, 27% after 14 days |
| Renewals | 84% of contracts renew when an offer is sent, 33% without; 65 contracts expire within 90 days (€85,220/year) |
| Invoicing | about 305 visits still billable before the 6-week limit (≈ €64k); Lyon re-keys paper job sheets for 8 days |

**Why a dashboard or a generic chatbot is not enough:** the rules are known (contract scope, 2026 price grid, 6-week billing, reminder stages), but nobody has time to apply them, and a chatbot that invents a price or a date is worse than no answer.

---

## 2. What we built

One FastAPI app, one deterministic rules engine (`backend/engine/`), one AI agent with 15 tools on top of it, and an app for the office staff:

1. **Call-backs — the overflow phone line** (Vapi). When every advisor is busy, the AI picks up, identifies the caller (phone number, name, SIRET; asks "which site?" when a number is shared by several restaurants), gives simple facts from the data (technician slot, contract coverage, open invoices) and prepares a quote if asked, **without sending it**. At hang-up, a card appears with the identified customer, the reason, a summary checked by the amount guard, the transcript, the prepared quote and the number to call back.
2. **Inbox.** Real follow-up e-mails from the Paris and Lyon service desks. **Prepare reply** drafts the answer from the customer's file (real slot, real status); the employee rereads it and clicks **Send**.
3. **Customer file.** Search by phone, name, brand, town or SIRET across Paris (Sellsy, Sage) and Lyon (EBP): upcoming visits, open invoices and quotes, contracts, equipment and leak-check status, what is waiting in the morning queues, recent visits with the technicians' reports.
   **Planning.** The 190 visits of the week (December 1–5), day by day: technician, customer, machine, and where the expected part stands, crossing the planning with the warehouse and van stock: received, already in the van, in the warehouse (load it), or not in stock (order it or reschedule). 43 visits need attention this week; technicians on leave on a visit day are flagged.
   **Checks & warranties.** Refrigerant leak checks due under the EU F-gas rules (every 12 months above 5 t CO₂e, every 6 months above 50 t), from the fleet file and the visit history: 3,818 machines never checked or overdue, €507k of billable checks outside contracts. And the 84 manufacturer warranty claims: 22 pending for a median 231 days (€5.5k to chase), 11 refused because they were filed too late (€2.6k lost).
4. **Morning work** — queues computed by the engine for the demo date (December 1, 2026):

   | Queue | Actions | Amount | Who sends |
   |---|---:|---:|---|
   | Invoices to issue before the 6-week limit | 305 | €64,230 excl. VAT | employee, after reading the draft |
   | Collections (overdue, never-reminded first) | 2,339 | €1.94M incl. VAT | **automatic**, by batches, every stage including formal notice |
   | Contract renewals within 90 days | 75 | €98,810/year | employee |
   | Quotes waiting to be sent | 34 | €527,645 excl. VAT | employee; a name is required above €1,500 excl. VAT |

   - **Automatic payment reminders**: fixed templates filled with the engine's figures (no free text, so nothing to reread and no invented amount), one tone per stage (courteous, reminder, phone call, formal notice), sent in batches of `RELANCE_AUTO_LOT` every `RELANCE_AUTO_INTERVALLE_MIN` minutes. Only the formal notice cites the €40 fixed recovery fee and article L441-10 of the French Commercial Code. `RELANCE_AUTO=0` puts reminders back in the queue, where a formal notice then needs the validator's name.
   - **Invoices**: each card has a real invoice page (`/facture/<ref>`) whose lines explain the amount (call-out, labour, each part, what the contract covers, VAT, 30-day due date). Its total equals the engine's expected amount for all 305 invoices (tested). The e-mail links to it.
   - **Prepare message** asks the LLM for a draft that may only use the card's figures; the same amount guard as the agent blocks anything else.
5. **Shared state:** when a customer says "I paid" or "I dispute this invoice", the agent pauses or freezes the reminder, and the invoice leaves the collection queue at once. A dispute opens a ticket for accounting and never promises a credit note.
6. **Morning brief for management** (sidebar **Morning brief**): key figures (calls taken by the AI, messages sent, decisions waiting, overdue to collect), today's risks (largest overdue invoices, contracts expiring this week, invoices close to the 6-week limit, parts missing for today's visits), what waits for a human, and the queues, each line linking to the right screen. **Send to management** e-mails the same content (deterministic, no AI) to the demo inbox.

---

## 3. Test it in 2 minutes

Open **[the live app](https://brevane-production.up.railway.app)**.

1. **Inbox** → first e-mail (a Paris restaurant asking when the technician comes) → **Prepare reply** → the agent looks up the file and drafts a reply with the real slot (Friday, December 5, 1:30–3:30 p.m., part received). **Send**: it goes to the demo inbox, never to the restaurant.
2. **Planning** → Thu 3 → "Only visits that need attention" → a visit whose part is not in stock, with the warehouse and van counts.
3. **Customer file** → type `Fratelli Paris 15` → Pizzeria Fratelli Paris-15e: the return visit planned on December 1, 8–10 a.m., with the compressor it needs; the Confort contract; three machines; the technicians' reports.
4. **Invoices to issue** → first card → **Prepare message** → **Send** → the e-mail in **Sent** links to the detailed invoice page.
5. **Collections** → the "Automatic reminders" panel shows how many went out on their own; open **Sent** to read them.
6. **Morning brief** → what the AI handled, what waits for a human, today's risks → **Send to management** (to the demo inbox).
7. **Phone** (green button, bottom left) → **Call** → say the name of one of the example customers and ask "when is the technician coming?" → hang up → the call appears in **Call-backs** with its summary and transcript.

Every number on screen can be traced to `data/` through the IDs shown on the cards.

---

## 4. Business value

- **Cash:** the 966 overdue invoices nobody ever reminded (€800k) now get a reminder with the right tone for their stage, without anyone clicking; chains are asked to go through their head office. Bringing the payment delay from 72 to 50 days frees about €1.06M (knowledge base, §6.8).
- **Revenue kept:** renewal offers go out 60 days before expiry (84% renew with an offer vs 33% without); quotes go out the same day instead of 5–7 days later; invoices leave before the 6-week limit, with a detailed invoice the customer can check.
- **Time and service:** the 13,795 calls that nobody picked up now reach an AI that answers the simple questions and leaves the advisor a ready-to-use call-back card; "when is he coming?" e-mails get a drafted answer in seconds; the customer file replaces the round trip between Sellsy, Sage, EBP and the planning.
- **Beyond Brévane:** the split (rules compute, the model talks, a human signs where it matters) fits any SMB whose processes live in spreadsheets and in two people's heads.

---

## 5. AI workflow: how we built it, and how AI runs in the product

### How we built it with AI

```mermaid
flowchart TD
    subgraph R["1 · Research before code"]
        RAW["20 raw French exports<br/>Paris: Sellsy + Sage · Lyon: EBP"] --> AUDIT["research/audit_brevane.py<br/>recomputes every figure from the raw files"]
        DOCS["13 memos + 15 interviews<br/>(English copies)"] --> KB
        AUDIT --> KB["KNOWLEDGE_BASE.md<br/>interview claims vs data, verified numbers"]
    end
    subgraph P["2 · Plan and contract"]
        KB --> PLAN["Two-person implementation plan<br/>shared pydantic + TypeScript contract<br/>tests written from the knowledge-base numbers"]
    end
    subgraph B["3 · Parallel build: 2 humans, each with Claude Code"]
        PLAN --> PA["Person A sessions<br/>data loader · client identity · 15 agent tools<br/>agent loop + amount guard · phone line · inbox<br/>office app redesign · automatic reminders · English UI"]
        PLAN --> PB["Person B sessions<br/>app shell · Docker · outbox · cockpit · invoices<br/>morning brief · customer file · planning<br/>checks & warranties · state volume"]
        PB --> SUB["3 subagents in separate git worktrees<br/>collection + renewals · invoices to issue · quotes"]
    end
    subgraph V["4 · Verification"]
        TDD["TDD: 181 pytest tests<br/>966 invoices / €800,434 · DSO 72 d · 65 renewals / €85,220<br/>every invoice page total = engine amount"]
        BUG["Data bug caught by a failing test<br/>duplicated intervention row: 109 bills, not 110"]
        BENCH["LLM benchmark on real tool calls<br/>latency and free quotas: Gemini · NVIDIA NIM · Groq"]
        UI["Headless Chrome checks<br/>desktop and 390 px"]
    end
    PA --> TDD
    SUB --> TDD
    TDD --> BUG
    PB --> UI
    TDD --> SHIP["5 · Railway (one Docker image) · live URL<br/>check_submission.py"]
    BENCH --> SHIP
    UI --> SHIP
```

### How AI runs inside the product

```mermaid
flowchart TD
    DATA["Brévane data<br/>Paris + Lyon CSV / JSONL"] --> ENG["Deterministic rules engine (Python)<br/>identity · contract scope from the fleet · 2026 price grid<br/>6-week billing rule · reminder stages · renewals"]
    subgraph AG["Customer agent"]
        CH["Overflow phone line (Vapi) · customer e-mails"] --> LLM["LLM + 15 tools<br/>Gemini flash-lite, then NVIDIA Nemotron, then Groq gpt-oss<br/>(Claude when an Anthropic key is set)"]
        LLM --> GUARD["Amount guard<br/>a euro amount no tool returned → blocked, ticket to a human"]
    end
    subgraph CO["Morning work"]
        Q["Queues: invoices · collections · renewals · quotes"]
        Q --> AUTO["Automatic payment reminders<br/>fixed templates, engine figures only"]
        Q --> DRAFT["LLM drafts the e-mail<br/>card figures only, same guard"]
        DRAFT --> HUMAN["Employee rereads and sends<br/>name required for a quote above €1,500"]
    end
    ENG --> LLM
    ENG --> Q
    ENG --> FILE["Customer file · planning + stock · leak checks · warranty claims<br/>invoice pages · morning brief"]
    LLM -. "payment announced · invoice disputed · quote prioritised" .-> Q
    GUARD --> CB["Call-backs: summary · transcript · prepared quote"]
    CB --> ADV["Advisor calls back"]
    GUARD --> MAILD["Drafted reply, reread by an employee"]
    MAILD --> OUT["Outbox → demo inbox (Resend)<br/>never a real customer"]
    CB --> VOL[("Railway volume<br/>call-backs · messages · quotes · queue state")]
    OUT --> VOL
    HUMAN --> OUT
    AUTO --> OUT
```

**Key choices:**
- **Models and roles:** Claude Code for research, planning, coding and review, in parallel sessions plus subagents. At runtime the LLM only understands and writes: tool calls go to the engine, and a guard rejects any euro amount that no tool returned. Payment reminders use no LLM at all. Free OpenAI-compatible providers (Gemini, NVIDIA NIM, Groq) chain automatically when one hits its quota; we picked the models by measuring real tool calls, not by reputation.
- **Orchestration:** a written plan with a shared data contract let the two builders and three subagents work in parallel; file ownership was explicit to limit conflicts.
- **Verification:** tests were written first from the knowledge-base figures; when a number did not match (110 vs 109 bills), we traced it to a duplicated row in `interventions_idf.csv` instead of adjusting the test.

---

## 6. Architecture, external services, credits

- **Hosting:** one Docker image on Railway: FastAPI serves the API and the React build (no CORS, relative URLs only); a Railway volume keeps the app's state across deployments.
- **Backend:** Python 3.12, FastAPI, pydantic v2, uv, pytest. Data loaded in memory at startup (Paris `,` CSVs; Lyon `;` + UTF-8 BOM, French decimals).
- **Frontend:** Vite + React + TypeScript, English UI, works down to 390 px, no technical identifier on screen (`frontend/src/labels.ts`).
- **External APIs:** Google Gemini, NVIDIA NIM, Groq (OpenAI-compatible chat completions); Anthropic Claude (optional); Vapi (phone line and browser call: speech recognition and voice); Resend (e-mail over HTTPS).
- **Open-source:** FastAPI, pydantic, httpx, the Anthropic Python SDK, React, Vite, the Vapi web SDK.

### Run it locally (development only)

```bash
cp .env.example .env            # add at least one LLM key (GEMINI_API_KEY, NVIDIA_API_KEY or GROQ_API_KEY)
uv sync
uv run pytest -q                # 181 tests, no network
uv run uvicorn backend.app:app --reload --port 8000
# in another terminal, for the front with hot reload:
pnpm --dir frontend install && API_TARGET=http://localhost:8000 pnpm --dir frontend dev
```

Deploy: `scripts/deploy_railway.sh` (Railway CLI, builds the `Dockerfile`).

### Repository map

| Path | Content |
|---|---|
| `backend/engine/` | rules engine: data loader, client identity, service tools, collection, renewals, billing, invoices, quotes, shared follow-ups |
| `backend/agent/` | agent prompt, tools, loop and amount guard, phone line (Vapi, Twilio), call-back queue |
| `backend/api/` | HTTP routes: agent, morning queues, automatic reminders, quote and invoice pages, customer file, planning, checks and warranties, morning brief |
| `backend/llm.py`, `backend/llm_compat.py` | Claude client, and the free OpenAI-compatible provider chain |
| `backend/outbox.py` | every outgoing message, always redirected to the demo recipient |
| `backend/state.py` | saves and reloads the app's state on the Railway volume between deployments |
| `frontend/src/` | office app: call-backs, inbox and phone (`bureau/`), morning queues (`cockpit/`), customer file (`clients/`), planning (`planning/`), checks and warranties (`compliance/`), morning brief (`brief/`) |
| `research/` | knowledge base, audit script, product plan |
| `docs/superpowers/` | the implementation plans and specs we executed |

### Known limits

- Free LLM tiers have quotas; when every provider is out, the agent says so and hands over to a human with a ticket.
- Call-back cards, sent messages, created quotes, tickets and queue states are saved on a Railway volume (`STATE_DIR`, written within 5 seconds of a change and on shutdown) and reloaded at startup, so a redeploy loses nothing. The demo date is fixed to December 1, 2026.
- The phone line needs a Vapi account (public key, assistant, number); without it the phone button stays hidden. A real switchboard would forward calls to it only when every advisor is busy.
- The customer e-mails, company names and technicians' reports are Brévane's own data and stay in French; everything the app writes is in English.

---

*All data is synthetic: Brévane Froid & Cuisine and every person, company, SIRET, phone number and e-mail in `data/` are fictional. The app never contacts anyone listed in the data. Hackathon brief: [`docs/`](docs/01-context-and-mission.md).*
