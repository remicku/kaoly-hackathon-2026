"""Customer service tools: visit tracking, contract coverage, account, leak checks, service requests.

Row keys such as r["statut"] or r["Code client"] are the CSV columns of the dataset; every dictionary returned
here uses English keys.
"""
import csv
import datetime as D
import itertools

from backend.config import DATA_DIR
from backend.engine.data import BrevaneData, client_contract, day, num, valid_contract
from backend.engine.identity import get_client
from backend.models import Coverage

SLA_H = {"Premium": 4, "Confort": 24, "Essentiel": 48}
INCLUDED = {
    "Essentiel": ["call-out on breakdowns", "1 preventive visit a year", "leak check"],
    "Confort": ["call-out on breakdowns", "labour on breakdowns", "2 preventive visits a year", "leak check"],
    "Premium": ["call-out on breakdowns", "labour on breakdowns", "parts on breakdowns",
                "2 preventive visits a year", "leak check", "customer portal"],
}
GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
RATES = {
    "Paris": {"call_out": 79, "hourly": 92, "leak_check": 145},
    "Lyon": {"call_out": 69, "hourly": 86, "leak_check": 135},
}
REQUESTS: dict[str, dict] = {}
_REQ_SEQ = itertools.count(1)


def _technicians() -> dict[str, str]:
    try:
        with open(DATA_DIR / "rh/salaries.csv", encoding="utf-8", newline="") as f:
            return {r["matricule"]: r["prenom"] for r in csv.DictReader(f)}
    except OSError:
        return {}


_TECH: dict[str, str] | None = None


def _tech_name(staff_id: str) -> str | None:
    global _TECH
    if _TECH is None:
        _TECH = _technicians()
    return _TECH.get(staff_id)


def _site(d: BrevaneData, client_id: str) -> str:
    c = get_client(d, client_id)
    return c.site if c else ("Lyon" if client_id.startswith("411LY") else "Paris")


# ---------------------------------------------------------------- visit tracking
def intervention_status(d: BrevaneData, client_id: str, today: D.date) -> list[dict]:
    """The customer's planned visits from `today` on (and those in progress / waiting for a part)."""
    out = []
    for r in d.planned_by_client.get(client_id, []):
        when = day(r["date_prevue"])
        if when is None or (when < today and r["statut"] not in ("en_cours", "en_attente_piece")):
            continue
        out.append({
            "visit_id": r["planif_id"], "date": when.isoformat(), "slot": r["creneau_prevu"],
            "type": r["type"], "priority": r["priorite"], "status": r["statut"],
            "expected_part": r["piece_attendue"] or None,
            "part_label": d.cat.get(r["piece_attendue"], {}).get("libelle") if r["piece_attendue"] else None,
            "technician": r["technicien"], "technician_first_name": _tech_name(r["technicien"]),
            "equipment_id": r["equipement_id"] or None, "note": r["notes_dispatch"],
        })
    return sorted(out, key=lambda x: (x["date"], x["slot"]))


# ---------------------------------------------------------------- contract
def _equipment_of(d: BrevaneData, client_id: str, equipment_id: str | None) -> dict | None:
    e = d.eq.get(equipment_id or "")
    return e if e and e["client_ref"] == client_id else None


def coverage(d: BrevaneData, client_id: str, equipment_id: str | None, today: D.date) -> Coverage:
    """Actual scope: a contract only covers the equipment attached to it in the fleet file."""
    e = _equipment_of(d, client_id, equipment_id)
    if e is not None:
        c = valid_contract(d, e["contrat_id"], today) if e["contrat_id"] else None
        eq_id = e["equipement_id"]
    else:
        c = client_contract(d, client_id, today)
        eq_id = None
    if not c:
        return Coverage(equipment_id=eq_id, contract_id=None, plan=None, guaranteed_response_h=None, included=[])
    included = list(INCLUDED[c["formule"]])
    if eq_id is None:
        covered = [x["equipement_id"] for x in d.fleet_by_client.get(client_id, []) if x["contrat_id"] == c["contrat_id"]]
        included.append("equipment covered: " + (", ".join(covered) if covered else "none attached in the fleet file"))
    return Coverage(equipment_id=eq_id, contract_id=c["contrat_id"], plan=c["formule"],
                    guaranteed_response_h=SLA_H[c["formule"]], included=included)


