"""Cockpit du matin : files d'actions calculées par le moteur, brouillon rédigé par l'IA, envoi validé par un humain.

- Factures, recouvrement et renouvellements sont calculés une fois (au premier appel ou au démarrage) ;
  la file devis est relue à chaque appel (l'agent crée des devis à valider en continu).
- Une facture dont le paiement est annoncé ou qui est contestée (followups, via l'agent) sort de la file.
- Le brouillon ne contient que des montants de l'action : le garde-fou de l'agent le vérifie.
- Devis chiffré par l'IA : jamais envoyé sans le nom de la personne qui le valide (409 sinon) ; la validation
  l'envoie, avec un modèle fixe et le lien d'acceptation. Mise en demeure et gros devis en mode manuel : idem.
- Une action n'est « envoyée » que si l'envoi a réellement abouti (outbox.livre).
- Relances de paiement (mise en demeure comprise), propositions de renouvellement, relances de devis et devis
  rédigés par l'ADV (devis.csv, à envoyer) : envoyés seuls (backend/api/relances.py), absentes de la file « à faire » tant que RELANCE_AUTO est actif. Le nom du
  validateur n'est exigé que pour un envoi manuel.
"""
import json
import logging
import os
import threading

import anthropic
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import config, llm, llm_compat, outbox
from backend.agent.agent import montants_non_sources
from backend.engine import billing, invoices, quotes, receivables, renewals
from backend.engine.data import get_data
from backend.engine.followups import is_reminder_blocked
from backend.models import Action, OutboxMessage

log = logging.getLogger(__name__)
router = APIRouter()

FILES = ("factures", "recouvrement", "renouvellements", "devis", "relances")
PREFIX = {"fac": "factures", "rec": "recouvrement", "ren": "renouvellements", "dev": "devis", "rel": "relances"}
AUTO_FILES = ("devis", "recouvrement", "renouvellements", "relances")  # files dont des messages partent seuls
INDEMNITE_FORFAITAIRE_EUR = 40  # art. D441-5 du Code de commerce, mentionnée au palier mise en demeure seulement

_LOCK = threading.Lock()
_STATIC: dict[str, list[Action]] | None = None
_STATE: dict[str, dict] = {}  # id d'action -> champs mis à jour (statut, message)


def warm() -> None:
    """Calcule les files fixes (appelé au démarrage de l'app)."""
    _static()


def _static() -> dict[str, list[Action]]:
    global _STATIC
    with _LOCK:
        if _STATIC is None:
            d, today = get_data(), config.TODAY
            _STATIC = {"factures": billing.billing_actions(d, today),
                       "recouvrement": receivables.collection_actions(d, today),
                       "renouvellements": renewals.renewal_actions(d, today),
                       "relances": quotes.followup_actions(d, today)}
    return _STATIC


def _queue(file: str) -> list[Action]:
    acts = quotes.quote_actions(get_data(), config.TODAY) if file == "devis" else _static()[file]
    if file == "recouvrement":
        acts = [a for a in acts if not is_reminder_blocked(a.sources["facture"], config.TODAY)]
    return [a.model_copy(update=_STATE[a.id]) if a.id in _STATE else a for a in acts]


def _find(action_id: str) -> Action:
    file = PREFIX.get(action_id.split("-", 1)[0])
    a = next((x for x in _queue(file) if x.id == action_id), None) if file else None
    if a is None:
        raise HTTPException(404, "Action not found (already handled or removed from the queue).")
    return a


def _jours_retard(a: Action) -> int:
    return (config.TODAY - a.echeance).days if a.echeance else 0


def _palier(a: Action) -> str | None:
    if a.file != "recouvrement" or _jours_retard(a) < 1:
        return None
    return receivables.reminder_step(_jours_retard(a))


def validation_requise(a: Action) -> str | None:
    """Pourquoi cette action ne part pas sans un nom de validateur (None si elle peut partir)."""
    if _palier(a) == "mise_en_demeure":
        return "formal notice"
    if a.file == "devis":
        if _devis_ia(a):
            return "quote prepared by the AI"
        if a.montant_eur > config.QUOTE_AUTO_SEND_MAX_HT:
            return f"quote above €{config.QUOTE_AUTO_SEND_MAX_HT:,.0f} excl. VAT"
    return None


