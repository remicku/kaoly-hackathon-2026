"""Page devis client (`GET /devis/{id}`) et acceptation (`POST /api/quotes/{id}/accept`)."""
import datetime as D
from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from backend.engine.quotes import VALIDITE_JOURS, accept_quote, get_quote
from backend.models import Quote, QuoteLine

router = APIRouter()

_TEMPLATE = Template((Path(__file__).parent.parent / "templates" / "devis.html").read_text(encoding="utf-8"))
_TYPE_LABEL = {"reparation": "de réparation", "contrat": "de contrat de maintenance", "remplacement": "de remplacement"}
_NNBSP = "\u202f"


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", _NNBSP).replace(".", ",") + "\u00a0€"


def _qty(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}".replace(".", ",")


def _sentence(s: str) -> str:
    return s[:1].upper() + s[1:]


def _line(line: QuoteLine) -> str:
    included = line.total_ht == 0
    ref = line.source.split(":", 1)[1] if line.source.startswith("catalogue:") else ""
    sub = "Inclus" if included else f"{_qty(line.quantite)} × {_eur(line.prix_unitaire_ht)} HT"
    if ref:
        sub += f" · réf. {ref}"
    return (f'      <li class="line{" included" if included else ""}">'
            f'<div class="l-main"><span class="l-label">{escape(line.libelle)}</span>'
            f'<span class="l-total">{"Inclus" if included else escape(_eur(line.total_ht))}</span></div>'
            f'<div class="l-sub">{escape(sub)}</div></li>')


_NEXT_STEP = {
    "reparation": "planifier l'intervention et commander les pièces si besoin",
    "contrat": "mettre en place votre contrat et planifier la première visite",
    "remplacement": "confirmer le prix lors de la visite gratuite et planifier le remplacement",
}


def _decision(q: Quote) -> str:
    done = ('<div class="card done" id="done" tabindex="-1"{hidden}><strong>Devis accepté, merci !</strong>'
            f"<p>Votre accord est enregistré. Nous vous recontactons pour {_NEXT_STEP[q.type]}.</p></div>")
    if q.statut == "accepte":
        return "    " + done.format(hidden="")
    return ('    <div class="card" id="ask"><p>Ce devis vous convient ? Un clic suffit pour nous donner votre accord.</p>'
            '<button type="button" class="accept" id="accept">J\'accepte le devis</button>'
            '<p class="error" id="err" role="alert" hidden>L\'enregistrement n\'a pas abouti. '
            "Réessayez dans un instant.</p></div>\n    " + done.format(hidden=" hidden"))


def render_quote(q: Quote) -> str:
    emis = q.cree_le.date()
    c = q.client
    detail = " · ".join(x for x in (c.enseigne if c.enseigne and c.enseigne != c.nom else None,
                                     f"client {c.id}", f"site de {c.site}") if x)
    if q.estimation:
        estimation_block = (f'<section class="card estimate"><strong>Estimation</strong>'
                            f"<p>{escape(_sentence(q.note))}</p></section>")
        note_block = ""
    else:
        estimation_block = ""
        note_block = f'<section class="card note"><p>{escape(_sentence(q.note))}</p></section>' if q.note else ""
    return _TEMPLATE.substitute(
        numero=escape(q.id), quote_id=escape(q.id), agence=escape(c.site), type_label=escape(_TYPE_LABEL[q.type]),
        emis_le=escape(f"{emis:%d/%m/%Y}"),
        valable_jusquau=escape(f"{emis + D.timedelta(days=VALIDITE_JOURS):%d/%m/%Y}"),
        client_nom=escape(c.nom), client_detail=escape(detail),
        estimation_block=estimation_block, note_block=note_block,
        lignes="\n".join(_line(line) for line in q.lignes),
        total_ht=escape(_eur(q.total_ht)), tva=escape(_eur(q.tva)), total_ttc=escape(_eur(q.total_ttc)),
        action_block=_decision(q),
    )


_NOT_FOUND = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Devis introuvable · Brévane</title></head>
<body style="font:16px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;margin:0;padding:32px 16px;background:#f5f2ec;color:#1b2326">
<main style="max-width:560px;margin:0 auto"><h1 style="font-size:24px">Devis introuvable</h1>
<p>Ce lien de devis n'existe pas ou n'est plus valable. Répondez au message qui vous l'a transmis et nous vous le renverrons.</p>
</main></body></html>"""


@router.get("/devis/{quote_id}", response_class=HTMLResponse)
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
        raise HTTPException(status_code=404, detail="Devis introuvable")
