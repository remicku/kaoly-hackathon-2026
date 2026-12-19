# Brévane 2.0 — Service client et ADV : plan d'implémentation (2 personnes, Claude Code)

> **Pour les agents :** sous-skill requis : `superpowers:executing-plans` (une personne = une session Claude Code qui exécute ses tâches dans l'ordre) ou `superpowers:subagent-driven-development`. Les étapes utilisent des cases `- [ ]`.

**Objectif :** une app en ligne avec deux piliers sur un même moteur de règles : un **agent client** (chat + voix + WhatsApp) qui répond aux appels de suivi, de devis et de facture, et un **cockpit du matin** qui prépare les factures, relances, renouvellements, devis et recouvrements, à valider en 1 clic.

**Architecture :** les CSV sont chargés une fois au démarrage dans un objet `BrevaneData` en mémoire. Un moteur de règles déterministe (`backend/engine/`) calcule tous les montants, dates et statuts. L'agent (Claude + outils) et le cockpit lisent le moteur ; le LLM ne fait que comprendre et rédiger. Tout envoi passe par une outbox qui redirige vers un destinataire démo. FastAPI sert aussi le build React : un seul conteneur Docker sur Hugging Face Spaces.

**Stack :** Python 3.12 + uv, FastAPI, pydantic v2, pytest, SDK `anthropic` (async) ; Vite + React + TypeScript (pnpm) ; Docker ; Hugging Face Spaces ; Twilio (sandbox WhatsApp).

**Spec :** [research/PLAN_SERVICE_CLIENT.md](../../../research/PLAN_SERVICE_CLIENT.md). Chiffres de référence : [research/KNOWLEDGE_BASE.md](../../../research/KNOWLEDGE_BASE.md). Logique à reprendre : [research/audit_brevane.py](../../../research/audit_brevane.py).

## Contraintes globales

- Toute config vient des variables d'env (`.env` ignoré par git, secrets du Space en prod) : `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (défaut `claude-opus-5-5`), `DEMO_TODAY` (défaut `2026-12-01`), `DEMO_EMAIL`, `DEMO_WHATSAPP`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `SMTP_URL`. Aucune URL, aucun modèle, aucun secret en dur.
- Le frontend appelle toujours des chemins relatifs (`/api/...`). Aucune chaîne `localhost` ou `127.0.0.1` dans le dépôt, hors `README.md` (section dev).
- Aucun chiffre codé en dur dans l'UI : tout vient de l'API, qui calcule depuis `data/`.
- Aucun envoi vers un contact du jeu de données : `outbox.send()` remplace toujours le destinataire par `DEMO_EMAIL` / `DEMO_WHATSAPP`, et l'UI affiche « mode démo : envoyé à … ».
- Interface 100 % en français. Aucun identifiant technique affiché (`a_envoyer`, `en_attente_piece`, `null`) : passer par `frontend/src/labels.ts`.
- Paris et Lyon sont traités partout. Fichiers lyonnais : `;`, `utf-8-sig`, `1 140,00`, dates `jj/mm/aa` ou `jj/mm/aaaa`.
- Le moteur prend toujours `today: date` en paramètre. L'app passe `config.TODAY` ; les tests qui retrouvent les chiffres de la KB passent `date(2026, 11, 30)`.
- Le LLM ne produit jamais un montant : chaque montant affiché ou envoyé vient d'une sortie du moteur.
- Mise en demeure, échéancier, avoir, devis > 1 500 € HT : jamais automatiques. Validation humaine.

## Comment travailler à deux avec Claude Code

| | Personne A : « Données et agent client » | Personne B : « Déploiement et cockpit » |
|---|---|---|
| Possède | `backend/engine/data.py`, `identity.py`, `service.py`, `backend/agent/`, `backend/llm.py`, `frontend/src/agent/` | `Dockerfile`, `backend/app.py`, `backend/outbox.py`, `backend/engine/receivables.py`, `renewals.py`, `billing.py`, `quotes.py`, `backend/api/cockpit.py`, `frontend/src/cockpit/`, `README.md` |
| Crée au départ (puis partagés) | `pyproject.toml`, `backend/config.py`, `backend/models.py`, `tests/conftest.py` (étape 0 de A1, poussés au bout de ≈ 10 min) | `frontend/` (Vite), `frontend/src/types.ts`, `frontend/src/labels.ts` (étape 0 de B1) |

Pas de tâche commune : chacun démarre tout de suite. Les fichiers partagés suivent la section « Contrat commun » ci-dessous, que les deux sessions lisent. Une fois créés, on ne les modifie qu'en **ajoutant** des champs, et on prévient l'autre.

- **Une session Claude Code par personne**, lancée à la racine du dépôt. Premier message : « Lis `docs/superpowers/plans/2026-12-19-brevane-service-client.md` et `research/PLAN_SERVICE_CLIENT.md`, puis exécute la tâche A1 avec le skill executing-plans. » Une tâche à la fois ; relire le diff avant chaque commit.
- **Git** : une branche courte par tâche (`a1-data`, `b2-recouvrement`…), `git pull --rebase origin main` avant de pousser, fusion dans `main` dès que les tests passent. Toutes les 30 à 45 min au plus.
- **Points de synchro** (5 min, à voix haute) : quand A pousse le socle Python (≈ 10 min après le départ : B fait `git pull` avant d'écrire du Python), à la fin de A1 (B passe sur les données réelles), à la fin de B4 (A branche les devis), et à 16h (gel des fonctionnalités).
- **Déploiement** : seul B lance `scripts/deploy_hf.sh`, à chaque fusion importante dans `main`.

| Créneau | A | B |
|---|---|---|
| 1 h 15 | A1 Socle Python + données + identité | B1 Front + Docker + squelette déployé + outbox |
| 1 h 15 | A2 Outils de service client | B2 Recouvrement + renouvellements |
| 1 h 15 | A3 Boucle agent + `/api/agent` | B3 Factures à émettre + B4 Devis client |
| 1 h | A4 Console agent (chat + micro) | B5 Cockpit API + UI |
| 1 h | A5 Appels devis et facture | B6 Relances, impact, entretiens contre données |
| 45 min | A6 WhatsApp (si tout le reste marche) | B7 Mise en production + README + schéma |
| 30 min | Démo, vidéo, `check_submission.py` | idem |

## Points d'attention pour la relecture

Cas que la spec implique mais qu'aucun test « chiffres de la KB » ne couvre. Chacun a son test dans la tâche indiquée.
1. **Appelant inconnu, numéro partagé ou doublon** : environ 690 numéros sont partagés par 2 à 4 clients (siège d'une chaîne, ex. `06 39 98 24 95` = Pausa Café Lyon-5e et Paris-16e). Un numéro inconnu ou partagé doit déboucher sur une question (quel établissement ? nom, ville), jamais sur un client choisi au hasard. Un SIRET en double renvoie le compte principal et liste les autres. → A1, A3.
2. **Client lyonnais** : numéro au format `06 39 98 24 95`, factures EBP en `1 140,00` ; l'agent et le cockpit doivent les traiter comme Paris. → A1, B2.
3. **Client sans intervention planifiée** : « il arrive quand ? » doit répondre « aucune intervention prévue » et proposer d'en créer une, pas inventer un créneau. → A2.
4. **Facture contestée ou paiement annoncé** : la relance correspondante disparaît de la file recouvrement. → A5, B2.
5. **Réponse du LLM avec un montant inventé** : le garde-fou doit la bloquer et renvoyer une escalade. → A3.

---

### Contrat commun (référence, pas une tâche)

A écrit la partie Python à l'étape 0 de A1, B écrit la partie TypeScript à l'étape 0 de B1. Les deux suivent exactement cette section.

- `backend/config.py` : `TODAY: date` (depuis `DEMO_TODAY`, défaut `2026-12-01`), `MODEL: str` (depuis `ANTHROPIC_MODEL`, défaut `claude-opus-5-5`), `DEMO_EMAIL`, `DEMO_WHATSAPP`, `QUOTE_AUTO_SEND_MAX_HT = 1500.0`, `DATA_DIR = Path(__file__).parent.parent / "data"`.
- `backend/models.py` (pydantic v2) :
  - `ClientRef(id: str, site: Literal["Paris","Lyon"], nom: str, enseigne: str | None, telephone: str | None, email: str | None, siret: str | None, autres_comptes: list[str] = [])`
  - `Coverage(equipement_id: str | None, contrat_id: str | None, formule: Literal["Essentiel","Confort","Premium"] | None, delai_garanti_h: int | None, inclus: list[str])`
  - `QuoteLine(libelle: str, quantite: float, prix_unitaire_ht: float, total_ht: float, source: str)`
  - `Quote(id: str, client: ClientRef, type: Literal["reparation","contrat","remplacement"], lignes: list[QuoteLine], total_ht: float, tva: float, total_ttc: float, estimation: bool, note: str, statut: Literal["a_valider","envoye","accepte"], cree_le: datetime)`
  - `Action(id: str, file: Literal["factures","recouvrement","renouvellements","devis","relances"], client: ClientRef, titre: str, montant_eur: float, echeance: date | None, sources: dict[str, str], raison: str, statut: Literal["a_faire","envoye","ignore"] = "a_faire", message: str | None = None)`
  - `OutboxMessage(id: str, canal: Literal["email","whatsapp"], destinataire_prevu: str, destinataire_demo: str, objet: str, corps: str, action_id: str | None, envoye_le: datetime, livre: bool, erreur: str | None = None)`
  - `AgentRequest(session_id: str, message: str, client_id: str | None = None, canal: Literal["web","whatsapp","email"] = "web")`
  - `AgentReply(session_id: str, reponse: str, outils_appeles: list[str], escalade: bool, ticket: str | None = None, devis: Quote | None = None)`
- `frontend/src/types.ts` : les mêmes types en TypeScript, à la main.
- **Routes (contrat)** : `GET /api/health` → `{"ok": true, "today": "2026-12-01"}` · `GET /api/actions?file=…&limit=50` → `Action[]` · `POST /api/actions/{id}/draft` → `Action` · `POST /api/actions/{id}/send` → `OutboxMessage` · `GET /api/impact` → `Impact` (défini en B6) · `GET /api/outbox` → `OutboxMessage[]` · `POST /api/agent` → `AgentReply` · `GET /api/demo/clients` → `ClientRef[]` · `GET /devis/{id}` (page HTML) · `POST /api/quotes/{id}/accept` → `Quote` · `POST /api/whatsapp` (webhook Twilio).

---

## Personne A : données et agent client

### Tâche A1 : socle Python, chargement des données et identité client

**Fichiers :**
- Créer (étape 0) : `pyproject.toml`, `.env.example`, `.gitignore` (ajouter `.env`, `frontend/dist`, `frontend/node_modules`), `backend/__init__.py`, `backend/config.py`, `backend/models.py`, `backend/api/__init__.py`, `tests/__init__.py`, `tests/conftest.py`
- Créer : `backend/engine/__init__.py`, `backend/engine/data.py`, `backend/engine/identity.py`
- Test : `tests/test_data.py`, `tests/test_identity.py`

**Interfaces :**
- Consomme : `config.DATA_DIR`
- Produit :
  - `data.py` : helpers repris de `audit_brevane.py` (`num`, `day`, `minutes`, `labor`, `contract_end`, `add_years`) et `@dataclass BrevaneData` avec les listes brutes `idf, ly, fi, fl, ct, parc, cli, cly, cat, pu, devis, appels, planif, emails`, plus les index `ctd`, `eq`, `fi_by_int`, `fl_by_bon`, `ct_by_client`, `parc_by_client`, `pu_by_int`, `planif_by_client`. `load_data(data_dir: Path = DATA_DIR) -> BrevaneData` ; `get_data() -> BrevaneData` (singleton, `functools.cache`). Fonctions de règles : `valid_contract(d, cid, day) -> dict | None`, `client_contract(d, client, day) -> dict | None`, `parts_value(d, iid) -> float`, `expected_idf(...)`, `expected_ly(...)`, `idf_formule(d, row, day)`, `ly_formule(d, row, day)` : mêmes corps que dans `audit_brevane.py`, avec `d: BrevaneData` en premier paramètre au lieu des globales.
  - `identity.py` : `normalize_phone(raw: str) -> str` (chiffres seuls, `+33` → `0`), `get_client(d, client_id: str) -> ClientRef | None`, `find_by_phone(d, phone: str) -> list[ClientRef]` (téléphones Sellsy et EBP, formats `06 39 98 19 05` et `06.39.98.20.38`, puis historique Aircall `numero_appelant` → `client_ref` ; liste vide si inconnu, plusieurs éléments si numéro partagé), `search_clients(d, query: str, limit: int = 5) -> list[ClientRef]` (nom, enseigne, ville, code postal, SIRET ; insensible aux accents et à la casse), `primary_account(d, client_id) -> ClientRef` (doublons SIRET, SIRET vides exclus ; le compte qui porte un contrat actif est principal, sinon le plus ancien ; `autres_comptes` rempli).

- [ ] **Étape 0 : socle Python, à pousser tout de suite (≈ 10 min)**
  - `uv init --no-workspace` puis `uv add fastapi uvicorn pydantic anthropic httpx python-multipart twilio` et `uv add --dev pytest pytest-asyncio` (`asyncio_mode = "auto"` dans `pyproject.toml`).
  - `backend/config.py` et `backend/models.py` exactement comme dans « Contrat commun ». `tests/conftest.py` : fixture `data` (portée session) qui appelle `load_data()`, importée paresseusement pour que le fichier existe avant `data.py`.
  - Vérifier : `uv run python -c "import backend.models, backend.config; print('ok')"` → `ok`.
  - Commit `chore: python foundation and shared models`, **pousser sur `main` et prévenir B**.

- [ ] **Étape 1 : tests qui échouent**

```python
# tests/test_data.py
def test_loads_both_sites(data):
    assert len(data.idf) == 41277 and len(data.ly) == 12942
    assert len(data.fl) == 9661 and len(data.planif) == 190

def test_lyon_amounts_parsed(data):
    from backend.engine.data import num
    assert num("1 140,00") == 1140.0

# tests/test_identity.py
def test_phone_lyon_formats(data):
    assert [c.id for c in find_by_phone(data, "06.39.98.20.38")] == ["411LY0106"]
    assert [c.id for c in find_by_phone(data, "+33 6 39 98 19 05")] == ["411LY0102"]

def test_phone_paris(data):
    assert [c.id for c in find_by_phone(data, "0639981245")] == ["CLI-10000"]

def test_shared_phone_returns_all(data):
    assert {c.id for c in find_by_phone(data, "06 39 98 24 95")} == {"411LY0100", "CLI-10097"}

def test_unknown_phone_returns_empty(data):
    assert find_by_phone(data, "0700000000") == []

def test_duplicate_siret_lists_other_account(data):
    p = primary_account(data, "CLI-30052")
    assert {p.id, *p.autres_comptes} == {"CLI-11742", "CLI-30052"}

def test_search_by_name(data):
    assert "411LY0100" in [c.id for c in search_clients(data, "pausa cafe lyon")]
```

- [ ] **Étape 2 :** `uv run pytest tests/test_data.py tests/test_identity.py -v` → ÉCHEC (module absent).
- [ ] **Étape 3 :** implémenter `data.py` puis `identity.py`.
- [ ] **Étape 4 :** mêmes tests → SUCCÈS. Chargement complet < 10 s.
- [ ] **Étape 5 :** commit `feat(engine): data loader and client identity`, fusion dans `main`, **prévenir B**.

### Tâche A2 : outils de service client (suivi, contrat, compte)

**Fichiers :**
- Créer : `backend/engine/service.py`
- Test : `tests/test_service.py`

**Interfaces :**
- Consomme : `BrevaneData`, `valid_contract`, `client_contract`, `get_client` (A1)
- Produit :
  - `intervention_status(d, client_id: str, today: date) -> list[dict]` : interventions planifiées du client à partir de `today`, avec `planif_id, date, creneau, type, priorite, statut, piece_attendue, technicien`, triées par date.
  - `coverage(d, client_id: str, equipement_id: str | None, today: date) -> Coverage` : périmètre lu dans `parc.contrat_id` ; `delai_garanti_h` : Premium 4, Confort 24, Essentiel 48 ; `inclus` d'après la grille de `research/KNOWLEDGE_BASE.md` §3.
  - `equipments(d, client_id: str) -> list[dict]` : parc du client (id, type, marque, modèle, mise en service, contrat).
  - `account_status(d, client_id: str, today: date) -> dict` : `{"factures_ouvertes": [{numero, date, echeance, ttc, jours_retard, relances}], "total_du": float, "devis": [{devis_id, objet, montant_ht, statut, date_demande, date_envoi}]}`. Sage et EBP.
  - `leak_check_status(d, client_id: str, today: date) -> list[dict]` : par équipement, `teq_co2 = charge_kg × PRG / 1000` (R404A 3922, R134a 1430, R452A 2140, R449A 1397, R290 3, R744 1), périodicité (12 mois au-delà de 5 t, 6 mois au-delà de 50 t, aucune sinon), `dernier_controle`, `statut` (`a_jour` / `en_retard` / `jamais` / `charge_inconnue` / `non_soumis`), et le prix du contrôle hors contrat (145 € Paris, 135 € Lyon ; 0 € sous contrat).
  - `create_request(d, client_id, equipement_id, symptome: str, urgent: bool, today: date) -> dict` : `{"demande_id", "priorite", "echeance_contractuelle": datetime | None, "prix_annonce": str}` ; prix hors contrat « 79 € de déplacement + 92 €/h » (Paris) ou « 69 € + 86 €/h » (Lyon), sinon « inclus dans votre contrat <formule> » ; stockée en mémoire dans `REQUESTS: dict`.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_planned_visit_paris(data):
    s = intervention_status(data, "CLI-10644", date(2026, 12, 1))
    assert s[0]["planif_id"] == "PLAN-2026-0008" and s[0]["creneau"] == "08:00-10:00"
    assert s[0]["piece_attendue"] == "COMP-KAL-114"

def test_planned_visit_lyon_awaiting_part(data):
    s = intervention_status(data, "411LY0136", date(2026, 12, 1))
    assert any(x["planif_id"] == "PLAN-2026-0080" and x["statut"] == "en_attente_piece" for x in s)

def test_no_planned_visit_returns_empty(data):
    assert intervention_status(data, "CLI-10008", date(2026, 12, 1)) == []

def test_coverage_premium_4h(data):
    c = coverage(data, "CLI-10000", "EQ-100002", date(2026, 12, 1))
    assert c.formule == "Premium" and c.delai_garanti_h == 4

def test_coverage_uses_fleet_not_client(data):
    assert coverage(data, "CLI-10008", "EQ-100040", date(2026, 12, 1)).formule is None

def test_leak_check_teq(data):
    eq = next(x for x in leak_check_status(data, "CLI-10000", date(2026, 12, 1)) if x["equipement_id"] == "EQ-100002")
    assert round(eq["teq_co2"], 1) == round(12.34 * 3922 / 1000, 1)

def test_request_price_without_contract(data):
    r = create_request(data, "CLI-10008", "EQ-100040", "plus de froid", True, date(2026, 12, 1))
    assert "79" in r["prix_annonce"] and "92" in r["prix_annonce"]
```

- [ ] **Étape 2 :** `uv run pytest tests/test_service.py -v` → ÉCHEC.
- [ ] **Étape 3 :** implémenter `service.py`.
- [ ] **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** commit `feat(engine): customer service tools`.

### Tâche A3 : boucle agent, garde-fou des montants et `/api/agent`

**Fichiers :**
- Créer : `backend/llm.py`, `backend/agent/__init__.py`, `backend/agent/tools.py`, `backend/agent/agent.py`, `backend/agent/prompt.md`, `backend/api/agent.py`
- Modifier : `backend/app.py` (une ligne : `app.include_router(agent_router)`)
- Test : `tests/test_agent_guard.py`, `tests/test_agent_tools.py`

**Interfaces :**
- Consomme : A1, A2
- Produit :
  - `llm.py` : `client = AsyncAnthropic()` ; `async def rediger(system: str, contexte: str, max_tokens: int = 2000) -> str` (un appel simple, `output_config={"effort": "low"}`, pour les brouillons de mails du cockpit : **utilisé par B5**).
  - `agent/tools.py` : chaque outil est une fonction `async def` ordinaire (testable directement), avec une docstring en français (description vue par le modèle) et un retour JSON (`str`) ; `TOOLS = [beta_async_tool(f) for f in (...)]` en bas du fichier. Outils : `identifier_client(telephone: str = "", recherche: str = "")` (renvoie `{"trouve": bool, "clients": [...], "question": str | None}` : `question` est remplie quand il y a 0 ou plusieurs candidats), `statut_intervention(client_id: str)`, `couverture_contrat(client_id: str, equipement_id: str = "")`, `lister_equipements(client_id: str)`, `etat_compte(client_id: str)`, `creer_demande(client_id: str, equipement_id: str, symptome: str, urgent: bool)`, `statut_controle_fluides(client_id: str)`, `ouvrir_ticket(service: str, resume: str, sources: str)`. Les outils devis et facture sont ajoutés en A5.
  - `agent/agent.py` : `async def repondre(req: AgentRequest) -> AgentReply`. Historique par `session_id` en mémoire (`SESSIONS: dict[str, list]`). Appel : `client.beta.messages.tool_runner(model=config.MODEL, max_tokens=4000, system=PROMPT, tools=TOOLS, messages=historique, output_config={"effort": "low"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`, puis `await runner.until_done()`. Si `stop_reason == "refusal"` → `escalade=True`, réponse « Je transmets votre demande à un conseiller. »
  - `montants_non_sources(reponse: str, sorties_outils: list[str]) -> list[str]` : extrait les montants en euros de la réponse (`\d[\d  .,]*\s?€`) ; renvoie ceux qui n'apparaissent dans aucune sortie d'outil (comparaison sur la valeur numérique arrondie au centime). Si la liste n'est pas vide → réponse remplacée par une escalade.
  - `prompt.md` : rôle (agent du service client Brévane, vouvoiement, phrases courtes, lisible à l'oral) ; « date du jour : {today} » ; règles : identifier le client avant tout, ne jamais donner un montant qui ne vient pas d'un outil, ne jamais promettre un avoir, un échéancier ou un geste commercial, escalader les pannes P1, les contestations et les clients mécontents.
  - `POST /api/agent` (body `AgentRequest`) → `AgentReply` ; `GET /api/demo/clients` → 6 clients réels choisis par règle (3 Paris, 3 Lyon : un client avec intervention en attente de pièce, un Premium, un avec facture en retard, un avec devis `a_envoyer`).

- [ ] **Étape 1 : tests qui échouent** (sans appel réseau)

```python
def test_guard_blocks_invented_amount():
    assert montants_non_sources("Cela vous coûtera 250 €.", ['{"total_ht": 171.0}']) == ["250 €"]

def test_guard_accepts_sourced_amount():
    assert montants_non_sources("Le total est de 1 176,38 €.", ['{"total_ht": 1176.38}']) == []

async def test_tool_identifier_unknown_asks_question(data):
    out = json.loads(await identifier_client(telephone="0700000000"))
    assert out["trouve"] is False and out["question"]

async def test_tool_identifier_shared_phone_asks_which_site(data):
    out = json.loads(await identifier_client(telephone="06 39 98 24 95"))
    assert len(out["clients"]) == 2 and out["question"]
```

- [ ] **Étape 2 :** `uv run pytest tests/test_agent_guard.py tests/test_agent_tools.py -v` → ÉCHEC.
- [ ] **Étape 3 :** implémenter `llm.py`, `tools.py`, `agent.py`, `prompt.md`, la route.
- [ ] **Étape 4 :** tests → SUCCÈS. Puis test réel (clé dans `.env`) :
  `curl -s -X POST localhost:8000/api/agent -H 'content-type: application/json' -d '{"session_id":"t1","message":"Bonjour, c est la pizzeria Fratelli Paris 15, le technicien arrive quand ?"}'` → la réponse cite le créneau 08:00-10:00 du 1er décembre, et `outils_appeles` contient `identifier_client` et `statut_intervention`.
- [ ] **Étape 5 :** commit `feat(agent): customer agent with tool use and amount guard`.

### Tâche A4 : console agent (chat + micro)

**Fichiers :**
- Créer : `frontend/src/agent/AgentPage.tsx`, `frontend/src/agent/Chat.tsx`, `frontend/src/agent/useVoice.ts`

**Interfaces :**
- Consomme : `POST /api/agent`, `GET /api/demo/clients`, `types.ts`
- Produit : la page « Je suis un client ».
  - Choix du client à simuler parmi `/api/demo/clients` (carte : nom, site, situation en une ligne), ou « appelant inconnu ».
  - Fil de conversation, champ texte, bouton micro : `useVoice()` → `{ecoute: boolean, demarrer(), arreter(), parler(texte)}` avec `webkitSpeechRecognition` (`lang = "fr-FR"`) et `speechSynthesis` (voix fr-FR). Si l'API n'existe pas (Firefox) : le bouton micro est masqué, pas désactivé.
  - Sous chaque réponse, en petit : les outils appelés, en libellés français (`labels.ts`). Bandeau si `escalade`. Carte devis cliquable si `devis` (lien `/devis/{id}`).
  - Onglet « Mails » : 5 vrais fils `sav@` / `sav-lyon@` du jeu de données (`GET /api/demo/emails`, ajouté dans `backend/api/agent.py` : derniers messages clients de type relance, ex. « Toujours personne »), envoyés à l'agent avec `canal="email"` → brouillon de réponse affiché, bouton « Envoyer » via `/api/outbox`.
  - Mobile 390 px : pas de défilement horizontal, cibles ≥ 44 px.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `pnpm --dir frontend build` → aucune erreur TypeScript.
- [ ] **Étape 3 :** en local, dans Chrome : choisir le client lyonnais en attente de pièce, dire au micro « il arrive quand le technicien ? » → réponse lue à voix haute avec le bon créneau ; zéro erreur dans la console.
- [ ] **Étape 4 :** commit `feat(front): agent console with voice`.

### Tâche A5 : appels pour un devis ou une facture

**Fichiers :**
- Modifier : `backend/agent/tools.py`, `backend/agent/prompt.md`
- Créer : `backend/engine/followups.py`
- Test : `tests/test_agent_quotes_invoices.py`

**Interfaces :**
- Consomme : `price_quote`, `save_quote`, `get_quote` (B4) ; `outbox.send` (B1) ; `account_status` (A2)
- Produit :
  - outils : `creer_devis(client_id: str, type: str, equipement_id: str = "", pieces: str = "", heures: float = 1.0)` → appelle `price_quote` puis `save_quote` ; si `total_ht <= QUOTE_AUTO_SEND_MAX_HT`, envoi via `outbox.send` (lien `/devis/{id}`) ; sinon statut `a_valider` (carte dans la file devis du cockpit). `statut_devis(client_id: str, devis_id: str = "")`, `relancer_devis_interne(devis_id: str, date_limite: str)`, `envoyer_facture(numero: str)`, `signaler_paiement(client_id: str, numero: str)`, `signaler_contestation(client_id: str, numero: str, motif: str)` (vérifie avec `coverage` si la ligne est couverte, ouvre un ticket comptable avec le diagnostic, n'émet **jamais** d'avoir).
  - `followups.py` : état partagé en mémoire, lu par B2 et B5 : `PAUSED_INVOICES: dict[str, date]` (paiement annoncé : relance suspendue 7 jours), `DISPUTED_INVOICES: set[str]` (relance gelée), `PRIORITY_QUOTES: dict[str, date]` (devis remonté avec sa date limite). Fonctions `pause_invoice(numero, today)`, `dispute_invoice(numero)`, `prioritize_quote(devis_id, date_limite)`, `is_reminder_blocked(numero, today) -> bool`.
  - `prompt.md` : ajouter les motifs devis et facture de la spec (§ « Appels pour un devis », « Appels pour une facture »).

- [ ] **Étape 1 : tests qui échouent**

```python
def test_paid_announcement_blocks_reminder(data):
    pause_invoice("FA-TEST", date(2026, 12, 1))
    assert is_reminder_blocked("FA-TEST", date(2026, 12, 3))
    assert not is_reminder_blocked("FA-TEST", date(2026, 12, 9))

def test_dispute_blocks_reminder():
    dispute_invoice("LY-F-TEST")
    assert is_reminder_blocked("LY-F-TEST", date(2026, 12, 1))

async def test_quote_status_pending(data):
    out = json.loads(await statut_devis(client_id="CLI-21838"))
    assert any(x["devis_id"] == "DV26-01600" and x["statut"] == "a_envoyer" for x in out["devis"])
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter. **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** test réel : « combien pour changer le compresseur de ma chambre froide ? » en tant que `CLI-10008` → devis avec des lignes issues du catalogue, montant identique à `price_quote` ; puis « je conteste ma facture, je suis sous contrat » en tant que client lyonnais → ticket ouvert, pas d'avoir promis.
- [ ] **Étape 6 :** commit `feat(agent): quote and invoice calls`.

### Tâche A6 : WhatsApp (seulement si A1–A5 et B1–B5 sont en ligne)

**Fichiers :**
- Créer : `backend/agent/whatsapp.py`
- Modifier : `backend/app.py` (inclure le routeur)

**Interfaces :**
- Produit : `POST /api/whatsapp` (form Twilio `From`, `Body`) : vérifie la signature (`twilio.request_validator.RequestValidator` avec `TWILIO_AUTH_TOKEN`) ; `session_id = From` ; client résolu par `DEMO_PHONE_MAP` (variable d'env `numero=client_id,…`, affichée dans l'UI comme table de démo) puis par `find_by_phone` ; appelle `repondre(AgentRequest(canal="whatsapp"))` ; répond en TwiML (`MessagingResponse`).

- [ ] **Étape 1 :** créer le sandbox Twilio, webhook `https://<space>.hf.space/api/whatsapp`.
- [ ] **Étape 2 :** implémenter, déployer (demander à B).
- [ ] **Étape 3 :** depuis le téléphone : « join <code> », puis « toujours personne ?? » → réponse du même agent avec le créneau réel. Requête sans signature valide → 403.
- [ ] **Étape 4 :** commit `feat(agent): WhatsApp channel via Twilio sandbox`.

---

## Personne B : déploiement et cockpit

### Tâche B1 : front, Docker, squelette déployé + outbox

**Fichiers :**
- Créer (étape 0) : `frontend/` (Vite React TS), `frontend/src/types.ts`, `frontend/src/labels.ts`, `Dockerfile`, `.dockerignore`, `scripts/deploy_hf.sh`
- Créer : `frontend/src/App.tsx`, `frontend/src/api.ts` (étape 0), `backend/app.py`, `backend/outbox.py`
- Test : `tests/test_outbox.py`, `tests/test_health.py`

**Interfaces :**
- Produit :
  - `app.py` : `app = FastAPI()`, `GET /api/health`, `GET /api/outbox`, montage de `frontend/dist` en statique avec retour vers `index.html` pour les routes front ; inclusion des routeurs `backend/api/*.py` (une ligne chacun).
  - `outbox.py` : `async def send(canal: Literal["email","whatsapp"], destinataire_prevu: str, objet: str, corps: str, action_id: str | None = None) -> OutboxMessage` : remplace toujours le destinataire par `DEMO_EMAIL` / `DEMO_WHATSAPP` ; e-mail via `SMTP_URL` si défini, WhatsApp via l'API Twilio si configurée ; sinon `livre=False` avec `erreur="canal non configuré"` (jamais de faux succès) ; `OUTBOX: list[OutboxMessage]`.
    - Lire la config **au moment de l'appel** : `from backend import config` puis `config.DEMO_EMAIL` (le test fait `monkeypatch.setattr(config, ...)`, donc pas de `from backend.config import DEMO_EMAIL`). `config.py` n'expose ni `SMTP_URL` ni `TWILIO_*` : les lire dans `os.environ` (le `.env` y est déjà chargé par `config.py`).
    - Si `DEMO_EMAIL` / `DEMO_WHATSAPP` est vide : `livre=False`, `erreur="destinataire démo non configuré"`. Ne jamais retomber sur `destinataire_prevu`.
  - `App.tsx` : accueil avec 2 entrées (« Je suis un client » → `/client`, « Je suis au bureau » → `/bureau`), bandeau « Données au {today} · mode démo ».
  - `api.ts` : `get<T>(path)`, `post<T>(path, body)` sur chemins relatifs.
  - `Dockerfile` : étape 1 `node:20` + pnpm → `frontend/dist` ; étape 2 `python:3.12-slim` + uv, copie `backend/`, `data/`, `frontend/dist`, `CMD uvicorn backend.app:app --host 0.0.0.0 --port 7860`. En-tête YAML du `README` du Space : `sdk: docker`, `app_port: 7860`.
  - `deploy_hf.sh` : `hf upload <org>/<space> . --repo-type=space --exclude "node_modules/*" ".env" ".git/*"`.
    - L'en-tête YAML du Space (`sdk: docker`, `app_port: 7860`) va dans un fichier à part, `scripts/space_README.md`, envoyé comme `README.md` du Space (`hf upload <org>/<space> scripts/space_README.md README.md --repo-type=space`). Le `README.md` du dépôt GitHub reste sans en-tête, parce que les juges le lisent (B7).
    - En local, `pnpm` n'est pas installé (Node 26 n'inclut plus corepack) : `npm i -g pnpm`. La CLI `hf` est disponible via `uvx --from huggingface_hub hf`.
  - **Ordre de livraison** : A a déjà fusionné A1 et A2 et enchaîne sur A3, qui ajoute une ligne à `backend/app.py`. Pousser d'abord `app.py` + `/api/health` + le squelette `frontend/` (`types.ts`, `labels.ts`, `api.ts`), puis outbox, Docker et déploiement.

- [ ] **Étape 0 : front et Docker, sans Python (≈ 20–30 min, pendant que A pose le socle)**
  - `pnpm create vite frontend --template react-ts`, puis `App.tsx` (accueil à 2 entrées) et `api.ts`.
  - `types.ts` : traduction TypeScript des modèles de « Contrat commun ». `labels.ts` : libellés français de toutes les valeurs (`a_envoyer` → « à envoyer », `en_attente_piece` → « en attente de pièce », `mise_en_demeure` → « mise en demeure », noms des outils de l'agent…).
  - `Dockerfile`, `.dockerignore`, `scripts/deploy_hf.sh` ; créer le Space Docker public et y saisir les secrets.
  - `pnpm --dir frontend build` → aucune erreur. Commit `feat(front): app shell, shared types and Docker`.
  - **`git pull --rebase origin main`** pour récupérer le socle Python de A avant l'étape 1. Ne pas créer `pyproject.toml` soi-même.

- [ ] **Étape 1 : tests qui échouent**

```python
async def test_outbox_redirects_to_demo(monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "vrai.client@restaurant.fr", "Objet", "Corps")
    assert m.destinataire_demo == "demo@example.org" and m.destinataire_prevu == "vrai.client@restaurant.fr"

async def test_outbox_unconfigured_channel_is_not_success(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    m = await send("email", "x@y.fr", "o", "c")
    assert m.livre is False and m.erreur

def test_health():
    assert TestClient(app).get("/api/health").json()["ok"] is True
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter. **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** lancer `scripts/deploy_hf.sh`.
- [ ] **Étape 6 :** `curl -s https://<user>-<space>.hf.space/api/health` → `{"ok":true,"today":"2026-12-01"}` ; l'URL s'ouvre en navigation privée sans compte ; `python3 scripts/check_submission.py --url <URL>` sans erreur bloquante.
- [ ] **Étape 7 :** commit `feat: deployable skeleton and demo outbox`, envoyer l'URL à A.

### Tâche B2 : files recouvrement et renouvellements

**Fichiers :**
- Créer : `backend/engine/receivables.py`, `backend/engine/renewals.py`
- Test : `tests/test_receivables.py`, `tests/test_renewals.py`

**Interfaces :**
- Consomme : `BrevaneData`, `get_client`, `num`, `day`, `add_years` (A1) ; `is_reminder_blocked` (A5 ; tant qu'A5 n'est pas fusionné, utiliser `lambda *_: False` dans un `try/except ImportError`)
- Produit :
  - `receivables.py` : `open_invoices(d) -> list[dict]` (Sage + EBP, TTC, échéance, relances, site, chaîne via `enseigne_groupe`) ; `dso(d, today) -> float` (encours ÷ CA TTC des 12 derniers mois × 365) ; `reminder_step(jours_retard: int) -> Literal["courtois","rappel","appel","mise_en_demeure"]` (1–14, 15–29, 30–44, ≥ 45) ; `collection_actions(d, today) -> list[Action]` : factures échues, celles jamais relancées en premier, puis par montant décroissant ; `file="recouvrement"` ; `sources={"facture": numero}` ; `raison` commence par « jamais relancée » si `relances == 0`, puis cite le palier et « chaîne » le cas échéant ; exclut `is_reminder_blocked`.
  - `renewals.py` : `next_renewal(contrat: dict, today) -> date` (`dernier_renouvellement` ou `date_debut` + 1 an, avancé jusqu'à dépasser `today`) ; `renewal_actions(d, today, within_days: int = 90) -> list[Action]` : contrats `actif` et `expresse` seulement ; `echeance` = date de renouvellement ; `raison` = « à envoyer avant le <échéance − 60 j> » ; formule recommandée : Essentiel → Confort si le client a eu au moins 3 dépannages facturés en 12 mois.

- [ ] **Étape 1 : tests qui échouent** (`KB = date(2026, 11, 30)`)

```python
def test_kb_never_reminded(data):
    acts = [a for a in collection_actions(data, KB) if a.raison.startswith("jamais relancée")]
    assert len(acts) == 966
    assert abs(sum(a.montant_eur for a in acts) - 800_434) / 800_434 < 0.01

def test_kb_dso(data):
    assert round(dso(data, KB)) == 72

def test_lyon_invoices_included(data):
    assert any(a.sources["facture"].startswith("LY-F") for a in collection_actions(data, KB))

def test_steps():
    assert [reminder_step(n) for n in (1, 15, 30, 45)] == ["courtois", "rappel", "appel", "mise_en_demeure"]

def test_kb_renewals_90_days(data):
    acts = renewal_actions(data, KB, 90)
    assert len(acts) == 65 and round(sum(a.montant_eur for a in acts)) == 85_220

def test_tacit_contracts_excluded(data):
    ids = {a.sources["contrat"] for a in renewal_actions(data, KB, 365)}
    assert all(data.ctd[i]["reconduction"] == "expresse" for i in ids)
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter (reprendre `creances()` et `contrats()` de `audit_brevane.py`). **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** commit `feat(engine): collection and renewal queues`.

### Tâche B3 : factures à émettre

**Fichiers :**
- Créer : `backend/engine/billing.py`
- Test : `tests/test_billing.py`

**Interfaces :**
- Consomme : `expected_idf`, `expected_ly`, `idf_formule`, `ly_formule`, `parts_value` (A1)
- Produit : `billing_actions(d, today) -> list[Action]` : interventions facturables sans facture et de moins de 42 jours (`today − 42 j`), Paris par `intervention_id`, Lyon par `N° bon` **après rapprochement client + date** des factures EBP sans réf. de bon (algorithme de `facturation()` dans `audit_brevane.py`, à reprendre tel quel) ; `file="factures"` ; `montant_eur` = montant attendu HT ; `echeance` = date d'intervention + 42 j ; `sources={"intervention": id}` ; `raison` cite la formule appliquée (« Confort : pièces seules »).

- [ ] **Étape 1 : tests qui échouent**

```python
def test_kb_billable_now(data):
    acts = billing_actions(data, KB)
    paris = [a for a in acts if a.client.site == "Paris"]; lyon = [a for a in acts if a.client.site == "Lyon"]
    assert len(paris) == 110 and len(lyon) == 196
    assert abs(sum(a.montant_eur for a in acts) - 64_488) < 50

def test_deadline_is_six_weeks(data):
    a = billing_actions(data, KB)[0]
    assert a.echeance > KB
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter. **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** commit `feat(engine): invoices to issue before six weeks`.

### Tâche B4 : devis client (chiffrage, page, acceptation)

**Fichiers :**
- Créer : `backend/engine/quotes.py`, `backend/api/quotes.py`, `backend/templates/devis.html`
- Test : `tests/test_quotes.py`

**Interfaces :**
- Consomme : `coverage`, `equipments` (A2) ; `get_client` (A1)
- Produit (**utilisé par A5 : fusionner au plus tôt**) :
  - `price_quote(d, client_id: str, type: Literal["reparation","contrat","remplacement"], today: date, equipement_id: str = "", pieces: list[str] = [], heures: float = 1.0, formule: str = "Confort") -> Quote` :
    - `reparation` : déplacement (79 / 69 €), main d'œuvre `labor(heures × 60, 92 | 86)`, pièces au `prix_vente_ht` du catalogue ; les lignes incluses dans le contrat de l'équipement sont mises à 0 € avec le libellé « inclus dans votre contrat <formule> » ;
    - `contrat` : `{"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}` × nombre d'équipements du client dans le parc ; `note` = « dépensé hors contrat sur 12 mois : X € » (factures d'intervention du client) ;
    - `remplacement` : médiane des `montant_ht` des devis **acceptés** de même `objet` ; `estimation=True` ; `note` = « estimation basée sur N devis similaires » ;
    - TVA 20 % ; `statut = "a_valider"` si `total_ht > QUOTE_AUTO_SEND_MAX_HT`, sinon `"envoye"` après envoi par l'appelant.
    - Réutiliser ce que A2 a déjà fusionné dans `backend/engine/service.py` : `TARIF` (déplacement, taux horaire, contrôle par site), `coverage()` pour la formule de l'équipement et `equipments()` pour le nombre d'équipements. Ne pas recopier les tarifs.
    - `remplacement` : l'objet de devis correspondant à un équipement est `"Remplacement " + type.lower()` (ex. EQ-100040 « Vitrine réfrigérée » → « Remplacement vitrine réfrigérée », 89 devis acceptés) ; sinon repli sur « Remplacement équipement ».
  - `save_quote(q: Quote) -> Quote`, `get_quote(id) -> Quote | None`, `accept_quote(id) -> Quote` (stockage en mémoire `QUOTES`).
  - `quote_actions(d, today) -> list[Action]` : devis `a_envoyer` de `devis.csv` + devis créés par l'agent en `a_valider` ; `file="devis"` ; ceux de `PRIORITY_QUOTES` en tête.
  - `GET /devis/{id}` : page HTML lisible sur mobile (lignes, HT, TVA, TTC, validité 30 jours, bouton « J'accepte le devis ») ; `POST /api/quotes/{id}/accept`.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_repair_without_contract_paris(data):
    q = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", ["COMP-POL-100"], 1.0)
    assert q.total_ht == round(79 + 92 + 1005.38, 2)

def test_repair_confort_parts_only(data):
    q = price_quote(data, "CLI-10079", "reparation", KB, "EQ-100650", ["COMP-POL-100"], 1.0)
    assert q.total_ht == 1005.38

def test_contract_quote_uses_fleet_count(data):
    q = price_quote(data, "CLI-10008", "contrat", KB, formule="Confort")
    assert q.total_ht == 890 + 110 * 5

def test_replacement_is_flagged_estimate(data):
    q = price_quote(data, "CLI-10008", "remplacement", KB, "EQ-100040")
    assert q.estimation and "devis similaires" in q.note

def test_vat(data):
    q = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", [], 1.0)
    assert q.total_ttc == round(q.total_ht * 1.2, 2)
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter. **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** commit `feat(engine): customer quotes with acceptance page`, fusion, **prévenir A**.

### Tâche B5 : cockpit (API + interface)

**Fichiers :**
- Créer : `backend/api/cockpit.py`, `frontend/src/cockpit/CockpitPage.tsx`, `frontend/src/cockpit/ActionCard.tsx`, `frontend/src/cockpit/QueueTabs.tsx`, `frontend/src/cockpit/Outbox.tsx`
- Test : `tests/test_cockpit_api.py`

**Interfaces :**
- Consomme : B2, B3, B4 ; `llm.rediger` (A3) ; `outbox.send` (B1)
- Produit :
  - `GET /api/actions?file=&limit=` : files calculées une fois au démarrage (`today = config.TODAY`), puis mises à jour quand une action est envoyée ou que l'agent change l'état (`followups`).
  - `POST /api/actions/{id}/draft` : appelle `rediger()` avec un contexte qui contient **uniquement** les champs de l'action (client, montants, dates, sources) ; consigne de ton par file (recouvrement : courtois, palier, chaînes sans menace ; mention de l'indemnité forfaitaire de 40 € et des pénalités de l'art. L441-10 seulement au palier mise en demeure) ; résultat passé dans `montants_non_sources` (A3) avec les montants de l'action comme sources.
  - `POST /api/actions/{id}/send` : 409 si palier `mise_en_demeure` ou devis `a_valider` sans `{"valide_par": "<nom>"}` dans le corps ; sinon `outbox.send`, `statut="envoye"`.
  - UI : onglets par file avec compteur et somme ; `ActionCard` : client (nom, site), montant, échéance, raison, ID sources visibles, bouton « Préparer le message » (appel réel, état de chargement réel), message éditable, « Valider et envoyer », « Ignorer » ; panneau outbox avec la mention « mode démo : envoyé à … ».

- [ ] **Étape 1 : tests qui échouent**

```python
def test_actions_have_sources(client):
    acts = client.get("/api/actions?file=recouvrement&limit=5").json()
    assert len(acts) == 5 and all(a["sources"] for a in acts)

def test_formal_notice_needs_human(client):
    a = next(x for x in client.get("/api/actions?file=recouvrement&limit=500").json() if "mise en demeure" in x["raison"])
    assert client.post(f"/api/actions/{a['id']}/send", json={}).status_code == 409
```

Fixture `client` dans `tests/conftest.py` : `TestClient(app)`.

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter l'API puis l'UI. **Étape 4 :** → SUCCÈS ; `pnpm --dir frontend build` sans erreur.
- [ ] **Étape 5 :** en local : préparer et envoyer une relance réelle → elle apparaît dans l'outbox et arrive dans la boîte démo.
- [ ] **Étape 6 :** commit `feat(cockpit): action queues with one-click send`.

### Tâche B6 : relances, impact, entretiens contre données

**Fichiers :**
- Créer : `backend/engine/impact.py`, `frontend/src/cockpit/ImpactBar.tsx`, `frontend/src/cockpit/Claims.tsx`
- Modifier : `backend/api/cockpit.py`, `backend/models.py` (ajout de `Impact`)
- Test : `tests/test_impact.py`

**Interfaces :**
- Produit :
  - `followup_actions(d, today) -> list[Action]` : `file="relances"` ; devis envoyés sans réponse à J+3 et J+7 (`devis.csv` `sans_reponse` dont `date_envoi` est à 3 ou 7 jours de `today`, et devis envoyés par l'agent).
  - `Impact(files: dict[str, {"nb": int, "montant_eur": float}], dso_jours: float, tresorerie_si_dso_50: float, heures_liberees_semaine: float, detail_heures: list[{"tache": str, "source": str, "heures": float}])` ; heures calculées depuis les entretiens : 20 rappels/jour × 3 min, 40 vérifications de contrat/jour × 1,5 min, 3 h/jour de relances mail, 1 h/jour de « devis pas reçu » (5 jours/semaine), chaque ligne citant l'entretien source.
  - `GET /api/impact` ; `GET /api/claims` : 4 lignes « ce qui est dit / ce que montrent les données », chacune **calculée** par le moteur (DSO 50 j → `dso()`, « petites factures » → part relancée < 500 € contre ≥ 500 €, « devis en 48 h » → délai médian, « la moitié des appels » → part des appels de suivi).

- [ ] **Étape 1 : tests qui échouent**

```python
def test_impact_cash_from_dso(data):
    i = compute_impact(data, KB)
    assert abs(i.tresorerie_si_dso_50 - 1_058_780) / 1_058_780 < 0.01

def test_hours_have_sources(data):
    assert all(l["source"] for l in compute_impact(data, KB).detail_heures)
```

- [ ] **Étape 2 :** → ÉCHEC. **Étape 3 :** implémenter. **Étape 4 :** → SUCCÈS.
- [ ] **Étape 5 :** commit `feat(cockpit): follow-ups, impact bar and claims vs data`.

### Tâche B7 : mise en production, README, schéma IA

**Fichiers :**
- Modifier : `README.md` (en haut : URL en ligne, lien de démo, schéma Mermaid ; puis installation et lancement), `.env.example`

- [ ] **Étape 1 :** schéma Mermaid à 2 blocs : construction (Claude Code ×2, skills du dépôt, `audit_brevane.py`, tests qui retrouvent les chiffres de la KB) et produit (données Paris + Lyon → moteur de règles → agent Claude + outils / cockpit → validation humaine → outbox → client).
- [ ] **Étape 2 :** déploiement final ; en navigation privée sur desktop et mobile (390 px) : tous les boutons fonctionnent, zéro erreur console, aucun identifiant technique affiché.
- [ ] **Étape 3 :** `uv run pytest -q` → tous verts ; `python3 scripts/check_submission.py --url <URL>` → OK.
- [ ] **Étape 4 :** commit `docs: README with live URL, demo and AI diagram`.
