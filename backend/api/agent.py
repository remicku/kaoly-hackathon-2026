"""Customer agent routes: POST /api/agent, GET /api/demo/clients, the demo inbox."""
import datetime as D
import functools
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import config
from backend.agent.agent import respond
from backend.engine.data import BrevaneData, get_data, valid_contract
from backend.engine.identity import _fold, get_client
from backend.engine.service import account_status, intervention_status
from backend.models import AgentReply, AgentRequest

router = APIRouter()


@router.post("/api/agent", response_model=AgentReply)
async def agent(req: AgentRequest) -> AgentReply:
    if not req.message.strip() or not req.session_id.strip():
        raise HTTPException(status_code=422, detail="message and session_id are required")
    if req.client_id and not get_client(get_data(), req.client_id):
        raise HTTPException(status_code=404, detail="unknown customer")
    return await respond(req)


def _short_date(iso: str) -> str:
    """'2026-12-03' -> 'December 3'."""
    return f"{D.date.fromisoformat(iso[:10]):%B %-d}"


def _eur(x: float) -> str:
    return f"€{x:,.2f}"


def _is_premium(d: BrevaneData, client_id: str) -> bool:
    return any(e["contrat_id"] and (c := valid_contract(d, e["contrat_id"], config.TODAY)) and c["formule"] == "Premium"
               for e in d.fleet_by_client.get(client_id, []))


@functools.cache
def demo_clients() -> list[dict]:
    """6 real customers picked by rule: 3 in Paris, 3 in Lyon (part awaited, Premium, overdue invoice, quote to send)."""
    d = get_data()
    today = config.TODAY
    chosen: list[dict] = []
    taken: set[str] = set()

    def site_of(cid: str) -> str:
        return "Lyon" if cid.startswith("411LY") else "Paris"

    def add(cid: str, situation: str) -> None:
        ref = get_client(d, cid)
        if ref and cid not in taken:
            taken.add(cid)
            chosen.append({**ref.model_dump(), "situation": situation})

    def awaiting_part(site: str) -> None:
        cands = sorted({r["client_ref"] for r in d.planned_jobs if r["statut"] == "en_attente_piece"
                        and site_of(r["client_ref"]) == site} - taken,
                       key=lambda c: (not _is_premium(d, c), c))
        if cands:
            cid = cands[0]
            visit = next(x for x in intervention_status(d, cid, today) if x["status"] == "en_attente_piece")
            part = visit["part_label"] or "part on order"
            extra = " · Premium contract" if _is_premium(d, cid) else ""
            add(cid, f"Visit on {_short_date(visit['date'])} waiting for a part ({part}){extra}")

    def premium(site: str) -> None:
        planned = {r["client_ref"] for r in d.planned_jobs}
        cands = sorted((c for c in {e["client_ref"] for e in d.fleet} - taken
                        if site_of(c) == site and _is_premium(d, c)), key=lambda c: (c not in planned, c))
        if cands:
            cid = cands[0]
            visits = intervention_status(d, cid, today)
            extra = f" · visit planned on {_short_date(visits[0]['date'])}" if visits else ""
            add(cid, f"Premium contract, urgent breakdown repair guaranteed within 4 hours{extra}")

    def overdue(site: str) -> None:
        rows = ([(r["client_ref"]) for r in d.invoices_paris if not r["date_reglement"]] if site == "Paris"
                else [r["Code client"] for r in d.invoices_lyon if not r["Réglée le"]])
        for cid in sorted(set(rows) - taken):
            late = [f for f in account_status(d, cid, today)["open_invoices"] if f["days_late"] > 0]
            if late and get_client(d, cid):
                add(cid, f"{len(late)} overdue invoice(s), {_eur(sum(f['incl_vat'] for f in late))} incl. VAT to pay")
                return

    def quote_pending(site: str) -> None:
        rows = sorted((r for r in d.quote_rows if r["statut"] == "a_envoyer" and site_of(r["client_ref"]) == site
                       and r["client_ref"] not in taken), key=lambda r: (r["date_demande"], r["devis_id"]),
                      reverse=True)
        for r in rows:
            if get_client(d, r["client_ref"]):
                add(r["client_ref"], f"Quote \"{r['objet']}\" requested on {_short_date(r['date_demande'])}, not sent yet")
                return

    for step in (awaiting_part, premium, overdue):
        step("Paris")
    for step in (awaiting_part, overdue, quote_pending):
        step("Lyon")
    return chosen


@router.get("/api/demo/clients")
async def demo_clients_route() -> list[dict]:
    return demo_clients()


# Customers chasing the after-sales team: the subjects of the dataset's e-mails are in French.
_CHASE = re.compile(r"toujours personne|\?\? technicien|relance", re.I)


@functools.cache
def _client_by_domain() -> dict[str, str]:
    """Sender's domain -> customer (domains repeat the business name; EBP has no e-mail)."""
    d = get_data()
    out: dict[str, str] = {}
    for r in d.clients_paris:
        if r["email"] and "@" in r["email"]:
            out.setdefault(r["email"].split("@", 1)[1].split(".")[0], r["id_client"])
    for r in d.clients_lyon:
        out.setdefault(_fold(r["Nom"]).replace(" ", ""), r["Code"])
    return out


@functools.cache
def demo_emails() -> list[dict]:
    """5 real chase e-mails from customers ("Toujours personne"): 3 to sav@, 2 to sav-lyon@, most recent first,
    preferring customers who have a planned visit."""
    d = get_data()
    by_domain = _client_by_domain()
    today = config.TODAY.isoformat()
    picked: list[dict] = []
    for mailbox, n in (("sav@brevane-fc.fr", 3), ("sav-lyon@brevane-fc.fr", 2)):
        cands = []
        for e in d.emails:
            if (e["boite"] != mailbox or "brevane" in (e["de"] or "") or e["date"] >= today
                    or not _CHASE.search(e["objet"] or "")):
                continue
            cid = by_domain.get((e["de"] or "").split("@")[-1].split(".")[0])
            if cid and get_client(d, cid):
                cands.append((cid in d.planned_by_client, e["date"], e, cid))
        cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
        seen: set[str] = set()
        for _, _, e, cid in cands:
            if cid in seen:
                continue
            seen.add(cid)
            ref = get_client(d, cid)
            picked.append({"id": e["id"], "thread": e["thread"], "mailbox": mailbox, "date": e["date"],
                           "sender": e["de"], "subject": e["objet"], "body": e["corps"].strip(), "client_id": cid,
                           "client_name": ref.name, "site": ref.site})
            if len(seen) == n:
                break
    return picked


@router.get("/api/demo/emails")
async def demo_emails_route() -> list[dict]:
    return demo_emails()


class EmailReply(BaseModel):
    body: str
    subject: str | None = None


@router.post("/api/demo/emails/{message_id}/reply")
async def reply_email(message_id: str, reply: EmailReply):
    """Sends the reply (reread by a person) through the outbox: always redirected to the demo recipient."""
    mail = next((e for e in demo_emails() if e["id"] == message_id), None)
    if mail is None:
        raise HTTPException(status_code=404, detail="unknown message")
    if not reply.body.strip():
        raise HTTPException(status_code=422, detail="empty reply")
    try:
        from backend.outbox import send
    except ImportError:
        raise HTTPException(status_code=503, detail="outbox not available yet")
    subject = reply.subject or (mail["subject"] if mail["subject"].lower().startswith("re:") else f"RE: {mail['subject']}")
    return await send("email", mail["sender"], subject, reply.body)
