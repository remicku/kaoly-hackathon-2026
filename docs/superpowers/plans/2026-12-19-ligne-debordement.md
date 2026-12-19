# Ligne de débordement et app des employés : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** l'app devient l'outil des seuls employés (onglets Rappels, Mails, Cockpit), et une vraie ligne Twilio Voice, appelable aussi depuis le navigateur, fait décrocher l'IA quand la ligne est pleine.

**Architecture:**
- Les webhooks Twilio Voice (`backend/agent/voice.py`) font tourner l'agent existant (`repondre`) sur un nouveau canal `telephone`, une session par `CallSid`.
- Chaque appel tient une carte en mémoire (`backend/agent/callbacks.py`), complétée par un récap Claude sans outils à la fin de l'appel.
- Le front remplace `/client` par une page bureau à onglets. Un bandeau de démo appelle la même ligne via `@twilio/voice-sdk`.

**Tech Stack:** FastAPI, Anthropic SDK (agent existant), `twilio` (TwiML Voice + AccessToken), React + TS, `@twilio/voice-sdk`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-19-ligne-debordement-design.md`

## Global Constraints

- **Échéance** : 17 h 30 aujourd'hui. Les tâches se livrent dans l'ordre, et chacune laisse main en état de marche (suite verte, front compilé).
- **Config** par variables d'environnement uniquement : `TWILIO_VOICE_NUMBER`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_TWIML_APP_SID`, plus celles qui existent déjà (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `PUBLIC_URL`).
- **Webhooks Twilio** : signature vérifiée (403 « signature invalide »), réponse en moins de 15 s.
- **Jamais de faux contenu** : aucune carte ni aucun récap inventés, aucune file pré-remplie. Tout montant dit ou écrit passe `montants_non_sources`.
- **Au téléphone**, l'IA n'envoie rien : un devis reste `a_valider`, sans e-mail. Elle ne promet ni avoir, ni échéancier, ni geste commercial.
- **Interface 100 % française**, sans identifiant technique affiché, avec des chemins relatifs uniquement (aucune chaîne `localhost` ou `127.0.0.1`).
- **`App.tsx` est à B** : prévenir B avant la tâche 2.
- **WhatsApp** : la route `/api/whatsapp` reste ; l'encadré disparaît de l'interface.

## Review Focus

1. **Silence et raccroché.** Un client qui ne parle pas, ou qui raccroche au milieu d'une réponse, laisse une carte complète (transcription partielle, statut « à rappeler »), jamais une carte bloquée « en cours ».
2. **Webhook rejoué.** Twilio rejoue un webhook avec le même `CallSid` : on obtient une seule carte et un seul tour d'agent par phrase du client.
3. **Agent lent.** S'il met plus de 10 s, `/api/voice/reply` répond par pause + redirection, et l'appel n'est jamais coupé.
4. **Appel depuis le navigateur** (`From` = `client:…`) : origine « navigateur », pas de numéro, pas de bouton Rappeler.
5. **Twilio non configuré** : les routes voix renvoient 403 ou 503, et le bandeau d'appel reste caché, sans bouton mort.

---

### Task 1: File des rappels (back)

**Files:**
- Modify: `backend/models.py` (ajouts)
- Create: `backend/agent/callbacks.py`
- Modify: `backend/app.py` (une ligne `include_router`)
- Test: `tests/test_callbacks.py`

