"""Customer quotes: deterministic pricing (repair, contract, replacement), storage, sales admin queue."""
import collections
import datetime as D
import math
import statistics
import uuid
from typing import Literal

from backend import config
from backend.engine.data import BrevaneData, day, labor, num
from backend.engine.identity import get_client
from backend.engine.service import RATES, coverage, equipments
from backend.models import Action, ClientRef, Quote, QuoteLine

try:
    from backend.engine.followups import PRIORITY_QUOTES
except ImportError:  # followups not merged yet
    PRIORITY_QUOTES: dict = {}

QuoteType = Literal["repair", "contract", "replacement"]

VAT_RATE = 0.20
VALIDITY_DAYS = 30
SEND_WITHIN_DAYS = 2  # KB §6.7: 42% accepted when sent within 2 days or less
CONTRACT_RATES = {"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}
# What each plan includes on a breakdown call (KB, 2026 contract rate card).
INCLUDED_ON_BREAKDOWN = {
    "Essentiel": {"call_out"},
    "Confort": {"call_out", "labour"},
    "Premium": {"call_out", "labour", "parts"},
}
DEFAULT_REPLACEMENT_SUBJECT = "Remplacement équipement"  # a subject value of commerce/devis.csv

QUOTES: dict[str, Quote] = {}


def _r(x: float) -> float:
    return round(x + 0.0, 2)


def _eur(x: float) -> str:
    return f"€{x:,.2f}"


def _client(d: BrevaneData, client_id: str) -> ClientRef:
    c = get_client(d, client_id)
    if c is None:
        raise ValueError(f"unknown customer: {client_id}")
    return c


def _own_equipment(d: BrevaneData, client_id: str, equipment_id: str) -> dict | None:
    e = d.eq.get((equipment_id or "").strip())
    return e if e and e["client_ref"] == client_id else None


def _line(label: str, quantity: float, unit_price: float, source: str) -> QuoteLine:
    return QuoteLine(label=label, quantity=quantity, unit_price_excl_vat=_r(unit_price), total_excl_vat=_r(quantity * unit_price), source=source)


def _included(label: str, quantity: float, plan: str, contract_id: str) -> QuoteLine:
    return QuoteLine(label=f"{label}: included in your {plan} contract", quantity=quantity,
                     unit_price_excl_vat=0.0, total_excl_vat=0.0, source=f"contract:{contract_id}")


# ---------------------------------------------------------------- pricing
def _repair(d: BrevaneData, client: ClientRef, today: D.date, equipment_id: str, parts: list[str],
            hours: float) -> tuple[list[QuoteLine], bool, str]:
    rates = RATES[client.site]
    e = _own_equipment(d, client.id, equipment_id)
    cov = coverage(d, client.id, e["equipement_id"], today) if e else None
    plan, contract_id = (cov.plan, cov.contract_id) if cov and cov.plan else (None, None)
    included = INCLUDED_ON_BREAKDOWN.get(plan, set())
    rate_source = f"rates:{client.site}"

    lines = []
    if "call_out" in included:
        lines.append(_included("Call-out", 1, plan, contract_id))
    else:
        lines.append(_line(f"Call-out ({client.site})", 1, rates["call_out"], rate_source))

    mins = max(float(hours or 0), 0) * 60
    billed_h = max(1, math.ceil(mins / 30) / 2)
    if "labour" in included:
        lines.append(_included("Labour", billed_h, plan, contract_id))
    else:
        labour_cost = labor(mins, rates["hourly"])
        lines.append(QuoteLine(label="Labour (per half hour started, 1 h minimum)", quantity=billed_h,
                                unit_price_excl_vat=_r(rates["hourly"]), total_excl_vat=_r(labour_cost), source=rate_source))

    for ref, qty in collections.Counter(p.strip().upper() for p in parts if p and p.strip()).items():
        part = d.cat.get(ref)
        if part is None:
            raise ValueError(f"part not in the catalogue: {ref}")
        if "parts" in included:
            lines.append(_included(part["libelle"], qty, plan, contract_id))
        else:
            lines.append(_line(part["libelle"], qty, float(part["prix_vente_ht"]), f"catalogue:{ref}"))

    if e and plan:
        note = f"Equipment {e['equipement_id']} ({e['type']}) covered by the {plan} contract {contract_id}."
    elif e:
        note = f"Equipment {e['equipement_id']} ({e['type']}) not under contract: {client.site} rates."
    else:
        note = (f"Equipment not identified in your fleet: {client.site} rates without contract. "
                "Tell us which machine it is, it may be covered by a contract.")
    if not parts:
        note += " Any parts extra, at catalogue price."
    return lines, False, note



def _spend_outside_contract(d: BrevaneData, client: ClientRef, today: D.date) -> tuple[float, int]:
    """The customer's service invoices over the last 12 months (excl. VAT)."""
    start = today - D.timedelta(days=365)
    total, n = 0.0, 0
    if client.site == "Paris":
        rows = ((day(r["date_facture"]), num(r["montant_ht"])) for r in d.invoices_paris
                if r["client_ref"] == client.id and r["nature"] == "intervention")
    else:
        rows = ((day(r["Date"]), num(r["Total HT"])) for r in d.invoices_lyon
                if r["Code client"] == client.id and r["Nature"] == "INTERVENTION")
    for when, ht in rows:
        if when and start < when <= today and ht is not None:
            total += ht
            n += 1
    return _r(total), n


def _contract(d: BrevaneData, client: ClientRef, today: D.date, plan: str) -> tuple[list[QuoteLine], bool, str]:
    if plan not in CONTRACT_RATES:
        raise ValueError(f"unknown plan: {plan}")
    base, per_eq = CONTRACT_RATES[plan]
    fleet = equipments(d, client.id)
    src = f"rates:contracts-2026-{plan}"
    lines = [_line(f"{plan} maintenance contract: annual fee", 1, base, src)]
    if fleet:
        lines.append(_line(f"Equipment in your fleet ({len(fleet)})", len(fleet), per_eq,
                            "fleet:" + ",".join(e["equipment_id"] for e in fleet)))
    spent, n = _spend_outside_contract(d, client, today)
    note = (f"spent without contract over 12 months: {_eur(spent)} excl. VAT ({n} service invoice{'s' if n != 1 else ''}). "
            f"Annual price excl. VAT for {len(fleet)} machine{'s' if len(fleet) != 1 else ''} in your fleet.")
    return lines, False, note


def _accepted_amounts(d: BrevaneData, subject: str, today: D.date) -> list[float]:
    out = []
    for r in d.quote_rows:
        if r["statut"] != "accepte" or r["objet"] != subject:
            continue
        when = day(r["date_reponse"]) or day(r["date_demande"])
        x = num(r["montant_ht"])
        if x is not None and (when is None or when <= today):
            out.append(x)
    return out


def _replacement(d: BrevaneData, client: ClientRef, today: D.date, equipment_id: str) -> tuple[list[QuoteLine], bool, str]:
    e = _own_equipment(d, client.id, equipment_id)
    subject = f"Remplacement {e['type'].lower()}" if e else DEFAULT_REPLACEMENT_SUBJECT
    amounts = _accepted_amounts(d, subject, today)
    if not amounts and subject != DEFAULT_REPLACEMENT_SUBJECT:
        subject = DEFAULT_REPLACEMENT_SUBJECT
        amounts = _accepted_amounts(d, subject, today)
    if not amounts:
        raise ValueError("no comparable accepted quote to estimate this replacement")
    median = _r(statistics.median(amounts))
    label = (f"Replacement: {e['type'].lower()} ({e['marque']} {e['modele']}, {e['equipement_id']})" if e
               else "Equipment replacement")
    lines = [_line(label, 1, median, f"quotes:{len(amounts)} accepted quotes \"{subject}\" (median)")]
    note = f"estimate based on {len(amounts)} similar accepted quotes"
    if len(amounts) >= 4:
        q1, _, q3 = statistics.quantiles(amounts, n=4)
        note += f", half of them between {_eur(_r(q1))} and {_eur(_r(q3))} excl. VAT"
    note += ". Final price after the free pre-quote visit."
    return lines, True, note


def price_quote(d: BrevaneData, client_id: str, type: QuoteType, today: D.date, equipment_id: str = "",
                parts: list[str] = [], hours: float = 1.0, plan: str = "Confort") -> Quote:
    """Prices a customer quote from the data (never from the LLM).

    `status` is always "pending_approval": a quote priced at the AI's request goes out only after a person approves
    it in the cockpit, which sends it. Raises ValueError if the customer, the part or the plan is unknown.
    The quote is not stored: call save_quote().
    """
    client = _client(d, client_id)
    if type == "repair":
        lines, estimation, note = _repair(d, client, today, equipment_id, list(parts or []), hours)
    elif type == "contract":
        lines, estimation, note = _contract(d, client, today, plan)
    elif type == "replacement":
        lines, estimation, note = _replacement(d, client, today, equipment_id)
    else:
        raise ValueError(f"unknown quote type: {type}")
    total_excl_vat = _r(sum(line.total_excl_vat for line in lines))
    total_incl_vat = _r(total_excl_vat * (1 + VAT_RATE))
    return Quote(
        id="DQ-" + uuid.uuid4().hex[:8].upper(), client=client, type=type, lines=lines,
        total_excl_vat=total_excl_vat, vat=_r(total_incl_vat - total_excl_vat), total_incl_vat=total_incl_vat, estimation=estimation, note=note,
        status="pending_approval",
        created_at=D.datetime.combine(today, D.datetime.now().time()).replace(microsecond=0),
    )


# ---------------------------------------------------------------- storage
def save_quote(q: Quote) -> Quote:
    QUOTES[q.id] = q
    return q


def get_quote(id: str) -> Quote | None:
    return QUOTES.get(id)


def accept_quote(id: str) -> Quote:
    """Records the customer's acceptance. KeyError if the quote does not exist."""
    q = QUOTES[id]
    if q.status != "accepted":
        q = QUOTES[id] = q.model_copy(update={"status": "accepted"})
    return q


# ---------------------------------------------------------------- sales admin queue (cockpit)
def _priority(quote_id: str) -> D.date | None:
    x = PRIORITY_QUOTES.get(quote_id)
    if isinstance(x, D.datetime):
        return x.date()
    if isinstance(x, D.date):
        return x
    return day(x) if x else None


TYPE_LABEL = {"repair": "repair", "contract": "maintenance contract", "replacement": "replacement"}


def quote_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Quotes to send (`devis.csv`, statut a_envoyer) + the agent's quotes to approve; prioritised ones first."""
    agent, backlog = [], []
    for q in sorted(QUOTES.values(), key=lambda q: q.created_at, reverse=True):  # most recent first
        if q.status != "pending_approval":
            continue
        deadline = _priority(q.id)
        agent.append(Action(
            id=f"quote-{q.id}", queue="quotes", client=q.client,
            title=f"Approve the {TYPE_LABEL[q.type]} quote ({_eur(q.total_excl_vat)} excl. VAT)",
            amount_eur=q.total_excl_vat, due_date=deadline or q.created_at.date() + D.timedelta(days=SEND_WITHIN_DAYS),
            sources={"quote": q.id, "page": f"/quote/{q.id}", "lines": " ; ".join(line.source for line in q.lines)},
            reason=(f"Quote priced by the AI on {q.created_at:%b %-d, %Y} at the customer's request: it goes out as "
                    "soon as a person has checked and approved it." + (" Estimate." if q.estimation else "")),
        ))
    for r in d.quote_rows:
        if r["statut"] != "a_envoyer":
            continue
        asked = day(r["date_demande"])
        client = get_client(d, r["client_ref"])
        if asked is None or asked > today or client is None:
            continue
        waited = (today - asked).days
        deadline = _priority(r["devis_id"])
        sources = {"quote": r["devis_id"], "subject": r["objet"], "file": "commerce/devis.csv"}
        if r["intervention_liee"]:
            sources["intervention"] = r["intervention_liee"]
        reason = (f"Requested on {asked:%b %-d, %Y} ({'source: ' + r['origine'] if r['origine'] else 'request'}), "
                  f"not sent yet: waiting for {waited} day{'s' if waited > 1 else ''}. "
                  "Accepted 42% of the time when sent within 2 days, 27% after 14 days.")
        if deadline:
            reason = f"The customer expects this quote before {deadline:%b %-d, %Y}. " + reason
        backlog.append(Action(
            id=f"quote-{r['devis_id']}", queue="quotes", client=client,
            title=f"Send the quote \"{r['objet']}\"", amount_eur=_r(num(r["montant_ht"]) or 0.0),
            due_date=deadline or asked + D.timedelta(days=SEND_WITHIN_DAYS), sources=sources, reason=reason,
        ))
    backlog.sort(key=lambda a: (a.due_date, a.id))
    actions = agent + backlog
    prio = [a for a in actions if _priority(a.sources["quote"])]
    prio.sort(key=lambda a: _priority(a.sources["quote"]))
    return prio + [a for a in actions if not _priority(a.sources["quote"])]


# ---------------------------------------------------------------- quote follow-ups
FOLLOWUP_AFTER_DAYS = 7  # first follow-up one week after sending


def followup_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Sent quotes still unanswered (`devis.csv`, statut en_attente): one follow-up each.

    `due_date` = follow-up date (sent + 7 days); past the 30 days of validity, the follow-up offers an updated
    quote. Oldest first."""
    out = []
    for r in d.quote_rows:
        if r["statut"] != "en_attente":
            continue
        sent = day(r["date_envoi"])
        client = get_client(d, r["client_ref"])
        if sent is None or sent > today or client is None:
            continue
        expires = sent + D.timedelta(days=VALIDITY_DAYS)
        followup_on = sent + D.timedelta(days=FOLLOWUP_AFTER_DAYS)
        waited = (today - sent).days
        reason = (f"Sent on {sent:%b %-d, %Y}, no answer for {waited} day{'s' if waited != 1 else ''}. "
                  + (f"Expired on {expires:%b %-d, %Y}: offer an updated quote." if expires < today else
                     f"Valid until {expires:%b %-d, %Y}."))
        out.append(Action(
            id=f"followup-{r['devis_id']}", queue="followups", client=client,
            title=f"Follow up on the quote \"{r['objet']}\"", amount_eur=_r(num(r["montant_ht"]) or 0.0),
            due_date=followup_on, reason=reason,
            sources={"quote": r["devis_id"], "subject": r["objet"], "sent_on": sent.isoformat(),
                     "valid_until": expires.isoformat(), "file": "commerce/devis.csv"},
        ))
    out.sort(key=lambda a: (a.due_date, a.sources["quote"]))
    return out
