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
    return f"€{x:,.2f}"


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
    return QuoteLine(libelle=f"{libelle}: included in your {formule} contract", quantite=quantite,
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
        lignes.append(_included("Call-out", 1, formule, contrat_id))
    else:
        lignes.append(_line(f"Call-out ({client.site})", 1, tarif["deplacement"], src_tarif))

    mins = max(float(heures or 0), 0) * 60
    billed_h = max(1, math.ceil(mins / 30) / 2)
    if "main_oeuvre" in inclus:
        lignes.append(_included("Labour", billed_h, formule, contrat_id))
    else:
        mo = labor(mins, tarif["horaire"])
        lignes.append(QuoteLine(libelle="Labour (per half hour started, 1 h minimum)", quantite=billed_h,
                                prix_unitaire_ht=_r(tarif["horaire"]), total_ht=_r(mo), source=src_tarif))

    for ref, qty in collections.Counter(p.strip().upper() for p in pieces if p and p.strip()).items():
        part = d.cat.get(ref)
        if part is None:
            raise ValueError(f"part not in the catalogue: {ref}")
        if "pieces" in inclus:
            lignes.append(_included(part["libelle"], qty, formule, contrat_id))
        else:
            lignes.append(_line(part["libelle"], qty, float(part["prix_vente_ht"]), f"catalogue:{ref}"))

    if e and formule:
        note = f"Equipment {e['equipement_id']} ({e['type']}) covered by the {formule} contract {contrat_id}."
    elif e:
        note = f"Equipment {e['equipement_id']} ({e['type']}) not under contract: {client.site} rates."
    else:
        note = (f"Equipment not identified in your fleet: {client.site} rates without contract. "
                "Tell us which machine it is, it may be covered by a contract.")
    if not pieces:
        note += " Any parts extra, at catalogue price."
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
        raise ValueError(f"unknown plan: {formule}")
    base, per_eq = CONTRAT_GRILLE[formule]
    parc = equipments(d, client.id)
    src = f"grille:contrats-2026-{formule}"
    lignes = [_line(f"{formule} maintenance contract: annual fee", 1, base, src)]
    if parc:
        lignes.append(_line(f"Equipment in your fleet ({len(parc)})", len(parc), per_eq,
                            "parc:" + ",".join(e["equipement_id"] for e in parc)))
    spent, n = _spend_outside_contract(d, client, today)
    note = (f"spent without contract over 12 months: {_eur(spent)} excl. VAT ({n} service invoice{'s' if n != 1 else ''}). "
            f"Annual price excl. VAT for {len(parc)} machine{'s' if len(parc) != 1 else ''} in your fleet.")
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
        raise ValueError("no comparable accepted quote to estimate this replacement")
    med = _r(statistics.median(amounts))
    libelle = (f"Replacement: {e['type'].lower()} ({e['marque']} {e['modele']}, {e['equipement_id']})" if e
               else "Equipment replacement")
    lignes = [_line(libelle, 1, med, f"devis:{len(amounts)} accepted quotes \"{objet}\" (median)")]
    note = f"estimate based on {len(amounts)} similar accepted quotes"
    if len(amounts) >= 4:
        q1, _, q3 = statistics.quantiles(amounts, n=4)
        note += f", half of them between {_eur(_r(q1))} and {_eur(_r(q3))} excl. VAT"
    note += ". Final price after the free pre-quote visit."
    return lignes, True, note


def price_quote(d: BrevaneData, client_id: str, type: QuoteType, today: D.date, equipement_id: str = "",
                pieces: list[str] = [], heures: float = 1.0, formule: str = "Confort") -> Quote:
    """Chiffre un devis client depuis les données (jamais depuis le LLM).

    `statut` : toujours « a_valider » : un devis chiffré à la demande de l'IA ne part qu'après validation humaine
    dans le cockpit, qui l'envoie. Lève ValueError si le client, la pièce ou la formule est inconnu.
    Le devis n'est pas stocké : appeler save_quote().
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
        statut="a_valider",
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


TYPE_LABEL = {"reparation": "repair", "contrat": "maintenance contract", "remplacement": "replacement"}


def quote_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Devis à envoyer (`devis.csv`, statut a_envoyer) + devis de l'agent à valider ; prioritaires en tête."""
    agent, backlog = [], []
    for q in sorted(QUOTES.values(), key=lambda q: q.cree_le, reverse=True):  # le plus récent d'abord
        if q.statut != "a_valider":
            continue
        limite = _priority(q.id)
        agent.append(Action(
            id=f"dev-{q.id}", file="devis", client=q.client,
            titre=f"Approve the {TYPE_LABEL[q.type]} quote ({_eur(q.total_ht)} excl. VAT)",
            montant_eur=q.total_ht, echeance=limite or q.cree_le.date() + D.timedelta(days=DELAI_ENVOI_JOURS),
            sources={"devis": q.id, "page": f"/devis/{q.id}", "lignes": " ; ".join(line.source for line in q.lignes)},
            raison=(f"Quote priced by the AI on {q.cree_le:%b %-d, %Y} at the customer's request: it goes out as "
                    "soon as a person has checked and approved it." + (" Estimate." if q.estimation else "")),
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
        sources = {"devis": r["devis_id"], "objet": r["objet"], "fichier": "commerce/devis.csv"}
        if r["intervention_liee"]:
            sources["intervention"] = r["intervention_liee"]
        raison = (f"Requested on {asked:%b %-d, %Y} ({'source: ' + r['origine'] if r['origine'] else 'request'}), "
                  f"not sent yet: waiting for {waited} day{'s' if waited > 1 else ''}. "
                  "Accepted 42% of the time when sent within 2 days, 27% after 14 days.")
        if limite:
            raison = f"The customer expects this quote before {limite:%b %-d, %Y}. " + raison
        backlog.append(Action(
            id=f"dev-{r['devis_id']}", file="devis", client=client,
            titre=f"Send the quote \"{r['objet']}\"", montant_eur=_r(num(r["montant_ht"]) or 0.0),
            echeance=limite or asked + D.timedelta(days=DELAI_ENVOI_JOURS), sources=sources, raison=raison,
        ))
    backlog.sort(key=lambda a: (a.echeance, a.id))
    actions = agent + backlog
    prio = [a for a in actions if _priority(a.sources["devis"])]
    prio.sort(key=lambda a: _priority(a.sources["devis"]))
    return prio + [a for a in actions if not _priority(a.sources["devis"])]


# ---------------------------------------------------------------- relances de devis
FOLLOWUP_AFTER_DAYS = 7  # première relance une semaine après l'envoi


def followup_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Devis envoyés restés sans réponse (`devis.csv`, statut en_attente) : une relance chacun.

    `echeance` = date de la relance (envoi + 7 jours) ; au-delà des 30 jours de validité, la relance propose un
    devis actualisé. Les plus anciens d'abord."""
    out = []
    for r in d.devis:
        if r["statut"] != "en_attente":
            continue
        sent = day(r["date_envoi"])
        client = get_client(d, r["client_ref"])
        if sent is None or sent > today or client is None:
            continue
        expires = sent + D.timedelta(days=VALIDITE_JOURS)
        relance = sent + D.timedelta(days=FOLLOWUP_AFTER_DAYS)
        waited = (today - sent).days
        raison = (f"Sent on {sent:%b %-d, %Y}, no answer for {waited} day{'s' if waited != 1 else ''}. "
                  + (f"Expired on {expires:%b %-d, %Y}: offer an updated quote." if expires < today else
                     f"Valid until {expires:%b %-d, %Y}."))
        out.append(Action(
            id=f"rel-{r['devis_id']}", file="relances", client=client,
            titre=f"Follow up on the quote \"{r['objet']}\"", montant_eur=_r(num(r["montant_ht"]) or 0.0),
            echeance=relance, raison=raison,
            sources={"devis": r["devis_id"], "objet": r["objet"], "envoye_le": sent.isoformat(),
                     "valable_jusqu_au": expires.isoformat(), "fichier": "commerce/devis.csv"},
        ))
    out.sort(key=lambda a: (a.echeance, a.sources["devis"]))
    return out