**Interfaces:**
- Produces:
  - `Replique(auteur: Literal["client","ia"], texte: str)`
  - `Rappel(id: str, call_sid: str, debut: datetime, duree_s: int | None, origine: Literal["telephone","navigateur"], numero: str | None, client: ClientRef | None, motif: str | None, recap: str | None, transcription: list[Replique], devis: Quote | None, ticket: str | None, statut: Literal["en_cours","a_rappeler","traite"])`
  - dans `callbacks.py` :
    - `RAPPELS: dict[str, Rappel]` (clé `call_sid`) ;
    - `ouvrir(call_sid: str, appelant: str) -> Rappel` : idempotent. `appelant` commence par `client:` → origine navigateur et numéro None ; sinon numéro normalisé, et client = résultat unique de `find_by_phone`.
    - `ajouter(call_sid: str, auteur: str, texte: str) -> None` ;
    - `cloturer(call_sid: str, duree_s: int | None) -> Rappel | None` : `en_cours` → `a_rappeler` ; ne touche pas une carte `traite`.
  - routes `GET /api/rappels` (récentes d'abord) et `POST /api/rappels/{id}/traite` (404 « rappel inconnu »).

- [ ] **Step 1: Write the failing tests**

```python
def test_open_is_idempotent_and_identifies_known_caller(data):
    # numéro d'un client unique du jeu de données (prendre celui de CLI-10756 via get_client)
    r1 = ouvrir("CA1", tel); r2 = ouvrir("CA1", tel)
    assert r1.id == r2.id and r1.client.id == "CLI-10756" and r1.origine == "telephone"

def test_browser_call_has_no_number(): r = ouvrir("CA2", "client:demo-1"); assert r.origine == "navigateur" and r.numero is None
def test_close_moves_to_callback_queue(): ... cloturer("CA3", 42) -> statut "a_rappeler", duree_s 42
def test_routes_list_and_mark_done(client): GET /api/rappels contient la carte ; POST /api/rappels/{id}/traite -> statut "traite" ; id inconnu -> 404 detail "rappel inconnu"
```

Each test resets `RAPPELS` via `monkeypatch.setattr(callbacks, "RAPPELS", {})`.

- [ ] **Step 2:** `uv run pytest tests/test_callbacks.py -q` → FAIL (module absent).
- [ ] **Step 3:** Implement the models, `callbacks.py` and its `router`, plus the `include_router` line in `app.py`.
- [ ] **Step 4:** `uv run pytest -q` → all pass.
- [ ] **Step 5:** Commit `feat(agent): callback queue for calls taken by the AI`.

### Task 2: App des employés (front)

**Files:**
- Modify: `frontend/src/App.tsx` (fichier de B)
- Create: `frontend/src/bureau/BureauPage.tsx`, `frontend/src/bureau/Rappels.tsx`
- Move: `frontend/src/agent/Mails.tsx` → `frontend/src/bureau/Mails.tsx`, `agent.css` → `bureau/bureau.css`
- Delete: `frontend/src/agent/{AgentPage,Chat,WhatsappDemo,useVoice}.tsx|ts`
- Modify: `frontend/src/types.ts` (`Rappel`, `Replique`), `frontend/src/labels.ts`

**Interfaces:**
- Consumes: `GET /api/rappels`, `POST /api/rappels/{id}/traite` (task 1), `/api/demo/emails…` (existants).
- Produces:
  - `BureauPage` (onglets Rappels · Mails · Cockpit, le cockpit étant le `CockpitPage` de B) ;
  - un emplacement `<DemoBanner />` vide (rempli à la task 6) ;
  - `RAPPEL_LABELS` : `en_cours` → « Appel en cours », `a_rappeler` → « À rappeler », `traite` → « Traité » ;
  - `ORIGINE_LABELS` : `telephone` → « Téléphone », `navigateur` → « Appel navigateur ».

- [ ] **Step 1:** In `App.tsx`:
  - `/` renders `BureauPage` ;
  - the nav becomes « Rappels · Mails · Cockpit » ;
  - `/client` and `/bureau` redirect to `/` (keep `NotFound` for the rest) ;
  - remove the home page with its two doors.
- [ ] **Step 2:** `Rappels.tsx`:
  - refreshes the list every 5 s (`GET /api/rappels`) ;
  - one card per call, as in the spec mockup : client or « Client non identifié », site, time, duration, origin, motif, recap (or « Récap en cours… » while `en_cours` / `recap` is null), collapsible transcript, quote card (`/devis/{id}`, « à valider »), ticket ;
  - `Rappeler` = `<a href="tel:{numero}">`, only if `numero` ;
  - `Traité` = POST, then refresh ;
  - when empty: « Aucun appel pris par l'IA pour l'instant. »
- [ ] **Step 3:** `cd frontend && pnpm build && pnpm lint` → build OK, no new warning ; `git grep -n "localhost\|127.0.0.1" frontend/src` → empty.
- [ ] **Step 4:** Browser check (Chrome, `uv run uvicorn backend.app:app --port 8000`):
  - `/` shows the 3 tabs ;
  - Mails « Préparer la réponse » works ;
  - Rappels is empty ;
  - at 390 px wide there is no horizontal scroll.
- [ ] **Step 5:** Commit `feat(front): employee-only app with callbacks and mails`.

### Task 3: Canal téléphone de l'agent

**Files:**
- Modify: `backend/models.py` (`AgentRequest.canal` += `"telephone"`, `AgentReply.client_id: str | None = None`), `backend/agent/agent.py`, `backend/agent/tools.py`
- Test: `tests/test_agent_phone.py`

**Interfaces:**
- Produces:
  - `AgentReply.client_id` : `req.client_id`, or the client of the last `identifier_client` output with `trouve: true` in the trace ;
  - `tools.CANAL: ContextVar[str]` set by `_repondre` ;
  - `creer_devis` on canal `telephone` : statut `a_valider`, `envoi` None, message « devis préparé pour le conseiller, qui l'enverra après son rappel ».

- [ ] **Step 1: Write the failing tests**

```python
async def test_phone_quote_is_never_sent(data, isolated_stores, monkeypatch):  # small quote: CLI-10008, EQ-100045, CONDO-UNI-142, 1 h
    token = tools.CANAL.set("telephone")
    out = json.loads(await creer_devis(...))
    assert out["devis"]["statut"] == "a_valider" and out["envoi"] is None and not isolated_stores

def test_phone_first_turn_tells_overflow_rules():
    txt = _user_text(AgentRequest(session_id="s", message="allo", canal="telephone", telephone="0611223344"), True)
    assert "débordement" in txt and "deux phrases" in txt and "0611223344" in txt

async def test_reply_reports_identified_client(monkeypatch, data):  # fake runner whose trace includes an identifier_client output with trouve true
    assert r.client_id == "CLI-10756"
```

Move the `isolated_stores` fixture from `test_agent_quotes_invoices.py` to `conftest.py`.

- [ ] **Step 2:** `uv run pytest tests/test_agent_phone.py -q` → FAIL.
- [ ] **Step 3:** Implement. Phone line added to `_user_text` on the first turn: « [Canal : téléphone — appel pris en débordement, tous les conseillers sont occupés. Réponses de deux phrases au plus, lisibles à voix haute. Ne promettez aucun rappel à heure fixe ; au-delà d'une information simple, dites qu'un conseiller rappelle.] ».
- [ ] **Step 4:** `uv run pytest -q` → all pass.
- [ ] **Step 5:** Commit `feat(agent): phone channel prepares quotes without sending`.

### Task 4: Récap de fin d'appel

**Files:**
- Modify: `backend/agent/callbacks.py`
- Test: `tests/test_callbacks.py`

**Interfaces:**
- Consumes: `llm.rediger(system, contexte, max_tokens)`, `montants_non_sources` (agent.py), `Rappel` (task 1).
- Produces: `async def finaliser(call_sid: str, duree_s: int | None) -> Rappel | None`:
  - calls `cloturer` ;
  - then `motif`, `recap` from `rediger`. Expected format, two lines: `Motif : …` and `Récap : …` (3 phrases max, ends with what the advisor has to do) ;
  - amount sources = the AI's transcript lines + `devis` as JSON ;
  - on an unsourced amount, an empty reply or an exception : `recap` = « Récap indisponible : voir la transcription. », `motif` = None.

- [ ] **Step 1: Write the failing tests** (monkeypatch `llm.rediger`):
  - `test_recap_fills_motif_and_recap` (rediger returns `"Motif : panne\nRécap : plus de froid."`) ;
  - `test_recap_with_invented_amount_falls_back` (« Récap : cela coûtera 999 € ») → fallback ;
  - `test_recap_failure_keeps_transcript` (rediger raises `anthropic.APIError`) → fallback, transcript intact, statut `a_rappeler`.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `uv run pytest -q` → all pass.
- [ ] **Step 5:** Commit `feat(agent): end-of-call recap with amount guard`.

### Task 5: Webhooks Twilio Voice

**Files:**
- Create: `backend/agent/voice.py`
- Modify: `backend/app.py` (une ligne)
- Test: `tests/test_voice.py` (signed requests as in `tests/test_whatsapp.py`)

**Interfaces:**
- Consumes: `repondre` (agent), `ouvrir`/`ajouter`/`finaliser` (tasks 1 and 4), `whatsapp._signed_url`.
- Produces: the routes `POST /api/voice/incoming`, `/api/voice/turn`, `/api/voice/reply`, `/api/voice/silence?n=…`, `/api/voice/status`, all signed. Constants:
  - `REPLY_WAIT_S = 10.0`, `MAX_CALL_S = 360` ;
  - `GREETING` = « Brévane, bonjour. Tous nos conseillers sont occupés : je prends votre demande, et un conseiller vous rappelle. Que puis-je faire pour vous ? » ;
  - `GOODBYE` = « Merci, un conseiller vous rappelle. Au revoir. ».
- Flow:
  - `incoming` : `ouvrir`, `<Say>` GREETING, then `<Gather input="speech" language="fr-FR" speechTimeout="auto" action="/api/voice/turn">`, followed by `<Redirect>/api/voice/silence?n=1</Redirect>` ;
  - `turn` : `ajouter(client)`, start `repondre(AgentRequest(session_id=f"voice:{CallSid}", canal="telephone", telephone=numero))` in a task stored in `_PENDING[CallSid]`, reply `<Redirect>/api/voice/reply</Redirect>` ;
  - `reply` : wait up to `REPLY_WAIT_S`. If done : `ajouter(ia)`, copy `client_id`/`devis`/`ticket` onto the card, `<Say>` + Gather ; if the call is older than `MAX_CALL_S` : GOODBYE + `<Hangup/>`. If not done : `<Pause length="1"/><Redirect>/api/voice/reply</Redirect>` ;
  - escalation : if the AgentReply has `escalade` (Claude unavailable, amount guard, urgent ticket), `<Say>` the reply then `<Hangup/>`, because the advisor calls back ;
  - `silence` : n=1 → « Je vous écoute. » + Gather + redirect n=2 ; n≥2 → GOODBYE + Hangup ;
  - `status` : if `CallStatus` is in completed/busy/no-answer/failed/canceled, start `finaliser` in the background.

- [ ] **Step 1: Write the failing tests:**
  - `test_unsigned_voice_webhook_is_refused` (403) ;
  - `test_incoming_greets_and_listens` (TwiML contains `Gather`, `fr-FR`, GREETING ; card `en_cours`) ;
  - `test_turn_then_reply_speaks_agent_answer` (monkeypatch `voice.repondre` → AgentReply « Le technicien passe mercredi. » ; the transcript has 1 client line and 1 AI line) ;
  - `test_slow_agent_gets_pause_and_redirect` (`REPLY_WAIT_S=0.01`, fake repondre that sleeps) ;
  - `test_second_silence_hangs_up` ;
  - `test_escalation_reply_hangs_up` (fake repondre → AgentReply escalade=True, ticket "TCK-9" → TwiML `Hangup`, the card has the ticket) ;
  - `test_status_completed_closes_card` (monkeypatch `rediger`) ;
  - `test_replayed_turn_runs_agent_once` (same CallSid + same SpeechResult twice → one repondre call, one transcript line).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `uv run pytest -q` → all pass.
- [ ] **Step 5:** Live check: `uv run uvicorn backend.app:app --port 8014` with a test `TWILIO_AUTH_TOKEN`, then a signed curl to `/api/voice/incoming` → 200 TwiML.
- [ ] **Step 6:** Commit `feat(agent): Twilio Voice overflow line`.

### Task 6: Appel depuis le navigateur

**Files:**
- Modify: `backend/agent/voice.py`
- Create: `frontend/src/bureau/DemoBanner.tsx`
- Modify: `frontend/package.json` (`pnpm add @twilio/voice-sdk`)
- Test: `tests/test_voice.py`

**Interfaces:**
- Produces:
  - `GET /api/voice/config` → `{numero: str | None, navigateur: bool, clients_exemples: list[{nom, site}]}`. The 3 example clients are the first `demo_clients()` ;
  - `GET /api/voice/token` → `{token: str}` (AccessToken TTL 3600, identity `demo-<8 hex>`, `VoiceGrant(outgoing_application_sid=TWILIO_TWIML_APP_SID, incoming_allow=False)`), 503 « appel navigateur non configuré » if a variable is missing.
- [ ] **Step 1: Write the failing tests:**
  - `test_token_needs_config` (503) ;
  - `test_token_is_a_jwt_for_the_twiml_app` (monkeypatch env ; decode the JWT payload in base64, `grants.voice.outgoing.application_sid` = the configured SID) ;
  - `test_config_hides_browser_call_when_unconfigured`.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement the routes.
- [ ] **Step 4:** `DemoBanner`:
  - hidden if `numero` is null and `navigateur` false ;
  - otherwise « Mode démo · ligne {numero} », button « Appeler depuis le navigateur » (`new Device(token)`, `device.connect()`), states « Connexion… / En ligne / Raccroché », button « Raccrocher », and « Dites par exemple : {nom}, {site} » ;
  - French error message if the microphone is refused.
- [ ] **Step 5:** `uv run pytest -q`, `pnpm build && pnpm lint` → OK.
- [ ] **Step 6:** Commit `feat: call the overflow line from the browser`.

### Task 7: Config, déploiement, vérification réelle

**Files:**
- Modify: `.env.example` (the 4 Twilio Voice variables)
- Test: manuel

- [ ] **Step 1:** `.env.example` ; tell B the new variables for the README (task B7).
- [ ] **Step 2:** `git pull --rebase origin main`, `uv run pytest -q`, `pnpm build`, push.
- [ ] **Step 3:** The user sets the variables in Railway and the Twilio webhooks (spec, « À faire par toi »).
- [ ] **Step 4:** Real test (needs `ANTHROPIC_API_KEY` and the Twilio setup) :
  - a phone call to the number, and a browser call ;
  - in each case : greeting, an answer drawn from the data, then hang up ;
  - a card « À rappeler » with recap appears in Rappels within 30 s.

  Record the result, including if NOT VERIFIED.
