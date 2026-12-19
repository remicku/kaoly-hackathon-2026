"""Outils de l'agent client. Chaque outil est une fonction async ordinaire (testable directement)
qui renvoie du JSON ; le moteur de règles calcule tout, le modèle ne fait que lire."""
import contextvars
import itertools
import json
from datetime import date, datetime

from anthropic import beta_async_tool

from backend import config
from backend.engine.data import get_data
from backend.engine.identity import client_city, find_by_phone, get_client, primary_account, search_clients
from backend.engine.service import (
    account_status,
    coverage,
    create_request,
    equipments,
    intervention_status,
    leak_check_status,
)

TICKETS: dict[str, dict] = {}
_TICKET_SEQ = itertools.count(1)

# Trace des appels d'outils de la requête en cours : [(nom, sortie_json)].
TRACE: contextvars.ContextVar[list[tuple[str, str]] | None] = contextvars.ContextVar("agent_trace", default=None)


def _today() -> date:
    return config.TODAY


def _json(obj) -> str:
    def default(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, "model_dump"):
            return o.model_dump(mode="json")
        raise TypeError(type(o).__name__)

    return json.dumps(obj, ensure_ascii=False, default=default)


def _out(name: str, obj) -> str:
    s = _json(obj)
    trace = TRACE.get()
    if trace is not None:
        trace.append((name, s))
    return s


def _unknown_client(name: str, client_id: str) -> str:
    return _out(name, {"erreur": f"client {client_id!r} inconnu : appelez d'abord identifier_client"})


def _summary(d, ref) -> dict:
    return {"id": ref.id, "nom": ref.nom, "site": ref.site, "ville": client_city(d, ref.id),
            "enseigne": ref.enseigne, "autres_comptes": ref.autres_comptes}


async def identifier_client(telephone: str = "", recherche: str = "") -> str:
    """Identifie le client qui appelle, à partir de son numéro de téléphone et/ou d'une recherche
    (nom de l'établissement, enseigne, ville, code postal ou SIRET). À appeler avant tout autre outil.
    Si `question` est rempli (aucun ou plusieurs clients possibles), posez cette question au client
    au lieu de choisir vous-même.

    Args:
        telephone: Numéro de l'appelant, dans n'importe quel format (06 12 34 56 78, +33 6...).
        recherche: Nom, enseigne, ville, code postal ou SIRET donné par le client.
    """
    d = get_data()
    found = find_by_phone(d, telephone) if telephone.strip() else []
    if not found and recherche.strip():
        found = search_clients(d, recherche, limit=5)
    clients, seen = [], set()
    for ref in found:
        main = primary_account(d, ref.id) or ref
        if main.id not in seen:
            seen.add(main.id)
            clients.append(_summary(d, main))
    if len(clients) == 1:
        question = None
    elif not clients:
        question = ("Je ne retrouve pas votre compte. Pouvez-vous me donner le nom de votre établissement "
                    "et sa ville ?")
    else:
        noms = " ; ".join(f"{c['nom']} ({c['ville'] or c['site']})" for c in clients)
        question = f"Plusieurs établissements correspondent : {noms}. Lequel est concerné ?"
    return _out("identifier_client", {"trouve": len(clients) == 1, "clients": clients, "question": question})


async def statut_intervention(client_id: str) -> str:
    """Interventions prévues pour ce client à partir d'aujourd'hui : date, créneau, statut, technicien,
    pièce attendue. Répond à « il arrive quand, le technicien ? ». Si la liste est vide, dites qu'aucune
    intervention n'est prévue et proposez d'en créer une ; n'inventez jamais de créneau.

    Args:
        client_id: Identifiant du client renvoyé par identifier_client.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("statut_intervention", client_id)
    items = intervention_status(d, client_id, _today())
    msg = (f"{len(items)} intervention(s) prévue(s)" if items
           else "aucune intervention prévue pour ce client ; proposer de créer une demande")
    return _out("statut_intervention", {"date_du_jour": _today(), "interventions": items, "message": msg})


async def couverture_contrat(client_id: str, equipement_id: str = "") -> str:
    """Contrat qui couvre un équipement (formule, délai garanti, ce qui est inclus). Le contrat ne couvre
    que les équipements qui lui sont rattachés dans le parc : précisez l'équipement dès que possible.

    Args:
        client_id: Identifiant du client.
        equipement_id: Identifiant de l'équipement (EQ-...), vide si inconnu.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("couverture_contrat", client_id)
    return _out("couverture_contrat", coverage(d, client_id, equipement_id or None, _today()))


async def lister_equipements(client_id: str) -> str:
    """Équipements du client (parc) : identifiant, type, marque, modèle, contrat rattaché.

    Args:
        client_id: Identifiant du client.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("lister_equipements", client_id)
    return _out("lister_equipements", {"equipements": equipments(d, client_id)})


async def etat_compte(client_id: str) -> str:
    """Factures non réglées (montant TTC, échéance, jours de retard, relances) et devis du client.

    Args:
        client_id: Identifiant du client.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("etat_compte", client_id)
    return _out("etat_compte", account_status(d, client_id, _today()))


async def creer_demande(client_id: str, equipement_id: str, symptome: str, urgent: bool) -> str:
    """Crée une demande d'intervention (nouvelle panne) : priorité, échéance garantie par le contrat
    et prix annoncé au client.

    Args:
        client_id: Identifiant du client.
        equipement_id: Équipement en panne (EQ-...), vide si le client ne sait pas.
        symptome: Description de la panne avec les mots du client.
        urgent: Vrai si la panne bloque l'activité (plus de froid, risque pour la marchandise).
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("creer_demande", client_id)
    return _out("creer_demande", create_request(d, client_id, equipement_id, symptome, urgent, _today()))


async def statut_controle_fluides(client_id: str) -> str:
    """Contrôles d'étanchéité réglementaires des équipements du client (tonnes équivalent CO2,
    périodicité, dernier contrôle, statut, prix du contrôle hors contrat). Pour les demandes
    d'attestation de contrôle des fluides.

    Args:
        client_id: Identifiant du client.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("statut_controle_fluides", client_id)
    return _out("statut_controle_fluides", {"equipements": leak_check_status(d, client_id, _today())})


async def ouvrir_ticket(service: str, resume: str, sources: str) -> str:
    """Transmet la demande à un conseiller humain (escalade) avec un résumé déjà rédigé. À utiliser pour
    une panne urgente P1, une contestation, une demande d'échéancier ou de geste commercial, un client
    mécontent, ou quand vous ne pouvez pas répondre avec les outils.

    Args:
        service: Service destinataire : "sav", "comptabilite", "recouvrement", "commercial" ou "contrats".
        resume: Résumé de la demande et de ce qui a déjà été vérifié.
        sources: Identifiants utiles séparés par des virgules (client, facture, contrat, équipement).
    """
    ticket = f"TCK-{next(_TICKET_SEQ):04d}"
    TICKETS[ticket] = {"ticket": ticket, "service": service, "resume": resume, "sources": sources,
                       "cree_le": datetime.now().isoformat(timespec="seconds")}
    return _out("ouvrir_ticket", {"ticket": ticket, "service": service,
                                  "message": f"demande transmise au service {service}"})


TOOL_FUNCS = [identifier_client, statut_intervention, couverture_contrat, lister_equipements, etat_compte,
              creer_demande, statut_controle_fluides, ouvrir_ticket]
TOOLS = [beta_async_tool(f) for f in TOOL_FUNCS]
