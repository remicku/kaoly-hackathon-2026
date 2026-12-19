#!/usr/bin/env python3
"""Figures audit of Brévane (Kaoly Hackathon 2026).

Reproduces every figure of research/KNOWLEDGE_BASE.md from data/.
Standard library only (no pandas needed):

    python3 research/audit_brevane.py                    # everything
    python3 research/audit_brevane.py billing contracts  # some sections

Conventions:
- End of the history = 2026-11-30 (export of 2026-12-01).
- "Recent" = a visit less than 6 weeks old: still billable
  (accounting rule: a job sheet not invoiced 6 weeks after the visit never is).
- A piece of equipment's contract status comes from parc_equipements.contrat_id
  ("authoritative" column according to SCHEMA.json), valid if date_debut <= date <= date_fin.
- Valued at the 2026 rates: call-out €79 (Paris) / €69 (Lyon), labour €92/h (Paris) / €86/h (Lyon)
  per half hour started, 1 h minimum, parts at catalogue selling price. This model reproduces exactly
  more than 95% of the existing invoices.
Dictionary keys such as r["statut"] are the CSV columns, and quoted French phrases are values or text of the dataset.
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
CUT = END - D.timedelta(days=42)          # the 6-week limit
Y12 = D.date(2025, 12, 1)                 # last 12 months window


# ---------------------------------------------------------------- loading
def rd(path, sep=",", enc="utf-8"):
    with open(DATA / path, encoding=enc) as f:
        return list(csv.DictReader(f, delimiter=sep))


def rd_ly(path):
    return rd(path, ";", "utf-8-sig")


def jl(path):
    with open(DATA / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def num(x):
    """'1 140,00' -> 1140.0; also handles numbers written with a decimal point."""
    x = (x or "").replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace(",", ".")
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
    """Lyon duration: '1h16' -> 76, '45' -> 45."""
    x = (x or "").strip()
    m = re.match(r"^(\d+)\s*h\s*(\d*)$", x)
    if m:
        return int(m[1]) * 60 + int(m[2] or 0)
    m = re.match(r"^(\d+)$", x)
    return int(m[1]) if m else None


def labor(mins, rate):
    """Labour: per half hour started, 1 h minimum."""
    return rate * max(1, math.ceil(max(mins, 0) / 30) / 2)


def med(xs):
    xs = list(xs)
    return S.median(xs) if xs else None


def eur(x):
    return f"€{x:,.0f}"


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


print("Loading the data…", file=sys.stderr)
IDF = rd("interventions/interventions_idf.csv")
LY = rd_ly("interventions/interventions_lyon.csv")
FI = rd("finance/factures_idf_sage.csv")
FL = rd_ly("finance/factures_lyon_ebp.csv")
CT = rd("contrats/contrats_maintenance.csv")
FLEET = rd("parc/parc_equipements.csv")
CLI = rd("crm/clients_idf_sellsy.csv")
CLY = rd_ly("crm/clients_lyon_ebp.csv")
STAFF = rd("rh/salaries.csv")
CAT = {r["ref"]: r for r in rd("stock/catalogue_pieces.csv")}
PU_ROWS = rd("interventions/pieces_utilisees.csv")
WARRANTIES = rd("stock/garanties_constructeur.csv")
EMAILS = jl("messagerie/courriels.jsonl")
TEAMS = jl("messagerie/teams.jsonl")

PU = C.defaultdict(list)
for p in PU_ROWS:
    PU[p["intervention_id"]].append(p)
CTD = {c["contrat_id"]: c for c in CT}
EQ = {e["equipement_id"]: e for e in FLEET}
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


def expected_paris(kind, plan, mins, parts):
    """Amount excl. VAT that should have been invoiced (conditions_contrats_2026 rules + 2026 rate card)."""
    if kind == "controle_etancheite":
        return 0 if plan else 145
    if kind == "absent":
        return 0 if plan else 79
    L = labor(mins, 92)
    travel = 79 if kind == "depannage" else 0
    if plan is None:
        return travel + L + parts
    if kind == "depannage":
        return {"Essentiel": L + parts, "Confort": parts, "Premium": 0}[plan]
    return {"Essentiel": parts, "Confort": parts, "Premium": 0}[plan]   # revisite (return visit)


def expected_lyon(kind, plan, mins, parts):
    if kind == "CTRL":
        return 0 if plan else 135
    if kind == "ABSENT":
        return 0 if plan else 69
    L = labor(mins, 86)
    travel = 69 if kind == "DEP" else 0
    if plan is None:
        return travel + L + parts
    if kind == "DEP":
        return {"Essentiel": L + parts, "Confort": parts, "Premium": 0}[plan]
    return {"Essentiel": parts, "Confort": parts, "Premium": 0}[plan]   # RETOUR (return visit)


def paris_plan(r, d):
    e = EQ.get(r["equipement_id"])
    if e:
        c = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
    else:
        c = valid_contract(r["contrat_id"], d) if r["contrat_id"] else None
    return c["formule"] if c else None


def lyon_plan(r, d):
    """Identified equipment -> its fleet contract; otherwise (free text) -> the customer's contract."""
    e = EQ.get(r["Matériel"]) if r["Matériel"].startswith("EQ-") else None
    if e:
        c = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
        return (c["formule"] if c else None), "fleet"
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
    print("Rebuilt revenue excl. VAT (12 months Dec 2025 → Nov 2026):")
    rev_paris = sum(float(r["montant_ht"]) for r in FI if day(r["date_facture"]) >= Y12)
    rev_lyon = sum(num(r["Total HT"]) for r in FL if day(r["Date"]) >= Y12)
    print(f"  Paris {eur(rev_paris)} | Lyon {eur(rev_lyon)} | total {eur(rev_paris + rev_lyon)}  (CFO 2026 forecast: €14,150k)")
    outstanding = sum(float(r["montant_ttc"]) for r in FI if not r["date_reglement"]) + \
        sum(num(r["Total TTC"]) for r in FL if not r["Réglée le"])
    print(f"Unpaid customer receivables incl. VAT: {eur(outstanding)}  (balance sheet at 11/30/2026: €3,470k)")


