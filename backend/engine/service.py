"""Outils de service client : suivi d'intervention, couverture contrat, compte, fluides, demandes."""
import csv
import datetime as D
import itertools

from backend.config import DATA_DIR
from backend.engine.data import BrevaneData, client_contract, day, num, valid_contract
from backend.engine.identity import get_client
from backend.models import Coverage

SLA_H = {"Premium": 4, "Confort": 24, "Essentiel": 48}
INCLUS = {
    "Essentiel": ["déplacement en dépannage", "1 visite préventive par an", "contrôle d'étanchéité"],
    "Confort": ["déplacement en dépannage", "main d'œuvre en dépannage", "2 visites préventives par an",
                "contrôle d'étanchéité"],
    "Premium": ["déplacement en dépannage", "main d'œuvre en dépannage", "pièces en dépannage",
                "2 visites préventives par an", "contrôle d'étanchéité", "portail client"],
}
GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
TARIF = {
    "Paris": {"deplacement": 79, "horaire": 92, "controle": 145},
    "Lyon": {"deplacement": 69, "horaire": 86, "controle": 135},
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


def _tech_name(matricule: str) -> str | None:
    global _TECH
    if _TECH is None:
        _TECH = _technicians()
    return _TECH.get(matricule)


def _site(d: BrevaneData, client_id: str) -> str:
    c = get_client(d, client_id)
    return c.site if c else ("Lyon" if client_id.startswith("411LY") else "Paris")


# ---------------------------------------------------------------- suivi
def intervention_status(d: BrevaneData, client_id: str, today: D.date) -> list[dict]:
    """Interventions planifiées du client à partir de `today` (et celles en cours / en attente de pièce)."""
    out = []
    for r in d.planif_by_client.get(client_id, []):
        when = day(r["date_prevue"])
        if when is None or (when < today and r["statut"] not in ("en_cours", "en_attente_piece")):
            continue
        out.append({
            "planif_id": r["planif_id"], "date": when.isoformat(), "creneau": r["creneau_prevu"],
            "type": r["type"], "priorite": r["priorite"], "statut": r["statut"],
            "piece_attendue": r["piece_attendue"] or None,
            "piece_libelle": d.cat.get(r["piece_attendue"], {}).get("libelle") if r["piece_attendue"] else None,
            "technicien": r["technicien"], "technicien_prenom": _tech_name(r["technicien"]),
            "equipement_id": r["equipement_id"] or None, "note": r["notes_dispatch"],
        })
    return sorted(out, key=lambda x: (x["date"], x["creneau"]))


# ---------------------------------------------------------------- contrat
def _equipment_of(d: BrevaneData, client_id: str, equipement_id: str | None) -> dict | None:
    e = d.eq.get(equipement_id or "")
    return e if e and e["client_ref"] == client_id else None


def coverage(d: BrevaneData, client_id: str, equipement_id: str | None, today: D.date) -> Coverage:
    """Périmètre réel : le contrat couvre seulement les équipements rattachés dans le parc."""
    e = _equipment_of(d, client_id, equipement_id)
    if e is not None:
        c = valid_contract(d, e["contrat_id"], today) if e["contrat_id"] else None
        eq_id = e["equipement_id"]
    else:
        c = client_contract(d, client_id, today)
        eq_id = None
    if not c:
        return Coverage(equipement_id=eq_id, contrat_id=None, formule=None, delai_garanti_h=None, inclus=[])
    inclus = list(INCLUS[c["formule"]])
    if eq_id is None:
        covered = [x["equipement_id"] for x in d.parc_by_client.get(client_id, []) if x["contrat_id"] == c["contrat_id"]]
        inclus.append("équipements couverts : " + (", ".join(covered) if covered else "aucun rattaché au parc"))
    return Coverage(equipement_id=eq_id, contrat_id=c["contrat_id"], formule=c["formule"],
                    delai_garanti_h=SLA_H[c["formule"]], inclus=inclus)


def equipments(d: BrevaneData, client_id: str) -> list[dict]:
    return [{
        "equipement_id": e["equipement_id"], "type": e["type"], "marque": e["marque"], "modele": e["modele"],
        "mise_en_service": e["date_mise_en_service"], "contrat_id": e["contrat_id"] or None,
        "localisation": e["localisation"],
    } for e in d.parc_by_client.get(client_id, [])]


# ---------------------------------------------------------------- compte
def account_status(d: BrevaneData, client_id: str, today: D.date) -> dict:
    factures = []
    for r in d.fi:
        if r["client_ref"] == client_id and not r["date_reglement"]:
            due = day(r["date_echeance"])
            factures.append({"numero": r["numero"], "date": r["date_facture"], "echeance": due.isoformat() if due else None,
                             "ttc": float(r["montant_ttc"]), "jours_retard": max(0, (today - due).days) if due else 0,
                             "relances": int(r["nb_relances"] or 0), "nature": r["nature"]})
    for r in d.fl:
        if r["Code client"] == client_id and not r["Réglée le"]:
            due = day(r["Echéance"]); inv = day(r["Date"])
            factures.append({"numero": r["N° pièce"], "date": inv.isoformat() if inv else r["Date"],
                             "echeance": due.isoformat() if due else None, "ttc": num(r["Total TTC"]) or 0.0,
                             "jours_retard": max(0, (today - due).days) if due else 0,
                             "relances": int(r["Relances"] or 0), "nature": r["Nature"].lower()})
    factures.sort(key=lambda x: x["date"])
    devis = sorted(({"devis_id": r["devis_id"], "objet": r["objet"], "montant_ht": float(r["montant_ht"]),
                     "statut": r["statut"], "date_demande": r["date_demande"], "date_envoi": r["date_envoi"] or None}
                    for r in d.devis if r["client_ref"] == client_id), key=lambda x: x["date_demande"], reverse=True)
    return {"factures_ouvertes": factures, "total_du": round(sum(f["ttc"] for f in factures), 2), "devis": devis}


# ---------------------------------------------------------------- fluides
def _last_checks(d: BrevaneData) -> dict[str, D.date]:
    last = d.__dict__.get("_last_leak_checks")
    if last is not None:
        return last
    last = {}
    for r in d.idf:
        if r["type"] == "controle_etancheite" and r["statut"] == "terminee" and r["equipement_id"]:
            x = day(r["debut_intervention"])
            if x and x > last.get(r["equipement_id"], D.date.min):
                last[r["equipement_id"]] = x
    for r in d.ly:
        if r["Type"] == "CTRL FLUIDE" and r["Etat"] == "TERMINEE" and r["Matériel"].startswith("EQ-"):
            x = day(r["Date interv"])
            if x and x > last.get(r["Matériel"], D.date.min):
                last[r["Matériel"]] = x
    d.__dict__["_last_leak_checks"] = last
    return last


def leak_check_status(d: BrevaneData, client_id: str, today: D.date) -> list[dict]:
    last_done = _last_checks(d)
    out = []
    for e in d.parc_by_client.get(client_id, []):
        if e["fluide"] not in GWP:
            continue
        site = "Lyon" if e["agence"] == "Vénissieux" else "Paris"
        covered = bool(e["contrat_id"]) and valid_contract(d, e["contrat_id"], today) is not None
        kg = num(e["charge_kg"])
        teq = kg * GWP[e["fluide"]] / 1000 if kg is not None else None
        dates = [x for x in (day(e["dernier_controle_etancheite"]), last_done.get(e["equipement_id"])) if x]
        last = max(dates) if dates else None
        if teq is None:
            periode, statut = None, "charge_inconnue"
        elif teq <= 5:
            periode, statut = None, "non_soumis"
        else:
            periode = 6 if teq > 50 else 12
            if last is None:
                statut = "jamais"
            else:
                statut = "en_retard" if (today - last).days > (182 if periode == 6 else 365) else "a_jour"
        out.append({
            "equipement_id": e["equipement_id"], "type": e["type"], "fluide": e["fluide"], "charge_kg": kg,
            "teq_co2": round(teq, 2) if teq is not None else None, "periodicite_mois": periode,
            "dernier_controle": last.isoformat() if last else None, "statut": statut, "sous_contrat": covered,
            "prix_controle_ht": 0 if covered else TARIF[site]["controle"],
        })
    return out


# ---------------------------------------------------------------- demandes
def add_business_hours(start: D.datetime, hours: float) -> D.datetime:
    """Ajoute des heures ouvrées (lun-ven, 8h-18h)."""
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


def create_request(d: BrevaneData, client_id: str, equipement_id: str, symptome: str, urgent: bool,
                   today: D.date, now: D.datetime | None = None) -> dict:
    site = _site(d, client_id)
    tarif = TARIF[site]
    e = _equipment_of(d, client_id, equipement_id)
    cov = coverage(d, client_id, e["equipement_id"], today) if e else None
    formule = cov.formule if cov else None
    priorite = "P1" if urgent else "P2"
    hors_contrat = f"{tarif['deplacement']} € de déplacement + {tarif['horaire']} €/h de main d'œuvre (par demi-heure entamée, 1 h minimum), pièces au tarif catalogue"
    if formule == "Premium":
        prix = "inclus dans votre contrat Premium"
    elif formule == "Confort":
        prix = "inclus dans votre contrat Confort (déplacement et main d'œuvre) ; pièces au tarif catalogue"
    elif formule == "Essentiel":
        prix = f"déplacement inclus dans votre contrat Essentiel ; main d'œuvre {tarif['horaire']} €/h et pièces au tarif catalogue"
    else:
        prix = hors_contrat
        if e is None and client_contract(d, client_id, today):
            prix += " (à confirmer : précisez l'équipement, il est peut-être couvert par votre contrat)"
    echeance = None
    if formule:
        delai = SLA_H[formule] if (formule != "Premium" or urgent) else SLA_H["Confort"]
        start = now or D.datetime.combine(today, D.datetime.now().time()).replace(second=0, microsecond=0)
        echeance = add_business_hours(start, delai)
    demande_id = f"DEM-{today:%Y%m%d}-{next(_REQ_SEQ):04d}"
    REQUESTS[demande_id] = {
        "demande_id": demande_id, "client_id": client_id, "equipement_id": e["equipement_id"] if e else None,
        "symptome": symptome, "priorite": priorite, "formule": formule,
        "echeance_contractuelle": echeance, "prix_annonce": prix, "site": site,
    }
    return {"demande_id": demande_id, "priorite": priorite, "echeance_contractuelle": echeance, "prix_annonce": prix}


# ---------------------------------------------------------------- factures
def find_invoice(d: BrevaneData, numero: str) -> dict | None:
    """Facture Sage (Paris) ou EBP (Lyon), au même format."""
    numero = (numero or "").strip().upper()
    fi = d.__dict__.get("_fi_by_num")
    if fi is None:
        fi = d.__dict__["_fi_by_num"] = {r["numero"].upper(): r for r in d.fi}
        d.__dict__["_fl_by_num"] = {r["N° pièce"].upper(): r for r in d.fl}
    r = fi.get(numero)
    if r:
        return {"numero": r["numero"], "site": "Paris", "client_id": r["client_ref"], "date": r["date_facture"],
                "echeance": r["date_echeance"], "nature": r["nature"], "ht": float(r["montant_ht"]),
                "ttc": float(r["montant_ttc"]), "reglee_le": r["date_reglement"] or None,
                "relances": int(r["nb_relances"] or 0), "intervention": r["intervention_id"] or None,
                "contrat_id": r["contrat_id"] or None}
    r = d.__dict__["_fl_by_num"].get(numero)
    if r:
        inv, due, paid = day(r["Date"]), day(r["Echéance"]), day(r["Réglée le"])
        return {"numero": r["N° pièce"], "site": "Lyon", "client_id": r["Code client"],
                "date": inv.isoformat() if inv else r["Date"], "echeance": due.isoformat() if due else r["Echéance"],
                "nature": r["Nature"].lower(), "ht": num(r["Total HT"]) or 0.0, "ttc": num(r["Total TTC"]) or 0.0,
                "reglee_le": paid.isoformat() if paid else None, "relances": int(r["Relances"] or 0),
                "intervention": r["Réf. bon"] or None, "contrat_id": None}
    return None


def invoice_diagnostic(d: BrevaneData, inv: dict) -> dict:
    """Recalcule ce que la facture d'intervention aurait dû être selon le contrat de l'équipement (parc)."""
    from backend.engine.data import expected_idf, expected_ly, idf_formule, ly_formule, minutes, parts_value

    out = {"numero": inv["numero"], "montant_facture_ht": inv["ht"], "intervention": inv["intervention"],
           "equipement_id": None, "formule": None, "contrat_id": None, "montant_attendu_ht": None,
           "ecart_ht": None, "conclusion": ""}
    iid = inv["intervention"]
    if inv["nature"] != "intervention" or not iid:
        out["conclusion"] = "facture sans intervention liée : vérification manuelle par la comptabilité"
        return out
    if inv["site"] == "Paris":
        r = next((x for x in d.idf if x["intervention_id"] == iid), None)
        if r is None:
            out["conclusion"] = "intervention introuvable"
            return out
        when = day(r["debut_intervention"]) or day(inv["date"])
        formule = idf_formule(d, r, when)
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else r["type"])
        expected = expected_idf(kind, formule, int(r["duree_sur_site_min"] or 0), parts_value(d, iid))
        eq = r["equipement_id"] or None
    else:
        r = next((x for x in d.ly if x["N° bon"] == iid), None)
        if r is None:
            out["conclusion"] = "bon d'intervention introuvable"
            return out
        when = day(r["Date interv"]) or day(inv["date"])
        formule, _src = ly_formule(d, r, when)
        kind = {"DEP": "DEP", "RETOUR": "RETOUR", "CTRL FLUIDE": "CTRL"}.get(r["Type"], r["Type"])
        if r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        expected = expected_ly(kind, formule, minutes(r["Durée"]) or 0, parts_value(d, iid))
        eq = r["Matériel"] if r["Matériel"].startswith("EQ-") else None
    e = d.eq.get(eq or "")
    contrat = valid_contract(d, e["contrat_id"], when) if e and e["contrat_id"] else client_contract(d, inv["client_id"], when)
    out.update(equipement_id=eq, formule=formule, contrat_id=contrat["contrat_id"] if contrat and formule else None,
               montant_attendu_ht=round(expected, 2), ecart_ht=round(inv["ht"] - expected, 2))
    if formule is None:
        out["conclusion"] = "équipement non couvert par un contrat à la date de l'intervention : tarif hors contrat"
    elif out["ecart_ht"] > 1:
        out["conclusion"] = (f"équipement couvert par le contrat {formule} : la facture dépasse le montant prévu "
                             f"par le contrat ; à corriger par la comptabilité")
    else:
        out["conclusion"] = f"facture conforme au contrat {formule}"
    return out
