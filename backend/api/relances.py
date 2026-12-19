"""Messages automatiques : personne n'a à cliquer.

Quatre files partent seules, par lots, avec un modèle fixe rempli par les chiffres du moteur (pas de texte libre
généré : rien à relire, aucun montant inventé possible) :
- recouvrement : tous les paliers (mail courtois, rappel, appel, mise en demeure). La mise en demeure cite
  l'indemnité forfaitaire de 40 € et l'article L441-10, et seulement elle. Une facture contestée ou dont le
  paiement est annoncé sort de la file (followups) : elle n'est pas relancée.
- renouvellements : proposition de reconduction à J−60 de l'échéance (formule, prix annuel, formule recommandée).
- relances : devis envoyé resté sans réponse, relancé à J+7 ; expiré (30 jours), on propose un devis actualisé.
- devis : devis rédigé par l'ADV (devis.csv, à envoyer), envoyé tout de suite, valable 30 jours. Un devis chiffré
  par l'IA n'en fait pas partie : il attend la validation d'un humain dans le cockpit (cockpit.part_seule).

Un message dont la date d'envoi n'est pas encore arrivée est « planifié » : il partira dans un lot à cette date.
Envoi par lots (RELANCE_AUTO_LOT messages toutes les RELANCE_AUTO_INTERVALLE_MIN minutes), à tour de rôle entre
les files, chacune dans l'ordre du moteur, et seulement pendant que quelqu'un a l'app ouverte dans un navigateur
(une requête /api venue de la page elle-même dans les 15 dernières minutes) : personne sur l'app, aucun envoi.
Les robots, les webhooks et le health check ne comptent pas. Le plafond EMAIL_MAX_JOUR de l'outbox borne le reste.
Un envoi en échec arrête le lot : l'action reste à faire et le lot suivant réessaie. L'erreur est exposée.
RELANCE_AUTO=0 coupe tout : les messages reviennent dans le cockpit.
"""
import asyncio
import logging
import os
from datetime import date, datetime, timedelta
from itertools import chain, zip_longest

from fastapi import APIRouter

from backend import config, outbox
from backend.api import cockpit
from backend.engine import renewals
from backend.models import Action

log = logging.getLogger(__name__)
router = APIRouter()

SIGNATURE = "Kind regards,\nSales administration, Brévane"

_ETAT: dict = {"dernier_lot": None, "derniere_erreur": None}
_ACTIVITE: dict = {"derniere": None}
EN_USAGE = timedelta(minutes=15)  # l'app compte comme ouverte pendant 15 min après la dernière requête de la page


def signaler_activite() -> None:
    """Appelé à chaque requête /api faite par la page de l'app (voir backend/app.py)."""
    _ACTIVITE["derniere"] = datetime.now()


def app_ouverte(maintenant: datetime | None = None) -> bool:
    d = _ACTIVITE["derniere"]
    return d is not None and (maintenant or datetime.now()) - d <= EN_USAGE


def prochain_lot(maintenant: datetime | None = None) -> datetime | None:
    """Heure du prochain lot : aucune si les envois sont coupés ou si personne n'a l'app ouverte."""
    maintenant = maintenant or datetime.now()
    if not cockpit.relance_auto_active() or not app_ouverte(maintenant):
        return None
    d = _ETAT["dernier_lot"]
    return maintenant if d is None else max(maintenant, d + _intervalle())


def _lot() -> int:
    return max(1, int(os.environ.get("RELANCE_AUTO_LOT") or 10))


def _intervalle() -> timedelta:
    return timedelta(minutes=max(1, float(os.environ.get("RELANCE_AUTO_INTERVALLE_MIN") or 30)))


def envoi_le(a: Action):
    """Date à partir de laquelle le message peut partir."""
    if a.file == "renouvellements":
        return renewals.send_date(a)
    if a.file == "relances":
        return a.echeance
    return config.TODAY