# ---------------------------------------------------------------- 1. billing
@section("billing")
def billing():
    print("--- Paris: billable visits without an invoice")
    lost = C.Counter(); lost_v = C.Counter(); base = C.Counter(); cause = C.Counter()
    for r in IDF:
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else None)
        if kind not in ("depannage", "revisite", "controle_etancheite", "absent"):
            continue
        d = day(r["debut_intervention"]); iid = r["intervention_id"]
        f = paris_plan(r, d)
        exp = expected_paris(kind, f, int(r["duree_sur_site_min"] or 0), parts_value(iid))
        if exp <= 0.5:
            continue
        period = "recent" if d > CUT else "lost"
        base[(period, r["rapport"])] += 1
        if iid not in FI_BY_INT:
            lost[(period, r["rapport"])] += 1
            lost_v[period] += exp
            lost_v[(period, d.year)] += exp
            if period == "lost" and r["contrat_id"] and not f:
                cause["contract applied to equipment not covered"] += 1
    for rp in ("papier", "app"):  # values of the "rapport" column: paper report or field app
        print(f"  report {rp:6}: {lost[('lost', rp)]} lost / {base[('lost', rp)]} billable "
              f"= {pct(lost[('lost', rp)], base[('lost', rp)])}")
    print(f"  lost (>6 weeks): {sum(v for k, v in lost.items() if k[0] == 'lost')} job sheets, {eur(lost_v['lost'])} "
          f"(2025: {eur(lost_v[('lost', 2025)])}, 2026: {eur(lost_v[('lost', 2026)])})")
    print(f"  of which {cause['contract applied to equipment not covered']} where a contract was applied to equipment outside its scope")
    print(f"  STILL BILLABLE (<6 weeks): {sum(v for k, v in lost.items() if k[0] == 'recent')} job sheets, {eur(lost_v['recent'])}")
    lag = C.defaultdict(list)
    for r in IDF:
        inv = FI_BY_INT.get(r["intervention_id"])
        if inv and r["debut_intervention"]:
            lag[r["rapport"]].append((day(inv["date_facture"]) - day(r["debut_intervention"])).days)
    print(f"  visit → invoice delay: paper {med(lag['papier'])} d, app {med(lag['app'])} d (medians)")

    print("--- Lyon: matching job sheets ↔ invoices (including invoices without a job sheet reference)")
    need = []
    lyrows = {}
    for r in LY:
        d = day(r["Date interv"]); b = r["N° bon"]; m = minutes(r["Durée"]) or 0
        f, src = lyon_plan(r, d)
        lyrows[b] = (r, d, f, src, m)
        kind = None
        if r["Etat"] == "TERMINEE" and r["Type"] in ("DEP", "RETOUR"):
            kind = r["Type"]
        elif r["Etat"] == "TERMINEE" and r["Type"] == "CTRL FLUIDE":
            kind = "CTRL"
        elif r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        if kind:
            exp = expected_lyon(kind, f, m, parts_value(b))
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
    print(f"  job sheets that must give an invoice: {len(need)}; without a linked invoice: {len(missing)}")
    print(f"  invoices without a job sheet reference: {sum(map(len, unlinked.values()))}, matched: {len(matched)} (of which {exact} at the exact amount)")
    print(f"  LOST (>6 weeks): {len(old)} job sheets = {pct(len(old), len(base_old))}, {eur(sum(x[3] for x in old))} "
          f"(2025: {eur(sum(x[3] for x in old if x[2].year == 2025))}, 2026: {eur(sum(x[3] for x in old if x[2].year == 2026))})")
    print(f"  STILL BILLABLE (<6 weeks): {len(rec)} job sheets, {eur(sum(x[3] for x in rec))}")
    entry = [(day(r["Saisi le"]) - d).days for (r, d, f, src, m) in lyrows.values() if day(r["Saisi le"])]
    lag_inv = [(day(FL_BY_BON[b]["Date"]) - lyrows[b][1]).days for b in FL_BY_BON if b in lyrows]
    print(f"  paper job sheet → data entry delay: median {med(entry)} d (p90 {sorted(entry)[int(.9 * len(entry))]} d); "
          f"visit → invoice: median {med(lag_inv)} d, {sum(x > 42 for x in lag_inv)} invoices after 6 weeks")

    print("--- Lyon: customers under contract invoiced by mistake")
    over = {}
    for b, (r, d, f, src, m) in lyrows.items():
        if b in FL_BY_BON and r["Type"] in ("DEP", "RETOUR") and r["Etat"] == "TERMINEE" and f:
            amt = num(FL_BY_BON[b]["Total HT"]); exp = expected_lyon(r["Type"], f, m, parts_value(b))
            if amt - exp > 1:
                over[FL_BY_BON[b]["N° pièce"]] = (amt - exp, f, src)
    disputes = {re.search(r"(LY-F[\d-]+)", e["objet"]).group(1) for e in EMAILS
                if e["boite"] == "compta@brevane-fc.fr" and "brevane" not in (e["de"] or "")
                and "LY-F" in (e["objet"] or "")}
    print(f"  {len(over)} overbilled invoices, {eur(sum(v[0] for v in over.values()))} excl. VAT "
          f"(by plan: {dict(C.Counter(v[1] for v in over.values()))}; contract status through the fleet file: "
          f"{sum(v[2] == 'fleet' for v in over.values())}, through the customer: {sum(v[2] == 'client' for v in over.values())})")
    print(f"  dispute e-mails received at compta@: {len(disputes)} (all about LY-F invoices); "
          f"of which {len(disputes & set(over))} match a detected overbilling")
    print(f"  overbilled and NOT disputed: {len(set(over) - disputes)} invoices, "
          f"{eur(sum(v[0] for k, v in over.items() if k not in disputes))}")
    # Teams message of the dataset: "do we charge Confort customers the call-out or not?"
    q = sum(1 for t in TEAMS if t["canal"] == "#lyon" and "déplacement aux clients Confort" in t["texte"])
    print(f"  Teams #lyon: \"do we charge Confort customers the call-out or not?\" asked {q} times")

    print("--- Paris: consistency check of customers under contract")
    ok = bad = 0
    for r in IDF:
        if r["statut"] != "terminee" or r["type"] not in ("depannage", "revisite") or not r["contrat_id"]:
            continue
        d = day(r["debut_intervention"]); c = valid_contract(r["contrat_id"], d)
        if not c:
            continue
        iid = r["intervention_id"]; inv = FI_BY_INT.get(iid)
        amt = float(inv["montant_ht"]) if inv else 0
        exp = expected_paris(r["type"], c["formule"], int(r["duree_sur_site_min"] or 0), parts_value(iid))
        ok += abs(amt - exp) < 1; bad += abs(amt - exp) >= 1
    print(f"  visits under contract invoiced by the rules: {pct(ok, ok + bad)} ({bad} differences)")


