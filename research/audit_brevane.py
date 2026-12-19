#!/usr/bin/env python3
"""Audit chiffré de Brévane (Kaoly Hackathon 2026).

Reproduit tous les chiffres de research/KNOWLEDGE_BASE.md à partir de data/.
Bibliothèque standard uniquement (pas besoin de pandas) :

    python3 research/audit_brevane.py            # tout
    python3 research/audit_brevane.py facturation contrats   # certaines sections

Conventions :
- Fin de l'historique = 2026-11-30 (export du 2026-12-01).
- "Récent" = intervention de moins de 6 semaines : encore facturable
  (règle comptable : un bon non facturé 6 semaines après l'intervention ne l'est jamais).
- Le statut contrat d'un équipement vient de parc_equipements.contrat_id
  (colonne "authoritative" selon SCHEMA.json), valide si date_debut <= date <= date_fin.
- Valorisation au tarif 2026 : déplacement 79 € (IDF) / 69 € (Lyon), main d'œuvre
  92 €/h (IDF) / 86 €/h (Lyon) par demi-heure entamée, 1 h minimum, pièces au prix
  de vente catalogue. Ce modèle reproduit exactement >95 % des factures existantes.
"""
import csv
import collections as C
import datetime as D
import json
import math
import re
import statistics as S
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
END = D.date(2026, 11, 30)
CUT = END - D.timedelta(days=42)          # limite des 6 semaines
Y12 = D.date(2025, 12, 1)                 # fenêtre des 12 derniers mois


# ---------------------------------------------------------------- chargement
def rd(path, sep=",", enc="utf-8"):
    with open(DATA / path, encoding=enc) as f:
        return list(csv.DictReader(f, delimiter=sep))


def rd_ly(path):
    return rd(path, ";", "utf-8-sig")