def _devis_ia(a: Action):
    """Le devis chiffré par l'IA derrière une action de la file devis (None pour un devis rédigé par l'ADV)."""
    return quotes.get_quote(a.sources.get("devis", "")) if a.file == "devis" else None


def relance_auto_active() -> bool:
    return os.environ.get("RELANCE_AUTO", "1").strip().lower() not in ("0", "non", "false", "off")


def file_auto(file: str) -> bool:
    return relance_auto_active() and file in AUTO_FILES


def part_seule(a: Action) -> bool:
    """Message envoyé sans humain : relance de paiement (tous paliers), renouvellement, relance de devis, devis
    rédigé par l'ADV. Un devis chiffré par l'IA attend toujours un humain."""
    return file_auto(a.file) and _devis_ia(a) is None


# ------------------------------------------------------------------ lecture

@router.get("/api/actions", response_model=list[Action])
def list_actions(file: str, limit: int = 50, statut: str = "a_faire") -> list[Action]:
    """Une file, dans l'ordre du moteur. statut=a_faire (défaut), envoye, ignore, ou tout.
    statut=tout sur une file automatique : messages partis d'abord, puis ceux à venir, puis les exclus."""
    if file not in FILES:
        raise HTTPException(400, f"Unknown queue: {file}. Queues: {', '.join(FILES)}.")
    acts = _queue(file)
    if statut != "tout":
        acts = [a for a in acts if a.statut == statut]
    elif file_auto(file):  # à valider par un humain, puis partis, puis à venir seuls, puis exclus
        rang = {"envoye": 1, "ignore": 3}
        acts = sorted(acts, key=lambda a: rang.get(a.statut, 2 if part_seule(a) else 0))
    if statut == "a_faire":
        acts = [a for a in acts if not part_seule(a)]
    return [a.model_copy(update={"auto": part_seule(a)}) for a in acts[:max(1, min(limit, 500))]]


@router.get("/api/queues")
def queues() -> list[dict]:
    """Compteur et somme de chaque file (actions à faire par un humain), et relances parties seules en attente."""
    out = []
    for f in FILES:
        tous = [a for a in _queue(f) if a.statut == "a_faire"]
        acts = [a for a in tous if not part_seule(a)]
        out.append({"file": f, "nb": len(acts), "montant_eur": round(sum(a.montant_eur for a in acts), 2),
                    "validation": sum(1 for a in acts if validation_requise(a)), "auto": len(tous) - len(acts),
                    "automatique": file_auto(f), "total": len(_queue(f))})
    return out


@router.get("/api/actions/{action_id}/rules")
def action_rules(action_id: str) -> dict:
    """Ce que l'interface doit savoir avant l'envoi : palier, validation humaine requise."""
    from backend.api import relances  # import tardif : relances importe ce module

    a = _find(action_id)
    return {"palier": _palier(a), "jours_retard": _jours_retard(a) if a.file == "recouvrement" else None,
            "validation_requise": None if part_seule(a) else validation_requise(a),
            "destinataire_prevu": a.client.email, "automatique": part_seule(a), "auto": relances.apercu(a),
            "modele": modele_devis_ia(a)}


def modele_devis_ia(a: Action) -> str | None:
    """E-mail fixe d'un devis chiffré par l'IA, prêt à valider (le lien d'acceptation est ajouté à l'envoi)."""
    q = _devis_ia(a)
    if q is None or a.statut != "a_faire":
        return None
    return (f"Subject: Your Brévane quote {q.id}\n\nHello,\n\nAs discussed, here is your quote {q.id}: "
            f"{_eur(q.total_ht)} excl. VAT, {_eur(q.total_ttc)} incl. VAT."
            + (" Equipment replacement prices are an estimate, confirmed after a site visit." if q.estimation else "")
            + "\n\nYou can review and accept it in one click with the link below. For any question, just reply "
            "to this e-mail.\n\nKind regards,\nSales administration, Brévane")


