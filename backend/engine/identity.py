"""Customer identity: Sellsy (Paris) + EBP (Lyon), phone, search, SIRET duplicates."""
import re
import unicodedata
from dataclasses import dataclass

from backend.engine.data import BrevaneData, day, valid_contract
from backend.models import ClientRef


def normalize_phone(raw: str) -> str:
    """Digits only; +33 / 0033 -> 0."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("0033"):
        digits = "0" + digits[4:]
    elif digits.startswith("33") and len(digits) == 11:
        digits = "0" + digits[2:]
    return digits


def _fold(s: str) -> str:
    """Lower case without accents, punctuation -> space."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _siret(raw: str) -> str:
    s = re.sub(r"\D", "", raw or "")
    return s if len(s) == 14 else ""


@dataclass
class _Index:
    refs: dict[str, ClientRef]
    created: dict[str, object]
    haystack: dict[str, str]
    by_phone: dict[str, list[str]]
    by_siret: dict[str, list[str]]
    calls_by_phone: dict[str, list[str]]
    city: dict[str, str]
    address: dict[str, str]


def _index(d: BrevaneData) -> _Index:
    idx = d.__dict__.get("_identity_index")
    if idx is not None:
        return idx
    refs: dict[str, ClientRef] = {}
    created: dict[str, object] = {}
    haystack: dict[str, str] = {}
    city: dict[str, str] = {}
    address: dict[str, str] = {}
    for r in d.clients_paris:
        cid = r["id_client"]
        refs[cid] = ClientRef(
            id=cid, site="Paris", name=r["raison_sociale"], chain=r["enseigne_groupe"] or None,
            phone=r["telephone"] or None, email=r["email"] or None, siret=_siret(r["siret"]) or None)
        created[cid] = day(r["date_creation"])
        city[cid] = r["ville"]
        haystack[cid] = _fold(" ".join([r["raison_sociale"], r["enseigne_groupe"], r["ville"],
                                        r["code_postal"], _siret(r["siret"])]))
        address[cid] = _fold(r["adresse"])
    for r in d.clients_lyon:
        cid = r["Code"]
        refs[cid] = ClientRef(
            id=cid, site="Lyon", name=r["Nom"], chain=None,
            phone=r["Tél"].strip() or None, email=None, siret=_siret(r["Siret"]) or None)
        created[cid] = day(r["Date création"])
        city[cid] = r["Ville"]
        haystack[cid] = _fold(" ".join([r["Nom"], r["Ville"], r["CP"], _siret(r["Siret"])]))
        address[cid] = _fold(r["Adresse 1"])
    by_phone: dict[str, list[str]] = {}
    by_siret: dict[str, list[str]] = {}
    for cid, ref in refs.items():
        p = normalize_phone(ref.phone or "")
        if p:
            by_phone.setdefault(p, []).append(cid)
        if ref.siret:
            by_siret.setdefault(ref.siret, []).append(cid)
    calls_by_phone: dict[str, list[str]] = {}
    for a in d.calls:
        p = normalize_phone(a["numero_appelant"])
        if p and a["client_ref"] in refs and a["client_ref"] not in calls_by_phone.get(p, []):
            calls_by_phone.setdefault(p, []).append(a["client_ref"])
    idx = _Index(refs, created, haystack, by_phone, by_siret, calls_by_phone, city, address)
    d.__dict__["_identity_index"] = idx
    return idx


def get_client(d: BrevaneData, client_id: str) -> ClientRef | None:
    ref = _index(d).refs.get((client_id or "").strip())
    return ref.model_copy() if ref else None


def client_city(d: BrevaneData, client_id: str) -> str | None:
    return _index(d).city.get(client_id) or None


def find_by_phone(d: BrevaneData, phone: str) -> list[ClientRef]:
    """Every customer with this number (CRM, then Aircall history). Empty if unknown."""
    idx = _index(d)
    p = normalize_phone(phone)
    if not p:
        return []
    ids = idx.by_phone.get(p) or idx.calls_by_phone.get(p) or []
    return [idx.refs[i].model_copy() for i in ids]


def search_clients(d: BrevaneData, query: str, limit: int = 5) -> list[ClientRef]:
    """Name, chain, city, postcode, address or SIRET; ignores accents and case."""
    idx = _index(d)
    q = _fold(query)
    digits = re.sub(r"\D", "", query or "")
    if len(digits) == 14 and digits in idx.by_siret:
        return [idx.refs[i].model_copy() for i in idx.by_siret[digits]][:limit]
    tokens = q.split()
    if not tokens:
        return []
    def matches(words: list[str]):
        if all(any(w.startswith(t) for w in words) for t in tokens):
            return (-sum(t in words for t in tokens), len(words))
        return None

    # Name, chain, city, postcode, SIRET first; the address only if nothing matches.
    hits = []
    for cid, hay in idx.haystack.items():
        score = matches(hay.split())
        if score:
            hits.append((*score, cid))
    if not hits:
        for cid, hay in idx.haystack.items():
            score = matches((hay + " " + idx.address[cid]).split())
            if score:
                hits.append((*score, cid))
    hits.sort()
    return [idx.refs[cid].model_copy() for _, _, cid in hits[:limit]]


def primary_account(d: BrevaneData, client_id: str) -> ClientRef | None:
    """Main account of a group of SIRET duplicates (active contract, otherwise the oldest)."""
    idx = _index(d)
    ref = idx.refs.get(client_id)
    if ref is None:
        return None
    group = idx.by_siret.get(ref.siret, [client_id]) if ref.siret else [client_id]
    if len(group) == 1:
        return ref.model_copy()
    from backend.config import TODAY

    def has_active_contract(cid: str) -> bool:
        if any(c["statut"] == "actif" for c in d.contracts_by_client.get(cid, [])):
            return True
        return any(e["contrat_id"] and valid_contract(d, e["contrat_id"], TODAY)
                   for e in d.fleet_by_client.get(cid, []))

    def key(cid: str):
        created = idx.created.get(cid)
        return (not has_active_contract(cid), created.toordinal() if created else 10**9, cid)

    main_id = min(group, key=key)
    main = idx.refs[main_id].model_copy()
    main.other_accounts = [c for c in group if c != main_id]
    return main