def jl(path):
    with open(DATA / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def num(x):
    """'1 140,00' -> 1140.0 ; gère aussi les nombres au format point."""
    x = (x or "").replace(" ", "").replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return None


def day(x):
    x = (x or "").strip().split(" ")[0].split("T")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return D.datetime.strptime(x, fmt).date()
        except ValueError:
            pass
    return None


def minutes(x):
    """Durée Lyon : '1h16' -> 76, '45' -> 45."""
    x = (x or "").strip()
    m = re.match(r"^(\d+)\s*h\s*(\d*)$", x)
    if m:
        return int(m[1]) * 60 + int(m[2] or 0)
    m = re.match(r"^(\d+)$", x)
    return int(m[1]) if m else None


def labor(mins, rate):
    """Main d'œuvre : par demi-heure entamée, 1 h minimum."""
    return rate * max(1, math.ceil(max(mins, 0) / 30) / 2)


def med(xs):
    xs = list(xs)
    return S.median(xs) if xs else None


def eur(x):
    return f"{x:,.0f} €".replace(",", " ")


def pct(a, b):
    return f"{100 * a / b:.1f} %" if b else "n/a"


print("Chargement des données…", file=sys.stderr)
IDF = rd("interventions/interventions_idf.csv")
LY = rd_ly("interventions/interventions_lyon.csv")
FI = rd("finance/factures_idf_sage.csv")
FL = rd_ly("finance/factures_lyon_ebp.csv")
CT = rd("contrats/contrats_maintenance.csv")
PARC = rd("parc/parc_equipements.csv")
CLI = rd("crm/clients_idf_sellsy.csv")
CLY = rd_ly("crm/clients_lyon_ebp.csv")
SAL = rd("rh/salaries.csv")
CAT = {r["ref"]: r for r in rd("stock/catalogue_pieces.csv")}
PU_ROWS = rd("interventions/pieces_utilisees.csv")
GAR = rd("stock/garanties_constructeur.csv")
EMAILS = jl("messagerie/courriels.jsonl")
TEAMS = jl("messagerie/teams.jsonl")

PU = C.defaultdict(list)
for p in PU_ROWS:
    PU[p["intervention_id"]].append(p)
CTD = {c["contrat_id"]: c for c in CT}
EQ = {e["equipement_id"]: e for e in PARC}
FI_BY_INT = {r["intervention_id"]: r for r in FI if r["intervention_id"]}
FL_BY_BON = {r["Réf. bon"]: r for r in FL if r["Réf. bon"]}
CT_BY_CLIENT = C.defaultdict(list)
for c in CT:
    CT_BY_CLIENT[c["client_ref"]].append(c)
ACTIVE_CLIENTS = {r["id_client"] for r in CLI if r["statut"] == "actif"} | {
    r["Code"] for r in CLY if r["Actif"] == "Oui"}


def parts_value(iid):
    return sum(float(CAT[p["ref_piece"]]["prix_vente_ht"]) * float(p["quantite"] or 1)
               for p in PU.get(iid, []) if p["ref_piece"] in CAT)


def contract_end(c):
    return day(c["date_fin"]) if c["date_fin"] else D.date(2099, 1, 1)


def valid_contract(cid, d):
    c = CTD.get(cid)
    return c if c and day(c["date_debut"]) <= d <= contract_end(c) else None


def client_contract(client, d):
    for c in CT_BY_CLIENT.get(client, []):
        if day(c["date_debut"]) <= d <= contract_end(c):
            return c
    return None


def expected_idf(kind, formule, mins, parts):
    """Montant HT qui aurait dû être facturé (règles conditions_contrats_2026 + grille 2026)."""
    if kind == "controle_etancheite":
        return 0 if formule else 145
    if kind == "absent":
        return 0 if formule else 79
    L = labor(mins, 92)
    travel = 79 if kind == "depannage" else 0
    if formule is None:
        return travel + L + parts
    if kind == "depannage":
        return {"Essentiel": L + parts, "Confort": parts, "Premium": 0}[formule]
    return {"Essentiel": parts, "Confort": parts, "Premium": 0}[formule]   # revisite


def expected_ly(kind, formule, mins, parts):
    if kind == "CTRL":
        return 0 if formule else 135
    if kind == "ABSENT":
        return 0 if formule else 69
    L = labor(mins, 86)
    travel = 69 if kind == "DEP" else 0
    if formule is None:
        return travel + L + parts
    if kind == "DEP":
        return {"Essentiel": L + parts, "Confort": parts, "Premium": 0}[formule]
    return {"Essentiel": parts, "Confort": parts, "Premium": 0}[formule]   # RETOUR


def idf_formule(r, d):
    e = EQ.get(r["equipement_id"])
    if e:
        c = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
    else:
        c = valid_contract(r["contrat_id"], d) if r["contrat_id"] else None
    return c["formule"] if c else None


def ly_formule(r, d):
    """Équipement identifié -> parc ; sinon (texte libre) -> contrat du client."""
    e = EQ.get(r["Matériel"]) if r["Matériel"].startswith("EQ-") else None
    if e:
        c = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
        return (c["formule"] if c else None), "parc"
    c = client_contract(r["Code client"], d)
    return (c["formule"] if c else None), "client"


SECTIONS = {}


def section(name):
    def deco(fn):
        SECTIONS[name] = fn
        return fn
    return deco


# ---------------------------------------------------------------- 0. validation
@section("validation")
def validation():
    print("Chiffre d'affaires HT reconstitué (12 mois déc. 2025 → nov. 2026) :")
    ca_idf = sum(float(r["montant_ht"]) for r in FI if day(r["date_facture"]) >= Y12)
    ca_ly = sum(num(r["Total HT"]) for r in FL if day(r["Date"]) >= Y12)
    print(f"  IDF {eur(ca_idf)} | Lyon {eur(ca_ly)} | total {eur(ca_idf + ca_ly)}  (prévision DAF 2026 : 14 150 k€)")
    enc = sum(float(r["montant_ttc"]) for r in FI if not r["date_reglement"]) + \
        sum(num(r["Total TTC"]) for r in FL if not r["Réglée le"])
    print(f"Créances clients TTC non réglées : {eur(enc)}  (bilan au 30/11/2026 : 3 470 k€)")


# ---------------------------------------------------------------- 1. facturation
@section("facturation")
def facturation():
    print("--- Paris (IDF) : interventions facturables sans facture")
    lost = C.Counter(); lost_v = C.Counter(); base = C.Counter(); cause = C.Counter()
    for r in IDF:
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else None)
        if kind not in ("depannage", "revisite", "controle_etancheite", "absent"):
            continue
        d = day(r["debut_intervention"]); iid = r["intervention_id"]
        f = idf_formule(r, d)
        exp = expected_idf(kind, f, int(r["duree_sur_site_min"] or 0), parts_value(iid))
        if exp <= 0.5:
            continue
        per = "récent" if d > CUT else "perdu"
        base[(per, r["rapport"])] += 1
        if iid not in FI_BY_INT:
            lost[(per, r["rapport"])] += 1
            lost_v[per] += exp
            lost_v[(per, d.year)] += exp
            if per == "perdu" and r["contrat_id"] and not f:
                cause["contrat appliqué à un équipement non couvert"] += 1
    for rp in ("papier", "app"):
        print(f"  rapport {rp:6}: {lost[('perdu', rp)]} perdus / {base[('perdu', rp)]} facturables "
              f"= {pct(lost[('perdu', rp)], base[('perdu', rp)])}")
    print(f"  perdus (>6 sem.) : {sum(v for k, v in lost.items() if k[0] == 'perdu')} bons, {eur(lost_v['perdu'])} "
          f"(2025 : {eur(lost_v[('perdu', 2025)])}, 2026 : {eur(lost_v[('perdu', 2026)])})")
    print(f"  dont {cause['contrat appliqué à un équipement non couvert']} où un contrat a été appliqué à un équipement hors périmètre")
    print(f"  ENCORE FACTURABLES (<6 sem.) : {sum(v for k, v in lost.items() if k[0] == 'récent')} bons, {eur(lost_v['récent'])}")
    lag = C.defaultdict(list)
    for r in IDF:
        inv = FI_BY_INT.get(r["intervention_id"])
        if inv and r["debut_intervention"]:
            lag[r["rapport"]].append((day(inv["date_facture"]) - day(r["debut_intervention"])).days)
    print(f"  délai intervention → facture : papier {med(lag['papier'])} j, appli {med(lag['app'])} j (médianes)")

    print("--- Lyon : rapprochement bons ↔ factures (y compris factures sans réf. de bon)")
    need = []
    lyrows = {}
    for r in LY:
        d = day(r["Date interv"]); b = r["N° bon"]; m = minutes(r["Durée"]) or 0
        f, src = ly_formule(r, d)
        lyrows[b] = (r, d, f, src, m)
        kind = None
        if r["Etat"] == "TERMINEE" and r["Type"] in ("DEP", "RETOUR"):
            kind = r["Type"]
        elif r["Etat"] == "TERMINEE" and r["Type"] == "CTRL FLUIDE":
            kind = "CTRL"
        elif r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        if kind:
            exp = expected_ly(kind, f, m, parts_value(b))
            if exp > 0.5:
                need.append((b, r["Code client"], d, exp))
    missing = [x for x in need if x[0] not in FL_BY_BON]
    unlinked = C.defaultdict(list)
    for i in FL:
        if i["Nature"] == "INTERVENTION" and not i["Réf. bon"]:
            unlinked[i["Code client"]].append((day(i["Date"]), num(i["Total HT"])))
    by_client = C.defaultdict(list)
    for x in missing:
        by_client[x[1]].append(x)
    matched = set(); exact = 0
    for client, invs in unlinked.items():
        for inv_d, inv_amt in sorted(invs):
            best = None
            for x in by_client.get(client, []):
                if x[0] in matched:
                    continue
                lag = (inv_d - x[2]).days
                if 0 <= lag <= 90:
                    score = (0 if abs(x[3] - inv_amt) < 1 else 1, lag)
                    if best is None or score < best[0]:
                        best = (score, x)
            if best:
                matched.add(best[1][0]); exact += best[0][0] == 0
    truly = [x for x in missing if x[0] not in matched]
    old = [x for x in truly if x[2] <= CUT]; rec = [x for x in truly if x[2] > CUT]
    base_old = [x for x in need if x[2] <= CUT]
    print(f"  bons qui doivent donner une facture : {len(need)} ; sans facture liée : {len(missing)}")
    print(f"  factures sans réf. de bon : {sum(map(len, unlinked.values()))}, rapprochées : {len(matched)} (dont {exact} au montant exact)")
    print(f"  PERDUS (>6 sem.) : {len(old)} bons = {pct(len(old), len(base_old))}, {eur(sum(x[3] for x in old))} "
          f"(2025 : {eur(sum(x[3] for x in old if x[2].year == 2025))}, 2026 : {eur(sum(x[3] for x in old if x[2].year == 2026))})")
    print(f"  ENCORE FACTURABLES (<6 sem.) : {len(rec)} bons, {eur(sum(x[3] for x in rec))}")
    saisie = [(day(r["Saisi le"]) - d).days for (r, d, f, src, m) in lyrows.values() if day(r["Saisi le"])]
    lag_inv = [(day(FL_BY_BON[b]["Date"]) - lyrows[b][1]).days for b in FL_BY_BON if b in lyrows]
    print(f"  délai bon papier → saisie : médiane {med(saisie)} j (p90 {sorted(saisie)[int(.9 * len(saisie))]} j) ; "
          f"intervention → facture : médiane {med(lag_inv)} j, {sum(x > 42 for x in lag_inv)} factures après 6 semaines")

    print("--- Lyon : clients sous contrat facturés à tort")
    over = {}
    for b, (r, d, f, src, m) in lyrows.items():
        if b in FL_BY_BON and r["Type"] in ("DEP", "RETOUR") and r["Etat"] == "TERMINEE" and f:
            amt = num(FL_BY_BON[b]["Total HT"]); exp = expected_ly(r["Type"], f, m, parts_value(b))
            if amt - exp > 1:
                over[FL_BY_BON[b]["N° pièce"]] = (amt - exp, f, src)
    disputes = {re.search(r"(LY-F[\d-]+)", e["objet"]).group(1) for e in EMAILS
                if e["boite"] == "compta@brevane-fc.fr" and "brevane" not in (e["de"] or "")
                and "LY-F" in (e["objet"] or "")}
    print(f"  {len(over)} factures sur-facturées, {eur(sum(v[0] for v in over.values()))} HT "
          f"(par formule : {dict(C.Counter(v[1] for v in over.values()))} ; statut contrat via parc : "
          f"{sum(v[2] == 'parc' for v in over.values())}, via client : {sum(v[2] == 'client' for v in over.values())})")
    print(f"  mails de contestation reçus sur compta@ : {len(disputes)} (tous sur des factures LY-F) ; "
          f"dont {len(disputes & set(over))} correspondent à une sur-facturation détectée")
    print(f"  sur-facturées NON contestées : {len(set(over) - disputes)} factures, "
          f"{eur(sum(v[0] for k, v in over.items() if k not in disputes))}")
    q = sum(1 for t in TEAMS if t["canal"] == "#lyon" and "déplacement aux clients Confort" in t["texte"])
    print(f"  Teams #lyon : « on facture le déplacement aux clients Confort ou pas ? » posé {q} fois")

    print("--- Paris : contrôle de cohérence des clients sous contrat")
    ok = bad = 0
    for r in IDF:
        if r["statut"] != "terminee" or r["type"] not in ("depannage", "revisite") or not r["contrat_id"]:
            continue
        d = day(r["debut_intervention"]); c = valid_contract(r["contrat_id"], d)
        if not c:
            continue
        iid = r["intervention_id"]; inv = FI_BY_INT.get(iid)
        amt = float(inv["montant_ht"]) if inv else 0
        exp = expected_idf(r["type"], c["formule"], int(r["duree_sur_site_min"] or 0), parts_value(iid))
        ok += abs(amt - exp) < 1; bad += abs(amt - exp) >= 1
    print(f"  interventions sous contrat facturées selon les règles : {pct(ok, ok + bad)} ({bad} écarts)")