# ------------------------------------------------------------------ brouillon

_TON = {
    "recouvrement": (
        "Payment reminder. Tone by stage: \"courteous\" = simple friendly reminder; \"reminder\" = firm and "
        "polite; \"call\" = offer a phone conversation to settle the matter; \"formal notice\" = formal, "
        "asks for payment within 8 days and recalls the fixed recovery fee of €40 and the late-payment penalties "
        "under article L441-10 of the French Commercial Code. Mention the fee and article L441-10 ONLY AT THE "
        "formal notice stage. If the customer belongs to a chain, stay cordial, no threats, and offer to go "
        "through head office."),
    "renouvellements": (
        "Maintenance contract renewal offer before it expires: thank the customer, recall the plan and the annual "
        "price, the expiry date, and the recommended plan if it differs."),
    "relances": (
        "Friendly follow-up on a quote sent and still unanswered: recall what it covers, the amount excl. VAT, the "
        "date it was sent and how long it stays valid; if it has expired, offer an updated quote."),
    "factures": (
        "Sending a service invoice: recall the date and nature of the visit, the total excl. VAT, the total "
        "incl. VAT and the payment due date from the context, and say the detailed invoice can be viewed through "
        "the link placed below the signature (do not write the link yourself, do not mention any attachment)."),
    "devis": (
        "Sending a quote: what the quote covers, amount excl. VAT, valid 30 days, and an invitation to accept it "
        "soon so the work can be scheduled."),
}

SYSTEME = (
    "You write a professional e-mail in English for Brévane (refrigeration and professional kitchen maintenance, "
    "Paris and Lyon), on behalf of the sales administration team. Polite, short sentences, no jargon. Use ONLY "
    "the amounts, dates and references from the context, written exactly as given with the euro sign; never "
    "invent an amount, rate, discount or payment term. Never mention a technical identifier or a context field "
    "name. Exact format: a first line \"Subject: …\", a blank line, then the body, signed \"Sales "
    "administration, Brévane\". The \"explication_interne\" field is there to understand the "
    "situation: do not copy it and never quote an internal statistic (acceptance rate, number of breakdowns, "
    "days waited)."
)


def _eur(x: float) -> str:
    """1176.38 -> '€1,176.38' (format anglais, recopié tel quel par le modèle)."""
    return f"€{x:,.2f}"


def _date(d) -> str | None:
    return d.strftime("%B %-d, %Y") if d else None


def _contexte(a: Action) -> dict:
    ctx = {"date_du_jour": _date(config.TODAY),
           "client": {"nom": a.client.nom, "enseigne": a.client.enseigne, "site": a.client.site},
           "objet_action": a.titre,
           "montant": _eur(a.montant_eur) + (" incl. VAT" if a.file == "recouvrement" else " excl. VAT"),
           "echeance": _date(a.echeance),
           "references": {k: v for k, v in a.sources.items() if k != "fichier"},
           "explication_interne": a.raison}
    if a.file == "factures":
        f = invoices.build_invoice(get_data(), a.sources["intervention"], config.TODAY)
        if f:
            ctx.update(facture={"numero": f.numero, "total_ht": _eur(f.total_ht) + " excl. VAT",
                                "total_ttc": _eur(f.total_ttc) + " incl. VAT", "echeance_paiement": _date(f.echeance)})
    palier = _palier(a)
    if palier:
        ctx.update(palier=receivables.STEP_LABELS.get(palier, palier), jours_de_retard=_jours_retard(a))
        if palier == "mise_en_demeure":
            ctx["indemnite_forfaitaire"] = _eur(INDEMNITE_FORFAITAIRE_EUR)
    return ctx


class Brouillon(BaseModel):
    objet: str
    corps: str


