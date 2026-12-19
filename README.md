# Brévane 2.0 — the office that keeps running when nobody can pick up

> **Pitch:** the court administrator refused the two hires Brévane asked for. So the employees' app now does the work they had no time for. An AI answers the overflow phone line when every advisor is busy and leaves a ready-to-use call-back card. It drafts replies to customer e-mails. Every morning, a rules engine builds the sales-admin queues on Brévane's real Paris and Lyon data: invoices to issue, payment reminders, contract renewals, quotes to send, quote follow-ups. Payment reminders, renewal offers, quote follow-ups and the quotes written by the team go out on their own; a quote priced by the AI waits for a person to approve it. **The AI understands and writes; every amount, date and contract status comes from the engine.**

| | |
|---|---|
| **Team name** | **Forward Deployed Builders** |
| **Builders** | Rémi Brenaut ([@remicku](https://github.com/remicku)) · Quentin Lauret ([@quentin-lauret](https://github.com/quentin-lauret)) |
| **Live app (1 click, no login)** | **[https://brevane-production.up.railway.app](https://brevane-production.up.railway.app)** |
| **Demo link** | **[Watch the demo on YouTube](https://youtu.be/T2zMOXZgSbA)** |
| **AI orchestration chart** | [`docs/assets/ai-orchestration-chart.png`](docs/assets/ai-orchestration-chart.png) (below), Mermaid sources in [Section 5](#5-ai-workflow-how-we-built-it-and-how-ai-runs-in-the-product) |

![AI orchestration chart: how we built it with AI, and how AI runs inside the product](docs/assets/ai-orchestration-chart.png)

> **Judge access:** no login. The app opens on **Call-backs**, with a sidebar: **Call-backs**, **Inbox**, **Customer file**, **Planning**, **Checks & warranties**, then the morning work: **Morning brief**, **Invoices to issue**, **Collections**, **Renewals**, **Quotes to send**, **Quote follow-ups**, and **Sent**. The green phone button (bottom left) calls the overflow line from the browser (allow the microphone). Demo mode is always on: no message ever reaches a real customer; every e-mail goes to the team's demo inbox.


<table>
<tr>
<td width="50%"><img src="docs/assets/screens/phone.png" alt="Overflow phone line"><br><sub><b>The overflow phone line</b>: the green button calls it from the browser; the AI picks up when every advisor is busy</sub></td>
<td width="50%"><img src="docs/assets/screens/call-transcript.png" alt="A saved call and its transcript"><br><sub><b>A real call, saved</b>: the customer identified, the summary, the full transcript and the customer's file, ready for the advisor to call back</sub></td>
</tr>
<tr>
<td><img src="docs/assets/screens/brief.png" alt="Morning brief"><br><sub><b>Morning brief</b>: what the AI handled, today's risks, what waits for a human</sub></td>
<td><img src="docs/assets/screens/renewals.png" alt="Renewals"><br><sub><b>Renewals</b>: offers sent automatically 60 days before expiry, the exact e-mail on the right</sub></td>
</tr>
<tr>
<td><img src="docs/assets/screens/customer-file.png" alt="Customer file"><br><sub><b>Customer file</b>: Paris and Lyon in one place, upcoming visit and the part it needs</sub></td>
<td><img src="docs/assets/screens/planning.png" alt="Planning"><br><sub><b>Planning</b>: the week's 190 visits crossed with warehouse and van stock</sub></td>
</tr>
</table>

---

## 1. The problem, and who it is for

**Users:** the advisors and sales-admin staff left in Brévane's Paris and Lyon offices. Customers keep calling and e-mailing as they do today; they never use a web page. The company is under court safeguard: **no hiring, no firing, cash needed in H1 2027**.

**What the data shows** (figures from [`research/KNOWLEDGE_BASE.md`](research/KNOWLEDGE_BASE.md), reproducible with [`research/audit_brevane.py`](research/audit_brevane.py)):

| Flow | Verified in the raw files |
|---|---|
| Calls | 93,113 calls, 13,795 never picked up (14.8%); at least 25% are "when is the technician coming?"; 42.5% of callers are not identified |
| Collection | 966 overdue invoices never reminded (€800,434); real payment delay 72 days at the end of November (73 on the demo date, December 1), while the CFO believes 50 |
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
   | Collections (overdue, never-reminded first) | 2,339 at startup | €1.94M incl. VAT | **automatic**, by batches, every stage including formal notice |
   | Contract renewals within 90 days | 75 | €98,810/year | **automatic**, 60 days before expiry |
   | Quotes to send | 34 + the AI's quotes | €527,645 excl. VAT | **automatic** for the quotes written by the team; a quote priced by the AI goes out once a person approves it |
   | Quote follow-ups (sent, no answer) | 78 | €692,184 excl. VAT | **automatic**, 7 days after sending |

   The figures of the automatic queues go down as the batches go out: the morning brief shows the live count and amount.

   - **Automatic messages**: fixed templates filled with the engine's figures (no free text, so nothing to reread and no invented amount), sent in batches of `RELANCE_AUTO_LOT` every `RELANCE_AUTO_INTERVALLE_MIN` minutes, taking turns between queues, only while someone has the app open (nobody on the app, nothing goes out), and never more than `EMAIL_MAX_JOUR` e-mails a day. Payment reminders have one tone per stage (courteous, reminder, phone call, formal notice); only the formal notice cites the €40 fixed recovery fee and article L441-10 of the French Commercial Code. A renewal offer recalls the plan, the annual price and the expiry date, and suggests Confort when breakdowns made Essentiel costly, without quoting a price. A quote follow-up recalls the amount and the validity date, or offers an updated quote once it has expired. A message whose date has not come yet is shown as scheduled. Each automatic queue lists what went out (« Sent automatically », with the exact e-mail), what is coming (with its send date and exact text) and what was excluded (« Don't send »). `RELANCE_AUTO=0` puts everything back in the manual queues, where a formal notice then needs the validator's name.
   - **Quotes priced by the AI** (phone, e-mail, chat) are never sent by the AI: each waits in **Quotes to send** with a ready e-mail; a person types their name and clicks **Approve and send**, and the quote leaves with its one-click acceptance link.
   - **Invoices**: each card has a real invoice page (`/facture/<ref>`) whose lines explain the amount (call-out, labour, each part, what the contract covers, VAT, 30-day due date). Its total equals the engine's expected amount for all 305 invoices (tested). The e-mail links to it.
   - **Prepare message** asks the LLM for a draft that may only use the card's figures; the same amount guard as the agent blocks anything else.
5. **Shared state:** when a customer says "I paid" or "I dispute this invoice", the agent pauses or freezes the reminder, and the invoice leaves the collection queue at once. A dispute opens a ticket for accounting and never promises a credit note.
6. **Morning brief for management** (sidebar **Morning brief**): key figures (calls taken by the AI, messages sent, decisions waiting, overdue to collect), today's risks (largest overdue invoices, contracts expiring this week, invoices close to the 6-week limit, parts missing for today's visits), what waits for a human, and the queues, each line linking to the right screen. **Send to management** e-mails the same content (deterministic, no AI) to the demo inbox. Below, **What people say vs what the data shows**: six claims quoted word for word from the managers' interviews, each next to the figure the engine recomputes from the raw files and a verdict drawn from it (the CFO's "DSO around 50 days" is 73; "our quotes go out in 48 hours" is 6 days; "we lose one call out of three on Monday mornings" is confirmed at 32%).

---

## 3. Test it in 2 minutes

Open **[the live app](https://brevane-production.up.railway.app)**.

1. **Inbox** → first e-mail (a Paris restaurant asking when the technician comes) → **Prepare reply** → the agent looks up the file and drafts a reply with the real slot (Friday, December 5, 1:30–3:30 p.m.) and says the replacement part has not arrived yet, as the planning shows. **Send**: it goes to the demo inbox, never to the restaurant.
2. **Planning** → Thu 3 → "Only visits that need attention" → a visit whose part is not in stock, with the warehouse and van counts.
3. **Customer file** → type `Fratelli Paris 15` → Pizzeria Fratelli Paris-15e: the return visit planned on December 1, 8–10 a.m., with the compressor it needs; the Confort contract; three machines; the technicians' reports.
4. **Invoices to issue** → first card → **Prepare message** → **Send** → the e-mail in **Sent** links to the detailed invoice page.
5. **Renewals** (or Collections, Quote follow-ups, Quotes to send) → the panel on top counts what went out on its own and when the next batch leaves → open a « Sent automatically » row to read the exact e-mail, or an « Automatic » row to see the message and its send date.
6. **Morning brief** → what the AI handled, what waits for a human, today's risks, and what the managers said in their interviews against what the data shows → **Send to management** (to the demo inbox).
7. **Phone** (green button, bottom left) → **Call** → say the name of one of the example customers and ask "when is the technician coming?" → hang up → the call appears in **Call-backs** with its summary and transcript.

Every number on screen can be traced to `data/` through the IDs shown on the cards.


### Every figure is recomputed live

Nothing on screen is written by hand: each figure comes from the engine on `data/` at request time. Open the endpoints yourself:

| Figure | Recompute it |
|---|---|
| 305 invoices to issue (€64,230), 2,339 overdue invoices to chase, 75 renewals, 34 quotes, 78 quote follow-ups | [`/api/queues`](https://brevane-production.up.railway.app/api/queues) |
| Automatic messages sent and waiting, next batch | [`/api/relances/auto`](https://brevane-production.up.railway.app/api/relances/auto) |
| Interview claims against the raw data (DSO, quotes in 48 h, Monday calls…) | [`/api/brief/reality`](https://brevane-production.up.railway.app/api/brief/reality) |
| Morning brief, as e-mailed to management | [`/api/brief`](https://brevane-production.up.railway.app/api/brief) |
| 3,818 leak checks due, €507k billable outside contracts | [`/api/controles`](https://brevane-production.up.railway.app/api/controles) → `resume` |
| 84 warranty claims, 22 pending | [`/api/garanties`](https://brevane-production.up.railway.app/api/garanties) → `resume` |
| The week's visits and part status | [`/api/planning`](https://brevane-production.up.railway.app/api/planning) |
| A customer across Paris and Lyon | [`/api/clients/search?q=Fratelli`](https://brevane-production.up.railway.app/api/clients/search?q=Fratelli) |

### What is real, and what is not

| What you see | What really happens |
|---|---|
| The green phone button | A real voice call through Vapi (speech recognition and voice); each turn goes to our API, where the LLM calls the engine's tools; the amount guard checks the answer before it is spoken |
| A call-back card | Written at hang-up from the real transcript, saved on the Railway volume, so it survives a redeploy |
| **Send**, and every automatic message | A real e-mail sent through Resend, always to the team's demo inbox (`backend/outbox.py` redirects every recipient), never to an address from the data |
| The automatic panels | Real batches every 30 minutes while the app is open (the first one within a minute of opening it); the counters move while you watch |
| An invoice or quote page | Built from the engine's lines (contract scope, 2026 price grid, parts, VAT); the invoice total equals the engine's amount for all 305 invoices (tested) |

What is not real, and we say so: the data are Kaoly's synthetic Brévane exports, the demo date is fixed to December 1, 2026, and no message ever reaches a customer from the data.

---

## 4. Business value: what it is worth, who pays, and why they would sign on Monday

**The target set by the court:** a recovery plan by June 30, 2027 that brings back ≈ €1M a year of net income, and cash from H1 2027, with no hiring, no firing and no investment above €10k without the administrator's approval.

| What the app does (live today) | Value, from the raw data | Who uses it on Monday |
|---|---|---|
| Automatic payment reminders, never-reminded first | 966 invoices (€800k) never reminded; bringing the payment delay back to 50 days frees **≈ €1.06M of cash, once**, more than the €800k overdraft the bank refused | credit controller, CFO |
| Invoices to issue before the 6-week limit | **€64k right now**, then ≈ €120k a year that is lost today | billing assistant, Lyon office |
| Renewal offers, sent automatically 60 days before expiry | 84% renew with an offer, 33% without; 75 contracts (€99k a year) due within 90 days; ≈ €120k a year kept | contract manager, who now only handles the replies |
| Quotes sent the same day, then followed up after 7 days | 42% accepted when sent within 2 days vs 27% after 14 days; 78 sent quotes (€692k) with no answer get a follow-up; ≈ €150–300k a year of extra margin (a correlation, stated as such) | sales admin, who approves the quotes priced by the AI |
| Leak checks due and warranty claims | €507k of billable checks outside contracts (≈ €125k a year at 25% uptake); 22 warranty claims to chase | quality manager, purchaser |
| Overflow phone line, drafted replies, customer file, planning | ≈ 8 hours a day of "human cable" work removed (contract checks, arrival-time questions, "where is my quote?", one-by-one reminders, part arrivals: times declared in the interviews), i.e. one of the two refused hires | advisors, planners |

**Total:** ≈ **€0.5–0.7M a year** of recurring value plus **≈ €1.06M of cash once**, from features that run today on Brévane's data. Estimates come from [`research/KNOWLEDGE_BASE.md`](research/KNOWLEDGE_BASE.md) §6–7; the amounts do not add up with certainty and are stated as orders of magnitude.

**Price and cost:** €2,500 a month (€30,000 a year), a subscription with no upfront investment. That is less than half of the two hires the court refused, and less than either one of them: a customer-service advisor and a sales-admin assistant cost €32–36k and €38–42k a year loaded (`data/rh/salaries.csv`), ≈ €5.8–6.5k a month together. Against ≈ €0.5–0.7M a year of recurring value, the product returns about 17 to 23 times its price. Running cost: the voice line is the main one, ≈ 6,900 overflow calls a year × 3 minutes ≈ €150–230 a month at Vapi's per-minute rates; the LLMs run on free tiers today. **Payback on day one:** the 305 invoices in the first queue (€64k) pay for more than two years of the product.

**Beyond Brévane:** this is the third layer of Kaoly's loop. The audit ([`research/audit_brevane.py`](research/audit_brevane.py)) finds the leaks, the rules engine is the company's rules written as code, and the agents run the workflows: fixed templates filled by the engine go out on their own, and a person approves anything the AI priced. For another SMB, Kaoly's audit fills in new rules (contract scope, price grid, deadlines, reminder stages); the agent, the amount guard, the outbox and the screens stay the same.

**Plugging in another SMB (what is reusable, what is not):** Brévane is the first company on this code, not a generic product yet. What moves to the next company with renaming and new wording: the amount guard (`montants_non_sources`), the LLM provider chain with fallback (`backend/llm_compat.py`), the outbox and its demo redirect (`backend/outbox.py`), the automatic batch sender (`backend/api/relances.py`), state persistence (`backend/state.py`) and the phone flow from call to call-back card (`backend/agent/vapi.py`, `backend/agent/callbacks.py`). What Kaoly's audit rewrites for each company: the data loader and the rules in `backend/engine/` (≈ 1,600 lines), pinned by tests against the audit's figures, plus the agent's prompt and tools. Next step: move the rules (price grid, contract scope, deadlines, reminder stages) into one configuration file per company.

**What comes next:** the same engine can see what nobody sees today. In this week's data, the defrost heater that blocks La Table Sakura's visit on December 5 is out of stock in both warehouses, yet one sits in another technician's van: crossing every van with the planning turns a rescheduled visit into a hand-over. And the leak checks become a new recurring service line, sold from a list the app already builds (3,818 machines due).


### Questions the jury will ask

1. **Are the amounts real?** They come from the engine on `data/` at request time (links above). Tests pin the knowledge-base figures: 966 invoices / €800,434 never reminded, 305 invoices to issue, invoice page total = engine amount.
2. **Can the model invent an amount?** It can write one, but it cannot send it: `montants_non_sources` (`backend/agent/agent.py`) blocks any euro amount that no tool returned and hands the case to a human with a ticket. The automatic messages use fixed templates with no LLM at all.
3. **What does the app do on its own?** Payment reminders (formal notice included), renewal offers at D-60, quote follow-ups at D+7 and the quotes written by the sales team, from fixed templates filled by the engine. A quote priced by the AI never leaves without a person's name. `RELANCE_AUTO=0` stops every automatic send and puts the messages back in the queues for validation.
4. **What if a customer says "I paid" or "I dispute this invoice"?** The agent pauses or freezes the reminder at once and the invoice leaves the collection queue; a dispute opens a ticket for accounting and never promises a credit note.
5. **What if the LLM providers are down?** The chain moves to the next provider on a quota or server error (Gemini, NVIDIA NIM, Groq); when all are out, the agent says so and opens a ticket for a human.
6. **Why is everything in English?** The jury is English-speaking. Brévane's own data (customer e-mails, technicians' reports) stays in French, and the engine reads it as is.
7. **Is it plug-and-play for another SMB?** Not yet, and we say so: the pattern is reusable, the code is written for Brévane today. See *Plugging in another SMB* in section 4.

---

## 5. AI workflow: how we built it, and how AI runs in the product

### How we built it with AI

```mermaid
flowchart LR
    subgraph R["1 · Research · 10:00–12:00<br/>Rémi + Claude Code (Claude Opus)"]
        direction TB
        RAW["20 raw French exports<br/>Paris: Sellsy + Sage<br/>Lyon: EBP (; + BOM, decimal commas)"] --> AUDIT["audit_brevane.py<br/>recomputes every figure<br/>from the raw files"]
        DOCS["13 memos + 15 interviews"] --> KB
        AUDIT --> KB["KNOWLEDGE_BASE.md<br/>what people say<br/>vs what the data shows"]
    end
    subgraph P["2 · Plan · 12:00–12:25<br/>Quentin + Claude Code (Claude Opus)"]
        direction TB
        PLAN["Two-person implementation plan<br/>shared pydantic + TypeScript contract<br/>explicit file ownership"]
        PLAN --> TFIRST["Tests written first<br/>from the knowledge-base numbers"]
    end
    subgraph B["3 · Parallel build · 12:25–16:20<br/>one Claude Code session (Claude Opus) per builder"]
        direction TB
        PA["Quentin<br/>data loader · client identity<br/>15 agent tools · amount guard<br/>overflow phone line (Vapi) · call-backs<br/>office app · automatic reminders"]
        PB["Rémi<br/>Docker + Railway · outbox<br/>LLM provider chain · invoice pages<br/>customer file · morning brief<br/>planning · checks & warranties"]
        PB --> SUB["3 Claude Code subagents (Claude Opus)<br/>one git worktree each<br/>collection + renewals<br/>invoices to issue · quotes"]
    end
    subgraph V["4 · Verification"]
        direction TB
        TDD["193 pytest tests<br/>966 invoices / €800,434<br/>DSO 72 d · 65 renewals / €85,220<br/>invoice page total = engine amount"]
        TDD --> BUG["A failing test caught a data bug<br/>duplicated row: 109 bills, not 110"]
        BENCH["LLM benchmark on real tool calls<br/>latency + free quotas<br/>→ Gemini, NVIDIA NIM, Groq"]
        UI["Headless Chrome checks<br/>desktop and 390 px"]
    end
    SHIP["5 · Live on Railway<br/>since 13:00<br/>one Docker image<br/>redeployed after each feature<br/>check_submission.py passes"]
    R --> P --> B --> V --> SHIP
```

### How AI runs inside the product

Purple: LLM. Green: a human. Grey: deterministic code, no AI.

```mermaid
flowchart TD
    DATA["Brévane data, loaded at startup<br/>Paris: Sellsy · Sage · Lyon: EBP · planning · stock · fleet"] --> ENG["Deterministic rules engine (Python, no AI)<br/>client identity · contract scope · 2026 price grid<br/>6-week billing · reminder stages · renewals · quote follow-ups · leak checks"]
    subgraph AG["Customer agent"]
        CH["Overflow phone line (Vapi) · customer e-mails"] --> LLM["LLM + 15 tools<br/>Gemini flash-lite → NVIDIA Nemotron → Groq gpt-oss<br/>next provider on quota · Claude when a key is set"]
        LLM --> GUARD["Amount guard<br/>a euro amount no tool returned → blocked, ticket to a human"]
    end
    subgraph CO["Morning work"]
        Q["Queues: invoices · collections · renewals<br/>quotes · quote follow-ups"]
        Q --> AUTO["Automatic batches, no LLM, no click<br/>payment reminders incl. formal notice · renewal offers D-60<br/>quote follow-ups D+7 · quotes written by the team"]
        Q --> DRAFT["Invoices to issue: LLM drafts the e-mail<br/>card figures only, same guard"]
        DRAFT --> HUMAN["Employee rereads and sends"]
        AIQ["Quote priced by the AI<br/>never sent by the AI"] --> APPROVE["A person approves it (name required)<br/>sent with its acceptance link"]
    end
    ENG -- "tool results" --> LLM
    ENG --> Q
    ENG --> FILE["Customer file · planning + parts · leak checks<br/>warranty claims · invoice pages · morning brief"]
    LLM -- "creer_devis" --> AIQ
    LLM -. "payment announced · invoice disputed · quote prioritised" .-> Q
    GUARD --> CB["Call-back card: summary · transcript · prepared quote"]
    CB --> ADV["Advisor calls back"]
    GUARD --> MAILD["Drafted reply, reread by an employee"]
    MAILD --> OUT["Outbox → demo inbox (Resend)<br/>never a real customer"]
    HUMAN --> OUT
    AUTO --> OUT
    APPROVE --> OUT
    CB --> VOL[("Railway volume<br/>call-backs · messages · quotes · queue state")]
    OUT --> VOL
    classDef ai fill:#EDE7F6,stroke:#7E57C2,color:#311B92
    classDef human fill:#E8F5E9,stroke:#43A047,color:#1B5E20
    class LLM,DRAFT ai
    class HUMAN,MAILD,ADV,APPROVE human
```

**Key choices:**
- **Models and roles:** Claude Code with Claude Opus for research, planning, coding and review, in parallel sessions plus subagents. At runtime the LLM only understands and writes: tool calls go to the engine, and a guard rejects any euro amount that no tool returned. Automatic messages (payment reminders, renewal offers, quote follow-ups, the team's quotes) use no LLM at all. Free OpenAI-compatible providers (Gemini, NVIDIA NIM, Groq) chain automatically when one hits its quota; we picked the models by measuring real tool calls, not by reputation.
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
uv run pytest -q                # 193 tests, no network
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
- Call-back cards, sent messages, created quotes, tickets and queue states are saved on a Railway volume (`STATE_DIR`, written within 5 seconds of a change and on shutdown) and reloaded at startup, so a redeploy loses nothing. The demo date is fixed to December 1, 2026, so renewal offers and quote follow-ups dated after it stay « scheduled ».
- Every automatic message goes to the demo inbox, and only while someone has the app open in a browser (robots, webhooks and the health check don't count). `EMAIL_MAX_JOUR` (50 by default) caps the e-mails sent per day, under Resend's free tier (100 a day). On the public deployment, `DEMO_EMAIL_AFFICHEE` replaces the demo address in the interface; run locally, the app shows your own `DEMO_EMAIL`.
- The phone line needs a Vapi account (public key, assistant, number); without it the phone button stays hidden. A real switchboard would forward calls to it only when every advisor is busy.
- The customer e-mails, company names and technicians' reports are Brévane's own data and stay in French; everything the app writes is in English.

---

*All data is synthetic: Brévane Froid & Cuisine and every person, company, SIRET, phone number and e-mail in `data/` are fictional. The app never contacts anyone listed in the data. Hackathon brief: [`docs/`](docs/01-context-and-mission.md).*