# ---------------------------------------------------------------- 2. contrats
def add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


@section("contrats")
def contrats():
    st = C.Counter((c["statut"], c["reconduction"]) for c in CT)
    print(f"Contrats : {dict(st)}")
    mails = C.defaultdict(list)
    for e in EMAILS:
        if e["boite"] == "contrats@brevane-fc.fr":
            m = re.search(r"CT-(?:IDF|LY)-\d+", e["objet"] or "")
            if m:
                mails[m.group(0)].append(day(e["date"]))
    events = []
    for c in CT:
        if c["reconduction"] != "expresse":
            continue
        a = add_years(day(c["date_debut"]), 1); end = day(c["date_fin"]) if c["date_fin"] else None
        while a <= END:
            if a >= D.date(2024, 12, 1):
                sent = [x for x in mails.get(c["contrat_id"], []) if 0 <= (a - x).days <= 120]
                events.append(((end is None) or end > a, bool(sent), max(((a - x).days for x in sent), default=None)))
            if end and a >= end:
                break
            a = add_years(a, 1)
    for s in (True, False):
        ev = [e for e in events if e[1] == s]
        print(f"  échéances exprès {'AVEC' if s else 'SANS'} proposition envoyée : {len(ev)}, "
              f"taux de renouvellement {pct(sum(e[0] for e in ev), len(ev))}")
    leads = [e[2] for e in events if e[1]]
    print(f"  proposition envoyée {med(leads)} j avant l'échéance (médiane) ; {sum(x < 30 for x in leads)} envois à moins d'un mois (règle : ≥ 1 mois)")
    lost = [c for c in CT if c["statut"] == "échu non renouvelé"]
    nomail = [c for c in lost if not any(0 <= (day(c["date_fin"]) - x).days <= 120 for x in mails.get(c["contrat_id"], []))]
    print(f"  échus non renouvelés : {len(lost)} ({eur(sum(float(c['prix_annuel_ht']) for c in lost))}/an), "
          f"dont {len(nomail)} SANS proposition ({eur(sum(float(c['prix_annuel_ht']) for c in nomail))}/an)")
    act = [c for c in CT if c["statut"] == "actif" and c["reconduction"] == "expresse"]
    nxt = []
    for c in act:
        a = add_years(day(c["dernier_renouvellement"]) or day(c["date_debut"]), 1)
        while a <= END:
            a = add_years(a, 1)
        nxt.append((a, c))
    for n in (30, 90, 180):
        s = [c for a, c in nxt if (a - END).days <= n]
        print(f"  contrats exprès actifs à renouveler sous {n} j : {len(s)} ({eur(sum(float(c['prix_annuel_ht']) for c in s))}/an)")
    res = [c for c in CT if c["statut"] == "résilié"]
    print(f"  résiliés (tacites) : {len(res)} ({eur(sum(float(c['prix_annuel_ht']) for c in res))}/an)")
    LIST = {"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}
    dev = [float(c["prix_annuel_ht"]) / (LIST[c["formule"]][0] + LIST[c["formule"]][1] * int(c["nb_equipements"])) - 1
           for c in CT if c["statut"] == "actif"]
    print(f"  écart prix actifs vs grille : médiane {100 * med(dev):.1f} % (pas de levier tarifaire majeur)")


# ---------------------------------------------------------------- 3. service
def business_hours(a, b):
    h = 0.0; t = a
    while t < b:
        nx = min(b, (t + D.timedelta(hours=1)).replace(minute=0, second=0))
        if t.weekday() < 5 and 8 <= t.hour < 18:
            h += (nx - t).total_seconds() / 3600
        t = nx
    return h


@section("service")
def service():
    SLA = {"Essentiel": 48, "Confort": 24, "Premium": 4}
    res = C.defaultdict(list)
    for r in IDF:
        if r["type"] != "depannage" or not r["debut_intervention"]:
            continue
        d = day(r["debut_intervention"]); f = idf_formule(r, d) or "hors contrat"
        res[(f, r["priorite"])].append(business_hours(D.datetime.fromisoformat(r["date_demande"]),
                                                      D.datetime.fromisoformat(r["debut_intervention"])))
    print("Délai demande → arrivée (heures ouvrées lun-ven 8h-18h), dépannages IDF :")
    for k in sorted(res):
        v = res[k]; lim = SLA.get(k[0])
        extra = f", hors délai contractuel ({lim} h) : {pct(sum(x > lim for x in v), len(v))}" if lim and not (k[0] == "Premium" and k[1] != "P1") else ""
        print(f"  {k[0]:12} {k[1]} : n={len(v)}, médiane {med(v):.1f} h{extra}")
    p1 = [r for r in IDF if r["priorite"] == "P1" and r["type"] == "depannage" and r["debut_intervention"]]
    same = lambda r: D.datetime.fromisoformat(r["debut_intervention"]).date() == D.datetime.fromisoformat(r["date_demande"]).date()
    early = [r for r in p1 if D.datetime.fromisoformat(r["date_demande"]).weekday() < 5 and D.datetime.fromisoformat(r["date_demande"]).hour < 14]
    print(f"  P1 traités le jour même : {pct(sum(map(same, p1)), len(p1))} ; P1 reçus en semaine avant 14h : {pct(sum(map(same, early)), len(early))}")

    print("Visites préventives dues vs faites (contrats actifs sur toute la période déc. 2025 → nov. 2026) :")
    need = {"Essentiel": 1, "Confort": 2, "Premium": 2}
    prev = C.Counter(); lyprev = C.Counter()
    for r in IDF:
        if r["type"] == "preventive" and r["statut"] == "terminee" and Y12 <= day(r["debut_intervention"]) <= END:
            e = EQ.get(r["equipement_id"]); prev[r["contrat_id"] or (e["contrat_id"] if e else "") or "cl:" + r["client_ref"]] += 1
    for r in LY:
        if r["Type"] == "PREV" and r["Etat"] == "TERMINEE" and Y12 <= day(r["Date interv"]) <= END:
            lyprev[r["Code client"]] += 1
    due = done = zero = 0
    for c in CT:
        if not (day(c["date_debut"]) <= Y12 and contract_end(c) >= END):
            continue
        n = prev.get(c["contrat_id"], 0) + prev.get("cl:" + c["client_ref"], 0) + lyprev.get(c["client_ref"], 0)
        due += need[c["formule"]]; done += min(n, need[c["formule"]]); zero += n == 0
    print(f"  dues {due}, faites {done}, manquantes {due - done} ({pct(due - done, due)}) ; contrats sans aucune visite : {zero}")
    pm = C.Counter(r["debut_intervention"][5:7] for r in IDF if r["type"] == "preventive" and r["statut"] == "terminee")
    dm = C.Counter(r["date_demande"][5:7] for r in IDF if r["type"] == "depannage")
    print(f"  préventives IDF par mois (2 ans cumulés) : {dict(sorted(pm.items()))}")
    print(f"  dépannages IDF par mois (2 ans cumulés)  : {dict(sorted(dm.items()))}")


# ---------------------------------------------------------------- 4. fluides
@section("fluides")
def fluides():
    GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
    unknown = C.Counter(); known = C.Counter(); sub = []
    for e in PARC:
        if e["fluide"] not in GWP:
            continue
        known[e["agence"]] += 1
        k = num(e["charge_kg"])
        if k is None:
            unknown[e["agence"]] += 1
            continue
        t = k * GWP[e["fluide"]] / 1000
        if t > 5:
            sub.append((e, t))
    print(f"Charge de fluide inconnue : Lyon {unknown['Vénissieux']} ({pct(unknown['Vénissieux'], known['Vénissieux'])}), "
          f"IDF {unknown['Gennevilliers']} ({pct(unknown['Gennevilliers'], known['Gennevilliers'])})")
    print(f"Équipements soumis au contrôle d'étanchéité (> 5 t éq. CO2) : {len(sub)} (dont {sum(t > 50 for e, t in sub)} > 50 t → tous les 6 mois)")
    st = C.Counter(); hc_val = 0; hc_clients = set()
    for e, t in sub:
        covered = bool(e["contrat_id"]) and valid_contract(e["contrat_id"], END) is not None
        lc = day(e["dernier_controle_etancheite"])
        status = "jamais contrôlé" if not lc else ("en retard" if (END - lc).days > (182 if t > 50 else 365) else "à jour")
        st[("sous contrat" if covered else "hors contrat", status)] += 1
        if not covered and status != "à jour" and e["client_ref"] in ACTIVE_CLIENTS:
            hc_val += 145 if e["agence"] == "Gennevilliers" else 135
            hc_clients.add(e["client_ref"])
    for k in sorted(st):
        print(f"  {k[0]:12} {k[1]:16}: {st[k]}")
    print(f"  à proposer (hors contrat, client actif, en retard/jamais) : {eur(hc_val)}/an au tarif grille, {len(hc_clients)} clients")
    done = C.Counter(r["debut_intervention"][:4] for r in IDF if r["type"] == "controle_etancheite" and not r["contrat_id"] and r["statut"] == "terminee")
    print(f"  contrôles hors contrat déjà réalisés en IDF : {dict(done)}")
    calls = sum(1 for r in rd("telephonie/appels_aircall.csv") if "attestation fluides" in (r["note"] or ""))
    print(f"  appels « demande attestation fluides » : {calls}")


# ---------------------------------------------------------------- 5. garanties
@section("garanties")
def garanties():
    W = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
    CONS = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}
    where = {r["intervention_id"]: (day(r["debut_intervention"]), r["equipement_id"]) for r in IDF}
    for r in LY:
        where[r["N° bon"]] = (day(r["Date interv"]), r["Matériel"] if r["Matériel"].startswith("EQ-") else None)
    claimed = {g["intervention_id"] for g in GAR}
    elig = []
    for p in PU_ROWS:
        d, e = where.get(p["intervention_id"], (None, None)); c = CAT.get(p["ref_piece"])
        if not (d and e and c) or c["famille"] in CONS or e not in EQ:
            continue
        E = EQ[e]; ms = day(E["date_mise_en_service"])
        if ms and E["marque"] in W and 0 <= (d - ms).days / 30.44 <= W[E["marque"]]:
            elig.append((E["marque"], float(c["prix_achat_ht"]) * float(p["quantite"] or 1) + 65, p["intervention_id"] in claimed))
    print(f"Pièces non consommables remplacées sous garantie : {len(elig)} lignes, valeur {eur(sum(x[1] for x in elig))} "
          f"(prix d'achat + forfait MO 65 €) ; réclamées {sum(x[2] for x in elig)} ; non réclamées {eur(sum(x[1] for x in elig if not x[2]))}")
    for b in W:
        e = [x for x in elig if x[0] == b]
        if e:
            print(f"  {b:10} éligibles {len(e):3} réclamées {pct(sum(x[2] for x in e), len(e))}")
    print(f"Demandes déposées : {len(GAR)} {dict(C.Counter(g['statut'] for g in GAR))} ; "
          f"réclamé {eur(sum(float(g['montant_reclame_ht']) for g in GAR))}, avoirs reçus {eur(sum(float(g['avoir_ht'] or 0) for g in GAR))}")
    pend = [g for g in GAR if g["statut"] == "en attente"]
    print(f"  en attente : {len(pend)} demandes ({eur(sum(float(g['montant_reclame_ht']) for g in pend))}), "
          f"depuis {med((END - day(g['date_demande'])).days for g in pend)} j en médiane")
    print("  NB : sous-estimé — seules 12,6 % des réparations résolues ont une pièce saisie dans pieces_utilisees.")


