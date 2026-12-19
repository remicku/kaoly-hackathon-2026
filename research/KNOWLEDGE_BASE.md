# Base de connaissance — Brévane 2.0 (Kaoly Hackathon 2026)

> Document d'équipe : tout ce qu'on sait sur le sujet, l'entreprise, les données, les problèmes chiffrés et les leviers.
> **Chaque chiffre est reproductible** : `python3 research/audit_brevane.py [section]` (bibliothèque standard Python, ~4 s).
> Sections du script : `validation facturation contrats service fluides garanties retours appels devis creances messageries organisation prospects`.
> Données : export du 01/12/2026, historique 01/12/2024 → 30/11/2026 + semaine planifiée 01–05/12/2026. **100 % synthétiques** : ne jamais contacter une personne ou une entreprise du jeu de données.

---

## 0. L'essentiel en 60 secondes

- **Le sujet** : construire « Brévane 2.0 », un logiciel **déployé en ligne** qui change la façon dont tourne une PME française de 150 personnes en procédure de sauvegarde. Pas de catégories imposées. L'idée qui guide tout : *le technicien français qui ne parle pas anglais et répare des frigos depuis sa camionnette*.
- **L'entreprise** : Brévane Froid & Cuisine, deux sites qui ne se parlent pas. **Paris** (Sellsy, Sage, appli terrain depuis juin 2025) et **Lyon** (EBP, **bons papier** ressaisis). **14,5 M€ de chiffre d'affaires**, une perte de 660 k€ prévue en 2026, ni embauche ni licenciement autorisés. Le tribunal attend **≈ 1 M€/an de résultat en plus** et de la trésorerie dès le 1er semestre 2027.
- **Le constat central** : l'entreprise **connaît toutes ses règles** (tarifs, périmètre des contrats, garanties, contrôles des fluides, renouvellements). Mais **personne ne les applique au moment de l'action**, et chaque fuite d'argent vient de là. Brévane 2.0, c'est appliquer la bonne règle au bon moment, pour la personne qui agit.
- **Les 5 chiffres les plus forts**, tous vérifiés :
  1. **800 k€ de factures en retard jamais relancées**. Le délai de paiement réel est de **72 jours** (le directeur financier croit 50) ; revenir à 50 jours libérerait **≈ 1,06 M€** de trésorerie, une fois.
  2. **Renouvellement des contrats** : **84 % avec la proposition, 33 % sans**. 173 contrats ont été perdus **sans que la proposition soit envoyée**, soit 237 k€/an. 65 contrats arrivent à échéance dans les 90 jours (85 k€/an).
  3. **Contrôles réglementaires des fluides** : 3 552 équipements de clients sans contrat sont en retard ou jamais contrôlés. Cela représente **≈ 473 k€/an au tarif officiel**, et 1 084 appels réclament déjà une attestation.
  4. **Interventions non facturées** : 9,3 % des interventions papier à Paris, 8,6 % à Lyon, **1,8 % avec l'appli**. **≈ 64 k€ sont encore facturables tout de suite** (interventions de moins de 6 semaines).
  5. **Lyon facture à tort ses clients sous contrat** : 605 factures, 92 k€ HT, et **421 contestations** (100 % lyonnaises). Sur Teams, l'équipe demande **76 fois** « on facture le déplacement aux clients Confort ou pas ? ».

---

## 1. Le hackathon

