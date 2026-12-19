"""File des rappels : un appel pris par l'IA (ligne pleine) devient une carte pour un conseiller."""
import itertools
from datetime import datetime

from fastapi import APIRouter, HTTPException

from backend.engine.data import get_data
from backend.engine.identity import find_by_phone, normalize_phone
from backend.models import Rappel, Replique

router = APIRouter()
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
