"""In-memory state shared by the customer agent and the cockpit (read by the collection and quotes queues)."""
from datetime import date

PAUSE_DAYS = 7

PAUSED_INVOICES: dict[str, date] = {}    # payment announced: reminders paused for 7 days from this date
DISPUTED_INVOICES: set[str] = set()      # disputed invoice: reminders frozen
PRIORITY_QUOTES: dict[str, date] = {}    # quote moved to the top of the queue, with the customer's deadline


def pause_invoice(number: str, today: date) -> date:
    """Pauses reminders; returns the date they resume."""
    PAUSED_INVOICES[number] = today
    return date.fromordinal(today.toordinal() + PAUSE_DAYS)


def dispute_invoice(number: str) -> None:
    DISPUTED_INVOICES.add(number)


def prioritize_quote(quote_id: str, deadline: date) -> None:
    PRIORITY_QUOTES[quote_id] = deadline


def is_reminder_blocked(number: str, today: date) -> bool:
    if number in DISPUTED_INVOICES:
        return True
    paused = PAUSED_INVOICES.get(number)
    return paused is not None and 0 <= (today - paused).days < PAUSE_DAYS