def equipments(d: BrevaneData, client_id: str) -> list[dict]:
    return [{
        "equipment_id": e["equipement_id"], "type": e["type"], "brand": e["marque"], "model": e["modele"],
        "in_service_since": e["date_mise_en_service"], "contract_id": e["contrat_id"] or None,
        "location": e["localisation"],
    } for e in d.fleet_by_client.get(client_id, [])]


# ---------------------------------------------------------------- account
def account_status(d: BrevaneData, client_id: str, today: D.date) -> dict:
    invoices = []
    for r in d.invoices_paris:
        if r["client_ref"] == client_id and not r["date_reglement"]:
            due = day(r["date_echeance"])
            invoices.append({"number": r["numero"], "date": r["date_facture"], "due_date": due.isoformat() if due else None,
                             "incl_vat": float(r["montant_ttc"]), "days_late": max(0, (today - due).days) if due else 0,
                             "reminders": int(r["nb_relances"] or 0), "nature": r["nature"]})
    for r in d.invoices_lyon:
        if r["Code client"] == client_id and not r["Réglée le"]:
            due = day(r["Echéance"]); inv = day(r["Date"])
            invoices.append({"number": r["N° pièce"], "date": inv.isoformat() if inv else r["Date"],
                             "due_date": due.isoformat() if due else None, "incl_vat": num(r["Total TTC"]) or 0.0,
                             "days_late": max(0, (today - due).days) if due else 0,
                             "reminders": int(r["Relances"] or 0), "nature": r["Nature"].lower()})
    invoices.sort(key=lambda x: x["date"])
    quote_list = sorted(({"quote_id": r["devis_id"], "subject": r["objet"], "amount_excl_vat": float(r["montant_ht"]),
                          "status": r["statut"], "requested_on": r["date_demande"], "sent_on": r["date_envoi"] or None}
                         for r in d.quote_rows if r["client_ref"] == client_id),
                        key=lambda x: x["requested_on"], reverse=True)
    return {"open_invoices": invoices, "total_due": round(sum(f["incl_vat"] for f in invoices), 2), "quotes": quote_list}


# ---------------------------------------------------------------- leak checks
def _last_checks(d: BrevaneData) -> dict[str, D.date]:
    last = d.__dict__.get("_last_leak_checks")
    if last is not None:
        return last
    last = {}
    for r in d.jobs_paris:
        if r["type"] == "controle_etancheite" and r["statut"] == "terminee" and r["equipement_id"]:
            x = day(r["debut_intervention"])
            if x and x > last.get(r["equipement_id"], D.date.min):
                last[r["equipement_id"]] = x
    for r in d.jobs_lyon:
        if r["Type"] == "CTRL FLUIDE" and r["Etat"] == "TERMINEE" and r["Matériel"].startswith("EQ-"):
            x = day(r["Date interv"])
            if x and x > last.get(r["Matériel"], D.date.min):
                last[r["Matériel"]] = x
    d.__dict__["_last_leak_checks"] = last
    return last


