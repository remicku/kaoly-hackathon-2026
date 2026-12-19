# Vidéo de démo Brévane 2.0 (< 2 min)

Voix : ElevenLabs, voix « Arthur » (anglais américain), un MP3 par scène dans `voice/`.
Texte et notes d'écran : [`script.json`](script.json).

```bash
cd video
python3 generate_voice.py               # régénère toutes les scènes
python3 generate_voice.py 03_phone      # une seule scène
```

Config dans `video/.env` (non versionné) : `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, `ELEVENLABS_OUTPUT_FORMAT`.

**Durée de la voix : 1 min 58 s.** Scènes collées (≤ 0,25 s entre elles), sinon on dépasse 2 min.

---

## Script et plans à filmer

Tournage : 1920×1080, navigateur zoomé à 110–125 %, URL visible dans la barre au moins une fois. Ouvrir chaque page une fois avant d'enregistrer (pas de chargement à l'écran). Filmer chaque écran en une prise lente (2–3 s sur chaque chiffre), puis caler sur la voix au montage. Commencer par l'appel téléphonique, le plus susceptible de devoir être refait.

### 1 · Accroche — `01_hook.mp3` (19,8 s)

> Brévane repairs commercial refrigeration and kitchens for restaurants in Paris and Lyon. Since October, it has been under court safeguard, and the administrator denied the two hires it asked for. One call in seven is never picked up. Nine hundred sixty-six overdue invoices, eight hundred thousand euros, were never even reminded.

**À l'écran (montage, pas de capture)** : 3 cartons — « Court safeguard since Oct 14, 2026 » · « 1 call in 7 never picked up » · « 966 invoices never reminded — €800,434 ». Optionnel : plan de cuisine de restaurant.

### 2 · Promesse — `02_promise.mp3` (14,5 s)

> Its president told us: if AI can do the work of the two people I can't recruit, I'll sign tomorrow. So we built Brévane 2.0, live, on the real data. The AI understands and writes; every amount, date and contract comes from a rules engine.

**À l'écran** : carton citation — *"If AI can do the work of the two people I'm not allowed to recruit for the call center, I'll sign tomorrow." — President*. Puis nouvel onglet : taper `brevane-production.up.railway.app`, l'app s'ouvre sur **Call-backs**.

### 3 · Ligne téléphonique, demande d'intervention — `03_phone.mp3` (17,6 s)

> When every advisor is busy, the AI answers the overflow line: from a real phone, at the number on screen, or with the call button built into the app. A restaurant reports a breakdown. The AI finds the machine, checks the contract, gives the guaranteed deadline and the price, and leaves the advisor a call-back card.

**À l'écran** :
1. Carton : « Call the AI from any phone: **+1 (628) 239-9340** » (idéalement, gros plan d'un vrai téléphone qui compose le numéro).
2. Carton : « Or one click in the app » sur le bouton vert (en bas à gauche) → **Call**.
3. Dire : *"Hi, this is Sushi Kumo in Nanterre. Our walk-in cold room in the kitchen stopped cooling, and we have fish inside."* (contrat Premium, chambre froide Kalda : l'IA doit répondre urgent, inclus au contrat, avec une échéance). Garder 3–4 s de la voix de l'IA sous la narration.
4. Raccrocher → ouvrir la nouvelle carte dans **Call-backs** (demande, résumé, transcription).

Depuis un téléphone perso, le numéro n'est pas au fichier : l'IA demande le nom du restaurant, c'est normal.

### 4 · Boîte de réception — `04_inbox.mp3` (10,6 s)

> An e-mail asks when the technician is coming. One click drafts the reply from the customer file: Friday afternoon, and the part hasn't arrived yet. The employee rereads it, and sends.

**À l'écran** : **Inbox** → premier e-mail → **Prepare reply** → le brouillon (vendredi 5 décembre, 13 h 30–15 h 30, pièce pas arrivée) → **Send**. Puis 2 s de **Customer file** (taper `Fratelli Paris 15`).

### 5 · Travail du matin — `05_morning.mp3` (13,9 s)

> Every morning, the engine builds the work queues, like three hundred and five invoices to issue before the six-week limit. Payment reminders and renewal offers go out on their own, from fixed templates. A quote priced by the AI waits for a person to approve it.

**À l'écran** : **Invoices to issue** (compteur 305 visible) → première carte → la page facture `/facture/…` → **Renewals** : panneau du haut + une ligne « Sent automatically » ouverte → **Quotes to send** : un devis de l'IA avec le champ nom et **Approve and send** (ne pas cliquer).

### 6 · Ce que le moteur voit — `06_sees.mp3` (14,1 s)

> And the engine sees what nobody had time to see. This week, forty-three visits need attention: a part still in the warehouse, or not in stock at all. And three thousand eight hundred machines are due a leak check: over five hundred thousand euros of billable work.

**À l'écran** : **Planning** → jeu. 3 → **Only visits that need attention** → une visite dont la pièce n'est pas en stock (compteurs entrepôt et camion) → **Checks & warranties** : compteurs 3 818 machines / 507 k€.

### 7 · Impact et prix — `07_impact.mp3` (17,7 s)

> The CFO believes customers pay in fifty days. The data says seventy-three. Bringing that back to fifty frees over a million euros of cash, plus around half a million a year no longer lost. Our price: two thousand five hundred dollars a month. The first invoice queue alone pays for two years of it.

**À l'écran** : **Morning brief** → défiler jusqu'à **What people say vs what the data shows**, s'arrêter sur la ligne DSO (50 → 73). Puis carton : « €1M+ cash freed · ~€0.5M/year · $2,500/month ».

### 8 · Clôture — `08_close.mp3` (9,6 s)

> Built in one day by two people and a team of Claude Code agents, with every figure tested against the raw data. Brévane couldn't hire. So we gave its office a second pair of hands.

**À l'écran** : `docs/assets/ai-orchestration-chart.png` (zoom lent), puis carton final : logo + URL + « Forward Deployed Builders ».

---

## À vérifier avant de tourner

- Les chiffres à l'écran (créneau du vendredi, 305 factures, 43 visites, 3 818 machines) viennent du README racine : les vérifier sur l'app en ligne.
- Le README racine (section 4) annonce encore 790 €/mois et l'argument « sous le seuil de 10 k€ de l'administratrice » : à aligner sur 2 500 $/mois.
