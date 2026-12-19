# Brévane 2.0 — the customer service and sales admin that run themselves

> **Pitch:** two hires were refused by the court administrator. When every advisor is busy, an AI now picks up Brévane's overflow phone line, recognises the customer, answers from the data, and hands a recap (and a prepared quote) to an advisor for the callback. It also drafts replies to customer e-mails and prepares the sales-admin morning (invoices, collection, renewals, quotes). A human validates every message. The AI understands and writes; **every amount, date and contract status comes from a rules engine** run on Brévane's real Paris and Lyon data. Customers never see a web page: the app is for employees.

| | |
|---|---|
| **Team name** | _to be filled_ |
| **Builders** | Rémi Brenaut ([@remicku](https://github.com/remicku)) · Quentin Lauret ([@quentin-lauret](https://github.com/quentin-lauret)) |
| **Live app (1 click, no login)** | **[https://brevane-production.up.railway.app](https://brevane-production.up.railway.app)** |
| **Demo link** | _to be added once recorded against the live URL_ |
| **AI workflow chart** | [Section 5](#5-ai-workflow-how-we-built-it-and-how-ai-runs-in-the-product) (Mermaid, renders on GitHub) |

> **Judge access:** no login. The app opens on the employees' **Bureau** with three tabs: **Rappels** (calls taken by the AI), **Mails** (customer e-mails with a prepared reply) and **Cockpit** (the morning queues). When the phone line is configured, a banner shows its number and an **« Appeler depuis le navigateur »** button, so you can call the real line with your computer's microphone. Demo mode is always on: no message ever reaches a real customer; every e-mail goes to the team's demo inbox and the UI says so.

---

## 1. The problem, and who it is for

**Users:** the advisors and sales-admin staff left in Brévane's office (customers keep calling and e-mailing as they do today; they never use a web page). A restaurant owner whose cold room is down calls « il arrive quand, le technicien ? »; the people in Brévane's sales-admin office (Paris and Lyon) who must invoice, chase payments and send quotes under court safeguard: **no hiring, no firing, cash needed in H1 2027**.

**What the data shows** (figures from [`research/KNOWLEDGE_BASE.md`](research/KNOWLEDGE_BASE.md), reproducible with [`research/audit_brevane.py`](research/audit_brevane.py)):

| Flow | Verified in the raw files |
|---|---|
| Calls | 93 113 calls, 13 795 never picked up (14.8 %); at least 25 % are « when is the technician coming? »; 42.5 % of callers are not identified |
| Quotes | sent in 5–7 days (median); accepted 42 % of the time when sent within 2 days, 27 % after 14 days |
| Collection | 966 overdue invoices never reminded (800 434 €); real payment delay 72 days, while the CFO believes 50 |
| Renewals | 84 % of contracts renew when a proposal is sent, 33 % without; 65 contracts expire within 90 days (85 220 €/year) |
| Invoicing | 306 interventions still billable before the 6-week limit (≈ 64 k€); Lyon re-keys paper slips for 8 days |

**Why a dashboard or a generic chatbot is not enough:** the rules are known (contract scope, 2026 price grid, 6-week billing, reminder steps) but nobody has time to apply them, and a chatbot that invents a price or a date is worse than no answer.

---

## 2. What we built

One FastAPI app, one deterministic rules engine (`backend/engine/`), one AI agent with 15 tools on top of it, and an app for employees with three tabs:

1. **Rappels — the overflow phone line** (Twilio Voice). When the line is full, the AI picks up in French, identifies the caller (phone number, name, SIRET; asks « which site? » when a number is shared by several restaurants), gives simple facts from the data (technician slot, contract coverage, open invoices) and prepares a quote if asked, **without sending it** on the phone. At hang-up, a card appears with the identified client, the reason, a recap checked by the amount guard, the transcript, the prepared quote and the number to call back.
2. **Mails.** Real follow-up e-mails received on the Paris and Lyon support inboxes (« Toujours personne ? »). The agent reads the case and drafts the reply with the real slot or status; the employee rereads it and sends it.
3. **Cockpit — the sales-admin morning.** Four queues computed by the engine for the demo date (1 December 2026):

   | Queue | Actions | Amount |
   |---|---:|---:|
   | Invoices to issue before 6 weeks | 305 | 64 230 € HT |
   | Collection (overdue, never-reminded first) | 2 339 | 1.94 M€ TTC |
   | Contract renewals within 90 days | 75 | 98 810 €/year |
   | Quotes waiting to be sent | 34 | 527 645 € HT |

   Each card shows its source IDs (invoice, contract, intervention, quote). « Préparer le message » asks the LLM for a draft that may only use the card's figures; the employee edits it and clicks « Valider et envoyer ». A formal notice (1 367 cases) or a quote above 1 500 € HT cannot leave without the validator's name. Payment reminders need no one, formal notices included (2 339 invoices): they go out on their own, in batches of `RELANCE_AUTO_LOT` every `RELANCE_AUTO_INTERVALLE_MIN` minutes, from a fixed template per step filled with the engine's figures (the 40 € indemnity and article L441-10 only in the formal notice); `RELANCE_AUTO=0` puts them back in the queue, where a formal notice again needs the validator's name.

**Shared state:** when a customer says « I paid » or « I dispute this invoice », the agent pauses or freezes the reminder and the invoice leaves the collection queue at once; a dispute opens a ticket for accounting and never promises a credit note.

---

## 3. Test it in 60 seconds

Open **[the live app](https://brevane-production.up.railway.app)**.

1. **Mails** → on the first e-mail (« relance intervention », a Paris restaurant asking when the technician comes) click **Préparer la réponse** → the agent looks up the case and drafts a reply with the real slot (Friday 5 December, 13:30–15:30, part received). Reread, then send: it goes to the demo inbox, never to the restaurant.
2. **Cockpit** → tab **Recouvrement** → open a card at the « mise en demeure » step → **Préparer le message** (the draft cites the 40 € recovery indemnity and article L441-10 only at this step) → **Valider et envoyer** stays locked until you type a name → the message appears in « Messages envoyés » with « mode démo : envoyé à … ».
3. **Phone line** (when the banner shows it) → **Appeler depuis le navigateur**, say the name of one of the example clients shown in the banner and ask « il arrive quand, le technicien ? » → hang up → the call appears in **Rappels** with its recap and transcript.

Every number on screen can be traced to `data/` through the IDs shown on the cards.

---

## 4. Business value

- **Cash:** 966 overdue invoices that nobody ever reminded (800 k€) are now first in a queue with the right tone for each step; chains are handled through their head office, without threats. Bringing the payment delay from 72 to 50 days frees about 1.06 M€ (knowledge base, §6.8).
- **Revenue kept:** renewal proposals go out 60 days before expiry (84 % renew with a proposal vs 33 % without); quotes go out the same day instead of 5–7 days later.
- **Time and service:** the 13 795 calls that nobody picked up now reach an AI that answers the simple questions and leaves the advisor a ready-to-use callback card; the « when is he coming? » e-mails get a drafted answer in seconds, with no new hire.
- **Beyond Brévane:** the engine/LLM split (rules compute, the model talks, a human signs) fits any SMB whose processes live in spreadsheets and in two people's heads.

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
        PLAN --> PA["Person A session<br/>data loader · client identity · 15 agent tools<br/>agent loop + amount guard · phone line · mails"]
        PLAN --> PB["Person B session<br/>app shell · Docker · outbox · cockpit"]
        PB --> SUB["3 subagents in separate git worktrees<br/>collection + renewals · invoices to issue · quotes"]
    end
    subgraph V["4 · Verification"]
        TDD["TDD: 136 pytest tests<br/>966 invoices / 800 434 € · DSO 72 d · 65 renewals / 85 220 €"]
        BUG["Data bug caught by a failing test<br/>duplicated intervention row: 109 bills, not 110"]
        BENCH["LLM benchmark on real tool calls<br/>latency and free quotas: Gemini · NVIDIA NIM · Groq"]
        UI["Headless Chrome checks<br/>1440 px and 390 px, no horizontal scroll"]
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
    DATA["Brévane data<br/>Paris + Lyon CSV / JSONL"] --> ENG["Deterministic rules engine (Python)<br/>identity · contract scope from the fleet · 2026 price grid<br/>6-week billing rule · reminder steps · renewals"]
    subgraph AG["Customer agent"]
        CH["Overflow phone line (Twilio Voice) · customer e-mails"] --> LLM["LLM + 15 tools<br/>Gemini flash-lite, then NVIDIA Nemotron, then Groq gpt-oss<br/>(Claude when an Anthropic key is set)"]
        LLM --> GUARD["Amount guard<br/>a euro amount no tool returned → blocked, ticket to a human"]
    end
    subgraph CO["Morning cockpit"]
        Q["Queues: invoices · collection · renewals · quotes"] --> DRAFT["LLM drafts the e-mail<br/>card figures only, same guard"]
        DRAFT --> HUMAN["Human validation<br/>name required for a formal notice or a quote above 1 500 € HT"]
    end
    ENG --> LLM
    ENG --> Q
    LLM -. "payment announced · invoice disputed · quote prioritised" .-> Q
    GUARD --> CB["Rappels: callback card<br/>recap · transcript · prepared quote"]
    CB --> HUMAN2["Advisor calls back"]
    GUARD --> MAILD["Drafted e-mail reply<br/>reread by an employee"]
    MAILD --> OUT["Outbox → demo inbox (Resend)<br/>never a real customer"]
    HUMAN --> OUT
```

**Key choices:**
- **Models and roles:** Claude Code for research, planning, coding and review, in two parallel sessions plus subagents. At runtime the LLM only understands and writes: tool calls go to the engine, and a guard rejects any euro amount that no tool returned. Free OpenAI-compatible providers (Gemini, NVIDIA NIM, Groq) chain automatically when one hits its quota; we picked the models by measuring real tool calls, not by reputation.
- **Orchestration:** a written plan with a shared data contract let the two builders and three subagents work in parallel without waiting on each other; ownership of files was explicit to avoid conflicts.
- **Verification:** tests were written first from the knowledge-base figures; when a number did not match (110 vs 109 bills), we traced it to a duplicated row in `interventions_idf.csv` instead of adjusting the test.

---

## 6. Architecture, external services, credits

- **Hosting:** one Docker image on Railway: FastAPI serves the API and the React build (no CORS, relative URLs only).
- **Backend:** Python 3.12, FastAPI, pydantic v2, uv, pytest. Data loaded in memory at startup (Paris `,` CSVs; Lyon `;` + UTF-8 BOM, French decimals).
- **Frontend:** Vite + React + TypeScript, French-only UI, works down to 390 px, no technical identifier on screen (`frontend/src/labels.ts`).
- **External APIs:** Google Gemini, NVIDIA NIM, Groq (OpenAI-compatible chat completions); Anthropic Claude (optional); Twilio Voice (phone line, speech recognition and French speech) and the Twilio Voice JavaScript SDK (call from the browser); Resend (e-mail over HTTPS).
- **Open-source:** FastAPI, pydantic, httpx, the Anthropic Python SDK, React, Vite.

### Run it locally (development only)

```bash
cp .env.example .env            # add at least one LLM key (GEMINI_API_KEY, NVIDIA_API_KEY or GROQ_API_KEY)
uv sync
uv run pytest -q                # 136 tests, no network
uv run uvicorn backend.app:app --reload --port 8000
# in another terminal, for the front with hot reload:
pnpm --dir frontend install && API_TARGET=http://localhost:8000 pnpm --dir frontend dev
```

Deploy: `scripts/deploy_railway.sh` (Railway CLI, builds the `Dockerfile`).

### Repository map

| Path | Content |
|---|---|
| `backend/engine/` | rules engine: data loader, client identity, service tools, collection, renewals, billing, quotes, shared follow-ups |
| `backend/agent/` | agent prompt, tools, loop and amount guard, phone line (Twilio Voice), callback queue |
| `backend/api/` | HTTP routes: agent, cockpit, quote page and acceptance |
| `backend/llm.py`, `backend/llm_compat.py` | Claude client, and the free OpenAI-compatible provider chain |
| `backend/outbox.py` | every outgoing message, always redirected to the demo recipient |
| `frontend/src/` | employees' app: callbacks and mails (`bureau/`), morning cockpit (`cockpit/`) |
| `research/` | knowledge base, audit script, product plan |
| `docs/superpowers/plans/` | the two-person implementation plan we executed |

### Known limits

- Free LLM tiers have quotas; when every provider is out, the agent says so and hands over to a human with a ticket.
- State (sent messages, created quotes) is in memory and resets on redeploy; the demo date is fixed to 1 December 2026.
- The phone line needs Twilio credentials (trial account, US number); without them the banner shows no number and no call button. A real switchboard would forward calls to it only when every advisor is busy; in the demo, the Twilio number is the overflow line.
- The Rappels tab is empty until someone calls: no fake calls are pre-loaded.

---

*All data is synthetic: Brévane Froid & Cuisine and every person, company, SIRET, phone number and e-mail in `data/` are fictional. The app never contacts anyone listed in the data. Hackathon brief: [`docs/`](docs/01-context-and-mission.md).*
