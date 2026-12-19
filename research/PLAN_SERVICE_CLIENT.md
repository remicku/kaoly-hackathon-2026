> Work plan: automating customer service and sales administration (calls, quotes, follow-ups, invoices, renewals, collection). Figures from [KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md), reproducible with `audit_brevane.py`. Written before the build; the names below are those of the plan, the code then used its own (see the README).

# Plan: "Brévane 2.0: customer service and sales administration that run on their own"

## Context

The CEO asks: *"Can AI absorb the load of customer service and sales administration?"*. The 2 positions requested (customer service, sales administration) were **refused** by the court administrator, and the court expects **cash from the first half of 2027**.
The data (see [research/KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md) §6.3, 6.6–6.8) shows that the 6 flows to automate are **known rules applied too late or by nobody**:

| Flow | Leak in figures (reproducible with `research/audit_brevane.py`) |
|---|---|
| Calls | 93,113 calls, 14.8% lost (32% on Mondays 8–10 a.m.), **≥ 25% = "when is he coming?"**, 42.5% of callers not identified, 44% of after-sales e-mails are chasers. Accounting and Sales queues: 4,880 calls, ≈ 12% not answered; at least 2,950 answered calls are about a quote or an invoice |
| Quotes | Sent in 5–7 d (median). Accepted **42% if ≤ 2 d against 27% if > 14 d**. 1,979 quotes without an answer never followed up. Quote requested by a technician: 8 d after the visit |
| Follow-ups | No process for quotes, no proactive information to the customer |
| Invoices | **306 job sheets still billable (≈ €64k)** before the 6-week limit. Lyon: 8 d to type a job sheet in again, then 15 d to invoice |
| Renewals | **84% renewed with the offer, 33% without**. 65 contracts expiring within 90 d (€85k/year) |
| Collection | **966 overdue invoices never chased (€800k)**. Real payment time 72 d; at 50 d → **≈ €1.06M of cash** |

Choices made: **two pillars of equal weight** on the same rules engine:
1. **Customer agent** (phone/voice + WhatsApp + e-mail);
2. **Morning cockpit**: a queue of ready actions, approved in 1 click (quotes, follow-ups, invoices, renewals, collection).

---

## Architecture (a single deployed app)

```
data/*.csv|jsonl ──► Ingestion (Paris + Lyon, normalised) ──► in-memory SQLite at startup
                                    │
                          RULES ENGINE (deterministic, Python)
     customer identity · contract/scope (fleet) · 2026 rates · due dates · 6 weeks · stages
                │                                         │
        CUSTOMER AGENT (LLM + tools)               ACTION GENERATORS (cockpit)
   web chat + mic · WhatsApp (Twilio)        quotes · follow-ups · invoices · renewals · collection
                │                                         │
                └──────────► OUTBOX (visible log + real sending to the demo recipient) ◄──┘
```

- **Stack** (global CLAUDE.md): FastAPI (uv, async, httpx) + Vite/React/TS. **A single Docker container**: FastAPI serves the front build → no CORS, no localhost URL.

### Free hosting: Hugging Face Spaces (Docker)
| Option | Free? | For us |
|---|---|---|
| **Hugging Face Spaces, Docker SDK** (choice) | Yes, without a credit card | 2 vCPU, **16 GB of RAM**; public HTTPS URL `https://<user>-<space>.hf.space`; sleeps only after **48 h** without a visit, so no cold start during judging; secrets (API key) in the Space settings; Twilio webhook possible |
| Render (free plan, as a backup) | Yes | 512 MB of RAM; **sleeps after 15 min**, with ≈ 1 min to wake up: risk that the automatic checker hits a timeout |
| Railway, Fly.io | No (trial credit only) | ruled out |
| Vercel | Yes for the front | Python functions too limited to load 47 MB of data; ruled out |

