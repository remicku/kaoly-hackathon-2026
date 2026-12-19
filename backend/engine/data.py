"""Chargement des données Brévane (Paris + Lyon) et règles de base.

Les helpers et règles sont repris de research/audit_brevane.py, avec `d: BrevaneData`
en premier paramètre au lieu des variables globales.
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
    """'1 140,00' -> 1140.0 ; gère aussi les nombres au format point."""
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
    """Durée Lyon : '1h16' -> 76, '45' -> 45."""
    x = (x or "").strip()
    m = re.match(r"^(\d+)\s*h\s*(\d*)$", x)
    if m:
        return int(m[1]) * 60 + int(m[2] or 0)
    m = re.match(r"^(\d+)$", x)
    return int(m[1]) if m else None


def labor(mins, rate) -> float:
    """Main d'œuvre : par demi-heure entamée, 1 h minimum."""
    return rate * max(1, math.ceil(max(mins, 0) / 30) / 2)


def contract_end(c: dict) -> D.date:
    return day(c["date_fin"]) if c["date_fin"] else D.date(2099, 1, 1)


def add_years(d: D.date, n: int) -> D.date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


# ---------------------------------------------------------------- chargement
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
    idf: list[dict]
    ly: list[dict]
    fi: list[dict]
    fl: list[dict]
    ct: list[dict]
    parc: list[dict]
    cli: list[dict]
    cly: list[dict]
    cat: dict[str, dict]
    pu: list[dict]
    devis: list[dict]
    appels: list[dict]
    planif: list[dict]
    emails: list[dict]
    ctd: dict[str, dict] = field(default_factory=dict)
    eq: dict[str, dict] = field(default_factory=dict)
    fi_by_int: dict[str, dict] = field(default_factory=dict)
    fl_by_bon: dict[str, dict] = field(default_factory=dict)
    ct_by_client: dict[str, list[dict]] = field(default_factory=dict)
    parc_by_client: dict[str, list[dict]] = field(default_factory=dict)
    pu_by_int: dict[str, list[dict]] = field(default_factory=dict)
    planif_by_client: dict[str, list[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.ctd = {c["contrat_id"]: c for c in self.ct}
        self.eq = {e["equipement_id"]: e for e in self.parc}
        self.fi_by_int = {r["intervention_id"]: r for r in self.fi if r["intervention_id"]}
        self.fl_by_bon = {r["Réf. bon"]: r for r in self.fl if r["Réf. bon"]}
        self.ct_by_client = _group(self.ct, "client_ref")
        self.parc_by_client = _group(self.parc, "client_ref")
        self.pu_by_int = _group(self.pu, "intervention_id")
        self.planif_by_client = _group(self.planif, "client_ref")


def _group(rows: list[dict], key: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = C.defaultdict(list)
    for r in rows:
        out[r[key]].append(r)
    return dict(out)


def load_data(data_dir: Path = DATA_DIR) -> BrevaneData:
    return BrevaneData(
        idf=_rd(data_dir, "interventions/interventions_idf.csv"),
        ly=_rd_ly(data_dir, "interventions/interventions_lyon.csv"),
        fi=_rd(data_dir, "finance/factures_idf_sage.csv"),
        fl=_rd_ly(data_dir, "finance/factures_lyon_ebp.csv"),
        ct=_rd(data_dir, "contrats/contrats_maintenance.csv"),
        parc=_rd(data_dir, "parc/parc_equipements.csv"),
        cli=_rd(data_dir, "crm/clients_idf_sellsy.csv"),
        cly=_rd_ly(data_dir, "crm/clients_lyon_ebp.csv"),
        cat={r["ref"]: r for r in _rd(data_dir, "stock/catalogue_pieces.csv")},
        pu=_rd(data_dir, "interventions/pieces_utilisees.csv"),
        devis=_rd(data_dir, "commerce/devis.csv"),
        appels=_rd(data_dir, "telephonie/appels_aircall.csv"),
        planif=_rd(data_dir, "interventions/interventions_planifiees.csv"),
        emails=_jl(data_dir, "messagerie/courriels.jsonl"),
    )


@functools.cache
def get_data() -> BrevaneData:
    return load_data()


# ---------------------------------------------------------------- règles
def parts_value(d: BrevaneData, iid: str) -> float:
    return sum(float(d.cat[p["ref_piece"]]["prix_vente_ht"]) * float(p["quantite"] or 1)
               for p in d.pu_by_int.get(iid, []) if p["ref_piece"] in d.cat)


def valid_contract(d: BrevaneData, cid: str, when: D.date) -> dict | None:
    c = d.ctd.get(cid)
    return c if c and day(c["date_debut"]) <= when <= contract_end(c) else None


def client_contract(d: BrevaneData, client: str, when: D.date) -> dict | None:
    for c in d.ct_by_client.get(client, []):
        if day(c["date_debut"]) <= when <= contract_end(c):
            return c
    return None


def expected_idf(kind: str, formule: str | None, mins: int, parts: float) -> float:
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


def expected_ly(kind: str, formule: str | None, mins: int, parts: float) -> float:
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


def idf_formule(d: BrevaneData, r: dict, when: D.date) -> str | None:
    e = d.eq.get(r["equipement_id"])
    if e:
        c = valid_contract(d, e["contrat_id"], when) if e["contrat_id"] else None
    else:
        c = valid_contract(d, r["contrat_id"], when) if r["contrat_id"] else None
    return c["formule"] if c else None


def ly_formule(d: BrevaneData, r: dict, when: D.date) -> tuple[str | None, str]:
    """Équipement identifié -> parc ; sinon (texte libre) -> contrat du client."""
    e = d.eq.get(r["Matériel"]) if r["Matériel"].startswith("EQ-") else None
    if e:
        c = valid_contract(d, e["contrat_id"], when) if e["contrat_id"] else None
        return (c["formule"] if c else None), "parc"
    c = client_contract(d, r["Code client"], when)
    return (c["formule"] if c else None), "client"
