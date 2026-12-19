"""Loading of the Brévane data (Paris + Lyon) and base rules.

Helpers and rules come from research/audit_brevane.py, with `d: BrevaneData`
as first parameter instead of global variables. Dictionary keys such as r["statut"] are the CSV columns.
"""
import collections as C
import csv
import datetime as D
import functools
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.config import DATA_DIR


# ---------------------------------------------------------------- helpers
def num(x) -> float | None:
    """'1 140,00' -> 1140.0; also handles numbers written with a decimal point."""
    x = (x or "").replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return None


def day(x) -> D.date | None:
    x = (x or "").strip().split(" ")[0].split("T")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return D.datetime.strptime(x, fmt).date()
        except ValueError:
            pass
    return None


def minutes(x) -> int | None:
    """Lyon duration: '1h16' -> 76, '45' -> 45."""
    x = (x or "").strip()
    m = re.match(r"^(\d+)\s*h\s*(\d*)$", x)
    if m:
        return int(m[1]) * 60 + int(m[2] or 0)
    m = re.match(r"^(\d+)$", x)
    return int(m[1]) if m else None


def labor(mins, rate) -> float:
    """Labour: per half hour started, 1 h minimum."""
    return rate * max(1, math.ceil(max(mins, 0) / 30) / 2)


def contract_end(c: dict) -> D.date:
    return day(c["date_fin"]) if c["date_fin"] else D.date(2099, 1, 1)


def add_years(d: D.date, n: int) -> D.date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


# ---------------------------------------------------------------- loading
def _rd(data_dir: Path, path: str, sep: str = ",", enc: str = "utf-8") -> list[dict]:
    with open(data_dir / path, encoding=enc, newline="") as f:
        return list(csv.DictReader(f, delimiter=sep))


def _rd_ly(data_dir: Path, path: str) -> list[dict]:
    return _rd(data_dir, path, ";", "utf-8-sig")


def _jl(data_dir: Path, path: str) -> list[dict]:
    with open(data_dir / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


@dataclass
class BrevaneData:
    jobs_paris: list[dict]
    jobs_lyon: list[dict]
    invoices_paris: list[dict]
    invoices_lyon: list[dict]
    contracts: list[dict]
    fleet: list[dict]
    clients_paris: list[dict]
    clients_lyon: list[dict]
    cat: dict[str, dict]
    parts_used: list[dict]
    quote_rows: list[dict]
    calls: list[dict]
    planned_jobs: list[dict]
    emails: list[dict]
    contracts_by_id: dict[str, dict] = field(default_factory=dict)
    eq: dict[str, dict] = field(default_factory=dict)
    paris_invoice_by_job: dict[str, dict] = field(default_factory=dict)
    lyon_invoice_by_job_sheet: dict[str, dict] = field(default_factory=dict)
    contracts_by_client: dict[str, list[dict]] = field(default_factory=dict)
    fleet_by_client: dict[str, list[dict]] = field(default_factory=dict)
    parts_by_job: dict[str, list[dict]] = field(default_factory=dict)
    planned_by_client: dict[str, list[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.contracts_by_id = {c["contrat_id"]: c for c in self.contracts}
        self.eq = {e["equipement_id"]: e for e in self.fleet}
        self.paris_invoice_by_job = {r["intervention_id"]: r for r in self.invoices_paris if r["intervention_id"]}
        self.lyon_invoice_by_job_sheet = {r["Réf. bon"]: r for r in self.invoices_lyon if r["Réf. bon"]}
        self.contracts_by_client = _group(self.contracts, "client_ref")
        self.fleet_by_client = _group(self.fleet, "client_ref")
        self.parts_by_job = _group(self.parts_used, "intervention_id")
        self.planned_by_client = _group(self.planned_jobs, "client_ref")


def _group(rows: list[dict], key: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = C.defaultdict(list)
    for r in rows:
        out[r[key]].append(r)
    return dict(out)


def load_data(data_dir: Path = DATA_DIR) -> BrevaneData:
    return BrevaneData(
        jobs_paris=_rd(data_dir, "interventions/interventions_idf.csv"),
        jobs_lyon=_rd_ly(data_dir, "interventions/interventions_lyon.csv"),
        invoices_paris=_rd(data_dir, "finance/factures_idf_sage.csv"),
        invoices_lyon=_rd_ly(data_dir, "finance/factures_lyon_ebp.csv"),
        contracts=_rd(data_dir, "contrats/contrats_maintenance.csv"),
        fleet=_rd(data_dir, "parc/parc_equipements.csv"),
        clients_paris=_rd(data_dir, "crm/clients_idf_sellsy.csv"),
        clients_lyon=_rd_ly(data_dir, "crm/clients_lyon_ebp.csv"),
        cat={r["ref"]: r for r in _rd(data_dir, "stock/catalogue_pieces.csv")},
        parts_used=_rd(data_dir, "interventions/pieces_utilisees.csv"),
        quote_rows=_rd(data_dir, "commerce/devis.csv"),
        calls=_rd(data_dir, "telephonie/appels_aircall.csv"),
        planned_jobs=_rd(data_dir, "interventions/interventions_planifiees.csv"),
        emails=_jl(data_dir, "messagerie/courriels.jsonl"),
    )


@functools.cache
def get_data() -> BrevaneData:
    return load_data()


# ---------------------------------------------------------------- rules
def parts_value(d: BrevaneData, iid: str) -> float:
    return sum(float(d.cat[p["ref_piece"]]["prix_vente_ht"]) * float(p["quantite"] or 1)
               for p in d.parts_by_job.get(iid, []) if p["ref_piece"] in d.cat)


def valid_contract(d: BrevaneData, cid: str, when: D.date) -> dict | None:
    c = d.contracts_by_id.get(cid)
    return c if c and day(c["date_debut"]) <= when <= contract_end(c) else None


def client_contract(d: BrevaneData, client: str, when: D.date) -> dict | None:
    for c in d.contracts_by_client.get(client, []):
        if day(c["date_debut"]) <= when <= contract_end(c):
            return c
    return None


def expected_paris(kind: str, plan: str | None, mins: int, parts: float) -> float:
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


def expected_lyon(kind: str, plan: str | None, mins: int, parts: float) -> float:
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


def paris_plan(d: BrevaneData, r: dict, when: D.date) -> str | None:
    e = d.eq.get(r["equipement_id"])
    if e:
        c = valid_contract(d, e["contrat_id"], when) if e["contrat_id"] else None
    else:
        c = valid_contract(d, r["contrat_id"], when) if r["contrat_id"] else None
    return c["formule"] if c else None


def lyon_plan(d: BrevaneData, r: dict, when: D.date) -> tuple[str | None, str]:
    """Identified equipment -> its fleet contract; otherwise (free text) -> the customer's contract."""
    e = d.eq.get(r["Matériel"]) if r["Matériel"].startswith("EQ-") else None
    if e:
        c = valid_contract(d, e["contrat_id"], when) if e["contrat_id"] else None
        return (c["formule"] if c else None), "fleet"
    c = client_contract(d, r["Code client"], when)
    return (c["formule"] if c else None), "client"
