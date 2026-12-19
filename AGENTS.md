# AGENTS.md — Brévane 2.0 (team Forward Deployed Builders, Kaoly Hackathon 2026)

Instructions for AI coding agents (Claude Code, Codex, Cursor…) working on this repository. Humans: start with [`README.md`](README.md).

**Live app:** https://brevane-production.up.railway.app (no login). **Demo date:** December 1, 2026 (`DEMO_TODAY`).

## 1. What this project is

The office app for Brévane's Paris and Lyon staff, a company under court safeguard (no hiring, no firing, no investment above €10k). One FastAPI app serves an API and a React build:

- an **overflow phone line** (Vapi) and **e-mail replies** handled by an AI agent with 15 tools on top of the rules engine, which leave call-back cards and drafts for the advisors;
- **morning queues** computed by the engine: invoices to issue, collections, renewals, quotes, quote follow-ups. Most go out automatically from fixed templates;
- a **customer file**, the **week planning** with part status, **leak checks and warranty claims**, and a **morning brief** for management that sets the managers' interview claims against the raw data.

**The rule everything follows:** the AI understands and writes; the deterministic engine computes every amount, date and contract status; a person approves anything the AI priced.

## 2. Read first

1. `README.md`: the product, the 2-minute test path, the business value and the AI workflow chart.
2. `research/KNOWLEDGE_BASE.md`: every verified figure, the business rules and the interviews against the data. `research/audit_brevane.py` recomputes the figures from the raw files.
3. `data/SCHEMA.json` and `data/context-en/`: the 20 raw tables (French columns, Paris `,` / Lyon `;` + BOM) and the English memos and interviews.
4. `docs/superpowers/plans/` and `docs/superpowers/specs/`: the plans we executed.
5. `docs/01…06`: the hackathon brief, rules and judging grid.

## 3. Repository map

| Path | Content |
|---|---|
| `backend/engine/` | deterministic rules engine, no AI: data loader (`data.py`), client identity, service facts, collections, renewals, billing, invoices, quotes, shared follow-ups, interview claims vs data (`reality.py`) |
| `backend/agent/` | agent prompt (`prompt.md`), 15 tools (`tools.py`), agent loop and amount guard (`agent.py`), Vapi phone line, call-back queue, Twilio voice and WhatsApp |
| `backend/api/` | HTTP routes: agent, morning queues (`cockpit.py`), automatic messages (`auto_send.py`), quote and invoice pages, customer file, planning, checks and warranties, morning brief |
| `backend/llm.py`, `backend/llm_compat.py` | Claude client, and the free OpenAI-compatible provider chain (Gemini → NVIDIA NIM → Groq → OpenRouter) |
| `backend/outbox.py` | every outgoing message, always redirected to the demo inbox |
| `backend/state.py` | saves and reloads the app's state on the Railway volume (`STATE_DIR`) |
| `backend/models.py` ↔ `frontend/src/types.ts` | shared data contract (pydantic ↔ TypeScript) |
| `frontend/src/` | React app: `office/` (call-backs, inbox, phone), `cockpit/` (queues), `clients/`, `planning/`, `compliance/`, `brief/`; screen labels in `labels.ts` |
| `tests/` | pytest suite, no network |
| `scripts/` | `deploy_railway.sh`, `check_submission.py` |

## 4. Commands

```bash
cp .env.example .env               # at least one LLM key: GEMINI_API_KEY, NVIDIA_API_KEY or GROQ_API_KEY
uv sync
uv run pytest -q                   # all tests, no network, ~5 s
uv run uvicorn backend.app:app --reload --port 8000
pnpm --dir frontend install && API_TARGET=http://localhost:8000 pnpm --dir frontend dev
pnpm --dir frontend build          # type-check + build, run before any deploy that touches the front
python3 scripts/check_submission.py --url https://brevane-production.up.railway.app
```

