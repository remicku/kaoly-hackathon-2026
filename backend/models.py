"""Shared pydantic models (contract between backend, agent, cockpit and frontend/src/types.ts)."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class ClientRef(BaseModel):
    id: str
    site: Literal["Paris", "Lyon"]
    name: str
    chain: str | None = None
    phone: str | None = None
    email: str | None = None
    siret: str | None = None
    other_accounts: list[str] = []


class Coverage(BaseModel):
    equipment_id: str | None
    contract_id: str | None
    plan: Literal["Essentiel", "Confort", "Premium"] | None
    guaranteed_response_h: int | None
    included: list[str]


class QuoteLine(BaseModel):
    label: str
    quantity: float
    unit_price_excl_vat: float
    total_excl_vat: float
    source: str


class Quote(BaseModel):
    id: str
    client: ClientRef
    type: Literal["repair", "contract", "replacement"]
    lines: list[QuoteLine]
    total_excl_vat: float
    vat: float
    total_incl_vat: float
    estimation: bool
    note: str
    status: Literal["pending_approval", "sent", "accepted"]
    created_at: datetime


class Action(BaseModel):
    id: str
    queue: Literal["invoices", "collection", "renewals", "quotes", "followups"]
    client: ClientRef
    title: str
    amount_eur: float
    due_date: date | None
    sources: dict[str, str]
    reason: str
    status: Literal["todo", "sent", "ignored"] = "todo"
    message: str | None = None
    auto: bool = False  # goes out on its own (automatic loop), without human approval


class OutboxMessage(BaseModel):
    id: str
    channel: Literal["email", "whatsapp"]
    intended_recipient: str
    demo_recipient: str
    subject: str
    body: str
    action_id: str | None
    sent_at: datetime
    delivered: bool
    error: str | None = None
    auto: bool = False  # sent without a human (automatic message)


class AgentRequest(BaseModel):
    session_id: str
    message: str
    client_id: str | None = None
    channel: Literal["web", "whatsapp", "email", "phone"] = "web"
    phone: str | None = None  # caller's number when known (WhatsApp, phone)


class AgentReply(BaseModel):
    session_id: str
    answer: str
    tools_called: list[str]
    escalated: bool
    ticket: str | None = None
    quote: Quote | None = None
    client_id: str | None = None  # customer identified during the exchange (or the one in the request)


class Utterance(BaseModel):
    speaker: Literal["client", "ai"]
    text: str


class Callback(BaseModel):
    """Call taken by the AI when the line is full, for an advisor to call back."""
    id: str
    call_sid: str
    started_at: datetime
    duration_s: int | None = None
    origin: Literal["phone", "browser"]
    number: str | None = None  # the number that called, never one from the dataset
    client: ClientRef | None = None
    reason: str | None = None
    recap: str | None = None
    transcription: list[Utterance] = []
    quote: Quote | None = None
    ticket: str | None = None
    status: Literal["in_progress", "to_call_back", "done"] = "in_progress"
