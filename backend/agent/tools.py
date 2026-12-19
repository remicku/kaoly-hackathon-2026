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
from backend.engine.followups import PRIORITY_QUOTES, dispute_invoice, pause_invoice, prioritize_quote
from backend.engine.service import (
    account_status,
    coverage,
    create_request,
    equipments,
    find_invoice,
    intervention_status,
    invoice_diagnostic,
    leak_check_status,
)

TICKETS: dict[str, dict] = {}
_TICKET_SEQ = itertools.count(1)

# Canal de la requête en cours (au téléphone, l'agent prépare sans rien envoyer).
CANAL: contextvars.ContextVar[str] = contextvars.ContextVar("agent_canal", default="web")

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


# ---------------------------------------------------------------- devis et factures
def _owns(d, client_id: str, other_id: str) -> bool:
    if client_id == other_id:
        return True
    a, b = primary_account(d, client_id), primary_account(d, other_id)
    return bool(a and b and a.id == b.id)


def _open_ticket_sync(service: str, resume: str, sources: str) -> str:
    ticket = f"TCK-{next(_TICKET_SEQ):04d}"
    TICKETS[ticket] = {"ticket": ticket, "service": service, "resume": resume, "sources": sources,
                       "cree_le": datetime.now().isoformat(timespec="seconds")}
    return ticket


def _not_available(name: str, what: str) -> str:
    return _out(name, {"erreur": f"{what} pas encore disponible : transmettez la demande avec ouvrir_ticket"})


async def chercher_pieces(recherche: str, equipement_id: str = "") -> str:
    """Cherche des pièces dans le catalogue (référence, libellé, prix de vente HT), pour préparer un devis
    de réparation. Si l'équipement est connu, les pièces de sa marque passent en premier.

    Args:
        recherche: Pièce cherchée avec les mots du client (ex. « compresseur », « carte de régulation »).
        equipement_id: Équipement concerné (EQ-...), vide si inconnu.
    """
    from backend.engine.identity import _fold

    d = get_data()
    marque = d.eq.get(equipement_id, {}).get("marque", "")
    tokens = [t for t in _fold(recherche).split() if len(t) > 2]
    hits = []
    for ref, row in d.cat.items():
        lib = _fold(row["libelle"])
        score = sum(t in lib for t in tokens)
        if score:
            hits.append((-score, row["marque"] != marque, float(row["prix_vente_ht"]), ref))
    hits.sort()
    pieces = [{"ref": ref, "libelle": d.cat[ref]["libelle"], "marque": d.cat[ref]["marque"],
               "prix_vente_ht": float(d.cat[ref]["prix_vente_ht"])} for *_, ref in hits[:8]]
    return _out("chercher_pieces", {"marque_equipement": marque or None, "pieces": pieces})


