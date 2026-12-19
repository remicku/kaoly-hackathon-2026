// English labels for every technical value. Nothing in snake_case may be displayed: go through label(value).
// Add here any new value the API returns. Keys in French are values of the Brévane dataset (CSV files).
import type { QueueName } from './types'

export const QUEUE_LABELS: Record<QueueName, string> = {
  invoices: 'Invoices to issue',
  collection: 'Collections',
  renewals: 'Renewals',
  quotes: 'Quotes to send',
  followups: 'Quote follow-ups',
}

// The customer agent's tools, as they appear in AgentReply.tools_called.
export const TOOL_LABELS: Record<string, string> = {
  identify_customer: 'Customer identification',
  get_visit_status: 'Visit tracking',
  get_contract_coverage: 'Contract check',
  list_equipment: 'Equipment list',
  get_account_status: 'Account status',
  create_service_request: 'New service request',
  get_leak_check_status: 'Leak check',
  open_ticket: 'Passed to an advisor',
  search_parts: 'Catalogue search',
  create_quote: 'Quote created',
  get_quote_status: 'Quote tracking',
  expedite_quote: 'Internal quote reminder',
  send_invoice_copy: 'Invoice sent',
  report_payment: 'Payment reported',
  report_dispute: 'Dispute recorded',
  // Not a tool: an answer held back by the amount check (backend/agent/agent.py).
  amount_guard: 'Amount guard',
}

// Status of a quote as the customer sees it (quote card of the customer page): "To approve" would make them
// think it is up to them to approve it.
export const CLIENT_QUOTE_LABELS: Record<string, string> = {
  pending_approval: 'Being approved by Brévane',
  sent: 'Sent by e-mail',
  accepted: 'Accepted',
}

export const LABELS: Record<string, string> = {
  // Status of a cockpit action
  todo: 'To do',
  sent: 'Sent',
  ignored: 'Ignored',
  // Quotes prepared by the AI
  pending_approval: 'To approve',
  accepted: 'Accepted',
  repair: 'Repair',
  replacement: 'Replacement',
  contract: 'Maintenance contract',
  // Quotes of the dataset (commerce/devis.csv)
  a_envoyer: 'To send',
  envoye: 'Sent',
  accepte: 'Accepted',
  sans_reponse: 'No reply',
  refuse: 'Declined',
  en_attente: 'Pending',
  // Planned visits of the dataset
  planifiee: 'Scheduled',
  en_cours: 'In progress',
  en_attente_piece: 'Waiting for a part',
  P1: 'Urgent',
  P2: 'Normal',
  P3: 'Planned',
  // Visit types of the dataset (Paris)
  depannage: 'Breakdown repair',
  revisite: 'Return visit',
  preventive: 'Preventive visit',
  controle_etancheite: 'Leak check',
  installation: 'Installation',
  visite_devis: 'Quote visit',
  // Invoice nature of the dataset
  intervention: 'Service visit',
  acompte: 'Deposit',
  vente_materiel: 'Equipment sale',
  // Reminder stages
  courteous: 'Friendly reminder',
  reminder: 'Reminder',
  call: 'Phone call',
  formal_notice: 'Formal notice',
  // Leak checks
  up_to_date: 'Up to date',
  overdue: 'Overdue',
  never: 'Never checked',
  charge_unknown: 'Refrigerant charge unknown',
  not_required: 'Not required',
  // Customer file: visits of the dataset (Paris lower case, Lyon upper case), contracts
  terminee: 'Completed',
  client_absent: 'Customer absent',
  annulee: 'Cancelled',
  TERMINEE: 'Completed',
  'CLIENT ABSENT': 'Customer absent',
  ANNULEE: 'Cancelled',
  DEP: 'Breakdown call',
  RETOUR: 'Return visit',
  'CTRL FLUIDE': 'Leak check',
  PREV: 'Preventive visit',
  INSTAL: 'Installation',
  VISITE: 'Quote visit',
  actif: 'Active',
  'échu non renouvelé': 'Expired, not renewed',
  résilié: 'Terminated',
  tacite: 'Automatic renewal',
  expresse: 'Renewal on request',
  // Channels
  email: 'E-mail',
  whatsapp: 'WhatsApp',
  web: 'Website',
  ...QUEUE_LABELS,
  ...TOOL_LABELS,
}

/** English label of a technical value; otherwise the value made readable (never snake_case). */
export function label(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  const known = LABELS[value]
  if (known) return known
  const text = value.replace(/_/g, ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// Call-back queue (calls taken by the AI).
export const CALLBACK_LABELS: Record<string, string> = {
  in_progress: 'Call in progress',
  to_call_back: 'To call back',
  done: 'Handled',
}

export const ORIGIN_LABELS: Record<string, string> = {
  phone: 'Phone',
  browser: 'Browser call',
}
