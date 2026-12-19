// Libellés français de toutes les valeurs techniques. Rien de snake_case ne doit s'afficher :
// passer par label(valeur). Ajouter ici toute nouvelle valeur renvoyée par l'API.
import type { FileAction } from './types'

export const FILE_LABELS: Record<FileAction, string> = {
  factures: 'Factures à émettre',
  recouvrement: 'Recouvrement',
  renouvellements: 'Renouvellements',
  devis: 'Devis à envoyer',
  relances: 'Relances de devis',
}

// Noms des outils de l'agent client, tels qu'ils apparaissent dans AgentReply.outils_appeles.
export const TOOL_LABELS: Record<string, string> = {
  identifier_client: 'Identification du client',
  statut_intervention: "Suivi d'intervention",
  couverture_contrat: 'Vérification du contrat',
  lister_equipements: 'Liste des équipements',
  etat_compte: 'État du compte',
  creer_demande: "Création d'une demande",
  statut_controle_fluides: "Contrôle d'étanchéité",
  ouvrir_ticket: 'Transmission à un conseiller',
  chercher_pieces: 'Recherche dans le catalogue',
  creer_devis: 'Création du devis',
  statut_devis: 'Suivi du devis',
  relancer_devis_interne: 'Relance interne du devis',
  envoyer_facture: 'Envoi de la facture',
  signaler_paiement: 'Paiement signalé',
  signaler_contestation: 'Contestation enregistrée',
  // Pas un outil : réponse retenue par le contrôle des montants (backend/agent/agent.py).
  garde_fou: 'Garde-fou des montants',
}

// Statut d'un devis vu par le client (carte devis de la page client) : « À valider » lui laisserait croire
// que c'est à lui de valider.
export const CLIENT_QUOTE_LABELS: Record<string, string> = {
  a_valider: 'En validation chez Brévane',
  envoye: 'Envoyé par e-mail',
  accepte: 'Accepté',
}

export const LABELS: Record<string, string> = {
  // Statut d'une action du cockpit
  a_faire: 'À faire',
  envoye: 'Envoyé',
  ignore: 'Ignoré',
  // Devis (Quote et devis.csv)
  a_valider: 'À valider',
  accepte: 'Accepté',
  a_envoyer: 'À envoyer',
  sans_reponse: 'Sans réponse',
  refuse: 'Refusé',
  en_attente: 'En attente',
  reparation: 'Réparation',
  remplacement: 'Remplacement',
  contrat: 'Contrat de maintenance',
  // Interventions planifiées
  planifiee: 'Planifiée',
  en_cours: 'En cours',
  en_attente_piece: 'En attente de pièce',
  P1: 'Urgent',
  P2: 'Normal',
  P3: 'Programmé',
  // Types d'intervention (Paris)
  depannage: 'Dépannage',
  revisite: 'Visite de retour',
  preventive: 'Visite préventive',
  controle_etancheite: "Contrôle d'étanchéité",
  installation: 'Installation',
  visite_devis: 'Visite pour devis',
  // Nature de facture
  intervention: 'Intervention',
  acompte: 'Acompte',
  vente_materiel: 'Vente de matériel',
  // Paliers de relance
  courtois: 'Relance courtoise',
  rappel: 'Rappel',
  appel: 'Appel téléphonique',
  mise_en_demeure: 'Mise en demeure',
  // Contrôle d'étanchéité
  a_jour: 'À jour',
  en_retard: 'En retard',
  jamais: 'Jamais contrôlé',
  charge_inconnue: 'Charge de fluide inconnue',
  non_soumis: 'Non soumis',
  // Fiche client : interventions (Paris en minuscules, Lyon en majuscules), contrats
  terminee: 'Terminée',
  client_absent: 'Client absent',
  annulee: 'Annulée',
  TERMINEE: 'Terminée',
  'CLIENT ABSENT': 'Client absent',
  ANNULEE: 'Annulée',
  DEP: 'Dépannage',
  RETOUR: 'Visite de retour',
  'CTRL FLUIDE': "Contrôle d'étanchéité",
  PREV: 'Visite préventive',
  INSTAL: 'Installation',
  VISITE: 'Visite pour devis',
  actif: 'Actif',
  'échu non renouvelé': 'Échu, non renouvelé',
  résilié: 'Résilié',
  tacite: 'Reconduction tacite',
  expresse: 'Reconduction expresse',
  // Canaux
  email: 'E-mail',
  whatsapp: 'WhatsApp',
  web: 'Site web',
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
  en_cours: 'Appel en cours',
  a_rappeler: 'À rappeler',
  traite: 'Traité',
}

export const ORIGINE_LABELS: Record<string, string> = {
  telephone: 'Téléphone',
  navigateur: 'Appel navigateur',
}