- **Deployment**: a 2-stage `Dockerfile` (Vite build, then Python + uv, `uvicorn backend.app:app --host 0.0.0.0 --port 7860`). Upload with `hf upload` (`hf-cli` skill), which handles the 2 files over 10 MB (`interventions_idf.csv`, `courriels.jsonl`). The public GitHub repository stays the source; the Space is a copy.
- **Fast startup**: at Docker build time, a script precomputes the data (CSV → SQLite + action queues) so the app answers in less than 2 s when it wakes up.
- **What isn't free**: calls to the Claude API (a few euros for the day; identical answers cached) and Twilio, covered by the free trial credit (WhatsApp sandbox). Demo e-mail: the team's Gmail SMTP or Resend (free plan).
- **To check from 10:30 a.m.**: the `.hf.space` URL opens in a private window without a Hugging Face account, and `check_submission.py` accepts it.
- **LLM**: Claude through the Anthropic SDK, model and keys in environment variables (`ANTHROPIC_MODEL`, `ANTHROPIC_API_KEY`). Load the `claude-api` skill before writing that code (tool use).
- **Key principle, to show in the UI and the diagram**: *the AI understands and writes; amounts, dates and contract statuses come from the rules engine.* The LLM never invents a figure.

### Reuse what exists
- [research/audit_brevane.py](audit_brevane.py): `rd_ly`, `num`, `day`, `minutes`, `labor`, `contract_end`, `valid_contract`, `client_contract`, `expected_paris`, `expected_lyon`, `paris_plan`, `lyon_plan`, `business_hours`, and the logic of the `billing`, `contracts`, `quotes`, `receivables`, `calls` sections. → extract into `backend/engine/` (instead of rewriting), with tests that find the KB's figures again (306 / €64k, 966 / €800k, 65 / €85k).
- [examples/load_data.py](../examples/load_data.py): `parse_french_number`, `parse_lyon_duration_minutes`, `load_csv`, `iter_jsonl`.