# ---------------------------------------------------------------- 6. retours & kit
@section("retours")
def retours():
    kit = set(re.findall(r"\| ([A-Z]{4,5}-[A-Z]{3}-\d{3}) \|", (DATA / "documents/kit_vehicule_2019.md").read_text(encoding="utf-8")))
    dep = [r for r in IDF if r["type"] == "depannage" and r["statut"] == "terminee"]
    ldep = [r for r in LY if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
    print(f"Résolu dès la 1re visite : IDF {pct(sum(r['resultat'] == 'resolu' for r in dep), len(dep))} "
          f"{dict(C.Counter(r['resultat'] for r in dep))}")
    print(f"                          Lyon {pct(sum(r['Résultat'] == 'resolu' for r in ldep), len(ldep))}")
    print(f"Visites de retour / dépannages : IDF {sum(r['type'] == 'revisite' for r in IDF) / sum(r['type'] == 'depannage' for r in IDF):.3f}, "
          f"Lyon {sum(r['Type'] == 'RETOUR' for r in LY) / sum(r['Type'] == 'DEP' for r in LY):.3f}")
    refs = C.Counter(m for r in dep if r["resultat"] == "piece_a_commander"
                     for m in re.findall(r"réf ([A-Z]{4,5}-[A-Z]{3}-\d{3})", r["compte_rendu"]))
    tot = sum(refs.values())
    print(f"Pièces manquantes citées (IDF) : {tot}, hors kit 2019 : {pct(sum(v for k, v in refs.items() if k not in kit), tot)}")
    cum = 0
    for i, (k, v) in enumerate(refs.most_common(), 1):
        cum += v
        if i in (10, 30, 50, 100):
            print(f"  top {i} références = {pct(cum, tot)} des pièces manquantes")
    fam = C.Counter(k.split("-")[0] for k in refs.elements())
    print(f"  familles : {fam.most_common(8)}")
    rv = [r for r in IDF if r["type"] == "revisite"]
    h = sum(int(r["trajet_min"] or 0) + max(0, int(r["duree_sur_site_min"] or 0)) for r in rv) / 60
    print(f"Visites de retour IDF : {len(rv)} en 2 ans = {h:,.0f} h technicien (≈ {h / 2:,.0f} h/an, dont trajet {sum(int(r['trajet_min'] or 0) for r in rv) / 60:,.0f} h)")
    print(f"  revisites sans lien vers l'intervention d'origine : {sum(not r['intervention_origine'] for r in rv)}")
    by_id = {r["intervention_id"]: r for r in IDF}
    lag = [(day(r["debut_intervention"]) - day(by_id[r["intervention_origine"]]["debut_intervention"])).days
           for r in rv if r["intervention_origine"] in by_id and r["debut_intervention"]]
    print(f"  délai panne → visite de retour : médiane {med(lag)} j (p90 {sorted(lag)[int(.9 * len(lag))]} j)")
    by_eq = C.defaultdict(list)
    for r in dep:
        if r["equipement_id"]:
            by_eq[r["equipement_id"]].append(r)
    relapse = n = 0
    for L in by_eq.values():
        L.sort(key=lambda r: r["debut_intervention"])
        for a, b in zip(L, L[1:]):
            if a["resultat"] == "resolu":
                n += 1; relapse += (day(b["debut_intervention"]) - day(a["debut_intervention"])).days <= 30
    print(f"  nouvelle panne < 30 j sur le même équipement après « résolu » : {pct(relapse, n)}")
    sv = rd("stock/stock_vehicules.csv")
    print(f"Stock camions (nov. 2026) : {sum(int(r['quantite']) < int(r['quantite_cible_kit']) for r in sv)} lignes sous la cible / {len(sv)}, "
          f"{sum(r['quantite'] == '0' for r in sv)} à zéro")
    sm = rd("stock/stock_magasins.csv")
    print(f"Magasins : réf. à zéro Gennevilliers {sum(r['stock_gennevilliers'] == '0' for r in sm)}, Vénissieux {sum(r['stock_venissieux'] == '0' for r in sm)} / {len(sm)}")
    lvl = {r["matricule"]: r["niveau_technique"] for r in SAL}
    t = C.defaultdict(lambda: [0, 0])
    for r in dep:
        t[lvl.get(r["technicien"], "?")][0] += 1; t[lvl.get(r["technicien"], "?")][1] += r["resultat"] == "resolu"
    print(f"Résolu 1re visite par niveau : { {k: pct(v[1], v[0]) for k, v in t.items()} }")


# ---------------------------------------------------------------- 7. service client
@section("appels")
def appels():
    A = rd("telephonie/appels_aircall.csv")
    ans = [r for r in A if r["decroche"] == "oui"]
    mon = [r for r in A if D.datetime.fromisoformat(r["date_heure"]).weekday() == 0 and 8 <= int(r["date_heure"][11:13]) < 10]
    after18 = [r for r in A if int(r["date_heure"][11:13]) >= 18]
    print(f"Appels : {len(A)} ; non décrochés {pct(len(A) - len(ans), len(A))} ; lundi 8h-10h {pct(sum(r['decroche'] == 'non' for r in mon), len(mon))} ; "
          f"après 18h {pct(sum(r['decroche'] == 'non' for r in after18), len(after18))}")
    print(f"  motif (appels décrochés) : {C.Counter(r['motif'] or '(vide)' for r in ans).most_common()}")
    stat = re.compile(r"quand passe|tech en retard|attend pièce|où en est|pas de date|relance", re.I)
    suivi = [r for r in ans if r["motif"] == "suivi_intervention" or (r["motif"] in ("", "autre") and stat.search(r["note"] or ""))]
    print(f"  appels de suivi (« quand arrive le technicien / la pièce ? ») : {len(suivi)} = {pct(len(suivi), len(ans))} des décrochés (borne basse)")
    print(f"  appelant non identifié (client_ref vide) : {pct(sum(not r['client_ref'] for r in A), len(A))}")
    byn = C.defaultdict(list)
    for r in A:
        byn[r["numero_appelant"]].append(r)
    rec = after_miss = 0
    for L in byn.values():
        L.sort(key=lambda r: r["date_heure"])
        for a, b in zip(L, L[1:]):
            if (D.datetime.fromisoformat(b["date_heure"]) - D.datetime.fromisoformat(a["date_heure"])).total_seconds() < 4 * 3600:
                rec += 1; after_miss += a["decroche"] == "non"
    print(f"  rappels du même numéro en moins de 4 h : {rec}, dont {after_miss} après un appel manqué")
    print(f"  notes les plus fréquentes : {C.Counter(r['note'] for r in A if r['note']).most_common(12)}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr"):
        inb = [e for e in EMAILS if e["boite"] == bx and "brevane" not in (e["de"] or "")]
        ch = [e for e in inb if re.search(r"relance|toujours personne|\?\? technicien|RE:", e["objet"] or "", re.I)]
        print(f"  {bx} : {len(inb)} mails clients, dont {pct(len(ch), len(inb))} de relances (« Toujours personne », « ?? technicien »…)")
    ext = [r for r in IDF if r["canal"] != "interne"]
    prem = [r for r in ext if CTD.get(r["contrat_id"], {}).get("formule") == "Premium"]
    print(f"  demandes IDF par email/WhatsApp : {pct(sum(r['canal'] in ('email', 'whatsapp') for r in ext), len(ext))} ; "
          f"clients Premium passant par le portail : {pct(sum(r['canal'] == 'portail' for r in prem), len(prem))}")


# ---------------------------------------------------------------- 8. devis
@section("devis")
def devis():
    DV = rd("commerce/devis.csv")
    sent = [r for r in DV if r["date_envoi"]]
    dl = lambda r: (day(r["date_envoi"]) - day(r["date_demande"])).days
    q = C.defaultdict(list)
    for r in sent:
        q[f"{r['date_demande'][:4]}-T{(int(r['date_demande'][5:7]) - 1) // 3 + 1}"].append(dl(r))
    print(f"Délai demande → envoi (médiane par trimestre) : { {k: med(v) for k, v in sorted(q.items())} }")
    dec = [r for r in sent if r["statut"] in ("accepte", "refuse", "sans_reponse")]
    bucket = lambda d: "0-2 j" if d <= 2 else "3-6 j" if d <= 6 else "7-13 j" if d <= 13 else "14 j+"
    for b in ("0-2 j", "3-6 j", "7-13 j", "14 j+"):
        x = [r for r in dec if bucket(dl(r)) == b]
        print(f"  envoyé en {b:6}: {len(x):5} devis, taux d'acceptation {pct(sum(r['statut'] == 'accepte' for r in x), len(x))}")
    for o in ("Remplacement équipement", "Réparation lourde", "Contrat de maintenance", "Extension / ajout matériel"):
        x = [r for r in dec if r["objet"] == o and dl(r) <= 2]; y = [r for r in dec if r["objet"] == o and dl(r) > 2]
        print(f"    {o:28} ≤2 j {pct(sum(r['statut'] == 'accepte' for r in x), len(x))} vs >2 j {pct(sum(r['statut'] == 'accepte' for r in y), len(y))}")
    print(f"  statuts : {dict(C.Counter(r['statut'] for r in DV))} ; sans réponse : {eur(sum(float(r['montant_ht']) for r in DV if r['statut'] == 'sans_reponse'))}")
    idt = {r["intervention_id"]: day(r["debut_intervention"]) for r in IDF}
    idt.update({r["N° bon"]: day(r["Date interv"]) for r in LY})
    t2 = [(day(r["date_envoi"]) - idt[r["intervention_liee"]]).days for r in DV if r["intervention_liee"] in idt and r["date_envoi"]]
    print(f"  devis issus d'une intervention : envoyés {med(t2)} j après le passage du technicien (médiane)")
    lost = sum(1 for t in TEAMS if t["canal"] == "#commerce" and "devis arrivé trop tard" in t["texte"])
    chase = sum(1 for t in TEAMS if t["canal"] == "#commerce" and ("est parti ?" in t["texte"] or "vous en êtes où" in t["texte"]))
    print(f"  Teams #commerce : {chase} relances internes « le devis est parti ? », {lost} « perdu, devis arrivé trop tard »")


# ---------------------------------------------------------------- 9. créances
@section("creances")
def creances():
    cl = {r["id_client"]: r for r in CLI}
    rows = [dict(site="IDF", grp=cl.get(r["client_ref"], {}).get("enseigne_groupe", ""), ttc=float(r["montant_ttc"]),
                 d=day(r["date_facture"]), due=day(r["date_echeance"]), paid=day(r["date_reglement"]), rel=int(r["nb_relances"] or 0))
            for r in FI]
    rows += [dict(site="LY", grp="", ttc=num(r["Total TTC"]), d=day(r["Date"]), due=day(r["Echéance"]),
                  paid=day(r["Réglée le"]), rel=int(r["Relances"] or 0)) for r in FL]
    op = [x for x in rows if not x["paid"]]
    ca12 = sum(x["ttc"] for x in rows if x["d"] >= Y12)
    print(f"Encours TTC {eur(sum(x['ttc'] for x in op))} → DSO ≈ {sum(x['ttc'] for x in op) / ca12 * 365:.0f} jours")
    for lo, hi in ((-9999, 0), (1, 30), (31, 90), (91, 180), (181, 9999)):
        s = [x for x in op if lo <= (END - x["due"]).days <= hi]
        lab = "non échu" if hi == 0 else f"retard {lo}-{hi} j" if hi < 9999 else f"retard > {lo - 1} j"
        print(f"  {lab:16}: {len(s):5} factures {eur(sum(x['ttc'] for x in s)):>14}  jamais relancées : {eur(sum(x['ttc'] for x in s if x['rel'] == 0))}")
    over = [x for x in op if (END - x["due"]).days > 0]
    print(f"  échu jamais relancé : {sum(x['rel'] == 0 for x in over)} factures, {eur(sum(x['ttc'] for x in over if x['rel'] == 0))}")
    pdl = C.defaultdict(list)
    for x in rows:
        if x["paid"]:
            pdl[("chaîne" if x["grp"] else "indépendant") if x["site"] == "IDF" else "Lyon"].append((x["paid"] - x["d"]).days)
    print(f"  délai de paiement médian après facture : { {k: med(v) for k, v in pdl.items()} }")
    sm = [x for x in op if (END - x["due"]).days > 30 and x["ttc"] < 500]
    bg = [x for x in op if (END - x["due"]).days > 30 and x["ttc"] >= 500]
    print(f"  échues > 30 j : petites (< 500 €) {len(sm)} = {eur(sum(x['ttc'] for x in sm))} relancées {pct(sum(x['rel'] > 0 for x in sm), len(sm))} ; "
          f"grosses {len(bg)} = {eur(sum(x['ttc'] for x in bg))} relancées {pct(sum(x['rel'] > 0 for x in bg), len(bg))}")
    print(f"  ramener le DSO de {sum(x['ttc'] for x in op) / ca12 * 365:.0f} à 50 jours libérerait ≈ "
          f"{eur((sum(x['ttc'] for x in op) / ca12 * 365 - 50) / 365 * ca12)} de trésorerie (une fois)")


# ---------------------------------------------------------------- 9 bis. messageries
@section("messageries")
def messageries():
    threads = C.defaultdict(list)
    for e in EMAILS:
        threads[e["thread"]].append(e)
    dv_in = [e for e in EMAILS if e["boite"] == "devis@brevane-fc.fr" and "brevane" not in (e["de"] or "")]
    print(f"devis@ : {len(dv_in)} mails clients ; les devis partent dans un NOUVEAU fil (la demande d'origine n'a jamais de réponse dans son fil) ; "
          f"relances « toujours pas reçu » : {sum('toujours pas reçu' in (e['corps'] or '') for e in dv_in)}, "
          f"menaces « on part avec un concurrent » : {sum('concurrent' in (e['corps'] or '') for e in dv_in)}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr", "compta@brevane-fc.fr"):
        n = noresp = 0; rt = []
        for L in threads.values():
            L.sort(key=lambda e: e["date"])
            if L[0]["boite"] != bx or "brevane" in (L[0]["de"] or ""):
                continue
            n += 1
            rep = [e for e in L[1:] if "brevane" in (e["de"] or "")]
            if rep:
                rt.append((D.datetime.fromisoformat(rep[0]["date"]) - D.datetime.fromisoformat(L[0]["date"])).total_seconds() / 3600)
            else:
                noresp += 1
        print(f"{bx:24}: {n} fils ouverts par un client, sans réponse écrite {pct(noresp, n)}, "
              f"1re réponse médiane {med(rt):.0f} h" if rt else f"{bx:24}: {n} fils, sans réponse écrite {pct(noresp, n)}")
    print(f"Volumes par boîte : {dict(C.Counter(e['boite'] for e in EMAILS))}")
    print(f"Teams par canal : {dict(C.Counter(t['canal'] for t in TEAMS))}")
    norm = lambda s: re.sub(r"[A-Z]{4,5}-[A-Z]{3}-\d{3}|\d+\S*", "#", s)[:70]
    for ch in ("#magasin", "#lyon", "#commerce", "#direction"):
        print(f"  {ch}: {C.Counter(norm(t['texte']) for t in TEAMS if t['canal'] == ch).most_common(4)}")


# ---------------------------------------------------------------- 10. sites, RH, qualité des données
@section("organisation")
def organisation():
    act = [r for r in SAL if not r["date_sortie"]]
    techs = C.Counter(r["site"] for r in act if r["service"] == "Technique")
    ca = {"Gennevilliers": sum(float(r["montant_ht"]) for r in FI if day(r["date_facture"]) >= Y12),
          "Vénissieux": sum(num(r["Total HT"]) for r in FL if day(r["Date"]) >= Y12)}
    pl = rd("rh/planning_techniciens.csv"); site = {r["matricule"]: r["site"] for r in SAL}
    wd = C.Counter(site.get(r["matricule"]) for r in pl if r["statut"] == "travail" and r["date"] < "2026-12-01")
    n = {"Gennevilliers": sum(r["statut"] != "annulee" for r in IDF), "Vénissieux": sum(r["Etat"] != "ANNULEE" for r in LY)}
    for s in ("Gennevilliers", "Vénissieux"):
        print(f"{s:13}: {techs[s]} techniciens, CA/technicien {eur(ca[s] / techs[s])}, interventions par jour travaillé {n[s] / wd[s]:.2f}")
    dep = [r for r in SAL if r["date_sortie"]]
    print(f"Départs sur 2 ans : {len(dep)} ({dict(C.Counter(r['poste'] for r in dep))})")
    lyt = C.Counter(r["initiales"] for r in act if r["site"] == "Vénissieux" and r["service"] == "Technique")
    print(f"Initiales en double chez les techniciens lyonnais : {[k for k, v in lyt.items() if v > 1]}")
    sir = lambda s: re.sub(r"\D", "", s or "")
    s1 = C.Counter(sir(r["siret"]) for r in CLI if len(sir(r["siret"])) == 14)
    dup = [k for k, v in s1.items() if v > 1]
    print(f"Doublons SIRET dans Sellsy : {len(dup)} groupes ({sum(s1[k] for k in dup)} comptes) ; "
          f"clients lyonnais recréés dans Sellsy : {sum(sir(r['Siret']) in s1 for r in CLY)}")
    ia = C.Counter(r["client_ref"] for r in IDF); fa = C.Counter(r["client_ref"] for r in FI)
    ca_ = C.Counter(c["client_ref"] for c in CT if c["statut"] == "actif")
    groups = [[r["id_client"] for r in CLI if sir(r["siret"]) == k] for k in dup]
    both = sum(1 for g in groups if sum(1 for x in g if ia[x] or fa[x]) > 1)
    split = sum(1 for g in groups if any(ca_[x] for x in g) and any(ia[x] and not ca_[x] for x in g))
    print(f"  doublons avec historique réparti sur ≥ 2 comptes : {both} ; contrat sur un compte et interventions sur l'autre : {split}")
    print(f"Comptes chaînes : {sum(bool(r['enseigne_groupe']) for r in CLI)} comptes pour {len({r['enseigne_groupe'] for r in CLI if r['enseigne_groupe']})} enseignes")
    print(f"Lyon : bons sans nom client {sum(not r['Client'] for r in LY)}, matériel en texte libre {sum(not r['Matériel'].startswith('EQ-') for r in LY)}, "
          f"priorité vide {sum(not r['Prio'] for r in LY)}, canal vide {sum(not r['Canal'] for r in LY)} / {len(LY)}")
    print(f"IDF : durées sur site négatives {sum(int(r['duree_sur_site_min'] or 0) < 0 for r in IDF)}, "
          f"code panne vide/AUTRE {sum(r['code_panne'] in ('', 'AUTRE') for r in IDF if r['type'] == 'depannage')}, "
          f"sans equipement_id {sum(not r['equipement_id'] for r in IDF)}")
    P = rd("interventions/interventions_planifiees.csv")
    print(f"Semaine 1-5 déc. : {len(P)} interventions {dict(C.Counter(r['statut'] for r in P))} {dict(C.Counter(r['type'] for r in P))}")
    print(f"  par site {dict(C.Counter(r['agence'] for r in P))}, par priorité {dict(C.Counter(r['priorite'] for r in P))}, "
          f"par jour {dict(sorted(C.Counter(r['date_prevue'] for r in P).items()))}")
    form = C.Counter((valid_contract(EQ.get(r["equipement_id"], {}).get("contrat_id", ""), END) or {}).get("formule", "hors contrat") for r in P)
    print(f"  par formule (parc) {dict(form)} ; pièces attendues : {C.Counter(r['piece_attendue'].split('-')[0] for r in P if r['piece_attendue']).most_common(6)}")


# ---------------------------------------------------------------- 10 bis. appli terrain
@section("appli")
def appli():
    """Comptes-rendus papier (avant le 02/06/2025) vs appli (après), Paris. Lyon (papier) sert de groupe témoin."""
    roll = D.datetime(2025, 6, 2)
    term = lambda r: r["statut"] == "terminee"
    dep = lambda r: r["type"] == "depannage" and term(r)

    def cmp(label, pred, base=lambda r: True):
        out = []
        for k in ("papier", "appli"):
            x = [r for r in IDF if r["rapport"] == ("app" if k == "appli" else k) and base(r)]
            out.append(f"{k} {pct(sum(1 for r in x if pred(r)), len(x))}")
        print(f"  {label:58}: " + " | ".join(out))

    print(f"Comptes-rendus : {dict(C.Counter(r['rapport'] for r in IDF))} (100 % papier avant le 02/06/2025, 100 % appli après)")
    print("Qualité de saisie, papier vs appli :")
    cmp("code panne vide ou « AUTRE » (dépannages)", lambda r: r["code_panne"] in ("", "AUTRE"), dep)
    cmp("identifiant d'équipement manquant", lambda r: not r["equipement_id"])
    cmp("visite de retour non reliée à l'intervention d'origine", lambda r: not r["intervention_origine"], lambda r: r["type"] == "revisite")
    cmp("durée sur site négative", lambda r: int(r["duree_sur_site_min"] or 0) < 0)
    cmp("intervention commencée avant la création de la demande",
        lambda r: bool(r["debut_intervention"]) and r["debut_intervention"] < r["date_demande"])
    cmp("dépannages réparés dès la 1re visite", lambda r: r["resultat"] == "resolu", dep)
    cmp("dépannages terminés en « pièce à commander »", lambda r: r["resultat"] == "piece_a_commander", dep)

    mm = C.Counter(); base = C.Counter()
    for r in IDF:
        if not term(r) or r["type"] not in ("depannage", "revisite") or not r["equipement_id"]:
            continue
        d = day(r["debut_intervention"]); e = EQ[r["equipement_id"]]
        pc = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
        base[r["rapport"]] += 1
        mm[(r["rapport"], "contrat saisi, machine non couverte")] += bool(r["contrat_id"]) and not pc
        mm[(r["rapport"], "machine couverte, contrat non saisi")] += (not r["contrat_id"]) and bool(pc)
    for lab in ("contrat saisi, machine non couverte", "machine couverte, contrat non saisi"):
        print(f"  {lab:58}: papier {pct(mm[('papier', lab)], base['papier'])} | appli {pct(mm[('app', lab)], base['app'])}")

    W = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
    CONS = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}
    claimed = {g["intervention_id"] for g in GAR}
    info = {r["intervention_id"]: (r["rapport"], day(r["debut_intervention"]), r["equipement_id"]) for r in IDF}
    g = C.Counter()
    for p in PU_ROWS:
        if p["intervention_id"] not in info:
            continue
        k, d, e = info[p["intervention_id"]]; c = CAT[p["ref_piece"]]
        if c["famille"] in CONS or e not in EQ:
            continue
        ms = day(EQ[e]["date_mise_en_service"])
        if ms and EQ[e]["marque"] in W and 0 <= (d - ms).days / 30.44 <= W[EQ[e]["marque"]]:
            g[(k, "élig")] += 1; g[(k, "récl")] += p["intervention_id"] in claimed
    print(f"  {'pièces sous garantie effectivement réclamées':58}: papier {pct(g[('papier', 'récl')], g[('papier', 'élig')])} | "
          f"appli {pct(g[('app', 'récl')], g[('app', 'élig')])}")

    last = C.defaultdict(lambda: D.date(1900, 1, 1))
    for r in IDF:
        if r["type"] == "controle_etancheite" and term(r) and r["equipement_id"]:
            last[r["equipement_id"]] = max(last[r["equipement_id"]], day(r["debut_intervention"]))
    reg = C.Counter(); lag = []
    for r in IDF:
        if r["type"] != "controle_etancheite" or not term(r):
            continue
        if not r["equipement_id"]:
            reg[(r["rapport"], "sans équipement")] += 1
            continue
        d = day(r["debut_intervention"])
        if d != last[r["equipement_id"]]:
            continue
        pc = day(EQ[r["equipement_id"]]["dernier_controle_etancheite"])
        if pc is None or pc < d:
            reg[(r["rapport"], "absent du parc")] += 1
            if pc:
                lag.append((d - pc).days)
    print(f"Registre des fluides : dernier contrôle fait mais absent du parc : papier {reg[('papier', 'absent du parc')]}, "
          f"appli {reg[('app', 'absent du parc')]} (retard médian du parc {med(lag)} j) ; contrôles sans identifiant d'équipement : "
          f"papier {reg[('papier', 'sans équipement')]}, appli {reg[('app', 'sans équipement')]}")

    idt = {r["intervention_id"]: (day(r["debut_intervention"]), r["rapport"]) for r in IDF}
    q = C.defaultdict(list)
    for r in rd("commerce/devis.csv"):
        if r["intervention_liee"] in idt and r["date_envoi"]:
            d, k = idt[r["intervention_liee"]]; q[k].append((day(r["date_envoi"]) - d).days)
    print(f"Devis issus d'une intervention, envoyés après le passage : papier {med(q['papier'])} j | appli {med(q['app'])} j (médianes)")

    print("Effet sur les clients (Paris a l'appli depuis juin 2025, Lyon non : Lyon sert de témoin)")
    stat = re.compile(r"quand passe|tech en retard|attend pièce|où en est|pas de date|relance", re.I)
    calls = C.Counter()
    for r in rd("telephonie/appels_aircall.csv"):
        if r["file"] in ("SAV IDF", "SAV Lyon") and r["decroche"] == "oui":
            per = "avant" if D.datetime.fromisoformat(r["date_heure"]) < roll else "après"
            calls[(r["file"], per)] += r["motif"] == "suivi_intervention" or (r["motif"] in ("", "autre") and bool(stat.search(r["note"] or "")))
    nint = C.Counter()
    for r in IDF:
        nint[("SAV IDF", "avant" if D.datetime.fromisoformat(r["date_demande"]) < roll else "après")] += 1
    for r in LY:
        nint[("SAV Lyon", "avant" if day(r["Date demande"]) < roll.date() else "après")] += 1
    for f in ("SAV IDF", "SAV Lyon"):
        print(f"  {f:9} appels de suivi par intervention : avant {calls[(f, 'avant')] / nint[(f, 'avant')]:.3f} → après {calls[(f, 'après')] / nint[(f, 'après')]:.3f}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr"):
        r_ = []
        for per in ("avant", "après"):
            inb = [e for e in EMAILS if e["boite"] == bx and "brevane" not in (e["de"] or "")
                   and (D.datetime.fromisoformat(e["date"]) < roll) == (per == "avant")]
            ch = [e for e in inb if re.search(r"relance|toujours personne|\?\? technicien|RE:", e["objet"] or "", re.I)]
            r_.append(pct(len(ch), len(inb)))
        print(f"  {bx:24} part de mails de relance : avant {r_[0]} → après {r_[1]}")

    print("Lyon sans appli :")
    bons = [e for e in EMAILS if e["boite"] == "sav-lyon@brevane-fc.fr" and "brevane" in (e["de"] or "")
            and any(p.lower().endswith(".jpg") for p in e["pieces_jointes"])]
    print(f"  mails de techniciens avec photos de bons envoyés à sav-lyon@ : {len(bons)}, photos jointes : "
          f"{sum(1 for e in bons for p in e['pieces_jointes'] if p.lower().endswith('.jpg'))}, "
          f"« il en manque, je les ai laissés chez le client » : {sum('laissés chez le client' in (e['corps'] or '') for e in bons)}")
    print(f"  Teams #lyon « toujours pas l'app sur nos tel ? » : {sum(1 for t in TEAMS if t['canal'] == '#lyon' and 'toujours pas l' in t['texte'])}")
    print(f"  clients lyonnais avec un téléphone dans EBP : {sum(bool(r['Tél'].strip()) for r in CLY)} / {len(CLY)}, "
          f"dont portables (06/07) : {sum(r['Tél'].strip()[:2] in ('06', '07') for r in CLY)}")
    print(f"  coût des licences pour les 18 techniciens lyonnais : {eur(18 * 39 * 12)}/an (note de déploiement)")