**Deploy:** `scripts/deploy_railway.sh` (Railway CLI, builds the `Dockerfile`). `railway up` uploads the **working directory**, not the last commit: when other sessions have uncommitted work in the folder, deploy a clean checkout instead:

```bash
git worktree add --detach /tmp/deploy-main origin/main
npx -y @railway/cli up /tmp/deploy-main --path-as-root --service brevane --ci
git worktree remove /tmp/deploy-main
```

After a deploy, check the live API (`/api/health`, `/api/queues`) before saying it is done.

## 5. Non-negotiable rules

1. **The engine computes, the LLM writes.** Amounts, dates, slots and contract statuses come from `backend/engine/` through a tool. Never let a model compute or invent them. Any new LLM output that reaches a person goes through the amount guard `montants_non_sources` (`backend/agent/agent.py`): a euro amount that no tool returned is blocked and handed to a human.
2. **Automatic messages use fixed templates** filled with the engine's figures, never free LLM text. A quote priced by the AI is never sent without a person's name. `AUTO_SEND=0` stops every automatic send.
3. **Every outgoing message goes through `backend/outbox.py`**, which redirects it to `DEMO_EMAIL`. Never contact a person, company, phone number or address from `data/` (all synthetic, and the rules forbid it).
4. **Paris and Lyon, always.** Lyon files use `;`, a UTF-8 BOM, French decimals (`1 140,00`), mixed dates and 3-letter technician initials. Never drop Lyon to make something work.
5. **The demo date is fixed:** use `config.TODAY` (from `DEMO_TODAY`), never `date.today()`, in the engine and the API.
6. **No fake data, no dead buttons.** Every figure on screen comes from an API call on the real data; a button that cannot do real work right now is removed, not stubbed. No `localhost` URL in the front: relative `/api/...` paths only (FastAPI serves the build).
7. **Tests first, from the knowledge base.** A new engine rule gets a test with the figure from `research/KNOWLEDGE_BASE.md`. When a number disagrees, trace it to the data before touching the test (the 109 vs 110 bills mismatch was a duplicated row in `interventions_idf.csv`).
8. **State that must survive a redeploy** (call-backs, sent messages, quotes, tickets, queue states) is listed in `_snapshot()` in `backend/state.py`. A new mutable store that is not added there is lost at the next deploy.

## 6. Conventions

- **Languages:** everything in the code is in English: identifiers, comments, API fields and routes, environment variables; so are the UI, the README, the agent's answers and every generated message. Brévane's own data stays in French: CSV column names and values (`r["statut"] == "terminee"`), names, e-mails, technicians' reports. Code reads them as data, never as names of its own.
- **No technical identifier on screen:** statuses and enums go through `frontend/src/labels.ts`.
- **Shared contract:** change `backend/models.py` and `frontend/src/types.ts` together.
- **Commits:** Conventional Commits, one concern per commit, docs separate from code.
- **Parallel sessions:** several Claude Code sessions work on this repository at the same time. Pull before editing, stay within the files of your task, and never commit, push or deploy another session's uncommitted changes.

## 7. Environment variables

All documented in [`.env.example`](.env.example). The main ones: one LLM key (`GEMINI_API_KEY`, `NVIDIA_API_KEY`, `GROQ_API_KEY`, or `ANTHROPIC_API_KEY` for Claude), `DEMO_TODAY`, `DEMO_EMAIL` and `RESEND_API_KEY` (demo inbox; `DEMO_EMAIL_DISPLAYED` hides it on the public deployment), `VAPI_*` (phone line), `AUTO_SEND`, `AUTO_SEND_BATCH`, `AUTO_SEND_INTERVAL_MIN` (automatic messages, sent only while someone has the app open), `EMAIL_DAILY_CAP` (daily e-mail cap, 50), `STATE_DIR` (Railway volume; empty in dev and tests).

## 8. Skills

`.agents/skills/` holds the four hackathon skills: `brevane-domain-primer`, `brevane-data-explorer`, `cloud-deploy-fast`, `hackathon-demo-craft`. Load the one that fits the step.