async def creer_devis(client_id: str, type: str, equipement_id: str = "", pieces: str = "", heures: float = 1.0,
                      formule: str = "Confort") -> str:
    """Crée un devis chiffré par le moteur de règles. Sous 1 500 € HT il part tout de suite au client ;
    au-dessus, il part en validation à l'ADV (annoncez-le au client). Donnez au client le total renvoyé.

    Args:
        client_id: Identifiant du client.
        type: "reparation", "contrat" (contrat de maintenance) ou "remplacement" (nouvel équipement).
        equipement_id: Équipement concerné (EQ-...), vide pour un contrat.
        pieces: Références catalogue séparées par des virgules (trouvées avec chercher_pieces), réparation seulement.
        heures: Main d'œuvre estimée en heures (réparation).
        formule: Pour un contrat : "Essentiel", "Confort" ou "Premium".
    """
    d = get_data()
    ref = get_client(d, client_id)
    if not ref:
        return _unknown_client("creer_devis", client_id)
    if type not in ("reparation", "contrat", "remplacement"):
        return _out("creer_devis", {"erreur": "type attendu : reparation, contrat ou remplacement"})
    try:
        from backend.engine.quotes import price_quote, save_quote
        from backend.outbox import send
    except ImportError:
        return _not_available("creer_devis", "le chiffrage des devis")
    refs = [p.strip().upper() for p in pieces.split(",") if p.strip()]
    unknown = [p for p in refs if p not in d.cat]
    if unknown:
        return _out("creer_devis", {"erreur": f"références inconnues : {', '.join(unknown)} (utilisez chercher_pieces)"})
    try:
        q = price_quote(d, client_id, type, _today(), equipement_id, refs, heures, formule)
    except ValueError as e:  # formule inconnue, remplacement sans devis comparable… : le modèle doit le dire
        return _out("creer_devis", {"erreur": str(e)})
    envoi = None
    if CANAL.get() == "telephone":  # appel pris en débordement : le conseiller envoie après son rappel
        q.statut = "a_valider"
        save_quote(q)
        return _out("creer_devis", {"devis": q, "lien": f"/devis/{q.id}", "envoi": None,
                                    "message": "devis préparé pour le conseiller, qui l'enverra après son rappel"})
    if q.total_ht <= config.QUOTE_AUTO_SEND_MAX_HT:
        lien = f"{config.PUBLIC_URL}/devis/{q.id}"
        corps = (f"Bonjour,\n\nVoici votre devis {q.id} : {q.total_ht:.2f} € HT, {q.total_ttc:.2f} € TTC.\n"
                 f"Consultez-le et acceptez-le en un clic : {lien}\n\nLe service client Brévane")
        msg = await send("email", ref.email or "", f"Votre devis Brévane {q.id}", corps)
        envoi = {"canal": msg.canal, "livre": msg.livre, "destinataire_demo": msg.destinataire_demo, "erreur": msg.erreur}
        # E-mail non parti : jamais « envoyé » ; le devis passe dans la file ADV pour qu'un humain l'envoie.
        q.statut = "envoye" if msg.livre else "a_valider"
    else:
        q.statut = "a_valider"
    save_quote(q)
    if envoi is None:
        message = "devis au-dessus de 1 500 € HT : validation par l'ADV avant envoi"
    elif envoi["livre"]:
        message = "devis envoyé au client par e-mail"
    else:
        message = "l'e-mail au client n'a pas pu partir : devis transmis à l'ADV, qui l'enverra"
    return _out("creer_devis", {"devis": q, "lien": f"/devis/{q.id}", "envoi": envoi, "message": message})


