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

SIGNATURE = "Cordialement,\nLe service administration des ventes, Brévane"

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
    ttc = cockpit._eur(a.montant_eur) + " TTC"
    echeance = cockpit._date(a.echeance)
    jours = cockpit._jours_retard(a)
    palier = cockpit._palier(a)
    if palier == "courtois":
        objet = f"Facture {num} en attente de règlement"
        corps = (f"Sauf erreur de notre part, la facture {num} d'un montant de {ttc}, arrivée à échéance le "
                 f"{echeance}, n'a pas encore été réglée.\n\nIl s'agit peut-être d'un simple oubli. Pourriez-vous "
                 "procéder au règlement dès que possible ? Si le paiement est déjà parti, merci de ne pas tenir "
                 "compte de ce message.")
    elif palier == "rappel":
        objet = f"Rappel : facture {num} échue depuis {jours} jours"
        corps = (f"Nous revenons vers vous au sujet de la facture {num} d'un montant de {ttc}, échue le "
                 f"{echeance}.\n\nNous vous remercions de bien vouloir procéder à son règlement dans les "
                 "meilleurs délais. Si un point de la facture pose question, répondez à ce mail : nous "
                 "l'examinerons rapidement.")
    elif palier == "appel":
        objet = f"Facture {num} : faisons le point"
        corps = (f"La facture {num} d'un montant de {ttc}, échue le {echeance}, reste impayée à ce jour.\n\n"
                 "Nous souhaitons trouver une solution avec vous. Répondez à ce mail en indiquant un créneau et un "
                 "numéro de téléphone : notre service vous rappelle pour faire le point.")
    elif palier == "mise_en_demeure":
        objet = f"Mise en demeure de payer la facture {num}"
        corps = (f"La facture {num} d'un montant de {ttc}, échue le {echeance}, demeure impayée à ce jour, soit "
                 f"{jours} jours après son échéance.\n\nPar le présent message, nous vous mettons en demeure de "
                 "régler cette somme sous 8 jours à compter de sa réception.\n\nEn application de l'article L441-10 "
                 "du Code de commerce, tout retard de paiement entraîne de plein droit des pénalités de retard ainsi "
                 "qu'une indemnité forfaitaire pour frais de recouvrement de "
                 f"{cockpit._eur(cockpit.INDEMNITE_FORFAITAIRE_EUR)}.\n\nSi vous avez déjà procédé au règlement, "
                 "merci de ne pas tenir compte de ce message. En cas de désaccord sur la facture, répondez à ce "
                 "mail : votre dossier sera examiné par notre service.")
    else:
        raise ValueError(f"{a.id} : facture non échue, pas de relance")
    if a.client.enseigne:
        corps += ("\n\nSi le règlement de vos établissements est centralisé, vous pouvez transmettre ce message à "
                  "votre siège ou nous indiquer le bon interlocuteur.")
    if palier != "mise_en_demeure":
        corps += "\n\nPour toute question, il suffit de répondre à ce mail."
    return objet, f"Bonjour,\n\n{corps}\n\n{SIGNATURE}"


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
        cockpit._STATE.setdefault(a.id, {}).update(statut="envoye", message=f"Objet : {objet}\n\n{corps}")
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
