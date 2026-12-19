// Libellés anglais de toutes les valeurs techniques. Rien de snake_case ne doit s'afficher :
// passer par label(valeur). Ajouter ici toute nouvelle valeur renvoyée par l'API.
import type { FileAction } from './types'

export const FILE_LABELS: Record<FileAction, string> = {
  factures: 'Invoices to issue',
  recouvrement: 'Collections',
  renouvellements: 'Renewals',
  devis: 'Quotes to send',
  relances: 'Quote follow-ups',
}

// Noms des outils de l'agent client, tels qu'ils apparaissent dans AgentReply.outils_appeles.
export const TOOL_LABELS: Record<string, string> = {
  identifier_client: 'Customer identification',
  statut_intervention: 'Visit tracking',
  couverture_contrat: 'Contract check',
  lister_equipements: 'Equipment list',
  etat_compte: 'Account status',
  creer_demande: 'New service request',
  statut_controle_fluides: 'Leak check',
  ouvrir_ticket: 'Passed to an advisor',
  chercher_pieces: 'Catalogue search',
  creer_devis: 'Quote created',
  statut_devis: 'Quote tracking',
  relancer_devis_interne: 'Internal quote reminder',
  envoyer_facture: 'Invoice sent',
  signaler_paiement: 'Payment reported',
  signaler_contestation: 'Dispute recorded',
  // Pas un outil : réponse retenue par le contrôle des montants (backend/agent/agent.py).
  garde_fou: 'Amount guard',
}

// Statut d'un devis vu par le client (carte devis de la page client) : « À valider » lui laisserait croire
// que c'est à lui de valider.
export const CLIENT_QUOTE_LABELS: Record<string, string> = {
  a_valider: 'Being approved by Brévane',
  envoye: 'Sent by e-mail',
  accepte: 'Accepted',
}

export const LABELS: Record<string, string> = {
  // Statut d'une action du cockpit
  a_faire: 'To do',
  envoye: 'Sent',
  ignore: 'Ignored',
  // Devis (Quote et devis.csv)
  a_valider: 'To approve',
  accepte: 'Accepted',
  a_envoyer: 'To send',
  sans_reponse: 'No reply',
  refuse: 'Declined',
  en_attente: 'Pending',
  reparation: 'Repair',
  remplacement: 'Replacement',
  contrat: 'Maintenance contract',
  // Interventions planifiées
  planifiee: 'Scheduled',
  en_cours: 'In progress',
  en_attente_piece: 'Waiting for a part',
  P1: 'Urgent',
  P2: 'Normal',
  P3: 'Planned',
  // Types d'intervention (Paris)
  depannage: 'Breakdown repair',
  revisite: 'Return visit',
  preventive: 'Preventive visit',
  controle_etancheite: 'Leak check',
  installation: 'Installation',
  visite_devis: 'Quote visit',
  // Nature de facture
  intervention: 'Service visit',
  acompte: 'Deposit',
  vente_materiel: 'Equipment sale',
  // Paliers de relance
  courtois: 'Friendly reminder',
  rappel: 'Reminder',
  appel: 'Phone call',
  mise_en_demeure: 'Formal notice',
  // Contrôle d'étanchéité
  a_jour: 'Up to date',
  en_retard: 'Overdue',
  jamais: 'Never checked',
  charge_inconnue: 'Refrigerant charge unknown',
  non_soumis: 'Not required',
  // Customer file: visits (Paris lower case, Lyon upper case), contracts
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
  // Canaux
  email: 'E-mail',
  whatsapp: 'WhatsApp',
  web: 'Website',
  ...FILE_LABELS,
  ...TOOL_LABELS,
}

/** Libellé français d'une valeur technique ; à défaut, la valeur rendue lisible (jamais de snake_case). */
export function label(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  const known = LABELS[value]
  if (known) return known
  const text = value.replace(/_/g, ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// File des rappels (appels pris par l'IA).
export const RAPPEL_LABELS: Record<string, string> = {
  en_cours: 'Call in progress',
  a_rappeler: 'To call back',
  traite: 'Handled',
}

export const ORIGINE_LABELS: Record<string, string> = {
  telephone: 'Phone',
  navigateur: 'Browser call',
}
