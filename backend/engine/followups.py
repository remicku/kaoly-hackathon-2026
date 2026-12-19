"""État partagé en mémoire entre l'agent client et le cockpit (lu par le recouvrement et la file devis)."""
from datetime import date

PAUSE_DAYS = 7

PAUSED_INVOICES: dict[str, date] = {}    # paiement annoncé : relance suspendue 7 jours à partir de cette date
DISPUTED_INVOICES: set[str] = set()      # facture contestée : relance gelée
PRIORITY_QUOTES: dict[str, date] = {}    # devis remonté en tête de file, avec la date limite du client


def pause_invoice(numero: str, today: date) -> date:
    """Suspend la relance ; renvoie la date de reprise."""
    PAUSED_INVOICES[numero] = today
    return date.fromordinal(today.toordinal() + PAUSE_DAYS)


def dispute_invoice(numero: str) -> None:
    DISPUTED_INVOICES.add(numero)


def prioritize_quote(devis_id: str, date_limite: date) -> None:
    PRIORITY_QUOTES[devis_id] = date_limite


def is_reminder_blocked(numero: str, today: date) -> bool:
    if numero in DISPUTED_INVOICES:
        return True
    paused = PAUSED_INVOICES.get(numero)
    return paused is not None and 0 <= (today - paused).days < PAUSE_DAYS
