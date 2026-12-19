"""Customer quote page (`GET /quote/{id}`) and acceptance (`POST /api/quotes/{id}/accept`)."""
import datetime as D
from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from backend.engine.quotes import VALIDITY_DAYS, accept_quote, get_quote
from backend.models import Quote, QuoteLine

router = APIRouter()

_TEMPLATE = Template((Path(__file__).parent.parent / "templates" / "quote.html").read_text(encoding="utf-8"))
_TYPE_LABEL = {"repair": "Repair", "contract": "Maintenance contract", "replacement": "Replacement"}
_NNBSP = "\u202f"


def _eur(x: float) -> str:
    return f"€{x:,.2f}"


def _qty(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _sentence(s: str) -> str:
    return s[:1].upper() + s[1:]


def _line(line: QuoteLine) -> str:
    included = line.total_excl_vat == 0
    ref = line.source.split(":", 1)[1] if line.source.startswith("catalogue:") else ""
    sub = "Included" if included else f"{_qty(line.quantity)} × {_eur(line.unit_price_excl_vat)} excl. VAT"
    if ref:
        sub += f" · ref. {ref}"
    return (f'      <li class="line{" included" if included else ""}">'
            f'<div class="l-main"><span class="l-label">{escape(line.label)}</span>'
            f'<span class="l-total">{"Included" if included else escape(_eur(line.total_excl_vat))}</span></div>'
            f'<div class="l-sub">{escape(sub)}</div></li>')


_NEXT_STEP = {
    "repair": "schedule the visit and order the parts if needed",
    "contract": "set up your contract and schedule the first visit",
    "replacement": "confirm the price during the free visit and schedule the replacement",
}


def _decision(q: Quote) -> str:
    done = ('<div class="card done" id="done" tabindex="-1"{hidden}><strong>Quote accepted, thank you!</strong>'
            f"<p>Your approval is recorded. We will contact you to {_NEXT_STEP[q.type]}.</p></div>")
    if q.status == "accepted":
        return "    " + done.format(hidden="")
    return ('    <div class="card" id="ask"><p>Happy with this quote? One click is enough to give us your approval.</p>'
            '<button type="button" class="accept" id="accept">I accept the quote</button>'
            '<p class="error" id="err" role="alert" hidden>Saving failed. '
            "Please try again in a moment.</p></div>\n    " + done.format(hidden=" hidden"))


def render_quote(q: Quote) -> str:
    issued = q.created_at.date()
    c = q.client
    detail = " · ".join(x for x in (c.chain if c.chain and c.chain != c.name else None,
                                     f"customer {c.id}", f"{c.site} site") if x)
    if q.estimation:
        estimation_block = (f'<section class="card estimate"><strong>Estimate</strong>'
                            f"<p>{escape(_sentence(q.note))}</p></section>")
        note_block = ""
    else:
        estimation_block = ""
        note_block = f'<section class="card note"><p>{escape(_sentence(q.note))}</p></section>' if q.note else ""
    return _TEMPLATE.substitute(
        number=escape(q.id), quote_id=escape(q.id), branch=escape(c.site), type_label=escape(_TYPE_LABEL[q.type]),
        issued_on=escape(f"{issued:%b %-d, %Y}"),
        valid_until=escape(f"{issued + D.timedelta(days=VALIDITY_DAYS):%b %-d, %Y}"),
        client_name=escape(c.name), client_detail=escape(detail),
        estimation_block=estimation_block, note_block=note_block,
        lines="\n".join(_line(line) for line in q.lines),
        total_excl_vat=escape(_eur(q.total_excl_vat)), vat=escape(_eur(q.vat)), total_incl_vat=escape(_eur(q.total_incl_vat)),
        action_block=_decision(q),
    )


_NOT_FOUND = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Quote not found · Brévane</title></head>
<body style="font:16px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;margin:0;padding:32px 16px;background:#f5f2ec;color:#1b2326">
<main style="max-width:560px;margin:0 auto"><h1 style="font-size:24px">Quote not found</h1>
<p>This quote link does not exist or is no longer valid. Reply to the message that sent it and we will send it again.</p>
</main></body></html>"""


@router.get("/quote/{quote_id}", response_class=HTMLResponse)
def quote_page(quote_id: str) -> HTMLResponse:
    q = get_quote(quote_id)
    if q is None:
        return HTMLResponse(_NOT_FOUND, status_code=404)
    return HTMLResponse(render_quote(q))


@router.post("/api/quotes/{quote_id}/accept", response_model=Quote)
def quote_accept(quote_id: str) -> Quote:
    try:
        return accept_quote(quote_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Quote not found")
