> Plan de travail : automatisation du service client et de l’ADV (appels, devis, relances, factures, renouvellements, recouvrement). Chiffres issus de [KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md), reproductibles avec `audit_brevane.py`.

# Plan — « Brévane 2.0 : le service client et l'ADV qui tournent tout seuls »

## Context

La PDG demande : *« L'IA peut-elle absorber la charge du service client et de l'ADV ? »*. Les 2 postes demandés (service client, ADV) ont été **refusés** par l'administratrice judiciaire, et le tribunal attend **de la trésorerie dès le 1er semestre 2027**.
Les données (voir [research/KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md) §6.3, 6.6–6.8) montrent que les 6 flux à automatiser sont des **règles connues mais appliquées trop tard ou par personne** :

| Flux | Fuite chiffrée (reproductible via `research/audit_brevane.py`) |
|---|---|
| Appels | 93 113 appels, 14,8 % perdus (32 % lundi 8h–10h), **≥ 25 % = « il arrive quand ? »**, 42,5 % d'appelants non identifiés, 44 % des mails SAV sont des relances. Files Comptabilité et Commercial : 4 880 appels, ≈ 12 % non décrochés ; au moins 2 950 appels décrochés portent sur un devis ou une facture |
| Devis | Envoyés en 5–7 j (médiane). Acceptation **42 % si ≤ 2 j contre 27 % si > 14 j**. 1 979 devis sans réponse jamais relancés. Devis demandé par un technicien : 8 j après son passage |
| Relances | Aucun processus pour les devis, aucune info proactive au client |
| Factures | **306 bons encore facturables (≈ 64 k€)** avant la limite des 6 semaines. Lyon : 8 j pour ressaisir un bon puis 15 j pour facturer |
| Renouvellements | **84 % de renouvellement avec la proposition, 33 % sans**. 65 contrats à échéance sous 90 j (85 k€/an) |
| Recouvrement | **966 factures en retard jamais relancées (800 k€)**. Délai de paiement réel 72 j ; à 50 j → **≈ 1,06 M€ de trésorerie** |

Choix validés : **deux piliers à parts égales** sur un même moteur de règles :
1. **Agent client** (téléphone/voix + WhatsApp + mail) ;
2. **Cockpit du matin** : file d'actions prêtes, validées en 1 clic (devis, relances, factures, renouvellements, recouvrement).

---

## Architecture (une seule app déployée)

```
data/*.csv|jsonl ──► Ingestion (Paris + Lyon, normalisé) ──► SQLite en mémoire au démarrage
                                    │
                          MOTEUR DE RÈGLES (déterministe, Python)
     identité client · contrat/périmètre (parc) · tarif 2026 · échéances · 6 semaines · paliers
                │                                         │
        AGENT CLIENT (LLM + outils)               GÉNÉRATEURS D'ACTIONS (cockpit)
   web chat + micro · WhatsApp (Twilio)     devis · relances · factures · renouv. · recouvrement
                │                                         │
                └──────────► OUTBOX (journal visible + envoi réel vers destinataire démo) ◄──┘
```

- **Stack** (CLAUDE.md global) : FastAPI (uv, async, httpx) + Vite/React/TS. **Un seul conteneur Docker** : FastAPI sert le build front → zéro CORS, zéro URL localhost.

