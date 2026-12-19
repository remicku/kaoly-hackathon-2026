# Ligne de débordement et app des employés : conception

Date : 19/12/2026 · Auteur : Personne A · Statut : à valider

## Pourquoi

Les clients de Brévane n'utiliseront jamais une page web. Ils appellent (44 % des demandes) ou écrivent aux boîtes SAV (13 %). Sur 93 113 appels du jeu de données, **13 795 n'ont pas été décrochés (15 %)** : quand tous les conseillers sont pris, le client tombe dans le vide.

L'app devient donc un vrai produit, **réservé aux employés**. Les clients n'y entrent jamais :
- **Téléphone.** Quand la ligne est pleine, l'IA décroche. Elle reconnaît le client et l'écoute. Elle peut donner une information simple tirée des données. Elle fait un récap, prépare un devis si on lui en demande un, puis remet le tout au conseiller, qui rappelle plus tard.
- **Mails.** L'IA prépare la réponse aux mails clients ; l'employé la relit et l'envoie (déjà construit).

## Objectifs

1. **Une seule app, pour les employés.** Plus de porte « Je suis un client », plus de choix de client à jouer, plus de chat client.
2. **Une vraie ligne téléphonique (Twilio Voice)** où l'IA décroche, parle et écoute en français.
3. **Un bouton « Appeler la ligne depuis le navigateur »** (Twilio Voice JavaScript SDK) : les juges appellent la vraie ligne avec le micro de leur ordinateur, sans téléphone. Toi, tu appelles avec ton téléphone pendant la présentation.
4. **La file Rappels.** Une carte par appel pris par l'IA : client identifié, motif, récap, transcription, devis préparé, numéro à rappeler, bouton « Traité ».
5. **La file Mails**, déplacée telle quelle dans l'app des employés.

## Non-objectifs

- Brancher un vrai standard (Aircall) qui détecte la ligne pleine. Dans la démo, **le numéro Twilio est la ligne de débordement** : en vrai, le standard y renverrait les appels quand tous les conseillers sont pris.
- Avoir un numéro français. Il faut des justificatifs et plusieurs jours : on prend un numéro américain du compte d'essai.
- Composer le rappel depuis l'app : « Rappeler » ouvre un lien `tel:`.
- Garder les rappels après un redéploiement : ils sont en mémoire, comme les tickets et les devis aujourd'hui.
- WhatsApp : retiré de l'interface. Le webhook existant reste dans le code, en sommeil (*mon choix*).

## Anti-objectifs (échec même si ça marche)

- **Des rappels ou des récaps inventés**, ou une file pré-remplie de faux appels. La file est vide tant que personne n'a appelé.
- **L'IA qui envoie un devis, promet un avoir, un échéancier ou un geste commercial au téléphone.** Au téléphone, elle prépare ; c'est le conseiller qui décide.
- **Un montant prononcé ou écrit dans le récap sans venir d'un outil.** Le garde-fou actuel s'applique aux répliques vocales comme au récap.
- **Un appel coupé par Twilio** parce que l'IA a mis plus de 15 s à répondre.
- **Une interface qui s'adresse au client.**

## Contraintes

- **Échéance** : le dépôt ferme le 19/12/2026 à 17 h 30. On livre dans cet ordre :
  1. l'app des employés (Rappels + Mails) ;
  2. la ligne Twilio ;
  3. le bouton navigateur.

  Chaque étape laisse l'app en état de marche.
- **Pile technique** : celle du projet. FastAPI, l'agent existant (`backend/agent/agent.py`, mêmes outils, même garde-fou) et React. Le SDK `@twilio/voice-sdk` est ajouté côté front, la bibliothèque `twilio` déjà présente côté back.
- **Configuration** par variables d'environnement uniquement. Nouvelles variables :
  - `TWILIO_VOICE_NUMBER` ;
  - `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET` ;
  - `TWILIO_TWIML_APP_SID`.
