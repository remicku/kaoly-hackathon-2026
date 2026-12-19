// Traduction TypeScript de backend/models.py (contrat commun). Dates ISO en chaînes.
// On n'y touche qu'en AJOUTANT des champs, et on prévient l'autre personne.

export type Site = 'Paris' | 'Lyon'
export type Formule = 'Essentiel' | 'Confort' | 'Premium'
export type FileAction = 'factures' | 'recouvrement' | 'renouvellements' | 'devis' | 'relances'
export type StatutAction = 'a_faire' | 'envoye' | 'ignore'
export type StatutQuote = 'a_valider' | 'envoye' | 'accepte'
export type TypeQuote = 'reparation' | 'contrat' | 'remplacement'
export type Canal = 'email' | 'whatsapp'
export type CanalAgent = 'web' | 'whatsapp' | 'email'

export interface ClientRef {
  id: string
  site: Site
  nom: string
  enseigne: string | null
  telephone: string | null
  email: string | null
  siret: string | null
  autres_comptes: string[]
}

export interface Coverage {
  equipement_id: string | null
  contrat_id: string | null
  formule: Formule | null
  delai_garanti_h: number | null
  inclus: string[]
}

export interface QuoteLine {
  libelle: string
  quantite: number
  prix_unitaire_ht: number
  total_ht: number
  source: string
}

export interface Quote {
  id: string
  client: ClientRef
  type: TypeQuote
  lignes: QuoteLine[]
  total_ht: number
  tva: number
  total_ttc: number
  estimation: boolean
  note: string
  statut: StatutQuote
  cree_le: string
}

export interface Action {
  id: string
  file: FileAction
  client: ClientRef
  titre: string
  montant_eur: number
  echeance: string | null
  sources: Record<string, string>
  raison: string
  statut: StatutAction
  message: string | null
  auto?: boolean
}

export interface OutboxMessage {
  id: string
  canal: Canal
  destinataire_prevu: string
  destinataire_demo: string
  objet: string
  corps: string
  action_id: string | null
  envoye_le: string
  livre: boolean
  erreur: string | null
  auto?: boolean
}

export interface RelancesAuto {
  actif: boolean
  lot: number
  intervalle_min: number
  envoyees: number
  en_attente: number
  dernier_lot: string | null
  prochain_lot: string | null
  derniere_erreur: string | null
  files: Record<string, RelancesAutoFile>
}

export interface RelancesAutoFile {
  envoyees: number
  en_attente: number
  planifiees: number
  prochaine_date: string | null
}

export interface AgentRequest {
  session_id: string
  message: string
  client_id?: string | null
  canal?: CanalAgent
  telephone?: string | null
}

export interface AgentReply {
  session_id: string
  reponse: string
  outils_appeles: string[]
  escalade: boolean
  ticket: string | null
  devis: Quote | null
}

export interface Health {
  ok: boolean
  today: string
}

// Cockpit (B5)
export interface QueueSummary {
  file: FileAction
  nb: number
  montant_eur: number
  validation: number
  auto?: number
  automatique?: boolean
  total?: number
}

export interface ActionRules {
  palier: string | null
  jours_retard: number | null
  validation_requise: string | null
  destinataire_prevu: string | null
  automatique?: boolean
  auto?: { envoi_le: string; pret: boolean; prochain_lot: string | null; objet: string; corps: string } | null
  modele?: string | null
}

export interface Replique {
  auteur: 'client' | 'ia'
  texte: string
}

// Appel pris par l'IA quand la ligne est pleine (backend/models.py, Rappel).
export interface Rappel {
  id: string
  call_sid: string
  debut: string
  duree_s: number | null
  origine: 'telephone' | 'navigateur'
  numero: string | null
  client: ClientRef | null
  motif: string | null
  recap: string | null
  transcription: Replique[]
  devis: Quote | null
  ticket: string | null
  statut: 'en_cours' | 'a_rappeler' | 'traite'
}

// Fiche client (GET /api/clients/search, GET /api/clients/{id})
export interface ClientResume extends ClientRef {
  ville: string | null
}

export interface ClientSheet {
  client: ClientResume
  contrats: {
    contrat_id: string
    formule: Formule
    statut: string
    reconduction: string
    date_debut: string | null
    date_fin: string | null
    prix_annuel_ht: number | null
    nb_equipements: number
  }[]
  equipements: {
    equipement_id: string
    type: string
    marque: string
    modele: string
    mise_en_service: string
    contrat_id: string | null
    localisation: string | null
  }[]
  interventions_a_venir: {
    planif_id: string
    date: string
    creneau: string
    type: string
    statut: string
    piece_libelle: string | null
    technicien_prenom: string | null
  }[]
  interventions_recentes: {
    reference: string
    date: string
    type: string
    statut: string
    resultat: string | null
    compte_rendu: string | null
  }[]
  compte: {
    factures_ouvertes: { numero: string; date: string; echeance: string; ttc: number; jours_retard: number; relances: number }[]
    total_du: number
    devis: { devis_id: string; objet: string; montant_ht: number; statut: string; date_demande: string }[]
  }
  controles_fluides: { equipement_id: string; statut: string; teq_co2: number | null }[]
  actions_en_cours: { id: string; file: FileAction; titre: string; montant_eur: number; echeance: string | null }[]
  rappels: { id: string; debut: string; motif: string | null; statut: string }[]
}
