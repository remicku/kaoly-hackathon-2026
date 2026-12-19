// TypeScript version of backend/models.py and of the API responses (shared contract). ISO dates as strings.

export type Site = 'Paris' | 'Lyon'
export type Plan = 'Essentiel' | 'Confort' | 'Premium'
export type QueueName = 'invoices' | 'collection' | 'renewals' | 'quotes' | 'followups'
export type ActionStatus = 'todo' | 'sent' | 'ignored'
export type QuoteStatus = 'pending_approval' | 'sent' | 'accepted'
export type QuoteType = 'repair' | 'contract' | 'replacement'
export type Channel = 'email' | 'whatsapp'
export type AgentChannel = 'web' | 'whatsapp' | 'email'

export interface ClientRef {
  id: string
  site: Site
  name: string
  chain: string | null
  phone: string | null
  email: string | null
  siret: string | null
  other_accounts: string[]
}

export interface Coverage {
  equipment_id: string | null
  contract_id: string | null
  plan: Plan | null
  guaranteed_response_h: number | null
  included: string[]
}

export interface QuoteLine {
  label: string
  quantity: number
  unit_price_excl_vat: number
  total_excl_vat: number
  source: string
}

export interface Quote {
  id: string
  client: ClientRef
  type: QuoteType
  lines: QuoteLine[]
  total_excl_vat: number
  vat: number
  total_incl_vat: number
  estimation: boolean
  note: string
  status: QuoteStatus
  created_at: string
}

export interface Action {
  id: string
  queue: QueueName
  client: ClientRef
  title: string
  amount_eur: number
  due_date: string | null
  sources: Record<string, string>
  reason: string
  status: ActionStatus
  message: string | null
  auto?: boolean
}

export interface OutboxMessage {
  id: string
  channel: Channel
  intended_recipient: string
  demo_recipient: string
  subject: string
  body: string
  action_id: string | null
  sent_at: string
  delivered: boolean
  error: string | null
  auto?: boolean
}

// GET /api/auto-send
export interface AutoSendState {
  enabled: boolean
  batch_size: number
  interval_min: number
  sent: number
  ready: number
  last_batch: string | null
  next_batch: string | null
  last_error: string | null
  queues: Record<string, AutoSendQueue>
}

export interface AutoSendQueue {
  sent: number
  ready: number
  scheduled: number
  next_date: string | null
}

export interface AgentRequest {
  session_id: string
  message: string
  client_id?: string | null
  channel?: AgentChannel
  phone?: string | null
}

export interface AgentReply {
  session_id: string
  answer: string
  tools_called: string[]
  escalated: boolean
  ticket: string | null
  quote: Quote | null
}

export interface Health {
  ok: boolean
  today: string
}

// Cockpit
export interface QueueSummary {
  queue: QueueName
  count: number
  amount_eur: number
  approval: number
  auto?: number
  automatic?: boolean
  total?: number
}

export interface ActionRules {
  step: string | null
  days_late: number | null
  approval_required: string | null
  intended_recipient: string | null
  automatic?: boolean
  auto?: { sends_on: string; ready: boolean; next_batch: string | null; subject: string; body: string } | null
  template?: string | null
}

export interface Utterance {
  speaker: 'client' | 'ai'
  text: string
}

// Call taken by the AI when the line is full (backend/models.py, Callback).
export interface Callback {
  id: string
  call_sid: string
  started_at: string
  duration_s: number | null
  origin: 'phone' | 'browser'
  number: string | null
  client: ClientRef | null
  reason: string | null
  recap: string | null
  transcription: Utterance[]
  quote: Quote | null
  ticket: string | null
  status: 'in_progress' | 'to_call_back' | 'done'
}

// Customer file (GET /api/clients/search, GET /api/clients/{id})
export interface ClientSummary extends ClientRef {
  city: string | null
}

export interface ClientSheet {
  client: ClientSummary
  contracts: {
    contract_id: string
    plan: Plan
    status: string
    renewal: string
    start_date: string | null
    end_date: string | null
    annual_price_excl_vat: number | null
    equipment_count: number
  }[]
  equipment: {
    equipment_id: string
    type: string
    brand: string
    model: string
    in_service_since: string
    contract_id: string | null
    location: string | null
  }[]
  upcoming_visits: {
    visit_id: string
    date: string
    slot: string
    type: string
    status: string
    part_label: string | null
    technician_first_name: string | null
  }[]
  recent_visits: {
    reference: string
    date: string
    type: string
    status: string
    result: string | null
    report: string | null
  }[]
  account: {
    open_invoices: { number: string; date: string; due_date: string; incl_vat: number; days_late: number; reminders: number }[]
    total_due: number
    quotes: { quote_id: string; subject: string; amount_excl_vat: number; status: string; requested_on: string }[]
  }
  leak_checks: { equipment_id: string; status: string; teq_co2: number | null }[]
  open_actions: { id: string; queue: QueueName; title: string; amount_eur: number; due_date: string | null }[]
  callbacks: { id: string; started_at: string; reason: string | null; status: string }[]
}
