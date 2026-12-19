"""File des rappels : un appel pris par l'IA (ligne pleine) devient une carte pour un conseiller."""
import itertools
import logging
import re
from datetime import datetime

from fastapi import APIRouter, HTTPException

from backend import llm
from backend.agent.agent import montants_non_sources
from backend.engine.data import get_data
from backend.engine.identity import find_by_phone, normalize_phone
from backend.models import Rappel, Replique

log = logging.getLogger(__name__)
router = APIRouter()
RECAP_INDISPONIBLE = "Récap indisponible : voir la transcription."
RECAP_SYSTEM = (
    "Tu résumes pour un conseiller de Brévane (froid commercial) un appel pris par l'assistant IA "
    "pendant que tous les conseillers étaient occupés. Réponds en français, exactement deux lignes :\n"
    "Motif : <quelques mots>\n"
    "Récap : <trois phrases au plus, la dernière dit ce que le conseiller doit faire en rappelant>\n"
    "N'invente rien : aucun montant, délai ou engagement absent de la transcription ou du devis. "
    "Écris les montants en chiffres suivis de € (ex. 1 234,56 €)."
)
RAPPELS: dict[str, Rappel] = {}  # clé : CallSid Twilio (Twilio peut rejouer un webhook)
_SEQ = itertools.count(1)


def ouvrir(call_sid: str, appelant: str) -> Rappel:
    """Crée la carte d'un appel entrant, une seule fois par CallSid."""
    if call_sid in RAPPELS:
        return RAPPELS[call_sid]
    if appelant.startswith("client:"):  # appel passé depuis le navigateur (SDK Twilio Voice)
        origine, numero, client = "navigateur", None, None
    else:
        numero = normalize_phone(appelant) or None
        found = find_by_phone(get_data(), numero) if numero else []
        origine, client = "telephone", (found[0] if len(found) == 1 else None)
    r = Rappel(id=f"RAP-{next(_SEQ):04d}", call_sid=call_sid, debut=datetime.now(), origine=origine,
               numero=numero, client=client)
    RAPPELS[call_sid] = r
    return r


def ajouter(call_sid: str, auteur: str, texte: str) -> None:
    r = RAPPELS.get(call_sid)
    if r is not None and texte.strip():
        r.transcription.append(Replique(auteur=auteur, texte=texte.strip()))


def cloturer(call_sid: str, duree_s: int | None) -> Rappel | None:
    """Fin d'appel : la carte passe « à rappeler » (sauf si un conseiller l'a déjà traitée)."""
    r = RAPPELS.get(call_sid)
    if r is None:
        return None
    if duree_s is not None:
        r.duree_s = duree_s
    if r.statut == "en_cours":
        r.statut = "a_rappeler"
    return r


async def finaliser(call_sid: str, duree_s: int | None) -> Rappel | None:
    """Fin d'appel : clôture la carte puis fait rédiger motif et récap (montants vérifiés)."""
    r = cloturer(call_sid, duree_s)
    if r is None:
        return None
    lignes = [f"{'Client' if x.auteur == 'client' else 'Assistant'} : {x.texte}" for x in r.transcription]
    contexte = "Transcription :\n" + ("\n".join(lignes) or "(vide)")
    sources = [x.texte for x in r.transcription if x.auteur == "ia"]
    if r.devis is not None:
        devis_json = r.devis.model_dump_json()
        contexte += "\n\nDevis préparé pendant l'appel (JSON) :\n" + devis_json
        sources.append(devis_json)
    if r.ticket:
        contexte += f"\n\nDemande transmise au service : {r.ticket}"
    try:
        texte = await llm.rediger(RECAP_SYSTEM, contexte, max_tokens=600)
    except Exception:  # API indisponible, quota… la transcription reste lisible
        log.exception("récap de l'appel %s impossible", call_sid)
        texte = ""
    motif = re.search(r"^\s*Motif\s*:\s*(.+)$", texte, re.M)
    recap = re.search(r"^\s*R[ée]cap\s*:\s*(.+)", texte, re.M | re.S)
    if not texte or recap is None or montants_non_sources(texte, sources):
        r.motif, r.recap = None, RECAP_INDISPONIBLE
    else:
        r.motif = motif.group(1).strip() if motif else None
        r.recap = recap.group(1).strip()
    return r


@router.get("/api/rappels", response_model=list[Rappel])
async def lister() -> list[Rappel]:
    return sorted(RAPPELS.values(), key=lambda r: r.debut, reverse=True)


@router.post("/api/rappels/{rappel_id}/traite", response_model=Rappel)
async def traiter(rappel_id: str) -> Rappel:
    r = next((x for x in RAPPELS.values() if x.id == rappel_id), None)
    if r is None:
        raise HTTPException(status_code=404, detail="rappel inconnu")
    r.statut = "traite"
    return r
