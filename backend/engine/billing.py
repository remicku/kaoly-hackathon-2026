"""Factures à émettre : interventions facturables sans facture, avant la limite des 6 semaines.

Algorithme repris tel quel de `facturation()` dans research/audit_brevane.py :
- Paris (Sage) : une intervention est facturée si son `intervention_id` figure dans une facture.
  Seul écart avec l'audit : les lignes en double à l'identique de l'export ne comptent qu'une fois.
- Lyon (EBP) : un bon est facturé s'il est cité en « Réf. bon », ou s'il est rapproché
  d'une facture d'intervention sans réf. de bon (même client, facture 0 à 90 j après le
  passage, montant exact en priorité, puis le plus petit délai).
"""
import collections as C
import datetime as D

from backend.engine.data import (BrevaneData, day, expected_idf, expected_ly, idf_formule,
                                 labor, ly_formule, minutes, num, parts_value)
from backend.engine.identity import get_client
from backend.models import Action, ClientRef

DELAI = D.timedelta(days=42)   # limite des 6 semaines

_KIND = {"DEP": "depannage", "RETOUR": "revisite", "CTRL": "controle_etancheite", "ABSENT": "absent"}
_TITRE = {"depannage": "breakdown call", "revisite": "return visit",
          "controle_etancheite": "leak check", "absent": "call-out (customer absent)"}

# (taux horaire, déplacement, forfait contrôle, forfait client absent) par site
_GRILLE = {"Paris": (92, 79, 145, 79), "Lyon": (86, 69, 135, 69)}


def _eur(x: float) -> str:
    return f"€{x:,.2f}"


def _raison(site: str, kind: str, formule: str | None, mins: int, parts: float, montant: float) -> str:
    """Explique le montant attendu par la formule appliquée (mêmes règles que expected_idf/ly)."""
    rate, travel, ctrl, absent = _GRILLE[site]
    k = _KIND.get(kind, kind)
    main = f"labour {_eur(labor(mins, rate))} ({mins} min on site, per half hour started, 1 h minimum)"
    pieces = f" + parts {_eur(parts)}" if parts else ""
    if k == "controle_etancheite":
        detail = f"leak check flat fee {_eur(ctrl)}"
    elif k == "absent":
        detail = f"call-out fee, customer absent {_eur(absent)}"
    elif formule is None:
        detail = (f"call-out {_eur(travel)} + " if k == "depannage" else "") + main + pieces
    elif formule == "Essentiel" and k == "depannage":
        detail = f"call-out included, {main}{pieces}"
    else:
        detail = f"parts only ({_eur(parts)})"
    prefix = f"{formule} plan" if formule else "No contract (no valid contract on the visit date)"
    return f"{prefix}: {detail}. Expected amount {_eur(montant)} excl. VAT."


def billing_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Interventions facturables sans facture et de moins de 42 jours, la plus urgente en tête."""
    cut = today - DELAI
    out: list[Action] = []

    # --- Paris (Sage, par intervention_id). L'export contient des lignes en double à l'identique :
    # une intervention ne donne qu'une facture, donc une seule action.
    seen: set[str] = set()
    for r in d.idf:
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else None)
        if kind not in ("depannage", "revisite", "controle_etancheite", "absent"):
            continue
        when = day(r["debut_intervention"])
        iid = r["intervention_id"]
        if when is None or iid in seen or iid in d.fi_by_int or not (cut < when <= today):
            continue
        seen.add(iid)
        f = idf_formule(d, r, when)
        mins = int(r["duree_sur_site_min"] or 0)
        parts = parts_value(d, iid)
        exp = expected_idf(kind, f, mins, parts)
        if exp <= 0.5:
            continue
        client = get_client(d, r["client_ref"])
        if client is None:
            continue
        out.append(_action(iid, "Paris", client, kind, when, f, mins, parts, exp))

    # --- Lyon (EBP, par N° bon, après rapprochement des factures sans réf. de bon)
    need = []
    for r in d.ly:
        when = day(r["Date interv"])
        b = r["N° bon"]
        m = minutes(r["Durée"]) or 0
        kind = None
        if r["Etat"] == "TERMINEE" and r["Type"] in ("DEP", "RETOUR"):
            kind = r["Type"]
        elif r["Etat"] == "TERMINEE" and r["Type"] == "CTRL FLUIDE":
            kind = "CTRL"
        elif r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        if not kind or when is None:
            continue
        f, _src = ly_formule(d, r, when)
        parts = parts_value(d, b)
        exp = expected_ly(kind, f, m, parts)
        if exp > 0.5:
            need.append((b, r["Code client"], when, exp, kind, f, m, parts))
    missing = [x for x in need if x[0] not in d.fl_by_bon]
    unlinked = C.defaultdict(list)
    for i in d.fl:
        if i["Nature"] == "INTERVENTION" and not i["Réf. bon"]:
            unlinked[i["Code client"]].append((day(i["Date"]), num(i["Total HT"])))
    by_client = C.defaultdict(list)
    for x in missing:
        by_client[x[1]].append(x)
    matched: set[str] = set()
    for client_id, invs in unlinked.items():
        for inv_d, inv_amt in sorted(invs):
            best = None
            for x in by_client.get(client_id, []):
                if x[0] in matched:
                    continue
                lag = (inv_d - x[2]).days
                if 0 <= lag <= 90:
                    score = (0 if abs(x[3] - inv_amt) < 1 else 1, lag)
                    if best is None or score < best[0]:
                        best = (score, x)
            if best:
                matched.add(best[1][0])
    for b, cid, when, exp, kind, f, m, parts in missing:
        if b in matched or not (cut < when <= today):
            continue
        client = get_client(d, cid)
        if client is None:
            continue
        out.append(_action(b, "Lyon", client, kind, when, f, m, parts, exp))

    out.sort(key=lambda a: (a.echeance, a.id))
    return out


def _action(ref: str, site: str, client: ClientRef, kind: str, when: D.date, formule: str | None,
            mins: int, parts: float, montant: float) -> Action:
    preuve = ("No Sage invoice for this visit." if site == "Paris" else
              "No EBP invoice linked to this job sheet, nor matchable by customer and date.")
    return Action(
        id=f"fac-{ref}",
        file="factures",
        client=client,
        titre=f"Invoice the {_TITRE[_KIND.get(kind, kind)]} of {when:%b %-d, %Y} ({ref})",
        montant_eur=round(montant, 2),
        echeance=when + DELAI,
        sources={"intervention": ref},
        raison=f"{_raison(site, kind, formule, mins, parts, montant)} {preuve}",
    )
