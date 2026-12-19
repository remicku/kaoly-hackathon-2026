"""Page facture d'une intervention (`GET /facture/{ref}`), envoyée au client depuis la file « factures »."""
from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from backend import config
from backend.api.quotes import _eur, _line
from backend.engine.data import get_data
from backend.engine.invoices import Facture, build_invoice

router = APIRouter()

_TEMPLATE = Template((Path(__file__).parent.parent / "templates" / "facture.html").read_text(encoding="utf-8"))

_NOT_FOUND = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Facture introuvable · Brévane</title></head>
<body style="font:16px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;margin:0;padding:32px 16px;background:#f5f2ec;color:#1b2326">
<main style="max-width:560px;margin:0 auto"><h1 style="font-size:24px">Facture introuvable</h1>
<p>Ce lien de facture n'existe pas. Répondez au message qui vous l'a transmis et nous vous la renverrons.</p>
</main></body></html>"""


def render_invoice(f: Facture) -> str:
    c = f.client
    detail = " · ".join(x for x in (c.enseigne if c.enseigne and c.enseigne != c.nom else None,
                                     f"client {c.id}", f"site de {c.site}") if x)
    return _TEMPLATE.substitute(
        numero=escape(f.numero), agence=escape(f.site), nature=escape(f.nature),
        emise_le=escape(f"{f.date_facture:%d/%m/%Y}"), echeance=escape(f"{f.echeance:%d/%m/%Y}"),
        client_nom=escape(c.nom), client_detail=escape(detail),
        date_intervention=escape(f"{f.date_intervention:%d/%m/%Y}"), reference=escape(f.reference),
        formule=escape(f" · contrat {f.formule}" if f.formule else " · hors contrat"),
        lignes="\n".join(_line(line) for line in f.lignes),
        total_ht=escape(_eur(f.total_ht)), tva=escape(_eur(f.tva)), total_ttc=escape(_eur(f.total_ttc)),
    )


@router.get("/facture/{ref}", response_class=HTMLResponse)
def invoice_page(ref: str) -> HTMLResponse:
    f = build_invoice(get_data(), ref, config.TODAY)
    if f is None:
        return HTMLResponse(_NOT_FOUND, status_code=404)
    return HTMLResponse(render_invoice(f))
