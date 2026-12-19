"""Devis client : chiffrage déterministe (réparation, contrat, remplacement), stockage, file ADV."""
import collections
import datetime as D
import math
import statistics
import uuid
from typing import Literal

from backend import config
from backend.engine.data import BrevaneData, day, labor, num
from backend.engine.identity import get_client
from backend.engine.service import TARIF, coverage, equipments
from backend.models import Action, ClientRef, Quote, QuoteLine

try:
    from backend.engine.followups import PRIORITY_QUOTES
except ImportError:  # A5 pas encore fusionné
    PRIORITY_QUOTES: dict = {}

QuoteType = Literal["reparation", "contrat", "remplacement"]

TVA_RATE = 0.20
VALIDITE_JOURS = 30
DELAI_ENVOI_JOURS = 2  # KB §6.7 : 42 % d'acceptation si envoyé en 2 jours ou moins
CONTRAT_GRILLE = {"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}
# Ce que la formule inclut en dépannage (KB, grille des contrats 2026).
INCLUS_DEPANNAGE = {
    "Essentiel": {"deplacement"},
    "Confort": {"deplacement", "main_oeuvre"},
    "Premium": {"deplacement", "main_oeuvre", "pieces"},
}
OBJET_REMPLACEMENT_DEFAUT = "Remplacement équipement"

QUOTES: dict[str, Quote] = {}


def _r(x: float) -> float:
    return round(x + 0.0, 2)


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " €"


def _client(d: BrevaneData, client_id: str) -> ClientRef:
    c = get_client(d, client_id)
    if c is None:
        raise ValueError(f"client inconnu : {client_id}")
    return c


def _own_equipment(d: BrevaneData, client_id: str, equipement_id: str) -> dict | None:
    e = d.eq.get((equipement_id or "").strip())
    return e if e and e["client_ref"] == client_id else None


def _line(libelle: str, quantite: float, pu: float, source: str) -> QuoteLine:
    return QuoteLine(libelle=libelle, quantite=quantite, prix_unitaire_ht=_r(pu), total_ht=_r(quantite * pu), source=source)


def _included(libelle: str, quantite: float, formule: str, contrat_id: str) -> QuoteLine:
    return QuoteLine(libelle=f"{libelle} : inclus dans votre contrat {formule}", quantite=quantite,
                     prix_unitaire_ht=0.0, total_ht=0.0, source=f"contrat:{contrat_id}")


# ---------------------------------------------------------------- chiffrage
def _repair(d: BrevaneData, client: ClientRef, today: D.date, equipement_id: str, pieces: list[str],
            heures: float) -> tuple[list[QuoteLine], bool, str]:
    tarif = TARIF[client.site]
    e = _own_equipment(d, client.id, equipement_id)
    cov = coverage(d, client.id, e["equipement_id"], today) if e else None
    formule, contrat_id = (cov.formule, cov.contrat_id) if cov and cov.formule else (None, None)
    inclus = INCLUS_DEPANNAGE.get(formule, set())
    src_tarif = f"tarif:{client.site}"

    lignes = []
    if "deplacement" in inclus:
        lignes.append(_included("Déplacement", 1, formule, contrat_id))
    else:
        lignes.append(_line(f"Déplacement ({client.site})", 1, tarif["deplacement"], src_tarif))

    mins = max(float(heures or 0), 0) * 60
    billed_h = max(1, math.ceil(mins / 30) / 2)
    if "main_oeuvre" in inclus:
        lignes.append(_included("Main d'œuvre", billed_h, formule, contrat_id))
    else:
        mo = labor(mins, tarif["horaire"])
        lignes.append(QuoteLine(libelle="Main d'œuvre (par demi-heure entamée, 1 h minimum)", quantite=billed_h,
                                prix_unitaire_ht=_r(tarif["horaire"]), total_ht=_r(mo), source=src_tarif))

    for ref, qty in collections.Counter(p.strip().upper() for p in pieces if p and p.strip()).items():
        part = d.cat.get(ref)
        if part is None:
            raise ValueError(f"pièce inconnue au catalogue : {ref}")
        if "pieces" in inclus:
            lignes.append(_included(part["libelle"], qty, formule, contrat_id))
        else:
            lignes.append(_line(part["libelle"], qty, float(part["prix_vente_ht"]), f"catalogue:{ref}"))

    if e and formule:
        note = f"Équipement {e['equipement_id']} ({e['type']}) couvert par le contrat {formule} {contrat_id}."
    elif e:
        note = f"Équipement {e['equipement_id']} ({e['type']}) hors contrat : tarif {client.site}."
    else:
        note = (f"Équipement non identifié dans votre parc : tarif hors contrat {client.site}. "
                "Précisez l'équipement, il est peut-être couvert par un contrat.")
    if not pieces:
        note += " Pièces éventuelles en supplément, au prix du catalogue."
    return lignes, False, note



def _spend_outside_contract(d: BrevaneData, client: ClientRef, today: D.date) -> tuple[float, int]:
    """Factures d'intervention du client sur les 12 derniers mois (HT)."""
    start = today - D.timedelta(days=365)
    total, n = 0.0, 0
    if client.site == "Paris":
        rows = ((day(r["date_facture"]), num(r["montant_ht"])) for r in d.fi
                if r["client_ref"] == client.id and r["nature"] == "intervention")
    else:
        rows = ((day(r["Date"]), num(r["Total HT"])) for r in d.fl
                if r["Code client"] == client.id and r["Nature"] == "INTERVENTION")
    for when, ht in rows:
        if when and start < when <= today and ht is not None:
            total += ht
            n += 1
    return _r(total), n


def _contract(d: BrevaneData, client: ClientRef, today: D.date, formule: str) -> tuple[list[QuoteLine], bool, str]:
    if formule not in CONTRAT_GRILLE:
        raise ValueError(f"formule inconnue : {formule}")
    base, per_eq = CONTRAT_GRILLE[formule]
    parc = equipments(d, client.id)
    src = f"grille:contrats-2026-{formule}"
    lignes = [_line(f"Contrat de maintenance {formule} : forfait annuel", 1, base, src)]
    if parc:
        lignes.append(_line(f"Équipements de votre parc ({len(parc)})", len(parc), per_eq,
                            "parc:" + ",".join(e["equipement_id"] for e in parc)))
    spent, n = _spend_outside_contract(d, client, today)
    note = (f"dépensé hors contrat sur 12 mois : {_eur(spent)} HT ({n} facture{'s' if n > 1 else ''} d'intervention). "
            f"Prix annuel HT pour {len(parc)} équipement{'s' if len(parc) > 1 else ''} de votre parc.")
    return lignes, False, note


def _accepted_amounts(d: BrevaneData, objet: str, today: D.date) -> list[float]:
    out = []
    for r in d.devis:
        if r["statut"] != "accepte" or r["objet"] != objet:
            continue
        when = day(r["date_reponse"]) or day(r["date_demande"])
        x = num(r["montant_ht"])
        if x is not None and (when is None or when <= today):
            out.append(x)
    return out


def _replacement(d: BrevaneData, client: ClientRef, today: D.date, equipement_id: str) -> tuple[list[QuoteLine], bool, str]:
    e = _own_equipment(d, client.id, equipement_id)
    objet = f"Remplacement {e['type'].lower()}" if e else OBJET_REMPLACEMENT_DEFAUT
    amounts = _accepted_amounts(d, objet, today)
    if not amounts and objet != OBJET_REMPLACEMENT_DEFAUT:
        objet = OBJET_REMPLACEMENT_DEFAUT
        amounts = _accepted_amounts(d, objet, today)
    if not amounts:
        raise ValueError("aucun devis accepté comparable pour estimer ce remplacement")
    med = _r(statistics.median(amounts))
    libelle = f"Remplacement {e['type'].lower()} ({e['marque']} {e['modele']}, {e['equipement_id']})" if e else objet
    lignes = [_line(libelle, 1, med, f"devis:{len(amounts)} devis acceptés « {objet} » (médiane)")]
    note = f"estimation basée sur {len(amounts)} devis similaires acceptés («\u00a0{objet}\u00a0»)"
    if len(amounts) >= 4:
        q1, _, q3 = statistics.quantiles(amounts, n=4)
        note += f", la moitié entre {_eur(_r(q1))} et {_eur(_r(q3))} HT"
    note += ". Prix définitif après la visite avant devis, gratuite."
    return lignes, True, note


def price_quote(d: BrevaneData, client_id: str, type: QuoteType, today: D.date, equipement_id: str = "",
                pieces: list[str] = [], heures: float = 1.0, formule: str = "Confort") -> Quote:
    """Chiffre un devis client depuis les données (jamais depuis le LLM).

    `statut` : « a_valider » au-dessus de config.QUOTE_AUTO_SEND_MAX_HT (validation ADV), sinon « envoye »
    (l'appelant envoie aussitôt le lien /devis/{id}). Lève ValueError si le client, la pièce ou la formule
    est inconnu. Le devis n'est pas stocké : appeler save_quote().
    """
    client = _client(d, client_id)
    if type == "reparation":
        lignes, estimation, note = _repair(d, client, today, equipement_id, list(pieces or []), heures)
    elif type == "contrat":
        lignes, estimation, note = _contract(d, client, today, formule)
    elif type == "remplacement":
        lignes, estimation, note = _replacement(d, client, today, equipement_id)
    else:
        raise ValueError(f"type de devis inconnu : {type}")
    total_ht = _r(sum(line.total_ht for line in lignes))
    total_ttc = _r(total_ht * (1 + TVA_RATE))
    return Quote(
        id="DQ-" + uuid.uuid4().hex[:8].upper(), client=client, type=type, lignes=lignes,
        total_ht=total_ht, tva=_r(total_ttc - total_ht), total_ttc=total_ttc, estimation=estimation, note=note,
        statut="a_valider" if total_ht > config.QUOTE_AUTO_SEND_MAX_HT else "envoye",
        cree_le=D.datetime.combine(today, D.datetime.now().time()).replace(microsecond=0),
    )


# ---------------------------------------------------------------- stockage
def save_quote(q: Quote) -> Quote:
    QUOTES[q.id] = q
    return q


def get_quote(id: str) -> Quote | None:
    return QUOTES.get(id)


def accept_quote(id: str) -> Quote:
    """Enregistre l'acceptation du client. KeyError si le devis n'existe pas."""
    q = QUOTES[id]
    if q.statut != "accepte":
        q = QUOTES[id] = q.model_copy(update={"statut": "accepte"})
    return q


# ---------------------------------------------------------------- file ADV (cockpit)
def _priority(devis_id: str) -> D.date | None:
    x = PRIORITY_QUOTES.get(devis_id)
    if isinstance(x, D.datetime):
        return x.date()
    if isinstance(x, D.date):
        return x
    return day(x) if x else None


TYPE_LABEL = {"reparation": "de réparation", "contrat": "de contrat de maintenance", "remplacement": "de remplacement"}


def quote_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Devis à envoyer (`devis.csv`, statut a_envoyer) + devis de l'agent à valider ; prioritaires en tête."""
    agent, backlog = [], []
    for q in sorted(QUOTES.values(), key=lambda q: q.cree_le, reverse=True):  # le plus récent d'abord
        if q.statut != "a_valider":
            continue
        limite = _priority(q.id)
        agent.append(Action(
            id=f"dev-{q.id}", file="devis", client=q.client,
            titre=f"Valider le devis {TYPE_LABEL[q.type]} ({_eur(q.total_ht)} HT)",
            montant_eur=q.total_ht, echeance=limite or q.cree_le.date() + D.timedelta(days=DELAI_ENVOI_JOURS),
            sources={"devis": q.id, "page": f"/devis/{q.id}", "lignes": " ; ".join(line.source for line in q.lignes)},
            raison=(f"Devis chiffré par l'agent le {q.cree_le:%d/%m/%Y} à la demande du client, "
                    + (f"au-dessus du seuil d'envoi automatique ({_eur(config.QUOTE_AUTO_SEND_MAX_HT)} HT) : "
                       "validation ADV avant envoi." if q.total_ht > config.QUOTE_AUTO_SEND_MAX_HT else
                       "sous le seuil d'envoi automatique, mais l'e-mail au client n'a pas pu partir : "
                       "à envoyer par l'ADV.")
                    + (" Estimation." if q.estimation else "")),
        ))
    for r in d.devis:
        if r["statut"] != "a_envoyer":
            continue
        asked = day(r["date_demande"])
        client = get_client(d, r["client_ref"])
        if asked is None or asked > today or client is None:
            continue
        waited = (today - asked).days
        limite = _priority(r["devis_id"])
        sources = {"devis": r["devis_id"], "fichier": "commerce/devis.csv"}
        if r["intervention_liee"]:
            sources["intervention"] = r["intervention_liee"]
        raison = (f"Demandé le {asked:%d/%m/%Y} ({'origine ' + r['origine'] if r['origine'] else 'demande'}), "
                  f"pas encore envoyé : {waited} jour{'s' if waited > 1 else ''} d'attente. "
                  "Acceptation 42 % si envoyé en 2 jours ou moins, 27 % au-delà de 14 jours.")
        if limite:
            raison = f"Le client attend ce devis avant le {limite:%d/%m/%Y}. " + raison
        backlog.append(Action(
            id=f"dev-{r['devis_id']}", file="devis", client=client,
            titre=f"Envoyer le devis « {r['objet']} »", montant_eur=_r(num(r["montant_ht"]) or 0.0),
            echeance=limite or asked + D.timedelta(days=DELAI_ENVOI_JOURS), sources=sources, raison=raison,
        ))
    backlog.sort(key=lambda a: (a.echeance, a.id))
    actions = agent + backlog
    prio = [a for a in actions if _priority(a.sources["devis"])]
    prio.sort(key=lambda a: _priority(a.sources["devis"]))
    return prio + [a for a in actions if not _priority(a.sources["devis"])]
