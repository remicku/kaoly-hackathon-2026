# Brévane 2.0 — the customer service and sales admin that run themselves

> **Pitch:** two hires were refused by the court administrator, so one rules engine now answers customers (chat, voice, e-mail, WhatsApp) and prepares the sales-admin morning (invoices, collection, renewals, quotes), with a human validating every message. The AI understands and writes; **every amount, date and contract status comes from the engine**, computed on Brévane's real Paris and Lyon data.

| | |
|---|---|
| **Team name** | _to be filled_ |
| **Builders** | Rémi Brenaut ([@remicku](https://github.com/remicku)) · Quentin Lauret ([@quentin-lauret](https://github.com/quentin-lauret)) |
| **Live app (1 click, no login)** | **[https://brevane-production.up.railway.app](https://brevane-production.up.railway.app)** |
| **Demo link** | _to be added once recorded against the live URL_ |
| **AI workflow chart** | [Section 5](#5-ai-workflow-how-we-built-it-and-how-ai-runs-in-the-product) (Mermaid, renders on GitHub) |

> **Judge access:** no login. The home page has two doors: **« Je suis un client »** (customer agent) and **« Je suis au bureau »** (morning cockpit). Demo mode is always on: no message ever reaches a real customer; every e-mail goes to the team's demo inbox and the UI says so.

---

## 1. The problem, and who it is for

**Users:** a restaurant owner whose cold room is down and who calls « il arrive quand, le technicien ? », and the two people left in Brévane's sales-admin office (Paris and Lyon) who must invoice, chase payments and send quotes under court safeguard: **no hiring, no firing, cash needed in H1 2027**.

**What the data shows** (figures from [`research/KNOWLEDGE_BASE.md`](research/KNOWLEDGE_BASE.md), reproducible with [`research/audit_brevane.py`](research/audit_brevane.py)):

| Flow | Verified in the raw files |
|---|---|
| Calls | 93 113 calls, 14.8 % missed; at least 25 % are « when is the technician coming? »; 42.5 % of callers are not identified |
| Quotes | sent in 5–7 days (median); accepted 42 % of the time when sent within 2 days, 27 % after 14 days |
| Collection | 966 overdue invoices never reminded (800 434 €); real payment delay 72 days, while the CFO believes 50 |
| Renewals | 84 % of contracts renew when a proposal is sent, 33 % without; 65 contracts expire within 90 days (85 220 €/year) |
| Invoicing | 306 interventions still billable before the 6-week limit (≈ 64 k€); Lyon re-keys paper slips for 8 days |

**Why a dashboard or a generic chatbot is not enough:** the rules are known (contract scope, 2026 price grid, 6-week billing, reminder steps) but nobody has time to apply them, and a chatbot that invents a price or a date is worse than no answer.

---

## 2. What we built

One FastAPI app, one deterministic rules engine (`backend/engine/`), two pillars:

1. **Customer agent** (`/client`): identifies the caller (phone number, name, SIRET; asks « which site? » when a number is shared by several restaurants), then answers with 15 tools: technician slot, contract coverage, account and open invoices, leak-check status, new request with the right price, quote creation (sent with an acceptance link under 1 500 € HT, otherwise queued for a human), invoice resend, payment announced (pauses the reminder), invoice disputed (freezes it and opens a ticket, never promises a credit note). Text, voice (browser speech) and e-mail; WhatsApp via the Twilio sandbox when its credentials are set.
2. **Morning cockpit** (`/bureau`): four queues computed by the engine for the demo date (1 December 2026):

   | Queue | Actions | Amount |
   |---|---:|---:|
   | Invoices to issue before 6 weeks | 305 | 64 230 € HT |
   | Collection (overdue, never-reminded first) | 2 339 | 1.94 M€ TTC |
   | Contract renewals within 90 days | 75 | 98 810 €/year |
   | Quotes waiting to be sent | 34 | 527 645 € HT |

   Each card shows its source IDs (invoice, contract, intervention, quote). « Préparer le message » asks the LLM for a draft that may only use the card's figures; the user edits it and clicks « Valider et envoyer ». A formal notice (1 367 cases) or a quote above 1 500 € HT cannot leave without the validator's name.
3. **Shared state:** when a customer tells the agent « I paid » or « I dispute this invoice », the invoice leaves the collection queue at once.

---

## 3. Test it in 60 seconds

Open **[the live app](https://brevane-production.up.railway.app)**.

1. **« Je suis un client »** → choose « appelant inconnu » and type: `Bonjour, c'est la pizzeria Fratelli Paris 15, le technicien arrive quand ?`
   → the agent identifies the client, reads the planning and answers « mardi 1er décembre, entre 8 h et 10 h, avec Stéphane; la pièce est arrivée ». The tools it called are listed under the answer.
2. Then type: `D'accord. Et pour mon autre restaurant à Lyon, Pausa Café Lyon 5e ?` → two accounts match: the agent asks which one instead of guessing.
3. **« Je suis au bureau »** → tab **Recouvrement** → open a card at the « mise en demeure » step → **Préparer le message** (the draft cites the 40 € recovery indemnity and article L441-10 only at this step) → **Valider et envoyer** stays locked until you type a name → the message appears in « Messages envoyés » with « mode démo : envoyé à … ».

Every number on screen can be traced to `data/` through the IDs shown on the card.

---

## 4. Business value

- **Cash:** 966 overdue invoices that nobody ever reminded (800 k€) are now first in a queue with the right tone for each step; chains are handled through their head office, without threats. Bringing the payment delay from 72 to 50 days frees about 1.06 M€ (knowledge base, §6.8).
- **Revenue kept:** renewal proposals go out 60 days before expiry (84 % renew with a proposal vs 33 % without); quotes go out the same day instead of 5–7 days later.
- **Time:** the agent absorbs the « when is he coming? » calls (at least a quarter of all calls) and the « I never received my quote » e-mails, with no new hire.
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
        PLAN --> PA["Person A session<br/>data loader · client identity · 15 agent tools<br/>agent loop + amount guard · voice · WhatsApp"]
        PLAN --> PB["Person B session<br/>app shell · Docker · outbox · cockpit"]
        PB --> SUB["3 subagents in separate git worktrees<br/>collection + renewals · invoices to issue · quotes"]
    end
    subgraph V["4 · Verification"]
        TDD["TDD: 113 pytest tests<br/>966 invoices / 800 434 € · DSO 72 d · 65 renewals / 85 220 €"]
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
        CH["Web chat · voice · e-mail · WhatsApp"] --> LLM["LLM + 15 tools<br/>Gemini flash-lite, then NVIDIA Nemotron, then Groq gpt-oss<br/>(Claude when an Anthropic key is set)"]
        LLM --> GUARD["Amount guard<br/>a euro amount no tool returned → blocked, ticket to a human"]
    end
    subgraph CO["Morning cockpit"]
        Q["Queues: invoices · collection · renewals · quotes"] --> DRAFT["LLM drafts the e-mail<br/>card figures only, same guard"]
        DRAFT --> HUMAN["Human validation<br/>name required for a formal notice or a quote above 1 500 € HT"]
    end
    ENG --> LLM
    ENG --> Q
    LLM -. "payment announced · invoice disputed · quote prioritised" .-> Q
    GUARD --> OUT["Outbox → demo inbox (Resend)<br/>never a real customer"]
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
- **Frontend:** Vite + React + TypeScript, French-only UI, mobile-first (390 px), no technical identifier on screen (`frontend/src/labels.ts`).
- **External APIs:** Google Gemini, NVIDIA NIM, Groq (OpenAI-compatible chat completions); Anthropic Claude (optional); Resend (e-mail over HTTPS); Twilio WhatsApp sandbox (optional); Web Speech API in the browser.
- **Open-source:** FastAPI, pydantic, httpx, the Anthropic Python SDK, React, Vite.

### Run it locally (development only)

```bash
cp .env.example .env            # add at least one LLM key (GEMINI_API_KEY, NVIDIA_API_KEY or GROQ_API_KEY)
uv sync
uv run pytest -q                # 113 tests, no network
uv run uvicorn backend.app:app --reload --port 8000
# in another terminal, for the front with hot reload:
pnpm --dir frontend install && API_TARGET=http://localhost:8000 pnpm --dir frontend dev
```

Deploy: `scripts/deploy_railway.sh` (Railway CLI, builds the `Dockerfile`).

### Repository map

| Path | Content |
|---|---|
| `backend/engine/` | rules engine: data loader, client identity, service tools, collection, renewals, billing, quotes, shared follow-ups |
| `backend/agent/` | agent prompt, tools, loop and amount guard, WhatsApp webhook |
| `backend/api/` | HTTP routes: agent, cockpit, quote page and acceptance |
| `backend/llm.py`, `backend/llm_compat.py` | Claude client, and the free OpenAI-compatible provider chain |
| `backend/outbox.py` | every outgoing message, always redirected to the demo recipient |
| `frontend/src/` | home, customer console (`agent/`), morning cockpit (`cockpit/`) |
| `research/` | knowledge base, audit script, product plan |
| `docs/superpowers/plans/` | the two-person implementation plan we executed |

### Known limits

- Free LLM tiers have quotas; when every provider is out, the agent says so and hands over to a human with a ticket.
- State (sent messages, created quotes) is in memory and resets on redeploy; the demo date is fixed to 1 December 2026.
- WhatsApp needs Twilio sandbox credentials; without them the channel stays hidden in the UI.

---

*All data is synthetic: Brévane Froid & Cuisine and every person, company, SIRET, phone number and e-mail in `data/` are fictional. The app never contacts anyone listed in the data. Hackathon brief: [`docs/`](docs/01-context-and-mission.md).*