# ---------------------------------------------------------------- 11. prospects
@section("prospects")
def prospects():
    has_ct = {c["client_ref"] for c in CT if c["statut"] == "actif"}
    cnt = C.Counter(r["client_ref"] for r in IDF if r["type"] == "depannage" and r["statut"] == "terminee" and day(r["debut_intervention"]) >= Y12)
    cnt.update(r["Code client"] for r in LY if r["Type"] == "DEP" and r["Etat"] == "TERMINEE" and day(r["Date interv"]) >= Y12)
    pros = [k for k, v in cnt.items() if v >= 3 and k not in has_ct and k in ACTIVE_CLIENTS]
    paid = C.Counter()
    for r in FI:
        if r["nature"] == "intervention" and day(r["date_facture"]) >= Y12:
            paid[r["client_ref"]] += float(r["montant_ht"])
    for r in FL:
        if r["Nature"] == "INTERVENTION" and day(r["Date"]) >= Y12:
            paid[r["Code client"]] += num(r["Total HT"])
    neq = C.Counter(e["client_ref"] for e in PARC)
    conf = {k: 890 + 110 * max(1, neq[k]) for k in pros}
    print(f"Clients actifs SANS contrat avec ≥ 3 dépannages en 12 mois : {len(pros)} (dont ≥ 5 : {sum(cnt[k] >= 5 for k in pros)})")
    print(f"  dépense médiane hors contrat {eur(med(paid[k] for k in pros))} vs prix Confort médian {eur(med(conf.values()))} ; "
          f"{sum(paid[k] > conf[k] for k in pros)} ont déjà payé plus que le prix d'un contrat Confort")


if __name__ == "__main__":
    wanted = sys.argv[1:] or list(SECTIONS)
    for name in wanted:
        print(f"\n===================== {name.upper()} =====================")
        SECTIONS[name]()