| | |
|---|---|
| **Date** | Samedi 19/12/2026, Albert School, 18 rue de Paradis, Paris 10e |
| **Fenêtre de construction** | **10h00 → 17h30** (dépôt fermé à 17h30). Gel conseillé à 17h00 |
| **Équipes** | 2 personnes, 40 à 50 équipes, un seul classement sans catégories |
| **Prix** | 1er : vols pour San Francisco · 2e : un Mac mini chacun · 3e : 300 € chacun |
| **Jugement** | 17h35–19h : vérification automatique (un agent IA inspecte le dépôt et l'URL) + binômes de juges. 19h–20h15 : finale (3 min de démo + 2 min de questions) pour 8 à 10 équipes |

**Notation (100 points)**
- **35** : démo, clarté et preuve en ligne. Le produit tourne sur les vraies données Brévane.
- **30** : valeur métier réelle, sous la contrainte « ni embauche ni licenciement ».
- **25** : créativité. Aller au-delà du chatbot sur fichiers CSV ou du tableau de bord.
- **10** : schéma d'utilisation de l'IA (comment on a construit avec l'IA + architecture IA du produit) et vérification du code.
- **Bonus explicite** : confronter ce que disent les entretiens à ce que montrent les données (voir §5).

**Disqualification immédiate**
- Une appli qui ne tourne qu'en local.
- Des résultats codés en dur présentés comme du calcul en direct (faux chargements, faux chiffres).
- Un projet commencé avant 10h.
- Une équipe incapable d'expliquer son architecture.

**5 éléments à déposer sur BuilderBase**
1. Nom de l'équipe.
2. Dépôt GitHub public.
3. **URL de l'appli en ligne** (testable en un clic, sans connexion, ou avec un accès démo visible).
4. Lien de démo : vidéo d'environ 2 min, captures ou diapositives.
5. Schéma d'utilisation de l'IA : en image sur BuilderBase **et** intégré au README (Mermaid, SVG ou PNG).

L'URL en ligne, le lien de démo et le schéma vont **en haut du README**. Le modèle à suivre est `templates/CASE-STUDY-TEMPLATE.md`. À 17h00, lancer `python3 scripts/check_submission.py --url <URL>`.

**Ce qui gagne rarement** : un « chat avec tes fichiers », un tableau de bord statique, des maquettes ou des faux chiffres, une interface de développeur pour un technicien.
**Ce qui est encouragé** : les API externes (météo et canicule, itinéraires, SIRET, WhatsApp, SMS, voix), la réglementation française, l'interface en français.

---

## 2. L'entreprise

### 2.1 Identité et histoire
- **Brévane Froid & Cuisine SAS** installe, entretient et dépanne le froid commercial (chambres froides, vitrines, armoires, machines à glaçons) et les cuisines professionnelles (lave-vaisselle, fours, hottes). Ses clients sont des restaurants, cafés, boulangeries, hôtels, cantines et supérettes.
- **1994** : fondation à Gennevilliers. **2015** : la fille du fondateur reprend la direction. **Avril 2023** : rachat de Rhône Froid Service à Vénissieux (Lyon, 22 personnes), **jamais intégré** (outils, bases clients et méthodes séparés).
- **150 salariés** au 01/12/2026 :
  - Gennevilliers : 117 personnes, dont 48 techniciens, 11 installateurs et 11 au service client (dont 1 intérimaire).
  - Vénissieux : 33 personnes, dont 20 techniciens et 1 personne au service client.
  - 10 départs en 2 ans, **tous des techniciens**, et non remplacés.

### 2.2 Deux mondes séparés

| | Paris / Gennevilliers | Lyon / Vénissieux |
|---|---|---|
| Fichier clients | Sellsy (`CLI-xxxxx`) | EBP (`411LYxxxx`) |
| Facturation | Sage 100 (`FA…`) | EBP (`LY-F…`) |
| Comptes-rendus d'intervention | **Appli mobile depuis le 02/06/2025** (papier avant) | **Bons papier** photographiés ou rapportés le vendredi, puis ressaisis dans Excel |
| Planning | Appli et Excel, Teams #dispatch-idf | Excel et tableau blanc, WhatsApp, Teams #dispatch-lyon |
| Techniciens | Matricule (`E111`) | Initiales à 3 lettres. **LMA et DDE désignent chacune 2 techniciens** |
| Contrats | Gérés par Paris | Lyon ne les voit pas toujours |

### 2.3 Finances
| k€ | 2024 | 2025 | 2026 (prévision) |
|---|---|---|---|
| Chiffre d'affaires | 12 210 | 13 080 | 14 150 |
| Résultat d'exploitation avant amortissements | 120 | 50 | **−50** |
| Résultat net | −180 | −410 | **−660** |
| Créances clients | 2 310 | 2 640 | **3 470** |

- Il reste 2,1 M€ à rembourser sur le prêt du rachat de Lyon.
- La banque **n'a pas renouvelé le découvert de 800 k€** au 30/09/2026.
- La **procédure de sauvegarde est ouverte depuis le 14/10/2026**. Ce n'est pas une faillite : les salaires et les fournisseurs actuels sont payés.
- Le directeur financier n'a **pas de comptabilité analytique par site**.

### 2.4 Contraintes fixées par le tribunal (à ne jamais oublier dans une proposition)
- **Aucune embauche** (pas de remplacement, pas d'intérimaire en plus) sans l'accord de l'administratrice judiciaire, Me Claire Dorval. Les 2 recrutements demandés (service client, administration des ventes) ont été **refusés**.
- **Aucun licenciement** : c'est l'engagement de la PDG.
- **Aucun investissement de plus de 10 k€** sans accord.
- **Plan de redressement à rendre avant le 30/06/2027** : retour à l'équilibre, soit **≈ +1 M€/an de résultat net**, et de la **trésorerie dès le 1er semestre**.

### 2.5 Ce que la PDG demande (réunion de direction du 19/11/2026)
1. **Où perd-on de l'argent, chiffré ?** → §6
2. **Qu'est-ce qui peut changer dès janvier sans embaucher ?** → §7
3. **L'IA peut-elle absorber la charge du service client et de l'administration des ventes ?** → §6.6, §6.7 et §8

Ses mots : *« Je ne veux pas un énième outil que personne n'ouvre. Mes techniciens ont 45 ans de moyenne et un téléphone. »*

---

## 3. Règles métier (ce que tout agent ou outil doit appliquer)

**Tarifs hors contrat 2026**

| | Paris | Lyon |
|---|---|---|
| Déplacement (forfait) | 79 € HT | 69 € HT |
| Main d'œuvre | 92 €/h HT | 86 €/h HT |
| Contrôle d'étanchéité (forfait) | 145 € HT | 135 € HT |

- La main d'œuvre est facturée **par demi-heure entamée, avec 1 h minimum**.
- Les pièces sont facturées au prix de vente catalogue (`stock/catalogue_pieces.csv`).
- La visite avant devis est gratuite.
- ✅ Ce modèle **reproduit au centime plus de 95 % des factures existantes**. On peut donc s'en servir pour valoriser des écarts.

**Contrats de maintenance**

| | Essentiel | Confort | Premium |
|---|---|---|---|
| Prix annuel HT | 480 € + 60 €/équipement | 890 € + 110 €/équipement | 1 450 € + 190 €/équipement |
| Visites préventives par an | 1 | 2 | 2 |
| Déplacement (dépannage) | inclus | inclus | inclus |
| Main d'œuvre (dépannage) | **facturée** | incluse | incluse |
| Pièces (dépannage) | facturées | **facturées** | incluses |
| Délai d'intervention garanti | 48 h ouvrées | 24 h ouvrées | **4 h** (panne urgente, P1) |
| Contrôle d'étanchéité | inclus | inclus | inclus |
| Portail client | non | non | oui |

- **Périmètre** : le contrat ne couvre **que les équipements qui lui sont rattachés** dans le parc (`parc_equipements.contrat_id`, la référence officielle).
- **Visite de retour** : le déplacement n'est **jamais** refacturé. La main d'œuvre du retour n'est facturée **qu'aux clients sans contrat**. Les pièces suivent la formule du contrat.
- **Client absent** : un client sans contrat paie le déplacement, un client sous contrat ne paie rien.
- **Renouvellement**
  - Contrats signés avant 2023 : renouvellement tacite.
  - Contrats signés depuis le 01/01/2023 : **renouvellement exprès**. Le contrat **s'arrête** si le client ne signe pas, et c'est au gestionnaire des contrats d'envoyer la proposition **au moins 1 mois avant l'échéance**.
- **Facturation** : le contrat est facturé une fois par an, d'avance. Les interventions sont facturées au plus tard à la fin du mois. **Une intervention non facturée 6 semaines après le passage ne l'est jamais.**
- **Remise** : les commerciaux peuvent accorder jusqu'à 10 %. Les contrats actifs sont en médiane à −1,2 % de la grille, donc il n'y a pas de levier tarifaire.

**Garanties fabricant**
- Durée : 24 mois après la mise en service pour Polarys, Glacéo et Vulcane ; 12 mois pour Frigonord, Thermaline, Inoxa et Kalda.
- **La demande doit partir dans les 60 jours** qui suivent le remplacement de la pièce.
- Le fabricant rembourse le **prix d'achat de la pièce et un forfait de 65 € HT** de main d'œuvre.
- **Exclus** : les consommables (fluide, filtres, joints, sondes, thermostats universels, contacteurs, condensateurs).
- Mode de dépôt : un portail pour Polarys (5 min) ; des formulaires PDF pour Glacéo, Vulcane et Kalda ; un e-mail au distributeur pour Frigonord et Thermaline ; un portail pour Inoxa, **dont les identifiants sont partis avec Martine en 2024**.
- Personne n'est chargé de repérer les pièces sous garantie.

**Contrôles réglementaires des fluides frigorigènes**
- Calcul : tonnes équivalent CO2 = charge (kg) × pouvoir de réchauffement du fluide ÷ 1 000. Valeurs : R404A 3 922, R134a 1 430, R452A 2 140, R449A 1 397, R290 3, R744 1.
- **Au-delà de 5 t** : contrôle d'étanchéité tous les 12 mois. **Au-delà de 50 t** : tous les 6 mois.
- L'obligation pèse sur le client, mais Brévane s'engage à faire ces contrôles pour **tous ses clients sous contrat**. Pour les autres, c'est une vente au tarif ci-dessus.
- Chaque contrôle doit figurer dans un registre, que la DREAL peut contrôler.

**Procédure de dépannage (2019, jamais mise à jour)**
- Prise d'appel, ticket dans Excel, priorité **P1** (même jour), **P2** (24 h) ou **P3**.
- Le planificateur choisit le technicien « à l'œil ».
- En cas de pièce manquante : commande, puis visite de retour.
- **Kit camion 2019** : 36 références (thermostats, joints, sondes, filtres, fluide, quelques ventilateurs, résistances et détendeurs Frigonord ou Inoxa).

---

## 4. Les données

### 4.1 Fichiers (20 fichiers bruts en français et 28 documents traduits en anglais dans `data/context-en/`)

| Domaine | Fichiers | Volume |
|---|---|---|
| Interventions | `interventions_idf.csv` (`,`), `interventions_lyon.csv` (`;` + BOM), `interventions_planifiees.csv` (semaine du 1er au 5 déc.), `pieces_utilisees.csv` | 41 277 + 12 942 + 190 + 9 128 |
| Facturation | `factures_idf_sage.csv`, `factures_lyon_ebp.csv` (`;` + BOM) | 31 663 + 9 661 |
| Clients, contrats, parc | `clients_idf_sellsy.csv`, `clients_lyon_ebp.csv` (`;`), `contrats_maintenance.csv`, `parc_equipements.csv` | 4 152 + 1 229 + 1 675 + 28 580 |
| Stock | `catalogue_pieces.csv`, `stock_magasins.csv`, `stock_vehicules.csv`, `garanties_constructeur.csv` | 571 + 571 + 2 480 + 84 |
| Commercial | `devis.csv` | 4 864 |
| RH | `salaries.csv`, `planning_techniciens.csv` | 160 + 30 817 |
| Communication | `appels_aircall.csv`, `courriels.jsonl` (7 boîtes partagées), `teams.jsonl` (7 canaux) | 93 113 + 37 462 + 10 830 |

### 4.2 Pièges de lecture (vérifiés)
- **Fichiers lyonnais** : séparateur `;`, encodage `utf-8-sig`, nombres au format `1 140,00`, dates au format `jj/mm/aa` **ou** `jj/mm/aaaa`, durées au format `1h16` **ou** en minutes.
- **`parc_equipements.charge_kg`** : virgule décimale pour les lignes lyonnaises.
- **1 721 factures d'intervention lyonnaises n'ont pas de référence de bon.** Il faut les **rapprocher par client et par date** : 1 610 se rapprochent, dont 1 530 au montant exact. Sans ce rapprochement, on surestime la non-facturation lyonnaise d'un facteur 2 à 3.
- **Contrats actifs** : `date_fin` est vide. L'échéance se calcule à partir de `dernier_renouvellement` (ou `date_debut`) plus un an.
- **SIRET vides** : 28 côté Sellsy et 96 côté EBP. Il faut les exclure avant de chercher les doublons, sinon ils forment un faux gros groupe de doublons.
- **`pieces_utilisees.origine`** contient aussi `commande_fournisseur`, une valeur non documentée dans le schéma.
- **Initiales** : une même initiale peut désigner un technicien et quelqu'un du bureau. Par exemple MFR est à la fois la planificatrice et un technicien, et LDU un technicien et un magasinier.

### 4.3 Qualité des données (problèmes à traiter dans tout produit)
- **Lyon, sur 12 942 bons** :
  - 6 441 n'ont pas de nom de client ;
  - 5 978 décrivent le matériel en texte libre (« le frigo cuisine ») ;
  - 3 911 n'ont pas de priorité ;
  - 4 577 n'ont pas de canal d'entrée.
- **Paris** :
  - 430 durées sur site sont négatives ;
  - 6 714 dépannages ont un code panne vide ou « AUTRE » (27 %) ;
  - 2 480 interventions n'ont pas d'identifiant d'équipement ;
  - 2 938 visites de retour ne sont pas reliées à leur intervention d'origine.
- **Clients** :
  - **53 numéros SIRET en double dans Sellsy (106 comptes).** Dans 51 cas, l'historique est réparti sur les 2 comptes ; dans 14 cas, le contrat est sur un compte et les interventions sur l'autre.
  - **37 clients lyonnais ont été recréés dans Sellsy**, tous avec un code postal 69.
  - Les 22 chaînes ont 337 comptes (un par restaurant).
- **Appels** : 42,5 % ne sont pas rattachés à un client, et 50 % des appels décrochés ont un motif vide ou « autre ».

### 4.4 Validation : les données recollent avec les comptes officiels
- **Chiffre d'affaires reconstitué** (déc. 2025 → nov. 2026) : **14,49 M€ HT**, dont Paris 11,49 M€ et Lyon 2,99 M€. La prévision du directeur financier est de 14,15 M€.
- **Créances non réglées** : **3,44 M€ TTC**, contre 3,47 M€ au bilan du 30/11/2026.
- On peut donc présenter les chiffres tirés des données comme fiables.

---

## 5. Entretiens contre données (le bonus explicite du jury)

| Qui | Ce qu'il dit | Ce que montrent les données | Verdict |
|---|---|---|---|
| PDG | « Je suis sûre qu'on facture tout » | 9,3 % des interventions papier à Paris et 8,6 % à Lyon ne sont jamais facturées ; 1,8 % avec l'appli | ❌ |
| Directeur financier | « Délai de paiement autour de 50 jours » | **≈ 72 jours** | ❌ |
| Directeur financier | « Les chaînes ne paient pas à 45 jours » | Médiane de **102 jours** après facture (35 pour les indépendants) | ✅ |
| Directeur financier | « Contestations des clients sous contrat facturés à tort à Lyon » | 421 contestations, **toutes lyonnaises** ; 605 factures et 92 k€ facturés à tort | ✅ |
| Directeur financier | « Les mêmes clients existent 2 ou 3 fois » | 53 SIRET en double dans Sellsy, 37 clients lyonnais recréés à Paris | ✅ |
| Directeur des opérations | « Réparé à la 1re visite : 80 % » ; en réunion de direction : « une panne sur 5 demande un retour » | **69 %** à Paris comme à Lyon : 31 % des pannes demandent un retour | ❌ |
| Planificateur Paris | « On répare 9 pannes sur 10 au 1er passage » | 69 % | ❌ |
| Directeur des opérations et technicien senior | « Le kit de 2019 n'a pas les bonnes pièces » | **95 % des pièces manquantes ne sont pas dans le kit.** En tête : cartes de régulation, électrovannes, compresseurs, pompes, ventilateurs électroniques | ✅ |
| Directeur des opérations | « L'été, on saute des visites préventives » | De juin à septembre, les préventives baissent de 30 à 40 % par rapport au printemps, alors que les dépannages culminent en juillet (3 194 sur 2 ans, contre ≈ 1 800 pour un mois d'hiver) ; il n'y a aucune préventive de décembre à février | ✅ |
| Responsable du service client | « Le lundi de 8h à 10h, on perd 1 appel sur 3 » | **32 %** | ✅ |
| Responsable du service client | « La moitié des appels, c'est "quand arrive le technicien ?" » | **Au moins 25 %** des appels décrochés (motif et notes). 44 % des mails reçus par le service client sont des relances | 〜 exagéré, mais énorme |
| Responsable du service client | « Le motif d'appel n'est pas rempli » | 30 % vides et 20 % « autre » | ✅ |
| Conseillère du service client | « Une demande sur 5 arrive par mail ou WhatsApp » | 22,7 % | ✅ |
| Conseillère du service client | « Les clients Premium appellent quand même au lieu d'utiliser le portail » | 7,4 % seulement passent par le portail | ✅ |
| Planificatrice Lyon | « On facture le déplacement à des clients Confort » | Confirmé, et la question revient 76 fois sur Teams | ✅ |
| Planificatrice Lyon | « Deux paires de techniciens ont les mêmes initiales » | Exactement **LMA et DDE** | ✅ |
| Acheteuse | « On rate la moitié des garanties » | **70 % ratées** (30 % réclamées) ; Inoxa 9 %, Polarys 52 % | ❌ c'est pire |
| Chargée de recouvrement | « Les petites factures, je n'y arrive jamais » | 57 % des petites factures en retard sont relancées, contre 61 % des grosses | 〜 peu de différence |
| Commercial | « Nos devis partaient en 48 h » ; en réunion de direction : « on est passé de 2 jours à une semaine » | Médiane de **5 à 7 jours sur toute la période**, sans dégradation visible depuis 12/2024 (pics l'été) | ❌ le problème est ancien |
| Commercial | « Je ne vois pas les clients sans contrat qui ont 3 pannes par an » | **1 887** clients actifs dans ce cas, dont 905 avec au moins 5 pannes | ✅ |
| Administration des ventes | « Les demandes de devis des techniciens, je les découvre une semaine plus tard » | Le devis part **8 jours** après le passage du technicien (médiane) | ✅ |
| Responsable qualité | « À Lyon, un tiers des charges de fluide ne sont pas renseignées » | **37,6 %**, contre 5,9 % à Paris | ✅ |
| Responsable qualité | « On ne propose jamais le contrôle aux clients sans contrat » | **Faux** : environ 600 par an sont vendus à Paris. Mais 3 552 équipements sans contrat restent en retard ou jamais contrôlés | 〜 |
| Directeur de Lyon | « Lyon est plus rentable que Paris à effectif égal » | Chiffre d'affaires par technicien de 150 k€ contre 239 k€ ; 1,6 intervention par jour travaillé contre 2,1 | ❌ |
| Directeur de Lyon | « Deux fois moins de visites de retour qu'à Paris » | 34 % contre 33,5 % : identique | ❌ |
| Directeur de Lyon | « Paris crée des doublons de nos clients » | 37 clients lyonnais recréés dans Sellsy | ✅ |

---

## 6. Les problèmes, chiffrés

### 6.1 Interventions non facturées (`facturation`)
- **Paris** :
  - 944 interventions sont définitivement perdues (plus de 6 semaines), soit **206 k€ en 2 ans** (150 k€ en 2025, 42 k€ en 2026).
  - Le taux de perte est de **9,3 % avec le papier** et de **1,8 % avec l'appli**. L'appli divise les pertes par 5 et ramène la facturation de 16 à 2 jours.
  - Le reste vient surtout d'**erreurs de périmètre** : dans 239 cas, un contrat a été appliqué à un équipement qu'il ne couvre pas.
- **Lyon** :
  - **733 bons sont perdus (8,6 %), soit 151 k€ en 2 ans** (82 k€ en 2025, 65 k€ en 2026).
  - Le taux est **le même quel que soit le technicien, le canal ou le type de matériel**. C'est donc une fuite du circuit, pas une faute individuelle.
  - Il faut 8 jours en médiane pour ressaisir un bon, puis 15 jours pour facturer. 137 factures sont parties après la limite des 6 semaines.
- **Encore facturable aujourd'hui** (interventions de moins de 6 semaines) : **Paris 110 bons (27 k€) + Lyon 196 bons (38 k€), soit ≈ 64 k€**.
- **Paris sait facturer les contrats** : 98,7 % des interventions sous contrat sont facturées selon les règles.

### 6.2 Lyon facture à tort ses clients sous contrat (`facturation`)
- **605 factures, 92 k€ HT** : le déplacement ou la main d'œuvre ont été facturés alors que le contrat les inclut.
- Répartition par formule : Confort 252, Essentiel 232, Premium 121.
- **421 mails de contestation**, tous sur des factures lyonnaises ; 312 correspondent exactement aux factures repérées.
- Le service comptable met **8 jours en médiane** pour répondre, et 52 % de ces mails n'ont **aucune réponse écrite**.
- **293 factures surfacturées n'ont pas été contestées (43 k€)**. Ce sont des clients qui ont trop payé : un risque juridique et de confiance.
- **Cause racine** : Lyon ne voit pas les contrats, qui sont gérés par Paris. Sur Teams #lyon, la question « on facture le déplacement aux clients Confort ou pas ? » revient **76 fois**.

### 6.3 Contrats perdus faute de proposition (`contrats`)
- Sur 562 échéances en renouvellement exprès sur la période : **83,6 % de renouvellement quand la proposition est envoyée, 32,9 % sans**.
- **223 contrats sont arrivés à échéance sans renouvellement (306 k€/an)**, dont **173 qui n'ont jamais reçu la proposition (237 k€/an)**.
- Quand elle est envoyée, la proposition part 29 jours avant l'échéance en médiane, et **158 fois à moins d'un mois**, contre la règle.
- **À traiter maintenant** : 10 contrats à renouveler sous 30 jours (13,6 k€), **65 sous 90 jours (85 k€)**, 136 sous 180 jours (188 k€).
- S'y ajoutent 129 contrats tacites résiliés par les clients (171 k€/an).

### 6.4 Délais promis non tenus et visites préventives manquées (`service`)
- **Clients Premium, panne urgente** : **52 % des interventions dépassent les 4 h promises**. Le délai médian (4,4 h ouvrées) est le **même que pour un client sans contrat** (4,8 h). Le planning ne tient pas compte du contrat.
- **Confort, demandes non urgentes (P3)** : **83 % dépassent les 24 h ouvrées promises**. Essentiel en P3 : 47 % dépassent 48 h. La priorité P1/P2/P3 écrase le délai prévu au contrat.
- **Pannes urgentes traitées le jour même** : 46 % au total, 76 % pour celles reçues en semaine avant 14h.
- **Visites préventives** (contrats actifs, sur 12 mois) : 334 visites dues sur 1 911 n'ont pas été faites (17,5 %), et **113 contrats n'ont eu aucune visite**.
  - Il n'y a aucune préventive de décembre à février.
  - De juin à septembre, elles baissent de 30 à 40 % par rapport au printemps, alors que les dépannages culminent en juillet (3 194 sur 2 ans, contre ≈ 1 800 pour un mois d'hiver).

### 6.5 Visites de retour et kit camion (`retours`)
- **69 % des pannes sont réparées dès la première visite**, à Paris comme à Lyon. À Paris, sur 24 191 dépannages, 5 916 se terminent par « pièce à commander ». Il y a une visite de retour pour 3 dépannages.
- **95 % des pièces manquantes ne sont pas dans le kit de 2019.**
- **50 références couvrent 70 % des pièces manquantes** (30 références couvrent 58 %, 100 en couvrent 85 %). Familles en tête :
  - cartes de régulation : 315 ;
  - électrovannes : 267 ;
  - compresseurs : 200 ;
  - pompes de vidange : 181 ;
  - ventilateurs électroniques d'évaporateur : 113 ;
  - ventilateurs de condenseur : 105.
- **Visites de retour à Paris : 8 479 en 2 ans, ≈ 7 300 h de technicien par an (≈ 4,5 équivalents temps plein)**, dont la moitié en trajet.
  - Le client attend **4 jours** en médiane avant le retour.
  - Le déplacement de retour n'est jamais refacturé.
- **Rechutes** : 14,6 % des pannes marquées « résolu » reviennent sur le même équipement en moins de 30 jours.
- **Stock** : dans les camions, 1 461 lignes sur 2 480 sont sous la cible du kit et 608 sont vides. Au magasin de Vénissieux, 552 références sur 571 sont à zéro. Sur Teams #magasin, « encore pas de X dans le camion… » revient 672 fois.
- **Réparé à la 1re visite selon l'expérience** : 72 % pour les seniors, 69 % pour les confirmés, 64 % pour les juniors. Le savoir est dans la tête des anciens, et 54 000 comptes-rendus en texte libre ne sont pas exploités.

### 6.6 Service client saturé (`appels`, `messageries`)
- **Appels** : 93 113 en 2 ans. **14,8 % ne sont pas décrochés** ; **32 % le lundi de 8h à 10h** ; **48 % après 18h**.
- **Au moins 25 % des appels décrochés sont des demandes de suivi.** Notes les plus fréquentes : « tech en retard », « demande quand passe le tech », « attend pièce », « où en est la pièce ? », « client relance, pas de date ».
- **12 242 rappels en moins de 4 h**, dont 8 951 juste après un appel manqué. Un appel manqué en génère d'autres.
- **Mails** :
  - **44 % des mails clients** de sav@ et sav-lyon@ sont des relances (« Toujours personne », « ?? technicien »).
  - ≈ 60 % des fils n'ont pas de réponse écrite (une partie est peut-être traitée par téléphone).
- 42,5 % des appelants ne sont pas identifiés, d'où la minute perdue à chercher le client à chaque appel.
- **1 084 appels réclament une attestation de contrôle des fluides** : la demande pour ce service existe déjà.

### 6.7 Devis lents (`devis`)
- Le délai médian entre la demande et l'envoi est de **5 à 7 jours**, **stable depuis 2 ans**, avec un pic l'été.
- **Taux d'acceptation selon le délai d'envoi** : **42 % en 2 jours ou moins**, 34 % entre 3 et 6 jours, 32 % entre 7 et 13 jours, **27 % au-delà de 14 jours**. L'écart se retrouve dans chaque type de devis :

| Type de devis | Envoyé en ≤ 2 j | Envoyé en > 2 j |
|---|---|---|
| Remplacement d'équipement | 47 % | 33 % |
| Réparation lourde | 45 % | 35 % |
| Contrat de maintenance | 39 % | 30 % |

- **1 979 devis n'ont jamais eu de réponse** et ne sont relancés par aucun processus.
- Côté clients : **66 messages « sans retour d'ici vendredi, on part avec un concurrent »** et 88 « toujours pas reçu ».
- En interne : 146 relances sur Teams (« le devis est parti ? ») et 86 messages « j'ai perdu X, devis arrivé trop tard ».
- Les devis demandés par un technicien partent **8 jours après son passage**.

### 6.8 Créances clients (`creances`)
- **3,44 M€ TTC à encaisser, soit un délai de paiement d'environ 72 jours.** 1,91 M€ sont en retard, dont 709 k€ de plus de 180 jours.
- **966 factures en retard n'ont jamais été relancées : 800 k€.**
- Les chaînes paient 102 jours après la facture en médiane, les indépendants 35 jours et Lyon 37 jours.
- **Ramener le délai à 50 jours libérerait ≈ 1,06 M€ de trésorerie, une fois.** C'est exactement ce que demande le tribunal pour le 1er semestre.

### 6.9 Garanties fabricant (`garanties`)
- 230 pièces remplacées étaient sous garantie, pour **53 k€**. **Seulement 69 ont été réclamées, et 37 k€ n'ont jamais été demandés.** C'est une **borne basse** : seules 12,6 % des réparations résolues ont une pièce saisie.
- **Taux de réclamation selon le mode de dépôt** : Polarys 52 % (portail de 5 min) ; Glacéo 31 %, Frigonord 26 %, Kalda 24 %, Vulcane 17 %, Thermaline 17 % (PDF ou mail) ; **Inoxa 9 %** (identifiants perdus).
- **Les 84 demandes déposées** :
  - 37 acceptées ;
  - **22 en attente depuis 230 jours en médiane** (5,5 k€) ;
  - 14 refusées ;
  - 11 refusées pour dépôt après 60 jours.
- Sur 20 k€ réclamés, 9,5 k€ d'avoirs ont été reçus. Sur Teams #direction, « qui suit les garanties constructeur ? » revient 33 fois.

### 6.10 Contrôles réglementaires des fluides (`fluides`)
- **5 424 équipements sont soumis au contrôle** (plus de 5 t éq. CO2), dont 659 à contrôler tous les 6 mois (plus de 50 t).
- **Clients sans contrat** : 1 650 équipements en retard et **1 902 jamais contrôlés** (560 à jour). C'est **≈ 473 k€/an à proposer** au tarif officiel, chez 2 094 clients actifs.
- **Clients sous contrat** : **302 équipements en retard ou jamais contrôlés**, alors que Brévane s'est engagée à les contrôler. C'est un risque en cas d'inspection de la DREAL.
- **Charge de fluide inconnue** : 37,6 % à Lyon (1 854 équipements) et 5,9 % à Paris (940). On ignore donc qui est soumis au contrôle.

### 6.11 Comparaison Paris / Lyon (`organisation`)
- **Chiffre d'affaires par technicien** : Paris 239 k€, Lyon 150 k€. **Interventions par jour travaillé** : Paris 2,12, Lyon 1,61.
- La résolution à la première visite et le taux de visites de retour sont identiques.
- Sur Teams #lyon :
  - « camion au garage, je fais mes interv en voiture perso » (83 fois) ;
  - « quelqu'un a les bons de la semaine dernière ? » (72 fois) ;
  - « toujours pas l'app sur nos tel ? » (62 fois).
- Équiper Lyon de l'appli coûterait **18 × 39 €/mois ≈ 8,4 k€/an**, sous le seuil d'investissement de 10 k€.

### 6.12 Gisement de nouveaux contrats (`prospects`)
- **1 887 clients actifs sans contrat ont eu au moins 3 dépannages en 12 mois** (905 en ont eu 5 ou plus).
- Ils ont dépensé en médiane **1 325 € hors contrat**, alors qu'un contrat Confort leur coûterait 1 550 €.
- **708 d'entre eux ont déjà payé plus que le prix d'un contrat Confort.**
- Un contrat est **facturé d'avance**, donc il fait rentrer de la trésorerie, et il inclut des visites préventives qui réduisent les pannes.

---

## 7. Les leviers (sans embaucher, sans investir plus de 10 k€)

| # | Levier | Impact (estimation vérifiée) | Type | Qui l'utilise lundi |
|---|---|---|---|---|
| 1 | Relancer automatiquement et par paliers les créances, en commençant par les 966 factures jamais relancées | **800 k€** en retard ; ramener le délai à 50 j ≈ **1,06 M€** de trésorerie | Trésorerie unique | Chargée de recouvrement, directeur financier |
| 2 | Facturer avant la limite des 6 semaines (rapprochement automatique bon ↔ facture) | **64 k€ tout de suite**, puis ≈ 110–130 k€/an (pure marge : le travail est déjà fait) | Trésorerie + récurrent | Facturation, assistante de saisie à Lyon |
| 3 | Envoyer automatiquement les propositions de renouvellement à J−60 | 65 contrats à 90 j (**85 k€**) ; ≈ 120 k€/an de contrats préservés (taux de 33 % → 84 %) | Récurrent | Gestionnaire des contrats |
| 4 | Contrôler la facture selon le contrat avant envoi, surtout à Lyon | Fin des 421 contestations et du temps perdu ; restitution proactive des 43 k€ surfacturés | Confiance, fidélité | Lyon, comptabilité |
| 5 | Vendre le contrôle des fluides comme un service récurrent (rappel, attestation, registre) | Plafond ≈ **473 k€/an** ; à 25 % d'adoption, ≈ 120 k€/an | Nouveau revenu | Commerciaux, service client, responsable qualité |
| 6 | Proposer un contrat aux 1 887 clients qui tombent souvent en panne | 708 « gagnants immédiats » ; revenu récurrent facturé d'avance | Récurrent + trésorerie | Commerciaux |
| 7 | Envoyer les devis en 48 h (devis de remplacement pré-remplis par l'IA) | Taux d'acceptation de 33 % à 42–47 % selon le type ; plafond théorique ≈ 1,8 M€/an de commandes en plus (corrélation, pas causalité) | Chiffre d'affaires | Administration des ventes, commerciaux |
| 8 | Revoir le kit camion d'après les pannes réelles (50 références = 70 %) | Jusqu'à ≈ 7 300 h/an de visites de retour ; chaque retour évité libère ≈ 1,7 h, réutilisables pour les préventives en retard et les contrôles de fluides vendus | Capacité | Directeur des opérations, magasin, techniciens |
| 9 | Détecter automatiquement les garanties et pré-remplir la demande avant J+60 | ≥ 18 k€/an (borne basse) et 22 demandes en attente à relancer | Pure marge | Acheteuse |
| 10 | Informer le client de l'heure d'arrivée par SMS ou WhatsApp | Absorbe au moins 25 % des appels et 44 % des mails de relance, soit les 2 postes refusés | Capacité | Service client, planificateurs |
| 11 | Faire tenir le délai promis au planning (Premium 4 h, Confort 24 h) | Protège les contrats (129 résiliations, 171 k€/an) | Fidélité | Planificateurs |
| 12 | Équiper Lyon de l'appli ou d'une saisie vocale | Facturation à J+2 au lieu de J+15 ; perte de 8,6 % → ≈ 1,8 % | Trésorerie + récurrent | Techniciens lyonnais |

**Lecture « objectif 1 M€ »** (ordres de grandeur, avec des hypothèses prudentes)

| Levier | Gain annuel estimé |
|---|---|
| Facturation complète | ≈ 0,12 M€ |
| Renouvellements préservés | ≈ 0,12 M€ |
| Contrôles de fluides | 0,1 à 0,15 M€ |
| Garanties | ≈ 0,02 M€ |
| Marge sur les devis gagnés en plus (25 à 50 % du plafond, ≈ 35 % de marge) | ≈ 0,15 à 0,3 M€ |
| Capacité libérée revendue (≈ 2 500 h à 92 €) | ≈ 0,2 M€ |
| **Total** | **≈ 0,7 à 0,9 M€/an** |

S'y ajoutent les nouveaux contrats, et **≈ 1 M€ de trésorerie unique** grâce aux créances. Les montants ne s'additionnent pas avec certitude : c'est une estimation à présenter comme telle.

**Ce qui peut changer dès janvier** (réponse à la question 2 de la PDG) : les leviers 1, 2, 3, 4, 9 et 10. Ils ne demandent aucun matériel et aucune embauche, seulement des règles appliquées automatiquement sur les données existantes.

---

## 8. Brévane 2.0 : ce qui le rendrait exceptionnel

### 8.1 Le principe
**Toutes les fuites sont des règles connues mais appliquées trop tard, ou par personne.** Les documents internes (grille tarifaire, conditions des contrats, garanties, mémo fluides, kit) sont des règles. Les données montrent qu'elles sont enfreintes au moment de l'action : le technicien chez le client, le planificateur, la comptabilité. Brévane 2.0 :

1. **Un cerveau unique.** Il réconcilie Paris et Lyon : clients en doublon, initiales ambiguës, matériel décrit en texte libre rattaché au bon équipement, contrat et périmètre réels. Il connaît les règles et répond à chaque instant : « Ce client est-il sous contrat pour **cette** machine ? Que doit-on facturer ? Est-ce sous garantie ? Ce contrôle de fluide est-il dû ? »
2. **Des agents qui agissent, pas des tableaux de bord.** Chaque matin, une file d'actions prêtes est validée en un clic par un humain : « 196 bons à facturer avant J+42 », « 14 relances prêtes », « 10 renouvellements à envoyer », « 6 demandes de garantie à déposer avant J+60 », « 40 contrôles de fluides à proposer ».
3. **Des interfaces humaines, en français, là où les gens sont déjà.**
   - Le **technicien** : une **note vocale WhatsApp** ou un bouton sur une page mobile, sans formulaire.
   - Le **client** : un SMS « votre technicien arrive à 14h20 » et une attestation de contrôle des fluides sans avoir à appeler.
   - La **PDG** : « où on perd de l'argent, avec un chiffre, et quoi faire lundi ».

### 8.2 Pistes produit (chacune appuyée sur une donnée vérifiée)

| Piste | Pour qui | Données qui la justifient | Effet de démo |
|---|---|---|---|
| **Note vocale du technicien → bon + facture juste + garantie + devis** | Technicien lyonnais | 8,6 % de bons perdus ; 605 factures fausses ; 70 % de garanties ratées ; devis 8 j après le passage | Il dicte, et apparaissent : « client Confort → pièces seules », « Glacéo de 14 mois → garantie pré-remplie », « devis de remplacement prêt » |
| **File « argent à récupérer » chaque matin** | Comptabilité, PDG | 64 k€ facturables, 800 k€ jamais relancés, 85 k€ de renouvellements | Un clic : la relance ou la proposition part, avec le vrai montant et le vrai client |
| **Agent « où en est mon intervention ? »** (SMS, WhatsApp, téléphone) | Client, service client | ≥ 25 % des appels, 44 % des mails de relance, 32 % d'appels perdus le lundi | Un client écrit : réponse immédiate tirée du planning du 1er au 5 décembre |
| **Kit camion intelligent** | Directeur des opérations, magasin | 95 % des pièces manquantes hors kit ; 50 références = 70 % ; 43 interventions en attente de pièce cette semaine | « Demain, Pierre a 3 interventions sur du Inoxa : charge la carte REGUL-INO-100 » |
| **Contrôle des fluides comme service** (+ alerte canicule par une API météo) | Commerciaux, responsable qualité | 3 552 équipements en retard, 473 k€/an, 1 084 demandes d'attestation, pic de pannes en juillet | Envoi groupé « votre contrôle est dû » et attestation générée |
| **Planning qui respecte le contrat** | Planificateurs | 52 % des Premium hors délai ; Premium traité comme sans contrat | Le Premium remonte en tête du planning, avec l'échéance du délai visible |
| **Base de pannes construite sur 54 000 comptes-rendus** | Techniciens juniors | 64 % de réparation à la 1re visite contre 72 % pour les seniors ; « tout est dans la tête des anciens » | « Sur ce modèle, la cause la plus probable est la pompe ; voici la référence » |

### 8.3 Notre recommandation
Construire **le cerveau des règles** et **une seule boucle de bout en bout, très frappante**. La meilleure candidate : **le technicien lyonnais dicte sa note vocale en français**. En sortie :
- un bon structuré, rattaché au bon client et au bon équipement ;
- **le statut contrat vérifié dans le parc**, donc une facture juste qui évite la contestation ;
- la **garantie détectée** et la demande pré-remplie ;
- la **pièce manquante** ajoutée au réapprovisionnement ;
- un **devis** pré-rempli si besoin ;
- et la facture qui part à J+0 au lieu de J+15.

Ensuite, si on a le temps, ajouter la **file d'actions du matin** (créances, renouvellements, fluides) sur le même cerveau.

**Pourquoi** :
- elle touche 5 leviers vérifiés d'un coup (facturation, surfacturation, garanties, devis, kit) ;
- elle colle exactement à l'idée qui guide le hackathon et à la phrase de la PDG (« un téléphone, pas un outil de plus ») ;
- elle respecte les contraintes (environ 8 k€/an, pas d'embauche) ;
- et elle se démontre en 60 secondes sur de **vraies** données.

**Un vrai cas pour la démo : le bon `LY25-0194`**, qui concentre 4 problèmes en une seule intervention.
- **Le contexte** : visite de retour du 27/01/2025 chez le client `411LY0482`, à Lyon 1er. Le **nom du client** et le **canal** manquent sur le bon. L'équipement est une chambre froide positive **Polarys** `EQ-250278`, mise en service le 20/05/2023, sous contrat **Essentiel** `CT-LY-1192`. Le technicien SBL note : « ventilateur condenseur HS. Changé (VCOND-POL-100) ».
- **Problème 1, surfacturation** : la facture `LY-F2025-00328` s'élève à **251,66 € HT**, soit 86 € de main d'œuvre et 165,66 € de pièce. Or la main d'œuvre d'un retour n'est facturée qu'aux clients sans contrat : **86 € facturés à tort**, payés sans contestation.
- **Problème 2, garantie ratée** : l'équipement avait **20 mois**, la garantie Polarys en couvre 24. La pièce (77,11 € à l'achat) plus le forfait de 65 € représentent **≈ 142 € d'avoir jamais demandés**.
- **Problème 3, fluides** : la charge de R449A est vide dans le parc. On ne sait donc pas si l'équipement est soumis au contrôle d'étanchéité.
- **Problème 4, délais** : bon ressaisi 4 jours après l'intervention, facturé 12 jours après.

**Démo en 60 secondes** : on rejoue ce bon en note vocale. Brévane 2.0 rattache le bon client et le bon équipement, applique le contrat (« retour, Essentiel → pièce seule »), pré-remplit la garantie Polarys, signale la charge de fluide manquante et facture le jour même. Puis le chiffre total : « × 605 factures fausses, × 161 garanties ratées, × 733 bons perdus ». Retrouver d'autres cas avec `research/audit_brevane.py` (même logique).

---

## 9. La semaine en cours (1er au 5 décembre 2026), pour une démo vivante
- **190 interventions** : 131 planifiées, 16 en cours, 43 en attente de pièce. Paris 143, Lyon 47.
- Par type : **95 visites de retour (la moitié de la charge !)**, 50 dépannages, 45 préventives. Par priorité : 68 P1, 61 P2, 61 P3.
- Par contrat (selon le parc) : 108 hors contrat, 39 Essentiel, 28 Confort, 15 Premium.
- Pièces attendues : surtout des cartes de régulation (23), puis des compresseurs, électrovannes et pompes (11 chacun).
- Le planning des techniciens couvre aussi la semaine : 235 jours travaillés, 19 congés, 5 formations, 3 arrêts maladie.

---

## 10. Méthode, hypothèses et limites
- Le **statut contrat** d'une intervention vient du **parc** (`contrat_id` de l'équipement, valide à la date). Pour les bons lyonnais en texte libre, il vient du contrat du client à la date : 277 des 605 surfacturations reposent sur ce cas, moins certain.
- La **valorisation** utilise la grille 2026 et les pièces de `pieces_utilisees`. Ce modèle reproduit plus de 95 % des factures existantes. Les montants sont **hors taxes**, sauf les créances (TTC).
- Une intervention est dite « **perdue** » si elle n'a pas de facture plus de 6 semaines après le passage (règle comptable), et « **encore facturable** » sinon.
- Les **garanties** sont une borne basse : seules 12,6 % des réparations ont une pièce saisie.
- Pour les **devis**, le lien entre délai et acceptation est une **corrélation**. Elle est confirmée type par type, mais ce n'est pas une preuve de causalité.
- Le **délai de paiement** est approximé par les créances non réglées divisées par le chiffre d'affaires TTC sur 12 mois, multiplié par 365.
- Les **délais promis** sont calculés en heures ouvrées, du lundi au vendredi de 8h à 18h.
- L'« **absence de réponse écrite** » dans les mails peut cacher une réponse par téléphone.

---

## 11. Corrections par rapport à la première analyse (faite au chat, avant vérification)

| Premier chiffre | Chiffre vérifié | Pourquoi |
|---|---|---|
| Lyon : 2 060 bons non facturés, ≈ 376 k€ | **733 perdus (151 k€) + 196 encore facturables (38 k€)** | 1 721 factures sans référence de bon, rapprochées par client et date |
| Paris : 608 non facturés, 120 k€ | **944 perdus (206 k€) + 110 encore facturables (27 k€)** | Périmètre contrat lu dans le parc, contrôles de fluides et clients absents inclus |
| Réparé à la 1re visite : 66 % | **69 %** (Paris et Lyon) | Seulement les dépannages terminés |
| Pièces manquantes hors kit : 60 % | **95 %** | Comparaison avec la vraie liste du kit 2019, pas avec tout le stock camion |
| Premium : 65 % au-delà de 4 h, médiane 16,5 h | **52 %**, médiane 4,4 h ouvrées | Heures ouvrées et seulement les contrats Premium valides à la date |
| Préventives manquées : 26 % | **17,5 %** | Seulement les contrats actifs sur les 12 mois complets, Lyon inclus |
| 90 SIRET en double, 133 Lyonnais dans Sellsy | **53 groupes, 37 Lyonnais** | Les SIRET vides formaient un faux groupe de doublons |
| Fluides : 3 789 équipements hors contrat, 543 k€ | **3 552 en retard ou jamais contrôlés, 473 k€** | Équipements déjà à jour et clients inactifs exclus |
| « Personne ne propose de renouvellement » | **Proposition envoyée 304 fois** ; le problème, c'est les **173** oubliées et l'envoi trop tardif | Lecture de la boîte contrats@ |
| 487 factures Confort/Premium suspectes à Lyon | **605 factures fausses (92 k€)**, recalculées ligne à ligne selon la formule | Les pièces facturées à un client Confort sont légitimes |

---

## 12. Glossaire
- **Dépannage / revisite (retour)** : intervention pour une panne, puis seconde visite, souvent après commande d'une pièce.
- **P1, P2, P3** : urgence. P1 = perte de froid ou cuisine à l'arrêt, objectif le jour même ; P2 = 24 h ; P3 = le reste.
- **Bon d'intervention** : compte-rendu papier, en 3 exemplaires, signé par le client (Lyon).
- **Contrôle d'étanchéité** : contrôle réglementaire des fuites de fluide frigorigène, inscrit dans un registre contrôlé par la **DREAL**.
- **Avoir** : facture négative. Remboursement d'un fabricant au titre de la garantie, ou correction d'une facture client.
- **Délai de paiement (DSO)** : nombre moyen de jours pour être payé.
- **Administration des ventes (ADV)** : le service qui rédige les devis.
- **Procédure de sauvegarde** : protection judiciaire avant cessation de paiements. Les dettes antérieures au 14/10/2026 sont gelées et un plan de redressement est à présenter.
- **Renouvellement exprès / tacite** : le contrat s'arrête sans signature du client / le contrat se renouvelle tout seul.
