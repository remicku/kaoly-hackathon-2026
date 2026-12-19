"""Cockpit du matin : files d'actions calculées par le moteur, brouillon rédigé par l'IA, envoi validé par un humain.

- Factures, recouvrement et renouvellements sont calculés une fois (au premier appel ou au démarrage) ;
  la file devis est relue à chaque appel (l'agent crée des devis à valider en continu).
- Une facture dont le paiement est annoncé ou qui est contestée (followups, via l'agent) sort de la file.
- Le brouillon ne contient que des montants de l'action : le garde-fou de l'agent le vérifie.
- Mise en demeure et devis au-dessus du seuil : jamais sans le nom de la personne qui valide (409 sinon).
- Une action n'est « envoyée » que si l'envoi a réellement abouti (outbox.livre).
- Relances de paiement, mise en demeure comprise : envoyées seules (backend/api/relances.py), absentes de la
  file « à faire » tant que RELANCE_AUTO est actif. Le nom du validateur n'est exigé que pour un envoi manuel.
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

FILES = ("factures", "recouvrement", "renouvellements", "devis")
PREFIX = {"fac": "factures", "rec": "recouvrement", "ren": "renouvellements", "dev": "devis"}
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
                       "renouvellements": renewals.renewal_actions(d, today)}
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
        raise HTTPException(404, "Action introuvable (déjà traitée ou retirée de la file).")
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
        return "mise en demeure"
    if a.file == "devis":
        q = quotes.get_quote(a.sources.get("devis", ""))
        if (q and q.statut == "a_valider") or a.montant_eur > config.QUOTE_AUTO_SEND_MAX_HT:
            return f"devis de plus de {config.QUOTE_AUTO_SEND_MAX_HT:,.0f} € HT".replace(",", " ")
    return None


def relance_auto_active() -> bool:
    return os.environ.get("RELANCE_AUTO", "1").strip().lower() not in ("0", "non", "false", "off")


def part_seule(a: Action) -> bool:
    """Relance de paiement envoyée sans humain, à tous les paliers (mise en demeure comprise)."""
    return relance_auto_active() and a.file == "recouvrement"


# ------------------------------------------------------------------ lecture

@router.get("/api/actions", response_model=list[Action])
def list_actions(file: str, limit: int = 50, statut: str = "a_faire") -> list[Action]:
    """Une file, dans l'ordre du moteur. statut=a_faire (défaut), envoye, ignore, ou tout."""
    if file not in FILES:
        raise HTTPException(400, f"File inconnue : {file}. Files : {', '.join(FILES)}.")
    acts = _queue(file)
    if statut != "tout":
        acts = [a for a in acts if a.statut == statut]
    if statut == "a_faire":
        acts = [a for a in acts if not part_seule(a)]
    return acts[:max(1, min(limit, 500))]


@router.get("/api/queues")
def queues() -> list[dict]:
    """Compteur et somme de chaque file (actions à faire par un humain), et relances parties seules en attente."""
    out = []
    for f in FILES:
        tous = [a for a in _queue(f) if a.statut == "a_faire"]
        acts = [a for a in tous if not part_seule(a)]
        out.append({"file": f, "nb": len(acts), "montant_eur": round(sum(a.montant_eur for a in acts), 2),
                    "validation": sum(1 for a in acts if validation_requise(a)), "auto": len(tous) - len(acts)})
    return out


@router.get("/api/actions/{action_id}/rules")
def action_rules(action_id: str) -> dict:
    """Ce que l'interface doit savoir avant l'envoi : palier, validation humaine requise."""
    a = _find(action_id)
    return {"palier": _palier(a), "jours_retard": _jours_retard(a) if a.file == "recouvrement" else None,
            "validation_requise": validation_requise(a), "destinataire_prevu": a.client.email}


# ------------------------------------------------------------------ brouillon

_TON = {
    "recouvrement": (
        "Relance de paiement. Ton selon le palier : « courtois » = simple rappel aimable ; « rappel » = ferme et "
        "poli ; « appel » = propose un échange téléphonique pour régler la situation ; « mise en demeure » = formel, "
        "demande le paiement sous 8 jours et rappelle l'indemnité forfaitaire de recouvrement de 40 € et les "
        "pénalités de retard prévues à l'article L441-10 du Code de commerce. Ne cite l'indemnité et l'article "
        "L441-10 QU'AU PALIER mise en demeure. Si le client fait partie d'une chaîne, reste cordial, sans menace, "
        "et propose de passer par le siège."),
    "renouvellements": (
        "Proposition de renouvellement du contrat de maintenance avant son échéance : remercie le client, rappelle "
        "la formule et le prix annuel, la date d'échéance, et la formule recommandée si elle diffère."),
    "factures": (
        "Envoi d'une facture d'intervention : rappelle la date et la nature de l'intervention, le total HT, le "
        "total TTC et la date d'échéance du contexte, et indique que la facture détaillée est consultable par le "
        "lien placé sous la signature (n'écris pas ce lien toi-même, ne parle pas de pièce jointe)."),
    "devis": (
        "Envoi d'un devis : objet du devis, montant HT, validité 30 jours, et invitation à l'accepter rapidement "
        "pour planifier l'intervention."),
}