def leak_check_status(d: BrevaneData, client_id: str, today: D.date) -> list[dict]:
    last_done = _last_checks(d)
    out = []
    for e in d.fleet_by_client.get(client_id, []):
        if e["fluide"] not in GWP:
            continue
        site = "Lyon" if e["agence"] == "Vénissieux" else "Paris"
        covered = bool(e["contrat_id"]) and valid_contract(d, e["contrat_id"], today) is not None
        kg = num(e["charge_kg"])
        teq = kg * GWP[e["fluide"]] / 1000 if kg is not None else None
        dates = [x for x in (day(e["dernier_controle_etancheite"]), last_done.get(e["equipement_id"])) if x]
        last = max(dates) if dates else None
        if teq is None:
            interval_months, status = None, "charge_unknown"
        elif teq <= 5:
            interval_months, status = None, "not_required"
        else:
            interval_months = 6 if teq > 50 else 12
            if last is None:
                status = "never"
            else:
                status = "overdue" if (today - last).days > (182 if interval_months == 6 else 365) else "up_to_date"
        out.append({
            "equipment_id": e["equipement_id"], "type": e["type"], "refrigerant": e["fluide"], "charge_kg": kg,
            "teq_co2": round(teq, 2) if teq is not None else None, "interval_months": interval_months,
            "last_check": last.isoformat() if last else None, "status": status, "under_contract": covered,
            "check_price_excl_vat": 0 if covered else RATES[site]["leak_check"],
        })
    return out


