"""Relances de paiement automatiques : personne n'a à cliquer.

- Tous les paliers (mail courtois, rappel, appel, mise en demeure) partent seuls, par lots, avec un modèle fixe
  rempli par les chiffres du moteur (pas de texte libre généré : rien à relire, aucun montant inventé possible).
- La mise en demeure cite l'indemnité forfaitaire de 40 € et l'article L441-10, et seulement elle.
- Une facture contestée ou dont le paiement est annoncé sort de la file (followups) : elle n'est pas relancée.
- Envoi par lots (RELANCE_AUTO_LOT messages toutes les RELANCE_AUTO_INTERVALLE_MIN minutes), dans l'ordre du
  moteur : factures jamais relancées d'abord, puis par montant décroissant.
- Un envoi en échec arrête le lot : l'action reste à faire et le lot suivant réessaie. L'erreur est exposée.
- RELANCE_AUTO=0 coupe tout : les relances reviennent alors dans la file du cockpit.
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta

from fastapi import APIRouter

from backend import outbox
from backend.api import cockpit
from backend.models import Action

log = logging.getLogger(__name__)
router = APIRouter()

SIGNATURE = "Kind regards,\nSales administration, Brévane"

_ETAT: dict = {"dernier_lot": None, "prochain_lot": None, "derniere_erreur": None}


def _lot() -> int:
    return max(1, int(os.environ.get("RELANCE_AUTO_LOT") or 10))


def _intervalle() -> timedelta:
    return timedelta(minutes=max(1, float(os.environ.get("RELANCE_AUTO_INTERVALLE_MIN") or 30)))


def en_attente() -> list[Action]:
    return [a for a in cockpit._queue("recouvrement") if a.statut == "a_faire" and cockpit.part_seule(a)]


def message(a: Action) -> tuple[str, str]:
    """(objet, corps) de la relance, selon le palier. Chiffres du moteur uniquement."""
    num = a.sources["facture"]
    ttc = cockpit._eur(a.montant_eur) + " incl. VAT"
    echeance = cockpit._date(a.echeance)
    jours = cockpit._jours_retard(a)
    palier = cockpit._palier(a)
    if palier == "courtois":
        objet = f"Invoice {num} awaiting payment"
        corps = (f"Unless we are mistaken, invoice {num} for {ttc}, due on {echeance}, has not been paid yet."
                 "\n\nIt may simply have been overlooked. Could you arrange payment as soon as possible? If the "
                 "payment has already been sent, please disregard this message.")
    elif palier == "rappel":
        objet = f"Reminder: invoice {num} overdue by {jours} days"
        corps = (f"We are following up on invoice {num} for {ttc}, due on {echeance}.\n\nWe would be grateful "
                 "if you could settle it as soon as possible. If anything on the invoice raises a question, reply "
                 "to this e-mail: we will look into it.")
    elif palier == "appel":
        objet = f"Invoice {num}: let's talk"
        corps = (f"Invoice {num} for {ttc}, due on {echeance}, is still unpaid.\n\n"
                 "We would like to find a solution with you. Reply to this e-mail with a time slot and a phone "
                 "number: our team will call you to discuss it.")
    elif palier == "mise_en_demeure":
        objet = f"Formal notice to pay invoice {num}"
        corps = (f"Invoice {num} for {ttc}, due on {echeance}, is still unpaid, {jours} days after its due date."
                 "\n\nBy this message, we formally request that you pay this sum within 8 days of receipt."
                 "\n\nUnder article L441-10 of the French Commercial Code, any late payment automatically incurs "
                 "late-payment penalties and a fixed recovery fee of "
                 f"{cockpit._eur(cockpit.INDEMNITE_FORFAITAIRE_EUR)}.\n\nIf you have already paid, please "
                 "disregard this message. If you disagree with the invoice, reply to this e-mail: our team will "
                 "review your file.")
    else:
        raise ValueError(f"{a.id} : facture non échue, pas de relance")
    if a.client.enseigne:
        corps += ("\n\nIf payments for your sites are handled centrally, you can forward this message to your "
                  "head office or tell us who to contact.")
    if palier != "mise_en_demeure":
        corps += "\n\nFor any question, just reply to this e-mail."
    return objet, f"Hello,\n\n{corps}\n\n{SIGNATURE}"


async def lancer_lot(n: int | None = None) -> list:
    """Envoie jusqu'à n relances. S'arrête au premier échec (canal coupé, refus du serveur)."""
    envoyes = []
    for a in en_attente()[: n or _lot()]:
        objet, corps = message(a)
        m = await outbox.send("email", a.client.email or "adresse client inconnue", objet, corps,
                              action_id=a.id, auto=True)
        envoyes.append(m)
        if not m.livre:
            _ETAT["derniere_erreur"] = m.erreur
            log.warning("relance auto %s non envoyée : %s", a.id, m.erreur)
            break
        cockpit._STATE.setdefault(a.id, {}).update(statut="envoye", message=f"Subject: {objet}\n\n{corps}")
        _ETAT["derniere_erreur"] = None
    _ETAT["dernier_lot"] = datetime.now()
    return envoyes


async def boucle(premier_lot_s: float = 60) -> None:
    """Tâche de fond lancée au démarrage de l'app : un lot, puis une pause, indéfiniment.
    Le premier lot attend une minute : un redémarrage en série ne déclenche pas une rafale d'envois."""
    _ETAT["prochain_lot"] = datetime.now() + timedelta(seconds=premier_lot_s)
    await asyncio.sleep(premier_lot_s)
    while True:
        if cockpit.relance_auto_active():
            try:
                await lancer_lot()
            except Exception:  # une erreur imprévue ne doit pas arrêter les lots suivants
                log.exception("relance auto : lot en échec")
        _ETAT["prochain_lot"] = datetime.now() + _intervalle()
        await asyncio.sleep(_intervalle().total_seconds())


@router.get("/api/relances/auto")
def etat() -> dict:
    """Où en sont les relances automatiques (pour l'en-tête de la file recouvrement)."""
    envoyees = sum(1 for m in outbox.OUTBOX if m.auto and m.livre)
    return {"actif": cockpit.relance_auto_active(), "lot": _lot(), "intervalle_min": int(_intervalle().total_seconds() // 60),
            "envoyees": envoyees, "en_attente": len(en_attente()), **_ETAT}