def _a_venir(file: str) -> list[Action]:
    return [a for a in cockpit._queue(file) if a.statut == "a_faire" and cockpit.part_seule(a)]


def en_attente(file: str | None = None) -> list[Action]:
    """Messages prêts à partir (date d'envoi atteinte), à tour de rôle entre les files automatiques."""
    files = [file] if file else cockpit.AUTO_FILES
    prets = [[a for a in _a_venir(f) if envoi_le(a) <= config.TODAY] for f in files]
    return [a for a in chain.from_iterable(zip_longest(*prets)) if a is not None]


def planifies(file: str) -> list[Action]:
    """Messages dont la date d'envoi n'est pas encore arrivée."""
    return [a for a in _a_venir(file) if envoi_le(a) > config.TODAY]


OBJETS_DEVIS = {
    "Remplacement équipement": "equipment replacement",
    "Contrat de maintenance": "maintenance contract",
    "Extension / ajout matériel": "equipment extension",
    "Réparation lourde": "major repair",
    "Installation chambre froide / cuisine complète": "cold room / full kitchen installation",
    "Remplacement vitrine réfrigérée": "refrigerated display case replacement",
    "Remplacement groupe de condensation": "condensing unit replacement",
    "Remplacement chambre froide négative": "freezer room replacement",
    "Remplacement armoire réfrigérée": "refrigerated cabinet replacement",
}


def _message_renouvellement(a: Action) -> tuple[str, str]:
    contrat, formule = a.sources["contrat"], a.sources["formule"]
    objet = f"Renewal of your {formule} maintenance contract {contrat}"
    corps = (f"Your {formule} maintenance contract {contrat} expires on {cockpit._date(a.echeance)}. Thank you "
             f"for your trust this past year.\n\nWe would be glad to renew it at the same annual price of "
             f"{cockpit._eur(a.montant_eur)} excl. VAT. Your contract does not renew automatically: simply reply "
             "to this e-mail to confirm the renewal.")
    if reco := a.sources.get("formule_recommandee"):
        corps += (f"\n\nGiven the call-outs on your equipment this year, the {reco} plan, which includes labour on "
                  f"breakdowns, may cost you less overall. Reply if you would like a {reco} quote.")
    return objet, corps


def _message_devis(a: Action) -> tuple[str, str]:
    num = a.sources["devis"]
    quoi = OBJETS_DEVIS.get(a.sources.get("objet", ""), "the work you requested")
    objet = f"Your {quoi} quote {num}"
    corps = (f"Following your request, here is our quote {num} for {quoi}: {cockpit._eur(a.montant_eur)} excl. "
             f"VAT. It is valid for 30 days, until {cockpit._date(config.TODAY + timedelta(days=30))}.\n\n"
             "To accept it, simply reply to this e-mail: we will then schedule the work with you.")
    return objet, corps


def _message_relance_devis(a: Action) -> tuple[str, str]:
    num = a.sources["devis"]
    quoi = OBJETS_DEVIS.get(a.sources.get("objet", ""), "work")
    envoye = cockpit._date(date.fromisoformat(a.sources["envoye_le"]))
    expire = date.fromisoformat(a.sources["valable_jusqu_au"])
    ht = cockpit._eur(a.montant_eur) + " excl. VAT"
    if expire < config.TODAY:
        objet = f"Your {quoi} quote {num}: still on your list?"
        corps = (f"On {envoye} we sent you quote {num} for {quoi}, for {ht}. It expired on {cockpit._date(expire)}."
                 "\n\nIf the project is still on, reply to this e-mail: we will send you an updated quote. "
                 "If it is no longer relevant, a short reply also helps us close the file.")
    else:
        objet = f"Your {quoi} quote {num}"
        corps = (f"On {envoye} we sent you quote {num} for {quoi}, for {ht}. It is valid until "
                 f"{cockpit._date(expire)}.\n\nDo you have any questions, or would you like us to adjust it? "
                 "Reply to this e-mail to accept it or tell us what to change, and we will schedule the work.")
    return objet, corps