SYSTEME = (
    "Tu rédiges un e-mail professionnel en français pour Brévane (maintenance froid et cuisines pro, Paris et "
    "Lyon), au nom du service administration des ventes. Vouvoiement, phrases courtes, pas de jargon. Utilise "
    "UNIQUEMENT les montants, dates et références du contexte, écrits tels quels avec le signe € ; n'invente "
    "aucun montant, aucun taux, aucune remise, aucun délai de paiement. Ne mentionne jamais d'identifiant "
    "technique ni de champ du contexte. Format exact : une première ligne « Objet : … », une ligne vide, puis "
    "le corps, signé « Le service administration des ventes, Brévane ». Le champ « explication_interne » sert à "
    "comprendre la situation : ne le recopie pas et ne cite jamais de statistique interne (taux d'acceptation, "
    "nombre de dépannages, jours d'attente)."
)


def _eur(x: float) -> str:
    """1176.38 -> '1 176,38 €' (format français, recopié tel quel par le modèle)."""
    return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " €"


def _date(d) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None


def _contexte(a: Action) -> dict:
    ctx = {"date_du_jour": _date(config.TODAY),
           "client": {"nom": a.client.nom, "enseigne": a.client.enseigne, "site": a.client.site},
           "objet_action": a.titre,
           "montant": _eur(a.montant_eur) + (" TTC" if a.file == "recouvrement" else " HT"),
           "echeance": _date(a.echeance),
           "references": {k: v for k, v in a.sources.items() if k != "fichier"},
           "explication_interne": a.raison}
    if a.file == "factures":
        f = invoices.build_invoice(get_data(), a.sources["intervention"], config.TODAY)
        if f:
            ctx.update(facture={"numero": f.numero, "total_ht": _eur(f.total_ht) + " HT",
                                "total_ttc": _eur(f.total_ttc) + " TTC", "echeance_paiement": _date(f.echeance)})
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
    if lignes and lignes[0].lower().lstrip("*# ").startswith("objet"):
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
            texte = await llm.rediger(consigne + ("\n\nATTENTION : ton brouillon précédent citait des montants "
                                                  f"absents du contexte ({', '.join(bad)}). Recommence sans eux."
                                                  if essai else ""),
                                      json.dumps(ctx, ensure_ascii=False, indent=1), max_tokens=1200)
        except (anthropic.APIError, TypeError, llm_compat.LLMUnavailable) as e:
            log.warning("cockpit draft: LLM unavailable (%s)", type(e).__name__)
            raise HTTPException(503, "L'assistant de rédaction est momentanément indisponible. "
                                     "Réessayez dans une minute, ou rédigez le message vous-même.")
        if not texte.strip():
            continue
        bad = montants_non_sources(texte, sources)
        if not bad:
            b = _split(texte, a)
            message = f"Objet : {b.objet}\n\n{b.corps}"
            _STATE.setdefault(a.id, {})["message"] = message
            return a.model_copy(update={"message": message})
    raise HTTPException(422, "Le brouillon proposé citait un montant non vérifié par le moteur"
                             + (f" ({', '.join(bad)})" if bad else "") + " : il a été bloqué. Relancez la préparation.")


# ------------------------------------------------------------------ envoi / ignorer

class Envoi(BaseModel):
    message: str | None = None
    valide_par: str | None = None


@router.post("/api/actions/{action_id}/send", response_model=OutboxMessage)
async def send(action_id: str, body: Envoi | None = None) -> OutboxMessage:
    body = body or Envoi()
    a = _find(action_id)
    if a.statut == "envoye":
        raise HTTPException(409, "Cette action a déjà été envoyée.")
    motif = validation_requise(a)
    if motif and not (body.valide_par or "").strip():
        raise HTTPException(409, f"Validation humaine obligatoire ({motif}) : indiquez votre nom pour envoyer.")
    texte = (body.message or a.message or "").strip()
    if not texte:
        raise HTTPException(400, "Préparez ou saisissez le message avant l'envoi.")
    b = _split(texte, a)
    corps = b.corps
    q = quotes.get_quote(a.sources.get("devis", "")) if a.file == "devis" else None
    if q and config.PUBLIC_URL:
        corps += f"\n\nConsulter et accepter le devis : {config.PUBLIC_URL}/devis/{q.id}"
    if a.file == "factures" and config.PUBLIC_URL:
        corps += f"\n\nVotre facture détaillée : {config.PUBLIC_URL}/facture/{a.sources['intervention']}"
    m = await outbox.send("email", a.client.email or "adresse client inconnue", b.objet, corps, action_id=a.id)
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