### Hébergement gratuit : Hugging Face Spaces (Docker)
| Option | Gratuit ? | Pour nous |
|---|---|---|
| **Hugging Face Spaces, SDK Docker** (choix) | Oui, sans carte bancaire | 2 vCPU, **16 Go de RAM** ; URL publique HTTPS `https://<user>-<space>.hf.space` ; mise en veille seulement après **48 h** sans visite, donc pas de démarrage à froid pendant le jugement ; secrets (clé API) dans les réglages du Space ; webhook Twilio possible |
| Render (offre gratuite, en secours) | Oui | 512 Mo de RAM ; **veille après 15 min**, avec ≈ 1 min de réveil : risque que le vérificateur automatique tombe sur un délai dépassé |
| Railway, Fly.io | Non (crédit d'essai seulement) | écartés |
| Vercel | Oui pour le front | fonctions Python trop limitées pour charger 47 Mo de données ; écarté |

- **Déploiement** : `Dockerfile` en 2 étapes (build Vite, puis Python + uv, `uvicorn backend.app:app --host 0.0.0.0 --port 7860`). Envoi avec `hf upload` (skill `hf-cli`), qui gère les 2 fichiers de plus de 10 Mo (`interventions_idf.csv`, `courriels.jsonl`). Le dépôt GitHub public reste la source ; le Space en est une copie.
- **Démarrage rapide** : au build Docker, un script précalcule les données (CSV → SQLite + files d'actions) pour que l'app réponde en moins de 2 s au réveil.
- **Ce qui n'est pas gratuit** : les appels à l'API Claude (quelques euros pour la journée ; cache des réponses identiques) et Twilio, couvert par le crédit d'essai gratuit (sandbox WhatsApp). Mail de démo : SMTP Gmail de l'équipe ou Resend (offre gratuite).
- **À vérifier dès 10h30** : l'URL `.hf.space` s'ouvre en navigation privée sans compte Hugging Face, et `check_submission.py` l'accepte.
- **LLM** : Claude via SDK Anthropic, modèle et clés en variables d'env (`ANTHROPIC_MODEL`, `ANTHROPIC_API_KEY`). Charger le skill `claude-api` avant d'écrire ce code (tool use).
- **Principe clé, à afficher dans l'UI et le schéma** : *l'IA comprend et rédige ; les montants, dates et statuts contrat viennent du moteur de règles.* Le LLM n'invente jamais un chiffre.

### Réutiliser l'existant
- [research/audit_brevane.py](audit_brevane.py) : `rd_ly`, `num`, `day`, `minutes`, `labor`, `contract_end`, `valid_contract`, `client_contract`, `expected_idf`, `expected_ly`, `idf_formule`, `ly_formule`, `business_hours`, et la logique des sections `facturation`, `contrats`, `devis`, `creances`, `appels`. → extraire dans `backend/engine/` (au lieu de réécrire), avec des tests qui retrouvent les chiffres de la KB (306 / 64 k€, 966 / 800 k€, 65 / 85 k€).
- [examples/load_data.py](../examples/load_data.py) : `parse_french_number`, `parse_lyon_duration_minutes`, `load_csv`, `iter_jsonl`.

### Fichiers à créer (structure)
- `backend/app.py` (FastAPI, routes `/api/...`, sert `frontend/dist`)
- `backend/engine/{load,identity,contracts,pricing,receivables,renewals,quotes,billing}.py`
- `backend/agent/{tools,agent,channels}.py` (outils de l'agent, boucle tool use, adaptateurs web/WhatsApp)
- `backend/outbox.py` (tout envoi passe ici)
- `frontend/src/` : `Cockpit`, `AgentConsole` (chat + micro), `ActionCard`, `ImpactBar`
- `tests/` (pytest sur le moteur), `README.md` (URL, démo, schéma IA en Mermaid en haut)

---

## Pilier 1 — Agent client (appels, WhatsApp, mails)

**Ce que l'agent traite** (un seul numéro, un seul agent, qui reconnaît la demande et l'oriente) :

| Motif d'appel | Volume sur 2 ans (borne basse : 30 % des motifs sont vides) | Ce que fait l'agent |
|---|---|---|
| « Il arrive quand, le technicien ? » | ≥ 25 % des appels décrochés | Créneau, statut, pièce attendue, délai garanti par le contrat |
| Nouvelle panne | 12 240 | Crée la demande avec la priorité, l'échéance du contrat et le prix annoncé |
| **Devis** | 1 040 appels « devis » + notes « relance devis » (240), « devis pas reçu » (236), « veut le devis avant vendredi » (290) | Voir ci-dessous |
| **Facture** | 1 323 appels « facture » + notes « paiement en cours » (247), « conteste facture » (240), « dit qu'il est sous contrat » (160), « demande duplicata » (131) | Voir ci-dessous |
| Attestation de contrôle des fluides | 1 084 | Statut du contrôle, sinon proposition au tarif officiel |

**Appels pour un devis**
- *« Je veux un devis »* : l'agent qualifie le besoin (équipement du parc, réparation, remplacement ou contrat), puis appelle `creer_devis`. Le devis part pendant l'appel, par mail ou WhatsApp. Au-delà du seuil, il part en validation ADV avec un délai annoncé au client.
- *« Mon devis, vous l'avez envoyé ? »* : l'agent lit `devis.csv` (statut, date d'envoi, montant). S'il est envoyé, il le renvoie tout de suite ; s'il est à envoyer, il le fait remonter en tête de la file ADV avec la date limite donnée par le client (« avant vendredi »).
- *« J'accepte le devis »* : l'acceptation est enregistrée, et l'intervention ou la commande de pièce est proposée.

**Appels pour une facture**
- *« Envoyez-moi un duplicata »* : la facture (Sage ou EBP) est renvoyée tout de suite.
- *« Combien je vous dois ? » / « J'ai payé »* : l'agent donne les factures ouvertes, leurs échéances et le montant restant. Si le client annonce un paiement, la relance de recouvrement est **suspendue** quelques jours et le recouvrement est prévenu.
- *« Je conteste, je suis sous contrat »* : l'agent vérifie dans le parc si l'équipement est couvert et ce que la formule inclut, puis explique la ligne contestée. Il **ne fait pas d'avoir** : il transmet au service comptable un ticket avec son diagnostic (facture, contrat, ligne en cause) et la relance de cette facture est gelée. Il n'y a pas de file « factures fausses » dans le cockpit.
- *« Je peux payer en plusieurs fois ? »* : jamais décidé par l'agent ; transmis au recouvrement avec le contexte.

**Outils de l'agent** (fonctions déterministes) :
1. `identifier_client(téléphone | nom | enseigne | SIRET)` : Sellsy + EBP, fusion des doublons SIRET (en excluant les SIRET vides), gestion des 37 Lyonnais recréés dans Sellsy.
2. `statut_intervention(client)` : lit `interventions_planifiees.csv` (créneau, statut, pièce attendue). Répond à « il arrive quand ? ».
3. `couverture_contrat(client, équipement)` : formule, périmètre réel lu dans le **parc**, délai garanti (Premium 4 h, Confort 24 h, Essentiel 48 h).
4. `creer_demande(client, équipement, symptôme)` : priorité + **échéance contractuelle** calculée, prix annoncé (79 € + 92 €/h, ou « inclus dans votre contrat »).
5. `etat_compte(client)` : factures ouvertes, échéances, relances déjà faites, devis en attente.
6. `creer_devis(client, besoin)` : devis client chiffré (voir pilier 2, « Devis client »).
7. `statut_devis(client | numéro)` : où en est un devis ; le renvoyer ou le faire remonter dans la file ADV.
8. `envoyer_facture(numéro)` : duplicata par mail ou WhatsApp (vers le destinataire démo).
9. `signaler_paiement(client, facture)` : suspend la relance et prévient le recouvrement.
10. `ouvrir_ticket(service, résumé, ID sources)` : contestation, échéancier, demande hors règles.
11. `demande_attestation_fluides` (1 084 appels la réclament) : statut du contrôle, sinon proposition de contrôle au tarif officiel.

**Canaux**
- **Web chat + micro dans la page** (Web Speech API fr-FR, gratuit) : c'est ce que le jury teste en 1 clic.
- **Vrai bot WhatsApp** via **Twilio WhatsApp Sandbox**, branché sur le même `/api/agent` : ≈ 45–60 min une fois le backend déployé (webhook + signature + 1 adaptateur). Voir la réponse détaillée plus bas.
- **Mails** : rejouer de vrais fils `sav@` / `sav-lyon@` du jeu de données (« Toujours personne ?? ») → brouillon de réponse en 1 clic.

**Escalade humaine** : panne P1, contestation de facture, demande d'échéancier, devis au-dessus du seuil, client énervé, ou ≥ 2 échecs d'identification → ticket transmis au conseiller avec le résumé déjà rédigé.

## Pilier 2 — Cockpit du matin (5 files sur le même moteur)

Chaque carte d'action affiche **le vrai client, le vrai montant, les ID sources** (facture, contrat, bon), le texte généré par l'IA, et deux boutons : **Valider et envoyer** et **Modifier**. En tête de page, une barre d'impact calculée en direct : € récupérables, heures libérées.

| File | Règle appliquée | Action générée |
|---|---|---|
| **Factures à émettre** | Bon sans facture, < 6 semaines. Lyon : rapprochement client + date pour les 1 721 factures sans réf. de bon | Facture pré-calculée (grille 2026 × contrat × périmètre parc) |
| **Recouvrement** | En retard et `nb_relances = 0` en priorité ; paliers J+1 mail courtois, J+15 rappel, J+30 appel, J+45 mise en demeure (validation humaine obligatoire) | Mail par palier ; ton différent pour les **chaînes** (contact du siège, pas de menace) |
| **Renouvellements** | Renouvellement exprès (signés depuis 2023), échéance = `dernier_renouvellement` (ou `date_debut`) + 1 an, **envoi à J−60** | Proposition + formule recommandée d'après les pannes réelles (ex. Essentiel → Confort) |
| **Devis client** | Voir ci-dessous | Devis prêt à envoyer au client |
| **Relances** | Devis client envoyé sans réponse à J+3 / J+7 ; demande client restée sans nouvelle | Relance personnalisée (mail ou WhatsApp) |

### Devis client (le devis que reçoit le client)
Un client demande un prix au téléphone, sur WhatsApp ou par mail (« combien pour changer mon compresseur ? », « je veux un contrat ») → il reçoit **un vrai devis chiffré, en minutes au lieu de 5–7 j**.
- **Entrées** : la demande du client (via l'agent) ou une demande en attente dans `devis.csv` (`a_envoyer`), plus le client, son parc d'équipements et son contrat.
- **Chiffrage déterministe** :
  - **réparation** : pièces au prix catalogue (`catalogue_pieces.csv`), main d'œuvre 92 ou 86 €/h, déplacement 79 ou 69 €, avec ce qui est **inclus dans son contrat** déduit ;
  - **contrat de maintenance** : 480 / 890 / 1 450 € + prix par équipement réellement présent dans son parc, avec la comparaison « vous avez dépensé X € hors contrat sur 12 mois » ;
  - **remplacement d'équipement** : pas de catalogue d'appareils dans les données, donc fourchette tirée des devis acceptés du même type (`objet`), affichée comme telle (« basé sur N devis similaires »).
- **Sortie** : devis lisible (page web ou PDF) avec lignes, HT/TTC, validité, lien « J'accepte ». L'acceptation met à jour le statut, visible dans le cockpit.
- **Validation** : sous un seuil (ex. 1 500 € HT), envoi direct par l'agent ; au-dessus, carte dans le cockpit pour validation par l'ADV.
- **Argument chiffré** : acceptation 42 % si envoyé en ≤ 2 j contre 27 % au-delà de 14 j ; 66 messages « sans retour d'ici vendredi, on part avec un concurrent ».

**Le fil conducteur à mettre en scène** : le même cerveau sert le client et le bureau. Ce que le client demande à l'agent (devis, contrat) apparaît dans le cockpit, et ce que le bureau valide part chez le client.

---

## Pièges (et parades)

**Disqualification / jugement**
1. **Faux chiffres** : aucun KPI codé en dur. Tout se calcule au démarrage depuis les CSV, et chaque carte montre ses ID sources. Pas de `setTimeout` qui imite l'IA.
2. **Boutons morts** : « Envoyer » doit vraiment envoyer : écriture dans l'**outbox** visible, plus envoi réel (mail / WhatsApp) vers un **destinataire démo** défini dans `.env`.
3. **Contacter de vraies personnes** : les données sont synthétiques mais les e-mails ou téléphones peuvent exister. **Tout envoi est redirigé** vers `DEMO_RECIPIENT_*`, jamais vers le contact du jeu de données. À afficher clairement dans l'UI (« mode démo : envoyé à … »).
4. **Localhost** : déployer le squelette avant 11h30 ; `scripts/check_submission.py` à 17h.
5. **Pas de mur de login** : la page d'accueil donne 2 entrées, « Je suis un client » et « Je suis au bureau ».

**Données**
6. **Date de référence** : le planning couvre le 1er au 5 déc. 2026, l'export date du 01/12. On fige une « date du jour » `DEMO_TODAY=2026-12-02` (variable d'env), **affichée** dans l'UI. Sinon « il arrive quand ? » ne renvoie rien, et les échéances et retards sont faux.
7. **Lyon** : `;`, BOM, `1 140,00`, dates `jj/mm/aa`, factures sans réf. de bon → rapprochement obligatoire, sinon la non-facturation lyonnaise est surestimée d'un facteur 2 à 3.
8. **Contrat** : le périmètre se lit dans `parc_equipements.contrat_id`, pas « le client a un contrat ». `date_fin` est vide pour les contrats actifs.
9. **Doublons** : 53 SIRET en double ; exclure les SIRET vides. L'agent doit gérer « j'ai deux comptes ».
10. **Appelant inconnu** (42,5 %) : l'agent doit pouvoir identifier le client par nom, enseigne, adresse ou numéro de bon.

**IA / produit**
11. **Hallucination de montant ou de clause** : montants issus des outils uniquement ; les clauses viennent de `conditions_contrats_2026.md` et `grille_tarifaire_2026.md` (cités). Garde-fou : si la réponse contient un montant absent des sorties d'outils → refus.
12. **Coût et latence** : ne pas générer 966 mails au chargement. Les textes sont générés **à l'ouverture d'une carte**, et la file se remplit par règles.
13. **Recouvrement délicat** : la mise en demeure n'est jamais automatique (validation humaine). Les chaînes menacent de partir : stratégie dédiée. Mentionner l'indemnité forfaitaire de 40 € et les pénalités de retard (art. L441-10 du Code de commerce) uniquement au palier mise en demeure. La procédure de sauvegarde gèle les **dettes de Brévane**, pas ses créances : relancer est légitime.
14. **Renouvellement tacite** : contrats signés avant 2023 → pas de proposition à envoyer. Ne pas gonfler la file.
15. **Message social** : on ne parle **pas** de remplacer des gens (engagement : aucun licenciement). On parle d'**absorber la charge des 2 postes refusés** et de rendre du temps aux préventives et au téléphone sortant.
16. **Dispersion** : 6 flux × 2 personnes. Le moteur d'abord, puis un composant `ActionCard` générique réutilisé par les 5 files.

## Réponse : un vrai bot WhatsApp, est-ce beaucoup plus long ?

**Non, si l'agent est déjà une API déployée : compter ≈ 45–60 min.** Mais il y a 3 contraintes :
- **Twilio Sandbox** (recommandé) : mise en place en 15 min, webhook vers `https://<space>.hf.space/api/whatsapp`. **Chaque testeur doit d'abord envoyer « join xxx »** au numéro sandbox. Le jury en ligne ne le fera pas forcément, donc le web chat reste l'entrée principale, et WhatsApp est le moment fort de la démo en direct (sur votre téléphone, projeté).
- **Meta Cloud API** directe : numéro de test limité à **5 destinataires vérifiés à la main**, token de 24 h, vérification d'entreprise trop longue → à éviter aujourd'hui.
- **Identité** : votre numéro n'est pas celui d'un client du jeu de données. Il faut une table de démo `numéro de l'équipe → client réel du jeu` (ex. un client Premium avec une intervention en attente de pièce), **affichée comme telle**.

→ À faire **à 14h30, uniquement si l'agent web fonctionne de bout en bout**. Même cerveau, 2 canaux : c'est précisément ce qui démontre « au-delà du chatbot ».

---

## Ce qu'il faut mettre en avant au hackathon

1. **Argent et trésorerie, chiffrés en direct** (30 pts de valeur métier) : **1,06 M€** de trésorerie via le recouvrement (exactement ce que le tribunal demande pour le 1er semestre), 85 k€ de renouvellements, 64 k€ facturables tout de suite, et des devis envoyés en minutes (acceptation 42 % au lieu de 27–34 %).
2. **Capacité, sans embauche ni licenciement** : heures libérées, calculées depuis les entretiens et les données. Par exemple, 20 rappels au planificateur par jour × 3 min, 40 vérifications de contrat × 1–2 min, 3 h/jour de relances mail, 1 h/jour de « pas reçu le devis » → ≈ **les 2 postes refusés**.
3. **Entretiens contre données** (bonus explicite) : le DAF croit 50 j, c'est **72 j** ; « la moitié des appels » → **≥ 25 %** ; « les petites factures, je n'y arrive jamais » → 57 % relancées contre 61 % pour les grosses ; « nos devis partaient en 48 h » → **5–7 j depuis 2 ans**. À montrer dans l'app, à côté de chaque file.
4. **Créativité** : un agent qui **agit** (crée la demande, calcule le prix, envoie), multicanal (voix, WhatsApp, mail), et un client qui obtient son devis chiffré pendant la conversation.
5. **Paris et Lyon** traités tous les deux, visiblement (un client lyonnais dans la démo).
6. **Schéma IA** (10 pts) : construction (agents Claude Code, skills, script d'audit, tests de vérification) et produit (données → moteur de règles → agent LLM + outils → humain qui valide → outbox).

**Scénario de démo (2 min)** : un client Premium lyonnais écrit sur WhatsApp « toujours personne ?? » → l'agent l'identifie, voit l'intervention en attente de pièce, répond avec le créneau et signale le délai de 4 h dépassé → le client demande « et pour changer la machine, ça coûte combien ? » → **devis chiffré reçu dans WhatsApp**, accepté d'un clic → on bascule sur le cockpit : le devis accepté y apparaît, sa facture en retard a sa relance prête, son contrat arrive à échéance → proposition de renouvellement en 1 clic → barre d'impact. Le cas réel sera choisi par script sur les données (client présent à la fois dans le planning, dans les factures en retard et dans les renouvellements à 90 j).

## Planning (10h00 → 17h30)

| Heure | Personne A (backend / moteur) | Personne B (front / canaux) |
|---|---|---|
| 10h–11h30 | Extraction du moteur depuis `audit_brevane.py` + tests qui retrouvent les chiffres de la KB | Squelette Vite + FastAPI **déployé sur Hugging Face Spaces** |
| 11h30–13h30 | Outils de l'agent + boucle tool use Claude | Cockpit : `ActionCard`, files recouvrement et renouvellements |
| 13h30–15h | Générateur de devis client (chiffrage + page « J'accepte ») et factures à émettre + outbox | Console agent (chat + micro), files factures et devis |
| 15h–16h | WhatsApp Twilio (si tout le reste marche) | Barre d'impact, panneau « entretiens contre données », passe anti-slop |
| 16h–16h45 | Choix du cas de démo, test mobile, navigation privée | Schéma Mermaid + README |
| 16h45–17h30 | `check_submission.py`, enregistrement de la vidéo, dépôt BuilderBase | idem |

## Vérification

- `uv run pytest` : le moteur retrouve les chiffres de la KB (966 / 800 k€, 65 / 85 k€, 306 / 64 k€) à ±1 %, et l'identité client est testée sur un doublon SIRET connu et un client lyonnais. Le chiffrage d'un devis de réparation est testé à la main contre la grille 2026 (client sans contrat, client Confort).
- `curl` sur l'URL `.hf.space` : `/api/agent` avec « combien pour changer mon compresseur ? » → devis avec des lignes issues du catalogue ; « mon devis, vous l'avez envoyé ? » pour un client qui a un devis `a_envoyer` → bon statut et remontée dans la file ADV ; « je conteste, je suis sous contrat » → diagnostic sur la vraie facture et ticket comptable, sans avoir ; `/api/agent` avec « il arrive quand le technicien ? » pour un client du planning → réponse avec le vrai créneau ; `/api/actions?type=recouvrement` → cartes avec ID réels.
- WhatsApp : message depuis le téléphone de l'équipe → réponse du même agent (capture vidéo).
- Clic sur « Envoyer » → entrée dans l'outbox + mail ou WhatsApp reçu par le destinataire démo.
- Navigation privée, sur desktop et mobile (390 px) : zéro erreur console, aucun bouton mort, aucun `snake_case` affiché.
- `python3 scripts/check_submission.py --url <URL>` à 17h00.