- **Webhooks Twilio** :
  - signature vérifiée comme pour WhatsApp (`PUBLIC_URL`, 403 sinon) ;
  - réponse en moins de 15 s ;
  - Twilio rejoue le webhook, donc chaque appel est identifié par son `CallSid`.
- **Code de B.** `frontend/src/App.tsx`, l'accueil, la navigation et `/bureau` sont à B. Ce changement les modifie : **à valider avec B avant de commencer**.
- Interface 100 % française, sans identifiant technique, avec des chemins relatifs uniquement.

## Approches envisagées

| | Ce que c'est | Pour | Contre |
|---|---|---|---|
| A | Ligne Twilio seule | Le vrai produit | Les juges doivent appeler un numéro américain ; file vide s'ils n'appellent pas |
| **B (retenue)** | A + appel de la même ligne depuis le navigateur (SDK Twilio Voice) | Les juges testent la vraie ligne sans téléphone, toi avec ton téléphone | Jetons d'accès, clé API et application TwiML en plus ; environ 1 h de plus, avec un risque de ne pas finir |
| C | A + simulation d'appel via le micro du navigateur, hors Twilio | Le moins cher | Ce n'est pas la vraie ligne |

**Tu as choisi B.**

## Conception

### Déroulé d'un appel

1. **`POST /api/voice/incoming`** (appel entrant, depuis un téléphone ou le navigateur). L'IA salue (« Brévane, bonjour. Tous nos conseillers sont occupés, je prends votre demande et un conseiller vous rappelle. ») puis écoute avec `<Gather input="speech" language="fr-FR" action="/api/voice/turn">`.
   - Elle cherche l'appelant par son numéro (`find_by_phone`).
   - Un appel depuis le navigateur n'a pas de numéro : l'IA demande le nom de l'établissement et la ville.
2. **`POST /api/voice/turn`** reçoit le texte reconnu (`SpeechResult`) et lance le tour de l'agent en tâche de fond, dans la session `voice:{CallSid}`, avec le canal `telephone`. Il répond tout de suite par `<Redirect>` vers `/api/voice/reply`.
3. **`POST /api/voice/reply`** attend la réponse jusqu'à environ 10 s.
   - Si elle est prête : `<Say language="fr-FR">` réponse `</Say>` puis un nouveau `<Gather>`.
   - Sinon : `<Pause length="1"/>` et `<Redirect>` vers lui-même. Twilio n'attend donc jamais plus de 15 s.
4. **Fin d'appel.** Le client raccroche. Ou il ne dit rien deux fois de suite (`<Gather>` sans parole) : l'IA dit « Un conseiller vous rappelle. Au revoir. » puis `<Hangup/>`. Même chose au plafond de 6 minutes. *(Mon choix : pas d'outil « terminer l'appel », le silence et le raccroché suffisent.)* Twilio appelle `POST /api/voice/status` (`statusCallback`, `completed`), qui crée la carte de rappel.

### L'agent en mode téléphone

