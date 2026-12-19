"""Routes de l'agent client : POST /api/agent, GET /api/demo/clients."""
import functools

from fastapi import APIRouter, HTTPException

from backend import config
from backend.agent.agent import repondre
from backend.engine.data import BrevaneData, get_data, valid_contract
from backend.engine.identity import get_client
from backend.engine.service import account_status, intervention_status
from backend.models import AgentReply, AgentRequest

router = APIRouter()


@router.post("/api/agent", response_model=AgentReply)
async def agent(req: AgentRequest) -> AgentReply:
    if not req.message.strip() or not req.session_id.strip():
        raise HTTPException(status_code=422, detail="message et session_id sont obligatoires")
    if req.client_id and not get_client(get_data(), req.client_id):
        raise HTTPException(status_code=404, detail="client inconnu")
    return await repondre(req)


def _fr_date(iso: str) -> str:
    y, m, d = iso.split("-")
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"][int(m) - 1]
    return f"{int(d)} {mois}"


def _eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


def _is_premium(d: BrevaneData, client_id: str) -> bool:
    return any(e["contrat_id"] and (c := valid_contract(d, e["contrat_id"], config.TODAY)) and c["formule"] == "Premium"
               for e in d.parc_by_client.get(client_id, []))


@functools.cache
def demo_clients() -> list[dict]:
    """6 vrais clients choisis par règle : 3 Paris, 3 Lyon (pièce attendue, Premium, facture en retard, devis à envoyer)."""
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
        cands = sorted({r["client_ref"] for r in d.planif if r["statut"] == "en_attente_piece"
                        and site_of(r["client_ref"]) == site} - taken,
                       key=lambda c: (not _is_premium(d, c), c))
        if cands:
            cid = cands[0]
            visit = next(x for x in intervention_status(d, cid, today) if x["statut"] == "en_attente_piece")
            piece = visit["piece_libelle"] or "pièce commandée"
            extra = " · contrat Premium" if _is_premium(d, cid) else ""
            add(cid, f"Intervention du {_fr_date(visit['date'])} en attente de pièce ({piece}){extra}")

    def premium(site: str) -> None:
        planned = {r["client_ref"] for r in d.planif}
        cands = sorted((c for c in {e["client_ref"] for e in d.parc} - taken
                        if site_of(c) == site and _is_premium(d, c)), key=lambda c: (c not in planned, c))
        if cands:
            cid = cands[0]
            visits = intervention_status(d, cid, today)
            extra = f" · visite prévue le {_fr_date(visits[0]['date'])}" if visits else ""
            add(cid, f"Contrat Premium, dépannage urgent garanti en 4 h{extra}")

    def overdue(site: str) -> None:
        rows = ([(r["client_ref"]) for r in d.fi if not r["date_reglement"]] if site == "Paris"
                else [r["Code client"] for r in d.fl if not r["Réglée le"]])
        for cid in sorted(set(rows) - taken):
            late = [f for f in account_status(d, cid, today)["factures_ouvertes"] if f["jours_retard"] > 0]
            if late and get_client(d, cid):
                add(cid, f"{len(late)} facture(s) en retard, {_eur(sum(f['ttc'] for f in late))} TTC à régler")
                return

    def quote_pending(site: str) -> None:
        rows = sorted((r for r in d.devis if r["statut"] == "a_envoyer" and site_of(r["client_ref"]) == site
                       and r["client_ref"] not in taken), key=lambda r: (r["date_demande"], r["devis_id"]),
                      reverse=True)
        for r in rows:
            if get_client(d, r["client_ref"]):
                add(r["client_ref"], f"Devis « {r['objet']} » demandé le {_fr_date(r['date_demande'])}, pas encore envoyé")
                return

    for step in (awaiting_part, premium, overdue):
        step("Paris")
    for step in (awaiting_part, overdue, quote_pending):
        step("Lyon")
    return chosen


@router.get("/api/demo/clients")
async def demo_clients_route() -> list[dict]:
    return demo_clients()
