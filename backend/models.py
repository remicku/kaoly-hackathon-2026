"""Shared pydantic models (contract between backend, agent, cockpit and frontend/src/types.ts)."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class ClientRef(BaseModel):
    id: str
    site: Literal["Paris", "Lyon"]
    nom: str
    enseigne: str | None = None
    telephone: str | None = None
    email: str | None = None
    siret: str | None = None
    autres_comptes: list[str] = []


class Coverage(BaseModel):
    equipement_id: str | None
    contrat_id: str | None
    formule: Literal["Essentiel", "Confort", "Premium"] | None
    delai_garanti_h: int | None
    inclus: list[str]


class QuoteLine(BaseModel):
    libelle: str
    quantite: float
    prix_unitaire_ht: float
    total_ht: float
    source: str


class Quote(BaseModel):
    id: str
    client: ClientRef
    type: Literal["reparation", "contrat", "remplacement"]
    lignes: list[QuoteLine]
    total_ht: float
    tva: float
    total_ttc: float
    estimation: bool
    note: str
    statut: Literal["a_valider", "envoye", "accepte"]
    cree_le: datetime


class Action(BaseModel):
    id: str
    file: Literal["factures", "recouvrement", "renouvellements", "devis", "relances"]
    client: ClientRef
    titre: str
    montant_eur: float
    echeance: date | None
    sources: dict[str, str]
    raison: str
    statut: Literal["a_faire", "envoye", "ignore"] = "a_faire"
    message: str | None = None
    auto: bool = False  # part seule (boucle automatique), sans validation humaine


class OutboxMessage(BaseModel):
    id: str
    canal: Literal["email", "whatsapp"]
    destinataire_prevu: str
    destinataire_demo: str
    objet: str
    corps: str
    action_id: str | None
    envoye_le: datetime
    livre: bool
    erreur: str | None = None
    auto: bool = False  # envoyé sans humain (relance de paiement automatique)


class AgentRequest(BaseModel):
    session_id: str
    message: str
    client_id: str | None = None
    canal: Literal["web", "whatsapp", "email", "telephone"] = "web"
    telephone: str | None = None  # numéro de l'appelant quand il est connu (WhatsApp, téléphone)


class AgentReply(BaseModel):
    session_id: str
    reponse: str
    outils_appeles: list[str]
    escalade: bool
    ticket: str | None = None
    devis: Quote | None = None
    client_id: str | None = None  # client identifié pendant l'échange (ou celui de la requête)


class Replique(BaseModel):
    auteur: Literal["client", "ia"]
    texte: str


class Rappel(BaseModel):
    """Appel pris par l'IA quand la ligne est pleine, à rappeler par un conseiller."""
    id: str
    call_sid: str
    debut: datetime
    duree_s: int | None = None
    origine: Literal["telephone", "navigateur"]
    numero: str | None = None  # le numéro qui a appelé, jamais celui du jeu de données
    client: ClientRef | None = None
    motif: str | None = None
    recap: str | None = None
    transcription: list[Replique] = []
    devis: Quote | None = None
    ticket: str | None = None
    statut: Literal["en_cours", "a_rappeler", "traite"] = "en_cours"