def _split(texte: str, a: Action) -> Brouillon:
    lignes = texte.strip().splitlines()
    if lignes and lignes[0].lower().lstrip("*# ").startswith(("subject", "objet")):
        objet = lignes[0].split(":", 1)[-1].strip(" *")
        corps = "\n".join(lignes[1:]).strip()
    else:
        objet, corps = a.titre, texte.strip()
    return Brouillon(objet=objet or a.titre, corps=corps)


@router.post("/api/actions/{action_id}/draft", response_model=Action)
async def draft(action_id: str) -> Action:
    a = _find(action_id)
    ctx = _contexte(a)
    sources = [json.dumps(ctx, ensure_ascii=False)]
    consigne = f"{SYSTEME}\n\n{_TON[a.file]}"
    bad: list[str] = []
    for essai in range(2):
        try:
            texte = await llm.rediger(consigne + ("\n\nWARNING: your previous draft quoted amounts "
                                                  f"missing from the context ({', '.join(bad)}). Start again without them."
                                                  if essai else ""),
                                      json.dumps(ctx, ensure_ascii=False, indent=1), max_tokens=1200)
        except (anthropic.APIError, TypeError, llm_compat.LLMUnavailable) as e:
            log.warning("cockpit draft: LLM unavailable (%s)", type(e).__name__)
            raise HTTPException(503, "The drafting assistant is briefly unavailable. "
                                     "Try again in a minute, or write the message yourself.")
        if not texte.strip():
            continue
        bad = montants_non_sources(texte, sources)
        if not bad:
            b = _split(texte, a)
            message = f"Subject: {b.objet}\n\n{b.corps}"
            _STATE.setdefault(a.id, {})["message"] = message
            return a.model_copy(update={"message": message})
    raise HTTPException(422, "The proposed draft quoted an amount the engine could not verify"
                             + (f" ({', '.join(bad)})" if bad else "") + ": it was blocked. Prepare it again.")


# ------------------------------------------------------------------ envoi / ignorer

class Envoi(BaseModel):
    message: str | None = None
    valide_par: str | None = None


@router.post("/api/actions/{action_id}/send", response_model=OutboxMessage)
async def send(action_id: str, body: Envoi | None = None) -> OutboxMessage:
    body = body or Envoi()
    a = _find(action_id)
    if a.statut == "envoye":
        raise HTTPException(409, "This action has already been sent.")
    motif = validation_requise(a)
    if motif and not (body.valide_par or "").strip():
        raise HTTPException(409, f"Human approval required ({motif}): enter your name to send.")
    texte = (body.message or a.message or modele_devis_ia(a) or "").strip()
    if not texte:
        raise HTTPException(400, "Prepare or type the message before sending.")
    b = _split(texte, a)
    corps = b.corps
    q = quotes.get_quote(a.sources.get("devis", "")) if a.file == "devis" else None
    if q and config.PUBLIC_URL:
        corps += f"\n\nView and accept the quote: {config.PUBLIC_URL}/devis/{q.id}"
    if a.file == "factures" and config.PUBLIC_URL:
        corps += f"\n\nYour detailed invoice: {config.PUBLIC_URL}/facture/{a.sources['intervention']}"
    m = await outbox.send("email", a.client.email or "unknown customer address", b.objet, corps, action_id=a.id)
    state = _STATE.setdefault(a.id, {})
    state["message"] = texte
    if m.livre:
        state["statut"] = "envoye"
        if q and q.statut != "accepte":
            quotes.save_quote(q.model_copy(update={"statut": "envoye"}))
    if motif:
        log.info("cockpit: %s %s validé par %s", a.id, motif, body.valide_par.strip())
    return m


@router.post("/api/actions/{action_id}/ignore", response_model=Action)
def ignore(action_id: str) -> Action:
    a = _find(action_id)
    _STATE.setdefault(a.id, {})["statut"] = "ignore"
    return a.model_copy(update={"statut": "ignore"})


@router.post("/api/actions/{action_id}/restore", response_model=Action)
def restore(action_id: str) -> Action:
    a = _find(action_id)
    _STATE.setdefault(a.id, {})["statut"] = "a_faire"
    return a.model_copy(update={"statut": "a_faire"})