async def statut_devis(client_id: str, devis_id: str = "") -> str:
    """Où en sont les devis du client (statut, date de demande, date d'envoi, montant HT).
    Statuts : a_envoyer (pas encore parti), envoye / sans_reponse (parti), accepte, refuse.

    Args:
        client_id: Identifiant du client.
        devis_id: Numéro du devis si le client le cite, sinon vide.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("statut_devis", client_id)
    devis = account_status(d, client_id, _today())["devis"]
    try:
        from backend.engine.quotes import QUOTES

        devis = [{"devis_id": q.id, "objet": q.type, "montant_ht": q.total_ht, "statut": q.statut,
                  "date_demande": q.cree_le.date().isoformat(), "date_envoi": None}
                 for q in QUOTES.values() if q.client.id == client_id] + devis
    except ImportError:
        pass
    if devis_id:
        devis = [x for x in devis if x["devis_id"].upper() == devis_id.strip().upper()]
    for x in devis:
        if x["devis_id"] in PRIORITY_QUOTES:
            x["remonte_avant_le"] = PRIORITY_QUOTES[x["devis_id"]]
    return _out("statut_devis", {"devis": devis[:10]})


async def relancer_devis_interne(devis_id: str, date_limite: str) -> str:
    """Fait remonter un devis pas encore envoyé en tête de la file de l'ADV, avec la date limite du client.

    Args:
        devis_id: Numéro du devis.
        date_limite: Date limite donnée par le client, au format AAAA-MM-JJ (calculée depuis la date du jour).
    """
    d = get_data()
    wanted = devis_id.strip().upper()
    try:
        limite = date.fromisoformat(date_limite.strip())
    except ValueError:
        return _out("relancer_devis_interne", {"erreur": "date_limite attendue au format AAAA-MM-JJ"})
    try:
        from backend.engine.quotes import QUOTES
    except ImportError:
        QUOTES = {}
    # Devis chiffré par l'agent (DQ-…), que statut_devis liste aussi : en file ADV tant qu'il est à valider.
    agent_quote = next((q for q in QUOTES.values() if q.id.upper() == wanted), None)
    if agent_quote is not None and agent_quote.statut != "a_valider":
        return _out("relancer_devis_interne", {"devis_id": agent_quote.id, "statut": agent_quote.statut,
                                               "message": "devis déjà envoyé au client : rien à relancer"})
    row = next((r for r in d.devis if r["devis_id"].upper() == wanted), None)
    found = agent_quote.id if agent_quote is not None else (row["devis_id"] if row else None)
    if found is None:
        return _out("relancer_devis_interne", {"erreur": f"devis {devis_id} introuvable"})
    prioritize_quote(found, limite)
    return _out("relancer_devis_interne", {"devis_id": found, "date_limite": limite,
                                           "message": "devis remonté en tête de la file ADV"})


async def envoyer_facture(numero: str, client_id: str) -> str:
    """Renvoie un duplicata de facture au client par e-mail.

    Args:
        numero: Numéro de la facture (FA… pour Paris, LY-F… pour Lyon).
        client_id: Identifiant du client qui demande (renvoyé par identifier_client).
    """
    d = get_data()
    inv = find_invoice(d, numero)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("envoyer_facture", {"erreur": f"facture {numero} introuvable pour ce client"})
    try:
        from backend.outbox import send
    except ImportError:
        return _not_available("envoyer_facture", "l'envoi de duplicata")
    ref = get_client(d, inv["client_id"])
    corps = (f"Bonjour,\n\nVoici le duplicata de votre facture {inv['numero']} du {inv['date']} : "
             f"{inv['ht']:.2f} € HT, {inv['ttc']:.2f} € TTC, échéance {inv['echeance']}.\n\nLe service client Brévane")
    msg = await send("email", (ref.email if ref else "") or "", f"Duplicata facture {inv['numero']}", corps)
    return _out("envoyer_facture", {"numero": inv["numero"], "ttc": inv["ttc"], "livre": msg.livre,
                                    "destinataire_demo": msg.destinataire_demo, "erreur": msg.erreur})


async def signaler_paiement(client_id: str, numero: str) -> str:
    """Le client annonce avoir payé une facture : la relance est suspendue 7 jours et le recouvrement prévenu.

    Args:
        client_id: Identifiant du client.
        numero: Numéro de la facture concernée.
    """
    d = get_data()
    inv = find_invoice(d, numero)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("signaler_paiement", {"erreur": f"facture {numero} introuvable pour ce client"})
    if inv["reglee_le"]:
        return _out("signaler_paiement", {"numero": inv["numero"], "message": f"facture déjà réglée le {inv['reglee_le']}"})
    reprise = pause_invoice(inv["numero"], _today())
    ticket = _open_ticket_sync("recouvrement", f"Paiement annoncé par le client pour {inv['numero']} "
                                               f"({inv['ttc']:.2f} € TTC) ; relance suspendue jusqu'au {reprise}.",
                               f"{client_id},{inv['numero']}")
    return _out("signaler_paiement", {"numero": inv["numero"], "ttc": inv["ttc"], "relance_suspendue_jusqu_au": reprise,
                                      "ticket": ticket, "message": "relance suspendue, recouvrement prévenu"})


async def signaler_contestation(client_id: str, numero: str, motif: str) -> str:
    """Le client conteste une facture (ex. « je suis sous contrat ») : vérifie dans le parc si l'équipement
    était couvert et ce que la formule inclut, gèle la relance et transmet un ticket à la comptabilité avec
    le diagnostic. N'émet jamais d'avoir : expliquez au client que la comptabilité vérifie et revient vers lui.

    Args:
        client_id: Identifiant du client.
        numero: Numéro de la facture contestée.
        motif: Motif de la contestation, avec les mots du client.
    """
    d = get_data()
    inv = find_invoice(d, numero)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("signaler_contestation", {"erreur": f"facture {numero} introuvable pour ce client"})
    diag = invoice_diagnostic(d, inv)
    dispute_invoice(inv["numero"])
    ticket = _open_ticket_sync("comptabilite", f"Contestation de {inv['numero']} : « {motif} ». Diagnostic : "
                                               f"{diag['conclusion']} (facturé {diag['montant_facture_ht']} € HT, "
                                               f"attendu {diag['montant_attendu_ht']} € HT).",
                               ",".join(x for x in (client_id, inv["numero"], diag["contrat_id"], diag["equipement_id"],
                                                    diag["intervention"]) if x))
    return _out("signaler_contestation", {"numero": inv["numero"], "diagnostic": diag, "ticket": ticket,
                                          "relance": "gelée pendant la vérification",
                                          "message": "aucun avoir n'est émis par l'agent : la comptabilité vérifie "
                                                     "et revient vers le client"})


TOOL_FUNCS = [identifier_client, statut_intervention, couverture_contrat, lister_equipements, etat_compte,
              creer_demande, statut_controle_fluides, ouvrir_ticket, chercher_pieces, creer_devis, statut_devis,
              relancer_devis_interne, envoyer_facture, signaler_paiement, signaler_contestation]
TOOLS = [beta_async_tool(f) for f in TOOL_FUNCS]