- Nouveau canal `telephone` dans `AgentRequest`.
- Une consigne s'ajoute au premier tour : « appel pris en débordement ; réponses de deux phrases au plus, lisibles à voix haute ; ne promettez aucun rappel à heure fixe ; pour tout ce qui dépasse une information simple, dites qu'un conseiller rappelle ».
- `creer_devis` sur le canal `telephone` laisse toujours le devis **à valider**, sans e-mail. Le conseiller l'envoie après son rappel.
- Garde-fou des montants : inchangé. Une réplique bloquée est remplacée par « Je note, un conseiller vous rappellera pour ce point. »
- Claude indisponible (clé absente, erreur de l'API) : l'IA dit « Un conseiller vous rappelle », raccroche, et la carte porte la transcription et le ticket ouvert. Jamais de silence ni d'appel coupé.

### Le récap

- Il est fait à la fin de l'appel, par un appel Claude **sans outils**, à partir de la transcription et des sorties d'outils de la session.
- Il contient le motif (une ligne), un récap de 3 phrases au plus et ce qui reste à faire pour le conseiller.
- Il passe le même garde-fou des montants. En cas d'échec, la carte porte la transcription seule, avec « récap indisponible ».

### La carte Rappel

`backend/agent/callbacks.py`, en mémoire, accessible par `GET /api/rappels` et `POST /api/rappels/{id}/traite`. Une carte contient :
- l'heure de l'appel et sa durée ;
- l'origine : téléphone ou navigateur ;
- le numéro qui a appelé (jamais celui du jeu de données) ;
- le client identifié ou « non identifié » ;
- le motif et le récap ;
- la transcription, réplique par réplique ;
- le devis préparé, s'il y en a un, avec son lien `/devis/{id}` ;
- le ticket, s'il y en a un ;
- le statut : à rappeler ou traité.

### Appel depuis le navigateur

- `GET /api/voice/token` renvoie un jeton d'accès Twilio de courte durée (VoiceGrant sur `TWILIO_TWIML_APP_SID`). L'application TwiML pointe sur `/api/voice/incoming`.
- Le front charge `Device` (`@twilio/voice-sdk`), puis `device.connect()`.
- Pendant l'appel, le bandeau affiche l'état (« en ligne », « raccroché ») et un bouton « Raccrocher ».
- Si les variables Twilio manquent, la route renvoie 503 et le bouton reste caché.

### L'app des employés

- `/` : en-tête Brévane · Bureau, puis trois onglets : **Rappels**, **Mails**, **Cockpit** (l'espace de B).
- Un bandeau « Mode démo » affiche le numéro de la ligne, le bouton « Appeler depuis le navigateur » et deux ou trois noms de clients à donner à l'IA.
- Les routes `/client` et les composants de chat client (choix du client, chat, suggestions) sont supprimés.
- `Mails.tsx` est réutilisé tel quel.

```
Brévane · Bureau                     [Rappels 2] [Mails 5] [Cockpit]
Mode démo · ligne +1 … · [Appeler depuis le navigateur] · dites « Pizzeria Fratelli, Paris »
┌ À rappeler · Pizzeria Fratelli (Paris) · 14:02 · 2 min ───────┐
│ Motif : compresseur de chambre froide en panne                │
│ Récap : plus de froid depuis ce matin ; contrat Confort ;     │
│ devis de remplacement préparé, à valider.                     │
│ Devis DQ-… · 1 554,32 € HT (à valider)  [Voir]                │
│ [Rappeler]  [Transcription]  [Traité]                         │
└───────────────────────────────────────────────────────────────┘
```

## Laissé à celui qui construit

- **La voix française de Twilio** (`<Say>`) : n'importe quelle voix fr-FR disponible sur le compte.
- **Le découpage des fichiers** : `backend/agent/voice.py` pour les webhooks, `backend/agent/callbacks.py` pour la file, et des composants dans `frontend/src/bureau/`.
- **La mise en forme** : reprendre le style de `agent.css`, avec des cibles tactiles de 44 px et l'affichage mobile.

## À faire par toi (hors code)

- Dans Twilio :
  - acheter un numéro américain avec la voix (crédit d'essai) ;
  - créer une clé API (SID + secret) ;
  - créer une application TwiML : Voice URL `{PUBLIC_URL}/api/voice/incoming`, Status Callback URL `{PUBLIC_URL}/api/voice/status` ;
  - régler sur le numéro « A call comes in » → `/api/voice/incoming` et « Call status changes » → `/api/voice/status`.
- Mettre les quatre nouvelles variables, plus `ANTHROPIC_API_KEY` et `PUBLIC_URL`, dans `.env` et dans Railway.
- Avec un compte d'essai, Twilio diffuse un message avant l'appel, et peut limiter les appels aux numéros vérifiés : **à vérifier dans ta console**. Si les juges doivent appeler avec leur propre téléphone, il faut passer le compte en payant (quelques dollars). Le bouton navigateur, lui, marche avec le compte d'essai.