def message(a: Action) -> tuple[str, str]:
    """(objet, corps) du message automatique de l'action. Chiffres du moteur uniquement."""
    modeles = {"renouvellements": _message_renouvellement, "relances": _message_relance_devis, "devis": _message_devis}
    if a.file in modeles:
        objet, corps = modeles[a.file](a)
        corps += "\n\nFor any question, just reply to this e-mail."
        return objet, f"Hello,\n\n{corps}\n\n{SIGNATURE}"
    return _message_recouvrement(a)


def _message_recouvrement(a: Action) -> tuple[str, str]:
    """(objet, corps) de la relance de paiement, selon le palier."""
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
    """Envoie jusqu'à n messages prêts, sans dépasser le plafond du jour. S'arrête au premier échec (canal coupé,
    refus du serveur)."""
    envoyes = []
    restants = outbox.emails_restants()
    if restants == 0:
        _ETAT["derniere_erreur"] = outbox.plafond_atteint()
    for a in en_attente()[: min(n or _lot(), restants)]:
        objet, corps = message(a)
        m = await outbox.send("email", a.client.email or "adresse client inconnue", objet, corps,
                              action_id=a.id, auto=True)
        envoyes.append(m)
        if not m.livre:
            _ETAT["derniere_erreur"] = m.erreur
            log.warning("message auto %s non envoyé : %s", a.id, m.erreur)
            break
        cockpit._STATE.setdefault(a.id, {}).update(statut="envoye", message=f"Subject: {objet}\n\n{corps}")
        _ETAT["derniere_erreur"] = None
    _ETAT["dernier_lot"] = datetime.now()
    return envoyes


async def boucle(premier_lot_s: float = 60, tic_s: float = 60) -> None:
    """Tâche de fond lancée au démarrage de l'app : chaque minute, un lot part si quelqu'un a l'app ouverte et que
    l'intervalle depuis le lot précédent est écoulé. Personne sur l'app : rien ne part, aucun appel à l'API mail.
    Le premier passage attend une minute : un redémarrage en série ne déclenche pas une rafale d'envois."""
    await asyncio.sleep(premier_lot_s)
    while True:
        prochain = prochain_lot()
        if prochain is not None and prochain <= datetime.now():
            try:
                await lancer_lot()
            except Exception:  # une erreur imprévue ne doit pas arrêter les lots suivants
                log.exception("relance auto : lot en échec")
                _ETAT["dernier_lot"] = datetime.now()
        await asyncio.sleep(tic_s)


def apercu(a: Action) -> dict | None:
    """Ce qui partira pour une action automatique encore à venir : date, prochain lot, message exact."""
    if not cockpit.part_seule(a) or a.statut != "a_faire":
        return None
    objet, corps = message(a)
    return {"envoi_le": envoi_le(a).isoformat(), "pret": envoi_le(a) <= config.TODAY,
            "prochain_lot": prochain_lot(), "objet": objet, "corps": corps}


@router.get("/api/relances/auto")
def etat() -> dict:
    """Où en sont les messages automatiques, au total et par file (pour l'en-tête de chaque file)."""
    partis = [m for m in outbox.OUTBOX if m.auto and m.livre]
    files = {}
    for f in cockpit.AUTO_FILES:
        plan = planifies(f)
        files[f] = {"envoyees": sum(1 for m in partis if cockpit.PREFIX.get((m.action_id or "").split("-", 1)[0]) == f),
                    "en_attente": len(en_attente(f)), "planifiees": len(plan),
                    "prochaine_date": min((envoi_le(a) for a in plan), default=None)}
    return {"actif": cockpit.relance_auto_active(), "lot": _lot(), "intervalle_min": int(_intervalle().total_seconds() // 60),
            "envoyees": len(partis), "en_attente": len(en_attente()), "files": files, **_ETAT,
            "prochain_lot": prochain_lot()}
