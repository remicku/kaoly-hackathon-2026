"""Renouvellements des contrats à reconduction expresse : échéance, date d'envoi (J−60), formule.

Logique reprise de `contrats()` dans research/audit_brevane.py.
"""
import collections as C
import datetime as D

from backend.engine.data import BrevaneData, add_years, day
from backend.engine.identity import get_client
from backend.models import Action

SEND_BEFORE_DAYS = 60          # proposition de renouvellement envoyée à J−60
UPGRADE_MIN_BREAKDOWNS = 3     # Essentiel -> Confort à partir de 3 dépannages en 12 mois


def next_renewal(contrat: dict, today: D.date) -> D.date:
    """Prochaine échéance : `dernier_renouvellement` (ou `date_debut`) + 1 an, avancée après `today`."""
    a = add_years(day(contrat["dernier_renouvellement"]) or day(contrat["date_debut"]), 1)
    while a <= today:
        a = add_years(a, 1)
    return a


def _breakdowns_12_months(d: BrevaneData, today: D.date) -> C.Counter:
    """Dépannages terminés par client sur les 12 derniers mois (Paris + Lyon), comme `prospects()`.
    Sous Essentiel, chaque dépannage est facturé (main d'œuvre + pièces)."""
    start = add_years(today, -1) + D.timedelta(days=1)
    cnt: C.Counter = C.Counter()
    for r in d.idf:
        if r["type"] == "depannage" and r["statut"] == "terminee":
            when = day(r["debut_intervention"])
            if when and start <= when <= today:
                cnt[r["client_ref"]] += 1
    for r in d.ly:
        if r["Type"] == "DEP" and r["Etat"] == "TERMINEE":
            when = day(r["Date interv"])
            if when and start <= when <= today:
                cnt[r["Code client"]] += 1
    return cnt


def send_date(a: Action) -> D.date:
    """Date d'envoi de la proposition : J−60 avant l'échéance."""
    return a.echeance - D.timedelta(days=SEND_BEFORE_DAYS)


def renewal_actions(d: BrevaneData, today: D.date, within_days: int = 90) -> list[Action]:
    """Contrats actifs à reconduction expresse dont l'échéance tombe dans `within_days` jours."""
    breakdowns: C.Counter | None = None
    out: list[Action] = []
    for c in d.ct:
        if c["statut"] != "actif" or c["reconduction"] != "expresse":
            continue
        echeance = next_renewal(c, today)
        if (echeance - today).days > within_days:
            continue
        client = get_client(d, c["client_ref"])
        if client is None:
            continue
        if breakdowns is None:
            breakdowns = _breakdowns_12_months(d, today)
        n = breakdowns[c["client_ref"]]
        upgrade = c["formule"] == "Essentiel" and n >= UPGRADE_MIN_BREAKDOWNS

        envoi = echeance - D.timedelta(days=SEND_BEFORE_DAYS)
        raison = f"send before {envoi:%b %-d, %Y}"
        if envoi < today:
            raison += " (date passed: send today)"
        raison += f" · expires on {echeance:%b %-d, %Y}"
        if upgrade:
            raison += (f" · recommended plan: Confort ({n} breakdown calls in 12 months: "
                       "labour billed under Essentiel, included under Confort)")
        else:
            raison += f" · {c['formule']} plan renewed ({n} breakdown call{'s' if n != 1 else ''} in 12 months)"

        titre = f"Renew contract {c['contrat_id']} ({c['formule']}"
        titre += " → Confort recommended)" if upgrade else ")"
        out.append(Action(
            id=f"ren-{c['contrat_id']}",
            file="renouvellements",
            client=client,
            titre=titre,
            montant_eur=float(c["prix_annuel_ht"]),
            echeance=echeance,
            sources={"contrat": c["contrat_id"], "formule": c["formule"],
                     **({"formule_recommandee": "Confort"} if upgrade else {})},
            raison=raison,
        ))
    out.sort(key=lambda a: (a.echeance, a.sources["contrat"]))
    return out
