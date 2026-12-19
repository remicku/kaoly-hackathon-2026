// Libellés français des outils de l'agent (affichés sous chaque réponse).
export const TOOL_LABELS: Record<string, string> = {
  identifier_client: "Identification du client",
  statut_intervention: "Suivi d'intervention",
  couverture_contrat: "Vérification du contrat",
  lister_equipements: "Parc d'équipements",
  etat_compte: "État du compte",
  creer_demande: "Demande d'intervention créée",
  statut_controle_fluides: "Contrôle des fluides",
  ouvrir_ticket: "Transmis à un conseiller",
  chercher_pieces: "Recherche catalogue",
  creer_devis: "Devis chiffré",
  statut_devis: "Suivi de devis",
  relancer_devis_interne: "Devis remonté à l'ADV",
  envoyer_facture: "Duplicata de facture",
  signaler_paiement: "Paiement signalé",
  signaler_contestation: "Contestation transmise",
  garde_fou: "Garde-fou des montants",
};

export const toolLabel = (name: string): string => TOOL_LABELS[name] ?? "Vérification";

export const SITE_LABELS: Record<string, string> = { Paris: "Paris", Lyon: "Lyon" };

export const QUOTE_STATUS: Record<string, string> = {
  a_valider: "en validation à l'ADV",
  envoye: "envoyé",
  accepte: "accepté",
};