# ---------------------------------------------------------------- 2. contracts
def add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


@section("contracts")
def contracts():
    st = C.Counter((c["statut"], c["reconduction"]) for c in CT)
    print(f"Contracts: {dict(st)}")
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
        print(f"  renewals on request {'WITH' if s else 'WITHOUT'} an offer sent: {len(ev)}, "
              f"renewal rate {pct(sum(e[0] for e in ev), len(ev))}")
    leads = [e[2] for e in events if e[1]]
    print(f"  offer sent {med(leads)} d before expiry (median); {sum(x < 30 for x in leads)} sent less than a month before (rule: ≥ 1 month)")
    lost = [c for c in CT if c["statut"] == "échu non renouvelé"]
    nomail = [c for c in lost if not any(0 <= (day(c["date_fin"]) - x).days <= 120 for x in mails.get(c["contrat_id"], []))]
    print(f"  expired, not renewed: {len(lost)} ({eur(sum(float(c['prix_annuel_ht']) for c in lost))}/year), "
          f"of which {len(nomail)} WITHOUT an offer ({eur(sum(float(c['prix_annuel_ht']) for c in nomail))}/year)")
    act = [c for c in CT if c["statut"] == "actif" and c["reconduction"] == "expresse"]
    nxt = []
    for c in act:
        a = add_years(day(c["dernier_renouvellement"]) or day(c["date_debut"]), 1)
        while a <= END:
            a = add_years(a, 1)
        nxt.append((a, c))
    for n in (30, 90, 180):
        s = [c for a, c in nxt if (a - END).days <= n]
        print(f"  active contracts renewing on request within {n} d: {len(s)} ({eur(sum(float(c['prix_annuel_ht']) for c in s))}/year)")
    res = [c for c in CT if c["statut"] == "résilié"]
    print(f"  terminated (automatic renewal): {len(res)} ({eur(sum(float(c['prix_annuel_ht']) for c in res))}/year)")
    LIST = {"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}
    dev = [float(c["prix_annuel_ht"]) / (LIST[c["formule"]][0] + LIST[c["formule"]][1] * int(c["nb_equipements"])) - 1
           for c in CT if c["statut"] == "actif"]
    print(f"  price of active contracts vs rate card: median {100 * med(dev):.1f}% (no major pricing lever)")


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
        d = day(r["debut_intervention"]); f = paris_plan(r, d) or "no contract"
        res[(f, r["priorite"])].append(business_hours(D.datetime.fromisoformat(r["date_demande"]),
                                                      D.datetime.fromisoformat(r["debut_intervention"])))
    print("Request → arrival time (working hours Mon-Fri 8 a.m.-6 p.m.), Paris breakdown calls:")
    for k in sorted(res):
        v = res[k]; lim = SLA.get(k[0])
        extra = f", past the contractual deadline ({lim} h): {pct(sum(x > lim for x in v), len(v))}" if lim and not (k[0] == "Premium" and k[1] != "P1") else ""
        print(f"  {k[0]:12} {k[1]}: n={len(v)}, median {med(v):.1f} h{extra}")
    p1 = [r for r in IDF if r["priorite"] == "P1" and r["type"] == "depannage" and r["debut_intervention"]]
    same = lambda r: D.datetime.fromisoformat(r["debut_intervention"]).date() == D.datetime.fromisoformat(r["date_demande"]).date()
    early = [r for r in p1 if D.datetime.fromisoformat(r["date_demande"]).weekday() < 5 and D.datetime.fromisoformat(r["date_demande"]).hour < 14]
    print(f"  P1 handled the same day: {pct(sum(map(same, p1)), len(p1))}; P1 received on a weekday before 2 p.m.: {pct(sum(map(same, early)), len(early))}")

    print("Preventive visits due vs done (contracts active over the whole period Dec 2025 → Nov 2026):")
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
    print(f"  due {due}, done {done}, missing {due - done} ({pct(due - done, due)}); contracts without any visit: {zero}")
    pm = C.Counter(r["debut_intervention"][5:7] for r in IDF if r["type"] == "preventive" and r["statut"] == "terminee")
    dm = C.Counter(r["date_demande"][5:7] for r in IDF if r["type"] == "depannage")
    print(f"  Paris preventive visits by month (2 years together): {dict(sorted(pm.items()))}")
    print(f"  Paris breakdown calls by month (2 years together): {dict(sorted(dm.items()))}")


# ---------------------------------------------------------------- 4. refrigerants
@section("refrigerants")
def refrigerants():
    GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
    unknown = C.Counter(); known = C.Counter(); sub = []
    for e in FLEET:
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
    print(f"Unknown refrigerant charge: Lyon {unknown['Vénissieux']} ({pct(unknown['Vénissieux'], known['Vénissieux'])}), "
          f"Paris {unknown['Gennevilliers']} ({pct(unknown['Gennevilliers'], known['Gennevilliers'])})")
    print(f"Equipment subject to leak checks (> 5 t CO2 eq.): {len(sub)} (of which {sum(t > 50 for e, t in sub)} > 50 t → every 6 months)")
    st = C.Counter(); oc_val = 0; oc_clients = set()
    for e, t in sub:
        covered = bool(e["contrat_id"]) and valid_contract(e["contrat_id"], END) is not None
        lc = day(e["dernier_controle_etancheite"])
        status = "never checked" if not lc else ("overdue" if (END - lc).days > (182 if t > 50 else 365) else "up to date")
        st[("under contract" if covered else "no contract", status)] += 1
        if not covered and status != "up to date" and e["client_ref"] in ACTIVE_CLIENTS:
            oc_val += 145 if e["agence"] == "Gennevilliers" else 135
            oc_clients.add(e["client_ref"])
    for k in sorted(st):
        print(f"  {k[0]:14} {k[1]:14}: {st[k]}")
    print(f"  to offer (no contract, active customer, overdue/never): {eur(oc_val)}/year at the rate card, {len(oc_clients)} customers")
    done = C.Counter(r["debut_intervention"][:4] for r in IDF if r["type"] == "controle_etancheite" and not r["contrat_id"] and r["statut"] == "terminee")
    print(f"  checks without contract already done in Paris: {dict(done)}")
    calls = sum(1 for r in rd("telephonie/appels_aircall.csv") if "attestation fluides" in (r["note"] or ""))
    print(f"  calls asking for a refrigerant certificate (\"attestation fluides\"): {calls}")


# ---------------------------------------------------------------- 5. warranties
@section("warranties")
def warranties():
    W = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
    CONS = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}
    where = {r["intervention_id"]: (day(r["debut_intervention"]), r["equipement_id"]) for r in IDF}
    for r in LY:
        where[r["N° bon"]] = (day(r["Date interv"]), r["Matériel"] if r["Matériel"].startswith("EQ-") else None)
    claimed = {g["intervention_id"] for g in WARRANTIES}
    elig = []
    for p in PU_ROWS:
        d, e = where.get(p["intervention_id"], (None, None)); c = CAT.get(p["ref_piece"])
        if not (d and e and c) or c["famille"] in CONS or e not in EQ:
            continue
        E = EQ[e]; ms = day(E["date_mise_en_service"])
        if ms and E["marque"] in W and 0 <= (d - ms).days / 30.44 <= W[E["marque"]]:
            elig.append((E["marque"], float(c["prix_achat_ht"]) * float(p["quantite"] or 1) + 65, p["intervention_id"] in claimed))
    print(f"Non-consumable parts replaced under warranty: {len(elig)} lines, value {eur(sum(x[1] for x in elig))} "
          f"(purchase price + €65 labour flat fee); claimed {sum(x[2] for x in elig)}; not claimed {eur(sum(x[1] for x in elig if not x[2]))}")
    for b in W:
        e = [x for x in elig if x[0] == b]
        if e:
            print(f"  {b:10} eligible {len(e):3} claimed {pct(sum(x[2] for x in e), len(e))}")
    print(f"Claims filed: {len(WARRANTIES)} {dict(C.Counter(g['statut'] for g in WARRANTIES))}; "
          f"claimed {eur(sum(float(g['montant_reclame_ht']) for g in WARRANTIES))}, credit notes received {eur(sum(float(g['avoir_ht'] or 0) for g in WARRANTIES))}")
    pending = [g for g in WARRANTIES if g["statut"] == "en attente"]
    print(f"  pending: {len(pending)} claims ({eur(sum(float(g['montant_reclame_ht']) for g in pending))}), "
          f"for {med((END - day(g['date_demande'])).days for g in pending)} d at the median")
    print("  NB: underestimated, only 12.6% of the resolved repairs have a part entered in pieces_utilisees.")


