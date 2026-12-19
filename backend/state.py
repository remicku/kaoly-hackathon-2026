"""État de l'app gardé entre deux déploiements : rappels, messages envoyés, devis, tickets, file du cockpit, suivis.

Actif seulement si STATE_DIR est défini (sur Railway : le volume monté, ex. /state). L'état est écrit en JSON
(écriture atomique) toutes les SAVE_EVERY_S secondes s'il a changé, et à l'arrêt du serveur ; il est relu au
démarrage. Les compteurs d'identifiants (RAP-, MSG-, TCK-, DEM-) repartent après le plus grand déjà utilisé.
Sans STATE_DIR (tests, dev), rien n'est écrit ni lu.
"""
import asyncio
import itertools
import json
import logging
import os
import re
from datetime import date
from pathlib import Path

log = logging.getLogger(__name__)
SAVE_EVERY_S = 5
FILENAME = "brevane-state.json"
_LAST: list[str] = [""]


def _path() -> Path | None:
    d = os.environ.get("STATE_DIR", "").strip()
    return Path(d) / FILENAME if d else None


def _snapshot() -> dict:
    from backend import outbox
    from backend.agent import callbacks, tools
    from backend.api import cockpit
    from backend.engine import followups, quotes, service

    return {
        "rappels": {k: v.model_dump(mode="json") for k, v in callbacks.RAPPELS.items()},
        "outbox": [m.model_dump(mode="json") for m in outbox.OUTBOX],
        "quotes": {k: q.model_dump(mode="json") for k, q in quotes.QUOTES.items()},
        "tickets": tools.TICKETS,
        "requests": service.REQUESTS,
        "cockpit": cockpit._STATE,
        "paused": {k: v.isoformat() for k, v in followups.PAUSED_INVOICES.items()},
        "disputed": sorted(followups.DISPUTED_INVOICES),
        "priority": {k: (v.isoformat() if isinstance(v, date) else str(v)) for k, v in followups.PRIORITY_QUOTES.items()},
    }


def _next_after(ids, prefix: str) -> itertools.count:
    nums = [int(m.group(1)) for i in ids if (m := re.search(rf"{prefix}(\d+)$", str(i)))]
    return itertools.count(max(nums, default=0) + 1)


def load() -> None:
    p = _path()
    if not p or not p.is_file():
        return
    from backend import outbox
    from backend.agent import callbacks, tools
    from backend.api import cockpit
    from backend.engine import followups, quotes, service
    from backend.models import OutboxMessage, Quote, Rappel

    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        callbacks.RAPPELS.update({k: Rappel.model_validate(v) for k, v in s.get("rappels", {}).items()})
        outbox.OUTBOX.extend(outbox.masquer(OutboxMessage.model_validate(m)) for m in s.get("outbox", []))
        quotes.QUOTES.update({k: Quote.model_validate(v) for k, v in s.get("quotes", {}).items()})
        tools.TICKETS.update(s.get("tickets", {}))
        service.REQUESTS.update(s.get("requests", {}))
        cockpit._STATE.update(s.get("cockpit", {}))
        followups.PAUSED_INVOICES.update({k: date.fromisoformat(v) for k, v in s.get("paused", {}).items()})
        followups.DISPUTED_INVOICES.update(s.get("disputed", []))
        followups.PRIORITY_QUOTES.update({k: date.fromisoformat(v[:10]) for k, v in s.get("priority", {}).items()})
        callbacks._SEQ = _next_after((r.id for r in callbacks.RAPPELS.values()), "RAP-")
        outbox._SEQ = _next_after((m.id for m in outbox.OUTBOX), "MSG-")
        tools._TICKET_SEQ = _next_after(tools.TICKETS.keys(), "TCK-")
        service._REQ_SEQ = _next_after(service.REQUESTS.keys(), "-")
        _LAST[0] = json.dumps(s, sort_keys=True, default=str)  # ce qui est sur le disque : un historique masqué au
        # chargement (outbox.masquer) est donc réécrit au prochain autosave, sans l'adresse démo
        log.info("state: loaded %d call-backs, %d messages, %d quotes from %s",
                 len(callbacks.RAPPELS), len(outbox.OUTBOX), len(quotes.QUOTES), p)
    except Exception:
        log.exception("state: could not load %s, starting empty", p)


def save(force: bool = False) -> bool:
    p = _path()
    if not p:
        return False
    data = json.dumps(_snapshot(), sort_keys=True, default=str)
    if not force and data == _LAST[0]:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, p)
    _LAST[0] = data
    return True


async def autosave() -> None:
    """Tâche de fond : enregistre l'état dès qu'il change (vérifié toutes les SAVE_EVERY_S secondes)."""
    while True:
        await asyncio.sleep(SAVE_EVERY_S)
        try:
            save()
        except Exception:
            log.exception("state: save failed")