### Files to create (structure)
- `backend/app.py` (FastAPI, `/api/...` routes, serves `frontend/dist`)
- `backend/engine/{load,identity,contracts,pricing,receivables,renewals,quotes,billing}.py`
- `backend/agent/{tools,agent,channels}.py` (the agent's tools, tool use loop, web/WhatsApp adapters)
- `backend/outbox.py` (every message goes through here)
- `frontend/src/`: `Cockpit`, `AgentConsole` (chat + mic), `ActionCard`, `ImpactBar`
- `tests/` (pytest on the engine), `README.md` (URL, demo, AI diagram in Mermaid at the top)

---

## Pillar 1: customer agent (calls, WhatsApp, e-mails)

**What the agent handles** (a single number, a single agent, which recognises the request and routes it):

| Call reason | Volume over 2 years (lower bound: 30% of reasons are empty) | What the agent does |
|---|---|---|
| "When is the technician coming?" | ≥ 25% of answered calls | Time slot, status, expected part, time guaranteed by the contract |
| New breakdown | 12,240 | Creates the request with the priority, the contract's deadline and the quoted price |
| **Quote** | 1,040 "quote" calls + notes "chasing the quote" (240), "quote not received" (236), "wants the quote before Friday" (290) | See below |
| **Invoice** | 1,323 "invoice" calls + notes "payment in progress" (247), "disputes the invoice" (240), "says he is under contract" (160), "asks for a copy" (131) | See below |
| Refrigerant check certificate | 1,084 | Status of the check, otherwise an offer at the official rate |

**Calls about a quote**
- *"I want a quote"*: the agent qualifies the need (equipment from the fleet, repair, replacement or contract), then calls `create_quote`. The quote goes out during the call, by e-mail or WhatsApp. Above the threshold, it goes to sales administration for approval, with a time announced to the customer.
- *"Did you send my quote?"*: the agent reads `devis.csv` (status, send date, amount). If it was sent, it sends it again right away; if it is still to send, it moves it to the top of the sales admin queue with the deadline the customer gave ("before Friday").
- *"I accept the quote"*: the acceptance is recorded, and the visit or the part order is offered.

**Calls about an invoice**
- *"Send me a copy"*: the invoice (Sage or EBP) is sent again right away.
- *"How much do I owe you?" / "I've paid"*: the agent gives the open invoices, their due dates and the amount left. If the customer announces a payment, the collection reminder is **paused** for a few days and collection is told.
- *"I dispute this, I'm under contract"*: the agent checks in the fleet file whether the equipment is covered and what the plan includes, then explains the disputed line. It **issues no credit note**: it passes a ticket with its diagnosis (invoice, contract, line in question) to accounting and the reminders for that invoice are frozen. There is no "wrong invoices" queue in the cockpit.
- *"Can I pay in instalments?"*: never decided by the agent; passed on to collection with the context.

**The agent's tools** (deterministic functions; names of the plan, final names in `backend/agent/tools.py`):
1. `identify_customer(phone | name | chain | SIRET)`: Sellsy + EBP, merging SIRET duplicates (excluding empty SIRET numbers), handling the 37 Lyon customers created again in Sellsy.
2. `get_visit_status(customer)`: reads `interventions_planifiees.csv` (time slot, status, expected part). Answers "when is he coming?".
3. `get_contract_coverage(customer, equipment)`: plan, real scope read in the **fleet file**, guaranteed time (Premium 4 h, Confort 24 h, Essentiel 48 h).
4. `create_service_request(customer, equipment, symptom)`: priority + computed **contractual deadline**, quoted price (€79 + €92/h, or "included in your contract").
5. `get_account_status(customer)`: open invoices, due dates, reminders already sent, pending quotes.
6. `create_quote(customer, need)`: priced customer quote (see pillar 2, "Customer quote").
7. `get_quote_status(customer | number)`: where a quote stands; send it again or move it up the sales admin queue.
8. `send_invoice_copy(number)`: copy by e-mail or WhatsApp (to the demo recipient).
9. `report_payment(customer, invoice)`: pauses the reminders and tells collection.
10. `open_ticket(team, summary, source ids)`: dispute, payment plan, request outside the rules.
11. `get_leak_check_status` (1,084 calls ask for it): status of the check, otherwise an offer of a check at the official rate.

**Channels**
- **Web chat + mic in the page** (Web Speech API, free): that's what the jury tests in 1 click.
- **A real WhatsApp bot** through the **Twilio WhatsApp Sandbox**, plugged into the same `/api/agent`: ≈ 45–60 min once the backend is deployed (webhook + signature + 1 adapter). See the detailed answer below.
- **E-mails**: replay real `sav@` / `sav-lyon@` threads of the dataset ("Toujours personne ??", still nobody) → draft reply in 1 click.

**Human escalation**: P1 breakdown, invoice dispute, payment plan request, quote above the threshold, angry customer, or ≥ 2 failed identifications → ticket passed to the advisor with the summary already written.

## Pillar 2: morning cockpit (5 queues on the same engine)

Each action card shows **the real customer, the real amount, the source ids** (invoice, contract, job sheet), the text generated by the AI, and two buttons: **Approve and send** and **Edit**. At the top of the page, an impact bar computed live: € recoverable, hours freed.

| Queue | Rule applied | Action generated |
|---|---|---|
| **Invoices to issue** | Job sheet without an invoice, < 6 weeks. Lyon: matching by customer + date for the 1,721 invoices without a job sheet reference | Precomputed invoice (2026 rate card × contract × fleet scope) |
| **Collection** | Overdue and `nb_relances = 0` first; stages D+1 courteous e-mail, D+15 reminder, D+30 call, D+45 formal notice (human approval required) | E-mail per stage; a different tone for **chains** (head office contact, no threats) |
| **Renewals** | Renewal on request (signed since 2023), expiry = `dernier_renouvellement` (or `date_debut`) + 1 year, **sent at D−60** | Offer + recommended plan based on the real breakdowns (e.g. Essentiel → Confort) |
| **Customer quotes** | See below | Quote ready to send to the customer |
| **Follow-ups** | Customer quote sent without an answer at D+3 / D+7; customer request left without news | Personalised follow-up (e-mail or WhatsApp) |

### Customer quote (the quote the customer receives)
A customer asks for a price on the phone, on WhatsApp or by e-mail ("how much to change my compressor?", "I want a contract") → they receive **a real priced quote, in minutes instead of 5–7 d**.
- **Inputs**: the customer's request (through the agent) or a pending request in `devis.csv` (`a_envoyer`), plus the customer, their equipment fleet and their contract.
- **Deterministic pricing**:
  - **repair**: parts at catalogue price (`catalogue_pieces.csv`), labour €92 or €86/h, call-out €79 or €69, with what is **included in their contract** deducted;
  - **maintenance contract**: €480 / €890 / €1,450 + a price per piece of equipment really in their fleet, with the comparison "you spent €X without a contract over 12 months";
  - **equipment replacement**: no appliance catalogue in the data, so a range drawn from accepted quotes of the same type (`objet`), shown as such ("based on N similar quotes").
- **Output**: a readable quote (web page or PDF) with lines, excl./incl. VAT, validity, an "I accept" link. Accepting updates the status, visible in the cockpit.
- **Approval**: below a threshold (e.g. €1,500 excl. VAT), sent directly by the agent; above, a card in the cockpit for sales administration to approve.
- **Argument in figures**: 42% accepted if sent within ≤ 2 d against 27% beyond 14 d; 66 messages "no answer by Friday, we'll go with a competitor".

**The thread to show**: the same brain serves the customer and the office. What the customer asks the agent (quote, contract) appears in the cockpit, and what the office approves goes to the customer.

---

## Traps (and how to avoid them)

**Disqualification / judging**
1. **Fake figures**: no hard-coded KPI. Everything is computed at startup from the CSV files, and each card shows its source ids. No `setTimeout` faking the AI.
2. **Dead buttons**: "Send" must really send: a line in the visible **outbox**, plus real sending (e-mail / WhatsApp) to a **demo recipient** set in `.env`.
3. **Contacting real people**: the data is synthetic but the e-mails or phone numbers may exist. **Every message is redirected** to `DEMO_RECIPIENT_*`, never to the dataset's contact. To be shown clearly in the UI ("demo mode: sent to …").
4. **Localhost**: deploy the skeleton before 11:30 a.m.; `scripts/check_submission.py` at 5 p.m.
5. **No login wall**: the home page gives 2 entries, "I'm a customer" and "I'm at the office".

**Data**
6. **Reference date**: the planning covers December 1 to 5, 2026, the export is dated 12/01. Freeze a "today" `DEMO_TODAY=2026-12-02` (environment variable), **shown** in the UI. Otherwise "when is he coming?" returns nothing, and due dates and delays are wrong.
7. **Lyon**: `;`, BOM, `1 140,00`, `dd/mm/yy` dates, invoices without a job sheet reference → matching required, otherwise Lyon's missed invoicing is overestimated by a factor of 2 to 3.
8. **Contract**: the scope is read in `parc_equipements.contrat_id`, not "the customer has a contract". `date_fin` is empty for active contracts.
9. **Duplicates**: 53 duplicate SIRET numbers; exclude empty SIRET numbers. The agent must handle "I have two accounts".
10. **Unknown caller** (42.5%): the agent must be able to identify the customer by name, chain, address or job sheet number.

**AI / product**
11. **Hallucinated amount or clause**: amounts from the tools only; clauses come from `conditions_contrats_2026.md` and `grille_tarifaire_2026.md` (quoted). Guard: if the answer contains an amount missing from the tool outputs → refused.
12. **Cost and latency**: don't generate 966 e-mails at load time. Texts are generated **when a card is opened**, and the queue is filled by rules.
13. **Sensitive collection**: the formal notice is never automatic (human approval). Chains threaten to leave: a dedicated strategy. Mention the €40 fixed recovery fee and the late-payment penalties (art. L441-10 of the French Commercial Code) at the formal notice stage only. The safeguard proceedings freeze **Brévane's debts**, not its receivables: chasing is legitimate.
14. **Automatic renewal**: contracts signed before 2023 → no offer to send. Don't inflate the queue.
15. **Social message**: we do **not** talk about replacing people (commitment: no layoffs). We talk about **absorbing the load of the 2 refused positions** and giving time back to preventive visits and outbound calls.
16. **Scattering**: 6 flows × 2 people. The engine first, then a generic `ActionCard` component reused by the 5 queues.

## Answer: is a real WhatsApp bot much longer?

**No, if the agent is already a deployed API: count ≈ 45–60 min.** But there are 3 constraints:
- **Twilio Sandbox** (recommended): set up in 15 min, webhook to `https://<space>.hf.space/api/whatsapp`. **Each tester must first send "join xxx"** to the sandbox number. The online jury won't necessarily do it, so the web chat stays the main entry, and WhatsApp is the highlight of the live demo (on your phone, projected).
- **Meta Cloud API** directly: test number limited to **5 recipients verified by hand**, 24 h token, business verification too long → to avoid today.
- **Identity**: your number isn't one of the dataset's customers. You need a demo table `team number → real customer of the dataset` (e.g. a Premium customer with a visit waiting for a part), **shown as such**.

→ To do **at 2:30 p.m., only if the web agent works end to end**. Same brain, 2 channels: that's precisely what demonstrates "beyond the chatbot".

---

## What to highlight at the hackathon

1. **Money and cash, in live figures** (30 points of business value): **€1.06M** of cash through collection (exactly what the court asks for the first half), €85k of renewals, €64k billable right away, and quotes sent in minutes (42% accepted instead of 27–34%).
2. **Capacity, without hiring or layoffs**: hours freed, computed from the interviews and the data. For instance, 20 calls back to the scheduler a day × 3 min, 40 contract checks × 1–2 min, 3 h a day of e-mail reminders, 1 h a day of "quote not received" → ≈ **the 2 refused positions**.
3. **Interviews against data** (explicit bonus): the CFO believes 50 d, it's **72 d**; "half of the calls" → **≥ 25%**; "the small invoices, I never get to them" → 57% chased against 61% for large ones; "our quotes went out in 48 h" → **5–7 d for 2 years**. To show in the app, next to each queue.
4. **Creativity**: an agent that **acts** (creates the request, computes the price, sends), multichannel (voice, WhatsApp, e-mail), and a customer who gets their priced quote during the conversation.
5. **Paris and Lyon** both handled, visibly (a Lyon customer in the demo).
6. **AI diagram** (10 points): building (Claude Code agents, skills, audit script, verification tests) and product (data → rules engine → LLM agent + tools → a person who approves → outbox).

**Demo scenario (2 min)**: a Lyon Premium customer writes on WhatsApp "toujours personne ??" (still nobody??) → the agent identifies them, sees the visit waiting for a part, answers with the time slot and flags the 4 h deadline missed → the customer asks "and to change the machine, how much is it?" → **priced quote received in WhatsApp**, accepted in one click → we switch to the cockpit: the accepted quote appears, their overdue invoice has its reminder ready, their contract is about to expire → renewal offer in 1 click → impact bar. The real case will be picked by script from the data (a customer present at the same time in the planning, the overdue invoices and the renewals within 90 d).

## Schedule (10:00 a.m. → 5:30 p.m.)

| Time | Person A (backend / engine) | Person B (front / channels) |
|---|---|---|
| 10–11:30 a.m. | Extract the engine from `audit_brevane.py` + tests that find the KB's figures again | Vite + FastAPI skeleton **deployed on Hugging Face Spaces** |
| 11:30 a.m.–1:30 p.m. | The agent's tools + Claude tool use loop | Cockpit: `ActionCard`, collection and renewals queues |
| 1:30–3 p.m. | Customer quote generator (pricing + "I accept" page) and invoices to issue + outbox | Agent console (chat + mic), invoices and quotes queues |
| 3–4 p.m. | Twilio WhatsApp (if everything else works) | Impact bar, "interviews against data" panel, anti-slop pass |
| 4–4:45 p.m. | Pick the demo case, mobile test, private window | Mermaid diagram + README |
| 4:45–5:30 p.m. | `check_submission.py`, record the video, BuilderBase submission | same |

## Verification

- `uv run pytest`: the engine finds the KB's figures again (966 / €800k, 65 / €85k, 306 / €64k) within ±1%, and customer identity is tested on a known SIRET duplicate and a Lyon customer. Pricing a repair quote is checked by hand against the 2026 rate card (customer without a contract, Confort customer).
- `curl` on the `.hf.space` URL: `/api/agent` with "how much to change my compressor?" → a quote with lines from the catalogue; "did you send my quote?" for a customer who has an `a_envoyer` quote → the right status and moved up the sales admin queue; "I dispute this, I'm under contract" → a diagnosis on the real invoice and an accounting ticket, without a credit note; `/api/agent` with "when is the technician coming?" for a customer of the planning → an answer with the real time slot; `/api/actions?queue=collection` → cards with real ids.
- WhatsApp: a message from the team's phone → an answer from the same agent (video capture).
- Click on "Send" → a line in the outbox + an e-mail or WhatsApp received by the demo recipient.
- Private window, on desktop and mobile (390 px): no console error, no dead button, no `snake_case` displayed.
- `python3 scripts/check_submission.py --url <URL>` at 5:00 p.m.