# ---------------------------------------------------------------- 6. return visits & kit
@section("return_visits")
def return_visits():
    kit = set(re.findall(r"\| ([A-Z]{4,5}-[A-Z]{3}-\d{3}) \|", (DATA / "documents/kit_vehicule_2019.md").read_text(encoding="utf-8")))
    dep = [r for r in IDF if r["type"] == "depannage" and r["statut"] == "terminee"]
    ldep = [r for r in LY if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
    print(f"Fixed on the first visit: Paris {pct(sum(r['resultat'] == 'resolu' for r in dep), len(dep))} "
          f"{dict(C.Counter(r['resultat'] for r in dep))}")
    print(f"                          Lyon {pct(sum(r['Résultat'] == 'resolu' for r in ldep), len(ldep))}")
    print(f"Return visits / breakdown calls: Paris {sum(r['type'] == 'revisite' for r in IDF) / sum(r['type'] == 'depannage' for r in IDF):.3f}, "
          f"Lyon {sum(r['Type'] == 'RETOUR' for r in LY) / sum(r['Type'] == 'DEP' for r in LY):.3f}")
    # Missing parts quoted in the technicians' reports ("réf XXXX-YYY-123").
    refs = C.Counter(m for r in dep if r["resultat"] == "piece_a_commander"
                     for m in re.findall(r"réf ([A-Z]{4,5}-[A-Z]{3}-\d{3})", r["compte_rendu"]))
    tot = sum(refs.values())
    print(f"Missing parts quoted (Paris): {tot}, outside the 2019 kit: {pct(sum(v for k, v in refs.items() if k not in kit), tot)}")
    cum = 0
    for i, (k, v) in enumerate(refs.most_common(), 1):
        cum += v
        if i in (10, 30, 50, 100):
            print(f"  top {i} references = {pct(cum, tot)} of the missing parts")
    fam = C.Counter(k.split("-")[0] for k in refs.elements())
    print(f"  families: {fam.most_common(8)}")
    rv = [r for r in IDF if r["type"] == "revisite"]
    h = sum(int(r["trajet_min"] or 0) + max(0, int(r["duree_sur_site_min"] or 0)) for r in rv) / 60
    print(f"Paris return visits: {len(rv)} in 2 years = {h:,.0f} technician hours (≈ {h / 2:,.0f} h/year, of which travel {sum(int(r['trajet_min'] or 0) for r in rv) / 60:,.0f} h)")
    print(f"  return visits without a link to the original visit: {sum(not r['intervention_origine'] for r in rv)}")
    by_id = {r["intervention_id"]: r for r in IDF}
    lag = [(day(r["debut_intervention"]) - day(by_id[r["intervention_origine"]]["debut_intervention"])).days
           for r in rv if r["intervention_origine"] in by_id and r["debut_intervention"]]
    print(f"  breakdown → return visit delay: median {med(lag)} d (p90 {sorted(lag)[int(.9 * len(lag))]} d)")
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
    print(f"  new breakdown < 30 d on the same equipment after \"resolu\" (fixed): {pct(relapse, n)}")
    sv = rd("stock/stock_vehicules.csv")
    print(f"Van stock (Nov 2026): {sum(int(r['quantite']) < int(r['quantite_cible_kit']) for r in sv)} lines below target / {len(sv)}, "
          f"{sum(r['quantite'] == '0' for r in sv)} at zero")
    sm = rd("stock/stock_magasins.csv")
    print(f"Warehouses: references at zero Gennevilliers {sum(r['stock_gennevilliers'] == '0' for r in sm)}, Vénissieux {sum(r['stock_venissieux'] == '0' for r in sm)} / {len(sm)}")
    lvl = {r["matricule"]: r["niveau_technique"] for r in STAFF}
    t = C.defaultdict(lambda: [0, 0])
    for r in dep:
        t[lvl.get(r["technicien"], "?")][0] += 1; t[lvl.get(r["technicien"], "?")][1] += r["resultat"] == "resolu"
    print(f"Fixed on the first visit by level: { {k: pct(v[1], v[0]) for k, v in t.items()} }")


# ---------------------------------------------------------------- 7. customer service calls
# Follow-up calls ("when is the technician / the part coming?"), from the French notes of the Aircall export.
FOLLOWUP_NOTE = re.compile(r"quand passe|tech en retard|attend pièce|où en est|pas de date|relance", re.I)
# Customers chasing the after-sales team, from the French subjects of the e-mails ("still nobody", "?? technician").
CHASE_SUBJECT = re.compile(r"relance|toujours personne|\?\? technicien|RE:", re.I)


@section("calls")
def calls():
    A = rd("telephonie/appels_aircall.csv")
    ans = [r for r in A if r["decroche"] == "oui"]
    mon = [r for r in A if D.datetime.fromisoformat(r["date_heure"]).weekday() == 0 and 8 <= int(r["date_heure"][11:13]) < 10]
    after18 = [r for r in A if int(r["date_heure"][11:13]) >= 18]
    print(f"Calls: {len(A)}; not answered {pct(len(A) - len(ans), len(A))}; Monday 8-10 a.m. {pct(sum(r['decroche'] == 'non' for r in mon), len(mon))}; "
          f"after 6 p.m. {pct(sum(r['decroche'] == 'non' for r in after18), len(after18))}")
    print(f"  reason (answered calls): {C.Counter(r['motif'] or '(empty)' for r in ans).most_common()}")
    followup = [r for r in ans if r["motif"] == "suivi_intervention" or (r["motif"] in ("", "autre") and FOLLOWUP_NOTE.search(r["note"] or ""))]
    print(f"  follow-up calls (\"when is the technician / the part coming?\"): {len(followup)} = {pct(len(followup), len(ans))} of the answered ones (lower bound)")
    print(f"  caller not identified (empty client_ref): {pct(sum(not r['client_ref'] for r in A), len(A))}")
    by_number = C.defaultdict(list)
    for r in A:
        by_number[r["numero_appelant"]].append(r)
    again = after_miss = 0
    for L in by_number.values():
        L.sort(key=lambda r: r["date_heure"])
        for a, b in zip(L, L[1:]):
            if (D.datetime.fromisoformat(b["date_heure"]) - D.datetime.fromisoformat(a["date_heure"])).total_seconds() < 4 * 3600:
                again += 1; after_miss += a["decroche"] == "non"
    print(f"  same number calling again within 4 h: {again}, of which {after_miss} after a missed call")
    print(f"  most frequent notes: {C.Counter(r['note'] for r in A if r['note']).most_common(12)}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr"):
        inbox = [e for e in EMAILS if e["boite"] == bx and "brevane" not in (e["de"] or "")]
        chase = [e for e in inbox if CHASE_SUBJECT.search(e["objet"] or "")]
        print(f"  {bx}: {len(inbox)} customer e-mails, of which {pct(len(chase), len(inbox))} chase e-mails (\"Toujours personne\", \"?? technicien\"…)")
    ext = [r for r in IDF if r["canal"] != "interne"]
    prem = [r for r in ext if CTD.get(r["contrat_id"], {}).get("formule") == "Premium"]
    print(f"  Paris requests by e-mail/WhatsApp: {pct(sum(r['canal'] in ('email', 'whatsapp') for r in ext), len(ext))}; "
          f"Premium customers using the portal: {pct(sum(r['canal'] == 'portail' for r in prem), len(prem))}")


# ---------------------------------------------------------------- 8. quotes
@section("quotes")
def quotes():
    DV = rd("commerce/devis.csv")
    sent = [r for r in DV if r["date_envoi"]]
    dl = lambda r: (day(r["date_envoi"]) - day(r["date_demande"])).days
    q = C.defaultdict(list)
    for r in sent:
        q[f"{r['date_demande'][:4]}-Q{(int(r['date_demande'][5:7]) - 1) // 3 + 1}"].append(dl(r))
    print(f"Request → send delay (median by quarter): { {k: med(v) for k, v in sorted(q.items())} }")
    dec = [r for r in sent if r["statut"] in ("accepte", "refuse", "sans_reponse")]
    bucket = lambda d: "0-2 d" if d <= 2 else "3-6 d" if d <= 6 else "7-13 d" if d <= 13 else "14 d+"
    for b in ("0-2 d", "3-6 d", "7-13 d", "14 d+"):
        x = [r for r in dec if bucket(dl(r)) == b]
        print(f"  sent in {b:6}: {len(x):5} quotes, acceptance rate {pct(sum(r['statut'] == 'accepte' for r in x), len(x))}")
    for o in ("Remplacement équipement", "Réparation lourde", "Contrat de maintenance", "Extension / ajout matériel"):
        x = [r for r in dec if r["objet"] == o and dl(r) <= 2]; y = [r for r in dec if r["objet"] == o and dl(r) > 2]
        print(f"    {o:28} ≤2 d {pct(sum(r['statut'] == 'accepte' for r in x), len(x))} vs >2 d {pct(sum(r['statut'] == 'accepte' for r in y), len(y))}")
    print(f"  statuses: {dict(C.Counter(r['statut'] for r in DV))}; no answer: {eur(sum(float(r['montant_ht']) for r in DV if r['statut'] == 'sans_reponse'))}")
    idt = {r["intervention_id"]: day(r["debut_intervention"]) for r in IDF}
    idt.update({r["N° bon"]: day(r["Date interv"]) for r in LY})
    t2 = [(day(r["date_envoi"]) - idt[r["intervention_liee"]]).days for r in DV if r["intervention_liee"] in idt and r["date_envoi"]]
    print(f"  quotes coming from a visit: sent {med(t2)} d after the technician's visit (median)")
    # Teams messages of the dataset: "lost, the quote came too late" and "has the quote gone out?" / "where are you at?".
    lost = sum(1 for t in TEAMS if t["canal"] == "#commerce" and "devis arrivé trop tard" in t["texte"])
    chase = sum(1 for t in TEAMS if t["canal"] == "#commerce" and ("est parti ?" in t["texte"] or "vous en êtes où" in t["texte"]))
    print(f"  Teams #commerce: {chase} internal chasers \"has the quote gone out?\", {lost} \"lost, the quote came too late\"")


# ---------------------------------------------------------------- 9. receivables
@section("receivables")
def receivables():
    cl = {r["id_client"]: r for r in CLI}
    rows = [dict(site="Paris", grp=cl.get(r["client_ref"], {}).get("enseigne_groupe", ""), incl_vat=float(r["montant_ttc"]),
                 d=day(r["date_facture"]), due=day(r["date_echeance"]), paid=day(r["date_reglement"]), rem=int(r["nb_relances"] or 0))
            for r in FI]
    rows += [dict(site="Lyon", grp="", incl_vat=num(r["Total TTC"]), d=day(r["Date"]), due=day(r["Echéance"]),
                  paid=day(r["Réglée le"]), rem=int(r["Relances"] or 0)) for r in FL]
    op = [x for x in rows if not x["paid"]]
    rev12 = sum(x["incl_vat"] for x in rows if x["d"] >= Y12)
    print(f"Outstanding incl. VAT {eur(sum(x['incl_vat'] for x in op))} → DSO ≈ {sum(x['incl_vat'] for x in op) / rev12 * 365:.0f} days")
    for lo, hi in ((-9999, 0), (1, 30), (31, 90), (91, 180), (181, 9999)):
        s = [x for x in op if lo <= (END - x["due"]).days <= hi]
        lab = "not due" if hi == 0 else f"late {lo}-{hi} d" if hi < 9999 else f"late > {lo - 1} d"
        print(f"  {lab:16}: {len(s):5} invoices {eur(sum(x['incl_vat'] for x in s)):>14}  never reminded: {eur(sum(x['incl_vat'] for x in s if x['rem'] == 0))}")
    over = [x for x in op if (END - x["due"]).days > 0]
    print(f"  overdue, never reminded: {sum(x['rem'] == 0 for x in over)} invoices, {eur(sum(x['incl_vat'] for x in over if x['rem'] == 0))}")
    pdl = C.defaultdict(list)
    for x in rows:
        if x["paid"]:
            pdl[("chain" if x["grp"] else "independent") if x["site"] == "Paris" else "Lyon"].append((x["paid"] - x["d"]).days)
    print(f"  median payment time after invoice: { {k: med(v) for k, v in pdl.items()} }")
    small = [x for x in op if (END - x["due"]).days > 30 and x["incl_vat"] < 500]
    big = [x for x in op if (END - x["due"]).days > 30 and x["incl_vat"] >= 500]
    print(f"  overdue > 30 d: small (< €500) {len(small)} = {eur(sum(x['incl_vat'] for x in small))} reminded {pct(sum(x['rem'] > 0 for x in small), len(small))}; "
          f"large {len(big)} = {eur(sum(x['incl_vat'] for x in big))} reminded {pct(sum(x['rem'] > 0 for x in big), len(big))}")
    print(f"  bringing the DSO from {sum(x['incl_vat'] for x in op) / rev12 * 365:.0f} to 50 days would free ≈ "
          f"{eur((sum(x['incl_vat'] for x in op) / rev12 * 365 - 50) / 365 * rev12)} of cash (once)")


# ---------------------------------------------------------------- 9 bis. messaging
@section("messaging")
def messaging():
    threads = C.defaultdict(list)
    for e in EMAILS:
        threads[e["thread"]].append(e)
    dv_in = [e for e in EMAILS if e["boite"] == "devis@brevane-fc.fr" and "brevane" not in (e["de"] or "")]
    # E-mail text of the dataset: "still not received" and "we'll go with a competitor".
    print(f"devis@: {len(dv_in)} customer e-mails; quotes go out in a NEW thread (the original request never gets an answer in its thread); "
          f"\"still not received\" chasers: {sum('toujours pas reçu' in (e['corps'] or '') for e in dv_in)}, "
          f"\"we'll go with a competitor\" threats: {sum('concurrent' in (e['corps'] or '') for e in dv_in)}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr", "compta@brevane-fc.fr"):
        n = noresp = 0; rt = []
        for L in threads.values():
            L.sort(key=lambda e: e["date"])
            if L[0]["boite"] != bx or "brevane" in (L[0]["de"] or ""):
                continue
            n += 1
            replies = [e for e in L[1:] if "brevane" in (e["de"] or "")]
            if replies:
                rt.append((D.datetime.fromisoformat(replies[0]["date"]) - D.datetime.fromisoformat(L[0]["date"])).total_seconds() / 3600)
            else:
                noresp += 1
        print(f"{bx:24}: {n} threads opened by a customer, without a written answer {pct(noresp, n)}, "
              f"first answer median {med(rt):.0f} h" if rt else f"{bx:24}: {n} threads, without a written answer {pct(noresp, n)}")
    print(f"Volumes by mailbox: {dict(C.Counter(e['boite'] for e in EMAILS))}")
    print(f"Teams by channel: {dict(C.Counter(t['canal'] for t in TEAMS))}")
    norm = lambda s: re.sub(r"[A-Z]{4,5}-[A-Z]{3}-\d{3}|\d+\S*", "#", s)[:70]
    for ch in ("#magasin", "#lyon", "#commerce", "#direction"):
        print(f"  {ch}: {C.Counter(norm(t['texte']) for t in TEAMS if t['canal'] == ch).most_common(4)}")


# ---------------------------------------------------------------- 10. sites, HR, data quality
@section("organization")
def organization():
    act = [r for r in STAFF if not r["date_sortie"]]
    techs = C.Counter(r["site"] for r in act if r["service"] == "Technique")
    rev = {"Gennevilliers": sum(float(r["montant_ht"]) for r in FI if day(r["date_facture"]) >= Y12),
           "Vénissieux": sum(num(r["Total HT"]) for r in FL if day(r["Date"]) >= Y12)}
    pl = rd("rh/planning_techniciens.csv"); site = {r["matricule"]: r["site"] for r in STAFF}
    wd = C.Counter(site.get(r["matricule"]) for r in pl if r["statut"] == "travail" and r["date"] < "2026-12-01")
    n = {"Gennevilliers": sum(r["statut"] != "annulee" for r in IDF), "Vénissieux": sum(r["Etat"] != "ANNULEE" for r in LY)}
    for s in ("Gennevilliers", "Vénissieux"):
        print(f"{s:13}: {techs[s]} technicians, revenue per technician {eur(rev[s] / techs[s])}, visits per day worked {n[s] / wd[s]:.2f}")
    left = [r for r in STAFF if r["date_sortie"]]
    print(f"Departures over 2 years: {len(left)} ({dict(C.Counter(r['poste'] for r in left))})")
    lyt = C.Counter(r["initiales"] for r in act if r["site"] == "Vénissieux" and r["service"] == "Technique")
    print(f"Duplicate initials among Lyon technicians: {[k for k, v in lyt.items() if v > 1]}")
    sir = lambda s: re.sub(r"\D", "", s or "")
    s1 = C.Counter(sir(r["siret"]) for r in CLI if len(sir(r["siret"])) == 14)
    dup = [k for k, v in s1.items() if v > 1]
    print(f"SIRET duplicates in Sellsy: {len(dup)} groups ({sum(s1[k] for k in dup)} accounts); "
          f"Lyon customers created again in Sellsy: {sum(sir(r['Siret']) in s1 for r in CLY)}")
    ia = C.Counter(r["client_ref"] for r in IDF); fa = C.Counter(r["client_ref"] for r in FI)
    ca_ = C.Counter(c["client_ref"] for c in CT if c["statut"] == "actif")
    groups = [[r["id_client"] for r in CLI if sir(r["siret"]) == k] for k in dup]
    both = sum(1 for g in groups if sum(1 for x in g if ia[x] or fa[x]) > 1)
    split = sum(1 for g in groups if any(ca_[x] for x in g) and any(ia[x] and not ca_[x] for x in g))
    print(f"  duplicates with history spread over ≥ 2 accounts: {both}; contract on one account and visits on the other: {split}")
    print(f"Chain accounts: {sum(bool(r['enseigne_groupe']) for r in CLI)} accounts for {len({r['enseigne_groupe'] for r in CLI if r['enseigne_groupe']})} chains")
    print(f"Lyon: job sheets without customer name {sum(not r['Client'] for r in LY)}, equipment as free text {sum(not r['Matériel'].startswith('EQ-') for r in LY)}, "
          f"empty priority {sum(not r['Prio'] for r in LY)}, empty channel {sum(not r['Canal'] for r in LY)} / {len(LY)}")
    print(f"Paris: negative durations on site {sum(int(r['duree_sur_site_min'] or 0) < 0 for r in IDF)}, "
          f"empty/AUTRE breakdown code {sum(r['code_panne'] in ('', 'AUTRE') for r in IDF if r['type'] == 'depannage')}, "
          f"without equipement_id {sum(not r['equipement_id'] for r in IDF)}")
    P = rd("interventions/interventions_planifiees.csv")
    print(f"Week of Dec 1-5: {len(P)} visits {dict(C.Counter(r['statut'] for r in P))} {dict(C.Counter(r['type'] for r in P))}")
    print(f"  by site {dict(C.Counter(r['agence'] for r in P))}, by priority {dict(C.Counter(r['priorite'] for r in P))}, "
          f"by day {dict(sorted(C.Counter(r['date_prevue'] for r in P).items()))}")
    plans = C.Counter((valid_contract(EQ.get(r["equipement_id"], {}).get("contrat_id", ""), END) or {}).get("formule", "no contract") for r in P)
    print(f"  by plan (fleet file) {dict(plans)}; expected parts: {C.Counter(r['piece_attendue'].split('-')[0] for r in P if r['piece_attendue']).most_common(6)}")


# ---------------------------------------------------------------- 10 bis. field app
@section("field_app")
def field_app():
    """Paper reports (before 06/02/2025) vs field app (after), Paris. Lyon (paper) is the control group."""
    roll = D.datetime(2025, 6, 2)
    done = lambda r: r["statut"] == "terminee"
    dep = lambda r: r["type"] == "depannage" and done(r)

    def cmp(label, pred, base=lambda r: True):
        out = []
        for k in ("paper", "app"):
            x = [r for r in IDF if r["rapport"] == ("papier" if k == "paper" else k) and base(r)]
            out.append(f"{k} {pct(sum(1 for r in x if pred(r)), len(x))}")
        print(f"  {label:58}: " + " | ".join(out))

    print(f"Reports: {dict(C.Counter(r['rapport'] for r in IDF))} (100% paper before 06/02/2025, 100% app after)")
    print("Data entry quality, paper vs app:")
    cmp("empty or \"AUTRE\" breakdown code (breakdown calls)", lambda r: r["code_panne"] in ("", "AUTRE"), dep)
    cmp("missing equipment id", lambda r: not r["equipement_id"])
    cmp("return visit not linked to the original visit", lambda r: not r["intervention_origine"], lambda r: r["type"] == "revisite")
    cmp("negative duration on site", lambda r: int(r["duree_sur_site_min"] or 0) < 0)
    cmp("visit started before the request was created",
        lambda r: bool(r["debut_intervention"]) and r["debut_intervention"] < r["date_demande"])
    cmp("breakdown calls fixed on the first visit", lambda r: r["resultat"] == "resolu", dep)
    cmp("breakdown calls ending in \"part to order\"", lambda r: r["resultat"] == "piece_a_commander", dep)

    mm = C.Counter(); base = C.Counter()
    for r in IDF:
        if not done(r) or r["type"] not in ("depannage", "revisite") or not r["equipement_id"]:
            continue
        d = day(r["debut_intervention"]); e = EQ[r["equipement_id"]]
        pc = valid_contract(e["contrat_id"], d) if e["contrat_id"] else None
        base[r["rapport"]] += 1
        mm[(r["rapport"], "contract entered, machine not covered")] += bool(r["contrat_id"]) and not pc
        mm[(r["rapport"], "machine covered, contract not entered")] += (not r["contrat_id"]) and bool(pc)
    for lab in ("contract entered, machine not covered", "machine covered, contract not entered"):
        print(f"  {lab:58}: paper {pct(mm[('papier', lab)], base['papier'])} | app {pct(mm[('app', lab)], base['app'])}")

    W = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
    CONS = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}
    claimed = {g["intervention_id"] for g in WARRANTIES}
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
            g[(k, "eligible")] += 1; g[(k, "claimed")] += p["intervention_id"] in claimed
    print(f"  {'parts under warranty actually claimed':58}: paper {pct(g[('papier', 'claimed')], g[('papier', 'eligible')])} | "
          f"app {pct(g[('app', 'claimed')], g[('app', 'eligible')])}")

    last = C.defaultdict(lambda: D.date(1900, 1, 1))
    for r in IDF:
        if r["type"] == "controle_etancheite" and done(r) and r["equipement_id"]:
            last[r["equipement_id"]] = max(last[r["equipement_id"]], day(r["debut_intervention"]))
    reg = C.Counter(); lag = []
    for r in IDF:
        if r["type"] != "controle_etancheite" or not done(r):
            continue
        if not r["equipement_id"]:
            reg[(r["rapport"], "no equipment")] += 1
            continue
        d = day(r["debut_intervention"])
        if d != last[r["equipement_id"]]:
            continue
        pc = day(EQ[r["equipement_id"]]["dernier_controle_etancheite"])
        if pc is None or pc < d:
            reg[(r["rapport"], "missing from the fleet file")] += 1
            if pc:
                lag.append((d - pc).days)
    print(f"Refrigerant register: last check done but missing from the fleet file: paper {reg[('papier', 'missing from the fleet file')]}, "
          f"app {reg[('app', 'missing from the fleet file')]} (median delay of the fleet file {med(lag)} d); checks without an equipment id: "
          f"paper {reg[('papier', 'no equipment')]}, app {reg[('app', 'no equipment')]}")

    idt = {r["intervention_id"]: (day(r["debut_intervention"]), r["rapport"]) for r in IDF}
    q = C.defaultdict(list)
    for r in rd("commerce/devis.csv"):
        if r["intervention_liee"] in idt and r["date_envoi"]:
            d, k = idt[r["intervention_liee"]]; q[k].append((day(r["date_envoi"]) - d).days)
    print(f"Quotes coming from a visit, sent after the visit: paper {med(q['papier'])} d | app {med(q['app'])} d (medians)")

    print("Effect on customers (Paris has had the app since June 2025, Lyon has not: Lyon is the control group)")
    calls = C.Counter()
    for r in rd("telephonie/appels_aircall.csv"):
        if r["file"] in ("SAV IDF", "SAV Lyon") and r["decroche"] == "oui":
            period = "before" if D.datetime.fromisoformat(r["date_heure"]) < roll else "after"
            calls[(r["file"], period)] += r["motif"] == "suivi_intervention" or (r["motif"] in ("", "autre") and bool(FOLLOWUP_NOTE.search(r["note"] or "")))
    visits = C.Counter()
    for r in IDF:
        visits[("SAV IDF", "before" if D.datetime.fromisoformat(r["date_demande"]) < roll else "after")] += 1
    for r in LY:
        visits[("SAV Lyon", "before" if day(r["Date demande"]) < roll.date() else "after")] += 1
    for f in ("SAV IDF", "SAV Lyon"):
        print(f"  {f:9} follow-up calls per visit: before {calls[(f, 'before')] / visits[(f, 'before')]:.3f} → after {calls[(f, 'after')] / visits[(f, 'after')]:.3f}")
    for bx in ("sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr"):
        shares = []
        for period in ("before", "after"):
            inbox = [e for e in EMAILS if e["boite"] == bx and "brevane" not in (e["de"] or "")
                     and (D.datetime.fromisoformat(e["date"]) < roll) == (period == "before")]
            chase = [e for e in inbox if CHASE_SUBJECT.search(e["objet"] or "")]
            shares.append(pct(len(chase), len(inbox)))
        print(f"  {bx:24} share of chase e-mails: before {shares[0]} → after {shares[1]}")

    print("Lyon without the app:")
    sheets = [e for e in EMAILS if e["boite"] == "sav-lyon@brevane-fc.fr" and "brevane" in (e["de"] or "")
              and any(p.lower().endswith(".jpg") for p in e["pieces_jointes"])]
    # Dataset text: "some are missing, I left them at the customer's".
    print(f"  technicians' e-mails with photos of job sheets sent to sav-lyon@: {len(sheets)}, photos attached: "
          f"{sum(1 for e in sheets for p in e['pieces_jointes'] if p.lower().endswith('.jpg'))}, "
          f"\"some are missing, I left them at the customer's\": {sum('laissés chez le client' in (e['corps'] or '') for e in sheets)}")
    print(f"  Teams #lyon \"still no app on our phones?\": {sum(1 for t in TEAMS if t['canal'] == '#lyon' and 'toujours pas l' in t['texte'])}")
    print(f"  Lyon customers with a phone number in EBP: {sum(bool(r['Tél'].strip()) for r in CLY)} / {len(CLY)}, "
          f"of which mobiles (06/07): {sum(r['Tél'].strip()[:2] in ('06', '07') for r in CLY)}")
    print(f"  licence cost for the 18 Lyon technicians: {eur(18 * 39 * 12)}/year (rollout note)")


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
    neq = C.Counter(e["client_ref"] for e in FLEET)
    conf = {k: 890 + 110 * max(1, neq[k]) for k in pros}
    print(f"Active customers WITHOUT a contract with ≥ 3 breakdown calls in 12 months: {len(pros)} (of which ≥ 5: {sum(cnt[k] >= 5 for k in pros)})")
    print(f"  median spend without contract {eur(med(paid[k] for k in pros))} vs median Confort price {eur(med(conf.values()))}; "
          f"{sum(paid[k] > conf[k] for k in pros)} have already paid more than the price of a Confort contract")


if __name__ == "__main__":
    wanted = sys.argv[1:] or list(SECTIONS)
    for name in wanted:
        print(f"\n===================== {name.upper()} =====================")
        SECTIONS[name]()