# ---------------------------------------------------------------- service requests
def add_business_hours(start: D.datetime, hours: float) -> D.datetime:
    """Adds working hours (Mon-Fri, 8 a.m. to 6 p.m.)."""
    t = start
    left = hours * 3600
    while left > 0:
        if t.weekday() >= 5 or t.hour >= 18:
            t = (t + D.timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
            continue
        if t.hour < 8:
            t = t.replace(hour=8, minute=0, second=0, microsecond=0)
            continue
        end_of_day = t.replace(hour=18, minute=0, second=0, microsecond=0)
        step = min(left, (end_of_day - t).total_seconds())
        t += D.timedelta(seconds=step)
        left -= step
    return t


def create_request(d: BrevaneData, client_id: str, equipment_id: str, symptom: str, urgent: bool,
                   today: D.date, now: D.datetime | None = None) -> dict:
    site = _site(d, client_id)
    rates = RATES[site]
    e = _equipment_of(d, client_id, equipment_id)
    cov = coverage(d, client_id, e["equipement_id"], today) if e else None
    plan = cov.plan if cov else None
    priority = "P1" if urgent else "P2"
    outside_contract = (f"€{rates['call_out']} call-out + €{rates['hourly']} an hour of labour (per half hour started, "
                        "1 h minimum), parts at catalogue price")
    if plan == "Premium":
        price = "included in your Premium contract"
    elif plan == "Confort":
        price = "included in your Confort contract (call-out and labour); parts at catalogue price"
    elif plan == "Essentiel":
        price = (f"call-out included in your Essentiel contract; labour €{rates['hourly']} an hour and parts at "
                 "catalogue price")
    else:
        price = outside_contract
        if e is None and client_contract(d, client_id, today):
            price += " (to be confirmed: name the equipment, it may be covered by your contract)"
    due_date = None
    if plan:
        guaranteed_hours = SLA_H[plan] if (plan != "Premium" or urgent) else SLA_H["Confort"]
        start = now or D.datetime.combine(today, D.datetime.now().time()).replace(second=0, microsecond=0)
        due_date = add_business_hours(start, guaranteed_hours)
    request_id = f"REQ-{today:%Y%m%d}-{next(_REQ_SEQ):04d}"
    REQUESTS[request_id] = {
        "request_id": request_id, "client_id": client_id, "equipment_id": e["equipement_id"] if e else None,
        "symptom": symptom, "priority": priority, "plan": plan,
        "contractual_deadline": due_date, "quoted_price": price, "site": site,
    }
    return {"request_id": request_id, "priority": priority, "contractual_deadline": due_date, "quoted_price": price}


# ---------------------------------------------------------------- invoices
def find_invoice(d: BrevaneData, number: str) -> dict | None:
    """Sage (Paris) or EBP (Lyon) invoice, in one format."""
    number = (number or "").strip().upper()
    paris_by_number = d.__dict__.get("_paris_invoice_by_number")
    if paris_by_number is None:
        paris_by_number = d.__dict__["_paris_invoice_by_number"] = {r["numero"].upper(): r for r in d.invoices_paris}
        d.__dict__["_lyon_invoice_by_number"] = {r["N° pièce"].upper(): r for r in d.invoices_lyon}
    r = paris_by_number.get(number)
    if r:
        return {"number": r["numero"], "site": "Paris", "client_id": r["client_ref"], "date": r["date_facture"],
                "due_date": r["date_echeance"], "nature": r["nature"], "excl_vat": float(r["montant_ht"]),
                "incl_vat": float(r["montant_ttc"]), "paid_on": r["date_reglement"] or None,
                "reminders": int(r["nb_relances"] or 0), "intervention": r["intervention_id"] or None,
                "contract_id": r["contrat_id"] or None}
    r = d.__dict__["_lyon_invoice_by_number"].get(number)
    if r:
        inv, due, paid = day(r["Date"]), day(r["Echéance"]), day(r["Réglée le"])
        return {"number": r["N° pièce"], "site": "Lyon", "client_id": r["Code client"],
                "date": inv.isoformat() if inv else r["Date"], "due_date": due.isoformat() if due else r["Echéance"],
                "nature": r["Nature"].lower(), "excl_vat": num(r["Total HT"]) or 0.0, "incl_vat": num(r["Total TTC"]) or 0.0,
                "paid_on": paid.isoformat() if paid else None, "reminders": int(r["Relances"] or 0),
                "intervention": r["Réf. bon"] or None, "contract_id": None}
    return None


def invoice_diagnostic(d: BrevaneData, inv: dict) -> dict:
    """Recomputes what a service invoice should have been under the equipment's contract (fleet file)."""
    from backend.engine.data import expected_paris, expected_lyon, paris_plan, lyon_plan, minutes, parts_value

    out = {"number": inv["number"], "invoiced_excl_vat": inv["excl_vat"], "intervention": inv["intervention"],
           "equipment_id": None, "plan": None, "contract_id": None, "expected_excl_vat": None,
           "difference_excl_vat": None, "conclusion": ""}
    iid = inv["intervention"]
    if inv["nature"] != "intervention" or not iid:
        out["conclusion"] = "invoice not linked to a visit: manual check by accounting"
        return out
    if inv["site"] == "Paris":
        r = next((x for x in d.jobs_paris if x["intervention_id"] == iid), None)
        if r is None:
            out["conclusion"] = "visit not found"
            return out
        when = day(r["debut_intervention"]) or day(inv["date"])
        plan = paris_plan(d, r, when)
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else r["type"])
        expected = expected_paris(kind, plan, int(r["duree_sur_site_min"] or 0), parts_value(d, iid))
        eq = r["equipement_id"] or None
    else:
        r = next((x for x in d.jobs_lyon if x["N° bon"] == iid), None)
        if r is None:
            out["conclusion"] = "job sheet not found"
            return out
        when = day(r["Date interv"]) or day(inv["date"])
        plan, _src = lyon_plan(d, r, when)
        kind = {"DEP": "DEP", "RETOUR": "RETOUR", "CTRL FLUIDE": "CTRL"}.get(r["Type"], r["Type"])
        if r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        expected = expected_lyon(kind, plan, minutes(r["Durée"]) or 0, parts_value(d, iid))
        eq = r["Matériel"] if r["Matériel"].startswith("EQ-") else None
    e = d.eq.get(eq or "")
    contract = valid_contract(d, e["contrat_id"], when) if e and e["contrat_id"] else client_contract(d, inv["client_id"], when)
    out.update(equipment_id=eq, plan=plan, contract_id=contract["contrat_id"] if contract and plan else None,
               expected_excl_vat=round(expected, 2), difference_excl_vat=round(inv["excl_vat"] - expected, 2))
    if plan is None:
        out["conclusion"] = "equipment not covered by a contract on the visit date: rates without contract"
    elif out["difference_excl_vat"] > 1:
        out["conclusion"] = (f"equipment covered by the {plan} contract: the invoice exceeds the amount the "
                             "contract provides for; to be corrected by accounting")
    else:
        out["conclusion"] = f"invoice consistent with the {plan} contract"
    return out
