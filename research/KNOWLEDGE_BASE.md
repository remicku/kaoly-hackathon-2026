# Knowledge base: Brévane 2.0 (Kaoly Hackathon 2026)

> Team document: everything we know about the brief, the company, the data, the problems in figures and the levers.
> **Every figure can be reproduced**: `python3 research/audit_brevane.py [section]` (Python standard library, ~4 s).
> Script sections: `validation billing contracts service refrigerants warranties return_visits calls quotes receivables messaging organization field_app prospects`.
> Data: export of 12/01/2026, history 12/01/2024 → 11/30/2026 + planned week 12/01–12/05/2026. **100% synthetic**: never contact a person or a company from the dataset.

---

## 0. The essentials in 60 seconds

- **The brief**: build "Brévane 2.0", software **deployed online** that changes how a French SMB of 150 people under safeguard proceedings runs. No imposed categories. The idea behind everything: *the French technician who doesn't speak English and repairs fridges from his van*.
- **The company**: Brévane Froid & Cuisine, two sites that don't talk to each other. **Paris** (Sellsy, Sage, field app since June 2025) and **Lyon** (EBP, **paper job sheets** typed in again). **€14.5M revenue**, a €660k loss expected in 2026, no hiring and no layoffs allowed. The court expects **≈ €1M/year more profit** and cash from the first half of 2027.
- **The central finding**: the company **knows all its rules** (rates, contract scope, warranties, refrigerant checks, renewals). But **nobody applies them at the moment of acting**, and every money leak comes from there. Brévane 2.0 means applying the right rule at the right moment, for the person who acts.
- **How information flows today**: **people act as cables** between 6 tools that don't communicate. They copy, phone, write on Teams, type things again in Excel (§2.6). The only digital link is the Paris field app, which fixed invoicing and **nothing else** (§6.13).
- **Our decision**: a **single system** for Paris and Lyon. The off-the-shelf app is used everywhere for the report, the photos and the signature. **Our product is the brain behind it**, which connects everything and triggers the actions (§8.4).
- **The 5 strongest figures**, all checked:
  1. **€800k of overdue invoices never chased**. The real payment time is **72 days** (the CFO believes 50); going back to 50 days would free **≈ €1.06M** of cash, once.
  2. **Contract renewals**: **84% with the offer, 33% without**. 173 contracts were lost **without the offer being sent**, i.e. €237k/year. 65 contracts expire within 90 days (€85k/year).
  3. **Regulatory refrigerant checks**: 3,552 pieces of equipment of customers without a contract are overdue or were never checked. That is **≈ €473k/year at the official rate**, and 1,084 calls already ask for a certificate.
  4. **Visits not invoiced**: 9.3% of paper visits in Paris, 8.6% in Lyon, **1.8% with the app**. **≈ €64k can still be invoiced right away** (visits less than 6 weeks old).
  5. **Lyon wrongly invoices its customers under contract**: 605 invoices, €92k excl. VAT, and **421 disputes** (100% from Lyon). On Teams, the team asks **76 times** "do we charge Confort customers the call-out or not?".

---

## 1. The hackathon

| | |
|---|---|
| **Date** | Saturday 12/19/2026, Albert School, 18 rue de Paradis, Paris 10th |
| **Build window** | **10:00 a.m. → 5:30 p.m.** (submission closes at 5:30 p.m.). Freeze recommended at 5:00 p.m. |
| **Teams** | 2 people, 40 to 50 teams, a single ranking without categories |
| **Prizes** | 1st: flights to San Francisco · 2nd: a Mac mini each · 3rd: €300 each |
| **Judging** | 5:35–7:00 p.m.: automatic check (an AI agent inspects the repository and the URL) + pairs of judges. 7:00–8:15 p.m.: final (3 min demo + 2 min questions) for 8 to 10 teams |

**Scoring (100 points)**
- **35**: demo, clarity and live proof. The product runs on the real Brévane data.
- **30**: real business value, under the "no hiring, no layoffs" constraint.
- **25**: creativity. Going beyond the chatbot over CSV files or the dashboard.
- **10**: AI usage diagram (how we built with AI + the product's AI architecture) and code check.
- **Explicit bonus**: confronting what the interviews say with what the data shows (see §5).

**Immediate disqualification**
- An app that only runs locally.
- Hard-coded results presented as live computation (fake loading, fake figures).
- A project started before 10 a.m.
- A team unable to explain its architecture.

**5 items to submit on BuilderBase**
1. Team name.
2. Public GitHub repository.
3. **URL of the live app** (testable in one click, without login, or with a visible demo access).
4. Demo link: a video of about 2 min, screenshots or slides.
5. AI usage diagram: as an image on BuilderBase **and** in the README (Mermaid, SVG or PNG).

The live URL, the demo link and the diagram go **at the top of the README**. The model to follow is `templates/CASE-STUDY-TEMPLATE.md`. At 5:00 p.m., run `python3 scripts/check_submission.py --url <URL>`.

**What rarely wins**: a "chat with your files", a static dashboard, mock-ups or fake figures, a developer interface for a technician.
**What is encouraged**: external APIs (weather and heat waves, routes, SIRET, WhatsApp, SMS, voice), French regulations, a French interface.

---

## 2. The company

### 2.1 Identity and history
- **Brévane Froid & Cuisine SAS** installs, maintains and repairs commercial refrigeration (cold rooms, display cases, cabinets, ice machines) and professional kitchens (dishwashers, ovens, hoods). Its customers are restaurants, cafés, bakeries, hotels, canteens and convenience stores.
- **1994**: founded in Gennevilliers. **2015**: the founder's daughter takes over. **April 2023**: acquisition of Rhône Froid Service in Vénissieux (Lyon, 22 people), **never integrated** (separate tools, customer bases and methods).
- **150 employees** at 12/01/2026:
  - Gennevilliers: 117 people, of whom 48 technicians, 11 installers and 11 in customer service (including 1 temp).
  - Vénissieux: 33 people, of whom 20 technicians and 1 person in customer service.
  - 10 departures in 2 years, **all technicians**, not replaced.

### 2.2 Two separate worlds

| | Paris / Gennevilliers | Lyon / Vénissieux |
|---|---|---|
| Customer file | Sellsy (`CLI-xxxxx`) | EBP (`411LYxxxx`) |
| Invoicing | Sage 100 (`FA…`) | EBP (`LY-F…`) |
| Visit reports | **Mobile app since 06/02/2025** (paper before) | **Paper job sheets** photographed or brought back on Friday, then typed again into Excel |
| Planning | App and Excel, Teams #dispatch-idf | Excel and a whiteboard, WhatsApp, Teams #dispatch-lyon |
| Technicians | Staff number (`E111`) | 3-letter initials. **LMA and DDE each refer to 2 technicians** |
| Contracts | Managed by Paris | Lyon does not always see them |

### 2.3 Finances
| €k | 2024 | 2025 | 2026 (forecast) |
|---|---|---|---|
| Revenue | 12,210 | 13,080 | 14,150 |
| Operating profit before depreciation | 120 | 50 | **−50** |
| Net profit | −180 | −410 | **−660** |
| Customer receivables | 2,310 | 2,640 | **3,470** |

- €2.1M is still to be repaid on the loan for the Lyon acquisition.
- The bank **did not renew the €800k overdraft** at 09/30/2026.
- The **safeguard proceedings have been open since 10/14/2026**. It is not a bankruptcy: salaries and current suppliers are paid.
- The CFO has **no management accounting by site**.

### 2.4 Constraints set by the court (never to forget in a proposal)
- **No hiring** (no replacement, no extra temp) without the agreement of the court administrator, Me Claire Dorval. The 2 hires requested (customer service, sales administration) were **refused**.
- **No layoffs**: it is the CEO's commitment.
- **No investment over €10k** without agreement.
- **Recovery plan due before 06/30/2027**: back to break-even, i.e. **≈ +€1M/year of net profit**, and **cash from the first half**.

### 2.5 What the CEO asks (management meeting of 11/19/2026)
1. **Where do we lose money, in figures?** → §6
2. **What can change from January without hiring?** → §7
3. **Can AI absorb the load of customer service and sales administration?** → §6.6, §6.7 and §8

Her words: *"I don't want yet another tool nobody opens. My technicians are 45 on average and have a phone."*

### 2.6 How information flows today: people act as cables
The 6 tools don't communicate with each other: Sellsy, Sage, EBP, the field app, Aircall and the fleet file (management meeting of 11/19/2026). **The only digital link is the Paris app**, which sends the report to the office in real time. Everything else goes through copying, the phone, Teams, e-mails and Excel.

**The journey of a breakdown**
1. **The request comes in.**
   - The customer calls (Aircall), writes to sav@ or sav-lyon@, sends a WhatsApp or goes through the sales rep.
   - The customer service advisor **creates the request again by hand** (in the app in Paris, in Excel in Lyon). 22.7% of requests arrive by e-mail or WhatsApp and are copied.
   - They **look for the customer in Sellsy**, with its duplicates (1 minute per call; 42.5% of calls are linked to no customer).
   - They **check the contract** in the fleet file and in Sellsy, or by asking the contract manager (1 to 2 minutes, 40 times a day). The contract is visibly assigned to the customer, not to the machine: this is where scope errors come from.
   - In Lyon, EBP does not always say whether the customer is under contract, because contracts are managed in Paris.
2. **Scheduling.**
   - The scheduler picks "by eye", without a written rule.
   - For an urgent breakdown: a message on Teams #dispatch ("who's free?"), then a call to the technician. In Lyon: Excel, a whiteboard and WhatsApp.
   - Nobody knows which parts are in which van.
3. **The visit.**
   - In Paris: report, photos and signature in the app. In Lyon: a paper job sheet in 3 copies.
   - If a part is missing: a message on Teams #magasin (5,110 messages) or a call to the warehouse.
4. **Reporting back to the office.**
   - In Paris: instant.
   - In Lyon: **999 e-mails** from technicians with **3,498 photos of job sheets** sent to sav-lyon@, or dropped off on Friday. The assistant then **types them again** into Excel (8 days at the median). In 248 e-mails, the technician writes "some are missing, I left them at the customer's".
5. **The invoice.**
   - In Paris: the billing assistant creates it in Sage, 2 days later.
   - In Lyon: the accountant creates it in EBP, 15 days later, **without seeing the contracts**. In 1,721 invoices, the job sheet reference is missing.
   - The invoice goes out as a PDF from compta@.
6. **The follow-ups, all done by hand.**
   - **Part to order**: the buyer orders it, then tells the scheduler on Teams when it arrives (30 minutes a day). The scheduler plans the return visit (1 hour a day). Meanwhile, the customer calls.
   - **Quote**: the technician mentions it in the report or on a scrap of paper. Sales administration finds out later, writes it in Sellsy from PDF catalogues, and sends it from devis@, 8 days after the visit.
   - **Warranty**: the claim is made only if the technician ticked the box or the buyer thinks of it; then the manufacturer's portal or a PDF form.
   - **Refrigerant check**: the quality manager checks in the app, copies it into an Excel register and rebuilds the list of equipment concerned every quarter.
7. **Collection.** Reminders **one invoice at a time** by e-mail, from Sage; for Lyon, someone has to go into EBP.
8. **Steering.** The CFO consolidates Sage and EBP in Excel (2 days a month); Lyon sends its figures to Paris (1 day a month); the CEO receives Excel files.

**What the information in a report is for.** A single report feeds 8 teams, and none receives it automatically.

| Who needs it | For what | How they get it | Result (checked data) |
|---|---|---|---|
| Invoicing | Invoice the right amount | Reads the app, or types the paper in again in Lyon | 1.8% never invoiced in Paris, 8.6% in Lyon; 605 wrong invoices in Lyon |
| Customer | Have proof, know when we come back | Pink copy of the job sheet; otherwise they call | At least 25% of calls are follow-up requests |
| Scheduler | Plan the return visit | The buyer's message on Teams, or nothing | 4 days of waiting for the customer |
| Buyer | Warranty, restocking | "When I think of it" | 70% of warranties never claimed |
| Sales administration | Write the quote | Note in the report, scrap of paper | 8 days of waiting |
| Quality | Keep the refrigerant register | Checks in the app, copies into Excel | 97 checks missing from the fleet file; 1,854 unknown charges in Lyon |
| Contract manager | Track preventive visits and renewals | Manual tracking | 17.5% of preventive visits missed; 173 offers never sent |
| Management | Repair rate, profitability by site | Excel consolidated by hand | No accounting by site; wrong figures announced (80% against 69% in reality) |

**Time spent linking things together** (stated in the interviews, per person interviewed)

| Who | Linking task | Time |
|---|---|---|
| Customer service advisor | Check the contract | 40 times a day × 1 to 2 min |
| Customer service advisor | Call the scheduler back for an arrival time | 20 times a day × 3 min |
| Paris scheduler | Answer customer service about arrival times | 1 h 30 a day |
| Paris scheduler | Plan return visits again | 1 h a day |
| Lyon scheduler | Collect the paper job sheets | 3 h a week |
| Lyon scheduler | Check contracts | 30 min a day |
| Buyer | Tell people that parts have arrived | 30 min a day |
| Buyer | Spot a warranty | 10 min per case |
| Sales administration | Answer "I still haven't received the quote" | 1 h a day |
| Sales rep | Chase sales administration | 20 min a day |
| Collection officer | Chase one invoice at a time | 3 h a day |
| Quality manager | Rebuild the list of checks; chase the technicians | 2 days a quarter; 2 h a week |
| CFO | Consolidate; handle the Lyon disputes | 2 days a month; 2 h a week |
| Lyon director | Send the figures up; handle disputes | 1 day a month; 2 h a week |

This is also an answer to the CEO's 3rd question: the positions she cannot hire for (customer service, sales administration) spend a good part of their time acting as cables.

---

## 3. Business rules (what every agent or tool must apply)

**2026 rates without contract**

| | Paris | Lyon |
|---|---|---|
| Call-out (flat fee) | €79 excl. VAT | €69 excl. VAT |
| Labour | €92/h excl. VAT | €86/h excl. VAT |
| Leak check (flat fee) | €145 excl. VAT | €135 excl. VAT |

- Labour is invoiced **per half hour started, with a 1 h minimum**.
- Parts are invoiced at the catalogue selling price (`stock/catalogue_pieces.csv`).
- The visit before a quote is free.
- ✅ This model **reproduces more than 95% of the existing invoices to the cent**. It can therefore be used to value differences.

**Maintenance contracts**

| | Essentiel | Confort | Premium |
|---|---|---|---|
| Annual price excl. VAT | €480 + €60/equipment | €890 + €110/equipment | €1,450 + €190/equipment |
| Preventive visits a year | 1 | 2 | 2 |
| Call-out (breakdown) | included | included | included |
| Labour (breakdown) | **invoiced** | included | included |
| Parts (breakdown) | invoiced | **invoiced** | included |
| Guaranteed response time | 48 working hours | 24 working hours | **4 h** (urgent breakdown, P1) |
| Leak check | included | included | included |
| Customer portal | no | no | yes |

- **Scope**: a contract **only covers the equipment attached to it** in the fleet file (`parc_equipements.contrat_id`, the official reference).
- **Return visit**: the call-out is **never** invoiced again. The labour of the return visit is invoiced **only to customers without a contract**. Parts follow the contract plan.
- **Customer absent**: a customer without a contract pays the call-out, a customer under contract pays nothing.
- **Renewal**
  - Contracts signed before 2023: automatic renewal.
  - Contracts signed since 01/01/2023: **renewal on request**. The contract **ends** if the customer doesn't sign, and the contract manager must send the offer **at least 1 month before expiry**.
- **Invoicing**: the contract is invoiced once a year, in advance. Visits are invoiced at the end of the month at the latest. **A visit not invoiced 6 weeks after it took place never is.**
- **Discount**: sales reps can grant up to 10%. Active contracts are at −1.2% of the rate card at the median, so there is no pricing lever.

**Manufacturer warranties**
- Duration: 24 months after commissioning for Polarys, Glacéo and Vulcane; 12 months for Frigonord, Thermaline, Inoxa and Kalda.
- **The claim must be filed within 60 days** of the part's replacement.
- The manufacturer refunds the **part's purchase price and a €65 excl. VAT labour flat fee**.
- **Excluded**: consumables (refrigerant, filters, gaskets, probes, universal thermostats, contactors, capacitors).
- How to file: a portal for Polarys (5 min); PDF forms for Glacéo, Vulcane and Kalda; an e-mail to the distributor for Frigonord and Thermaline; a portal for Inoxa, **whose credentials left with Martine in 2024**.
- Nobody is in charge of spotting parts under warranty.

**Regulatory refrigerant checks**
- Calculation: tonnes of CO2 equivalent = charge (kg) × the refrigerant's global warming potential ÷ 1,000. Values: R404A 3,922, R134a 1,430, R452A 2,140, R449A 1,397, R290 3, R744 1.
- **Above 5 t**: leak check every 12 months. **Above 50 t**: every 6 months.
- The obligation lies with the customer, but Brévane commits to doing these checks for **all its customers under contract**. For the others, it is a sale at the rate above.
- Every check must appear in a register, which the DREAL (regional environment authority) can inspect.

**Breakdown procedure (2019, never updated)**
- Call taken, ticket in Excel, priority **P1** (same day), **P2** (24 h) or **P3**.
- The scheduler picks the technician "by eye".
- If a part is missing: order, then a return visit.
- **2019 van kit**: 36 references (thermostats, gaskets, probes, filters, refrigerant, a few Frigonord or Inoxa fans, heaters and expansion valves).

---

## 4. The data

### 4.1 Files (20 raw files in French and 28 documents translated into English in `data/context-en/`)

| Area | Files | Volume |
|---|---|---|
| Visits | `interventions_idf.csv` (`,`), `interventions_lyon.csv` (`;` + BOM), `interventions_planifiees.csv` (week of Dec 1 to 5), `pieces_utilisees.csv` | 41,277 + 12,942 + 190 + 9,128 |
| Invoicing | `factures_idf_sage.csv`, `factures_lyon_ebp.csv` (`;` + BOM) | 31,663 + 9,661 |
| Customers, contracts, fleet | `clients_idf_sellsy.csv`, `clients_lyon_ebp.csv` (`;`), `contrats_maintenance.csv`, `parc_equipements.csv` | 4,152 + 1,229 + 1,675 + 28,580 |
| Stock | `catalogue_pieces.csv`, `stock_magasins.csv`, `stock_vehicules.csv`, `garanties_constructeur.csv` | 571 + 571 + 2,480 + 84 |
| Sales | `devis.csv` | 4,864 |
| HR | `salaries.csv`, `planning_techniciens.csv` | 160 + 30,817 |
| Communication | `appels_aircall.csv`, `courriels.jsonl` (7 shared mailboxes), `teams.jsonl` (7 channels) | 93,113 + 37,462 + 10,830 |

### 4.2 Reading traps (checked)
- **Lyon files**: `;` separator, `utf-8-sig` encoding, numbers written `1 140,00`, dates written `dd/mm/yy` **or** `dd/mm/yyyy`, durations written `1h16` **or** in minutes.
- **`parc_equipements.charge_kg`**: decimal comma for the Lyon rows.
- **1,721 Lyon service invoices have no job sheet reference.** They must be **matched by customer and date**: 1,610 can be matched, of which 1,530 at the exact amount. Without this matching, Lyon's missed invoicing is overestimated by a factor of 2 to 3.
- **Active contracts**: `date_fin` is empty. The expiry date is `dernier_renouvellement` (or `date_debut`) plus one year.
- **Empty SIRET numbers**: 28 in Sellsy and 96 in EBP. They must be excluded before looking for duplicates, otherwise they form a fake big group of duplicates.
- **`pieces_utilisees.origine`** also contains `commande_fournisseur`, a value not documented in the schema.
- **Initials**: the same initials can refer to a technician and someone in the office. For example MFR is both the scheduler and a technician, and LDU a technician and a warehouse worker.

### 4.3 Data quality (problems any product must handle)
- **Lyon, out of 12,942 job sheets**:
  - 6,441 have no customer name;
  - 5,978 describe the equipment as free text ("the kitchen fridge");
  - 3,911 have no priority;
  - 4,577 have no entry channel.
- **Paris**:
  - 430 durations on site are negative;
  - 6,714 breakdown calls have an empty or "AUTRE" breakdown code (27%);
  - 2,480 visits have no equipment id;
  - 2,938 return visits are not linked to their original visit.
- **Customers**:
  - **53 duplicate SIRET numbers in Sellsy (106 accounts).** In 51 cases, the history is spread over the 2 accounts; in 14 cases, the contract is on one account and the visits on the other.
  - **37 Lyon customers were created again in Sellsy**, all with a 69 postcode.
  - The 22 chains have 337 accounts (one per restaurant).
- **Calls**: 42.5% are not linked to a customer, and 50% of answered calls have an empty or "autre" (other) reason.

### 4.4 Validation: the data matches the official accounts
- **Rebuilt revenue** (Dec 2025 → Nov 2026): **€14.49M excl. VAT**, of which Paris €11.49M and Lyon €2.99M. The CFO's forecast is €14.15M.
- **Unpaid receivables**: **€3.44M incl. VAT**, against €3.47M on the balance sheet at 11/30/2026.
- The figures drawn from the data can therefore be presented as reliable.

---

## 5. Interviews against data (the jury's explicit bonus)

| Who | What they say | What the data shows | Verdict |
|---|---|---|---|
| CEO | "I'm sure we invoice everything" | 9.3% of paper visits in Paris and 8.6% in Lyon are never invoiced; 1.8% with the app | ❌ |
| CFO | "Payment time around 50 days" | **≈ 72 days** | ❌ |
| CFO | "The chains don't pay at 45 days" | Median of **102 days** after invoice (35 for independents) | ✅ |
| CFO | "Disputes from customers under contract wrongly invoiced in Lyon" | 421 disputes, **all from Lyon**; 605 invoices and €92k invoiced by mistake | ✅ |
| CFO | "The same customers exist 2 or 3 times" | 53 duplicate SIRET numbers in Sellsy, 37 Lyon customers created again in Paris | ✅ |
| Operations director | "Fixed on the first visit: 80%"; at the management meeting: "one breakdown in 5 needs a return visit" | **69%** in Paris as in Lyon: 31% of breakdowns need a return visit | ❌ |
| Paris scheduler | "We fix 9 breakdowns out of 10 on the first visit" | 69% | ❌ |
| Operations director and senior technician | "The 2019 kit doesn't have the right parts" | **95% of the missing parts are not in the kit.** At the top: control boards, solenoid valves, compressors, pumps, electronic fans | ✅ |
| Operations director | "In summer, we skip preventive visits" | From June to September, preventive visits drop 30 to 40% compared with spring, while breakdown calls peak in July (3,194 over 2 years, against ≈ 1,800 for a winter month); there is no preventive visit from December to February | ✅ |
| Customer service manager | "On Mondays from 8 to 10 a.m., we lose 1 call in 3" | **32%** | ✅ |
| Customer service manager | "Half of the calls are 'when is the technician coming?'" | **At least 25%** of answered calls (reason and notes). 44% of the e-mails received by customer service are chasers | 〜 overstated, but huge |
| Customer service manager | "The call reason isn't filled in" | 30% empty and 20% "autre" (other) | ✅ |
| Customer service advisor | "One request in 5 arrives by e-mail or WhatsApp" | 22.7% | ✅ |
| Customer service advisor | "Premium customers call anyway instead of using the portal" | Only 7.4% go through the portal | ✅ |
| Lyon scheduler | "We charge Confort customers the call-out" | Confirmed, and the question comes up 76 times on Teams | ✅ |
| Lyon scheduler | "Two pairs of technicians have the same initials" | Exactly **LMA and DDE** | ✅ |
| Buyer | "We miss half of the warranties" | **70% missed** (30% claimed); Inoxa 9%, Polarys 52% | ❌ it's worse |
| Collection officer | "The small invoices, I never get to them" | 57% of small overdue invoices are chased, against 61% of large ones | 〜 little difference |
| Sales rep | "Our quotes went out in 48 h"; at the management meeting: "we went from 2 days to a week" | Median of **5 to 7 days over the whole period**, no visible decline since 12/2024 (peaks in summer) | ❌ the problem is old |
| Sales rep | "I don't see the customers without a contract who have 3 breakdowns a year" | **1,887** active customers in that case, of whom 905 with at least 5 breakdowns | ✅ |
| Sales administration | "The technicians' quote requests, I find out about them a week later" | The quote goes out **8 days** after the technician's visit (median) | ✅ |
| Quality manager | "In Lyon, a third of the refrigerant charges are not filled in" | **37.6%**, against 5.9% in Paris | ✅ |
| Quality manager | "We never offer the check to customers without a contract" | **False**: about 600 a year are sold in Paris. But 3,552 pieces of equipment without a contract are still overdue or were never checked | 〜 |
| Lyon director | "Lyon is more profitable than Paris for the same headcount" | Revenue per technician of €150k against €239k; 1.6 visits per day worked against 2.1 | ❌ |
| Lyon director | "Half as many return visits as Paris" | 34% against 33.5%: the same | ❌ |
| Lyon director | "Paris creates duplicates of our customers" | 37 Lyon customers created again in Sellsy | ✅ |
| Lyon director | "What I need is the app" | In Paris, the app brought missed invoicing from 9.3% to 1.8%, but changed nothing for warranties, customer calls, return visits or quotes (§6.13) | 〜 necessary, not sufficient |
| Senior technician | "Warranty? If I remember to tick the box" | 29% of warranties claimed with the app, against 31% on paper | ✅ |

---

## 6. The problems, in figures

### 6.1 Visits not invoiced (`billing`)
- **Paris**:
  - 944 visits are lost for good (more than 6 weeks), i.e. **€206k over 2 years** (€150k in 2025, €42k in 2026).
  - The loss rate is **9.3% on paper** and **1.8% with the app**. The app divides the losses by 5 and brings invoicing from 16 days down to 2.
  - The rest mostly comes from **scope errors**: in 239 cases, a contract was applied to equipment it does not cover.
- **Lyon**:
  - **733 job sheets are lost (8.6%), i.e. €151k over 2 years** (€82k in 2025, €65k in 2026).
  - The rate is **the same whatever the technician, the channel or the type of equipment**. So it is a leak in the process, not an individual mistake.
  - It takes 8 days at the median to type a job sheet in again, then 15 days to invoice. 137 invoices went out after the 6-week limit.
- **Still billable today** (visits less than 6 weeks old): **Paris 110 job sheets (€27k) + Lyon 196 job sheets (€38k), i.e. ≈ €64k**.
- **Paris knows how to invoice contracts**: 98.7% of visits under contract are invoiced by the rules.

### 6.2 Lyon wrongly invoices its customers under contract (`billing`)
- **605 invoices, €92k excl. VAT**: the call-out or the labour was invoiced although the contract includes it.
- By plan: Confort 252, Essentiel 232, Premium 121.
- **421 dispute e-mails**, all about Lyon invoices; 312 match exactly the invoices found.
- Accounting takes **8 days at the median** to answer, and 52% of these e-mails get **no written answer**.
- **293 overbilled invoices were not disputed (€43k)**. These are customers who paid too much: a legal and trust risk.
- **Root cause**: Lyon doesn't see the contracts, which are managed by Paris. On Teams #lyon, the question "do we charge Confort customers the call-out or not?" comes up **76 times**.

### 6.3 Contracts lost for want of an offer (`contracts`)
- Out of 562 renewals on request over the period: **83.6% renewed when the offer is sent, 32.9% without**.
- **223 contracts expired without renewal (€306k/year)**, of which **173 never received the offer (€237k/year)**.
- When it is sent, the offer goes out 29 days before expiry at the median, and **158 times less than a month before**, against the rule.
- **To handle now**: 10 contracts to renew within 30 days (€13.6k), **65 within 90 days (€85k)**, 136 within 180 days (€188k).
- On top of that, 129 automatically renewing contracts were terminated by customers (€171k/year).

### 6.4 Promised response times not kept and preventive visits missed (`service`)
- **Premium customers, urgent breakdown**: **52% of visits exceed the 4 h promised**. The median time (4.4 working hours) is the **same as for a customer without a contract** (4.8 h). Scheduling ignores the contract.
- **Confort, non-urgent requests (P3)**: **83% exceed the 24 working hours promised**. Essentiel in P3: 47% exceed 48 h. The P1/P2/P3 priority overrides the time set in the contract.
- **Urgent breakdowns handled the same day**: 46% overall, 76% for those received on a weekday before 2 p.m.
- **Preventive visits** (active contracts, over 12 months): 334 visits due out of 1,911 were not done (17.5%), and **113 contracts had no visit at all**.
  - There is no preventive visit from December to February.
  - From June to September, they drop 30 to 40% compared with spring, while breakdown calls peak in July (3,194 over 2 years, against ≈ 1,800 for a winter month).

### 6.5 Return visits and the van kit (`return_visits`)
- **69% of breakdowns are fixed on the first visit**, in Paris as in Lyon. In Paris, out of 24,191 breakdown calls, 5,916 end with "part to order". There is one return visit for 3 breakdown calls.
- **95% of the missing parts are not in the 2019 kit.**
- **50 references cover 70% of the missing parts** (30 references cover 58%, 100 cover 85%). Top families:
  - control boards: 315;
  - solenoid valves: 267;
  - compressors: 200;
  - drain pumps: 181;
  - electronic evaporator fans: 113;
  - condenser fans: 105.
- **Return visits in Paris: 8,479 over 2 years, ≈ 7,300 technician hours a year (≈ 4.5 full-time equivalents)**, half of it driving.
  - The customer waits **4 days** at the median before the return visit.
  - The return call-out is never invoiced again.
- **Relapses**: 14.6% of breakdowns marked "resolu" (fixed) come back on the same equipment within 30 days.
- **Stock**: in the vans, 1,461 lines out of 2,480 are below the kit's target and 608 are empty. In the Vénissieux warehouse, 552 references out of 571 are at zero. On Teams #magasin, "still no X in the van…" comes up 672 times.
- **Fixed on the first visit by experience**: 72% for seniors, 69% for experienced technicians, 64% for juniors. The know-how is in the older technicians' heads, and 54,000 free-text reports are not used.

### 6.6 Customer service overloaded (`calls`, `messaging`)
- **Calls**: 93,113 over 2 years. **14.8% are not answered**; **32% on Mondays from 8 to 10 a.m.**; **48% after 6 p.m.**
- **At least 25% of answered calls are follow-up requests.** Most frequent notes: "tech en retard" (tech late), "demande quand passe le tech" (asks when the tech comes), "attend pièce" (waiting for a part), "où en est la pièce ?" (where is the part?), "client relance, pas de date" (customer chasing, no date).
- **12,242 calls back within 4 h**, of which 8,951 right after a missed call. A missed call creates more calls.
- **E-mails**:
  - **44% of the customer e-mails** at sav@ and sav-lyon@ are chasers ("Toujours personne" — still nobody, "?? technicien").
  - ≈ 60% of the threads have no written answer (some may be handled by phone).
- 42.5% of callers are not identified, hence the minute lost looking for the customer on every call.
- **1,084 calls ask for a refrigerant check certificate**: the demand for this service already exists.

### 6.7 Slow quotes (`quotes`)
- The median time between the request and sending is **5 to 7 days**, **stable for 2 years**, with a peak in summer.
- **Acceptance rate by sending time**: **42% within 2 days or less**, 34% between 3 and 6 days, 32% between 7 and 13 days, **27% beyond 14 days**. The gap shows up in every type of quote:

| Type of quote | Sent in ≤ 2 d | Sent in > 2 d |
|---|---|---|
| Equipment replacement | 47% | 33% |
| Major repair | 45% | 35% |
| Maintenance contract | 39% | 30% |

- **1,979 quotes never got an answer** and are followed up by no process.
- On the customers' side: **66 messages "no answer by Friday, we'll go with a competitor"** and 88 "still not received".
- Internally: 146 chasers on Teams ("has the quote gone out?") and 86 messages "I lost X, the quote came too late".
- Quotes requested by a technician go out **8 days after the visit**.

### 6.8 Customer receivables (`receivables`)
- **€3.44M incl. VAT to collect, i.e. a payment time of about 72 days.** €1.91M is overdue, of which €709k by more than 180 days.
- **966 overdue invoices were never chased: €800k.**
- Chains pay 102 days after the invoice at the median, independents 35 days and Lyon 37 days.
- **Bringing the time down to 50 days would free ≈ €1.06M of cash, once.** That is exactly what the court asks for the first half.

### 6.9 Manufacturer warranties (`warranties`)
- 230 replaced parts were under warranty, for **€53k**. **Only 69 were claimed, and €37k was never asked for.** This is a **lower bound**: only 12.6% of resolved repairs have a part entered.
- **Claim rate by filing method**: Polarys 52% (5-minute portal); Glacéo 31%, Frigonord 26%, Kalda 24%, Vulcane 17%, Thermaline 17% (PDF or e-mail); **Inoxa 9%** (credentials lost).
- **The 84 claims filed**:
  - 37 accepted;
  - **22 pending for 230 days at the median** (€5.5k);
  - 14 refused;
  - 11 refused for being filed after 60 days.
- Out of €20k claimed, €9.5k of credit notes was received. On Teams #direction, "who follows the manufacturer warranties?" comes up 33 times.

### 6.10 Regulatory refrigerant checks (`refrigerants`)
- **5,424 pieces of equipment are subject to checks** (more than 5 t CO2 eq.), of which 659 must be checked every 6 months (more than 50 t).
- **Customers without a contract**: 1,650 pieces of equipment overdue and **1,902 never checked** (560 up to date). That is **≈ €473k/year to offer** at the official rate, at 2,094 active customers.
- **Customers under contract**: **302 pieces of equipment overdue or never checked**, although Brévane committed to checking them. It is a risk if the DREAL inspects.
- **Unknown refrigerant charge**: 37.6% in Lyon (1,854 pieces of equipment) and 5.9% in Paris (940). So nobody knows who is subject to checks.

### 6.11 Paris / Lyon comparison (`organization`)
- **Revenue per technician**: Paris €239k, Lyon €150k. **Visits per day worked**: Paris 2.12, Lyon 1.61.
- First-visit resolution and the return visit rate are the same.
- On Teams #lyon:
  - "van at the garage, I'm doing my visits in my own car" (83 times);
  - "does anyone have last week's job sheets?" (72 times);
  - "still no app on our phones?" (62 times).
- Equipping Lyon with the app would cost **18 × €39/month ≈ €8.4k/year**, under the €10k investment threshold.

### 6.12 A pool of new contracts (`prospects`)
- **1,887 active customers without a contract had at least 3 breakdown calls in 12 months** (905 had 5 or more).
- At the median, they spent **€1,325 without a contract**, while a Confort contract would cost them €1,550.
- **708 of them have already paid more than the price of a Confort contract.**
- A contract is **invoiced in advance**, so it brings in cash, and it includes preventive visits that reduce breakdowns.

### 6.13 The Paris field app: useful for invoicing, and nothing else (`field_app`)
**What it is.** An **off-the-shelf software**, not an in-house app: it is paid in licences, €39 per technician per month, and the rollout note doesn't give its name. It handles the report, the photos, the customer's signature and sending to the office in real time. The schedulers also use it to organise the rounds (20 h a week). According to the rollout note, it **doesn't manage the vans' stock**. All Paris technicians have used it since 06/02/2025.

**Why it isn't in Lyon.** The licences were not budgeted (18 × €39/month, i.e. **€8,424/year**) and it **isn't connected to EBP**. The rollout was postponed from September 2025 to the first quarter of 2026, then again. On Teams #lyon, "still no app on our phones?" comes up 62 times.

**Method.** Paper reports (before June 2025) are compared with those entered in the app (after), in Paris. Lyon, still on paper, is the **control group**: it neutralises the seasons, the "app" period containing two summers.

**What it improved**
- Invoice sent **2 days** after the visit, against 16 on paper.
- Visits never invoiced: **1.8%**, against 9.3%.
- The replaced parts quoted in the reports are entered correctly: no leak on that side.

**What it did not change**

| Point | Paper | App |
|---|---|---|
| Empty or "AUTRE" breakdown code | 27.9% | **26.2%** |
| Return visit not linked to the original breakdown | 36.2% | **34.3%** |
| Missing equipment id | 6.5% | 5.9% |
| Negative duration on site (end before start) | 1.0% | 1.1% |
| Visit started before the request was created | 4.9% | 3.8% |
| Contract entered on a machine not covered | 1.1% | 1.0% |
| Machine covered without a contract entered | 2.0% | 2.2% |
| Parts under warranty claimed | 31.4% | **28.8%** |
| Fixed on the first visit | 70.0% | 68.6% |
| Breakdown call ending in "part to order" | 23.8% | 24.6% |
| Quote sent after the visit (median) | 8 d | 8 d |

**Effect on customers: none.**
- Follow-up calls per visit: in Paris, from 0.317 to 0.371; in Lyon without the app, from 0.324 to 0.362. The same change.
- Share of chase e-mails: sav@ from 39% to 45%, sav-lyon@ from 39% to 44%.
- The app gives the customer neither an arrival time nor a notification.

**Refrigerant register not fed.** For 97 pieces of equipment, the last leak check done in the app does not appear in the fleet file (227 days behind at the median). 130 checks were done without an equipment id.

**Conclusion.** Paris **digitised the paper form**: that fixed invoicing. **The intelligence behind it is missing**, the part that checks the contract in the fleet file, spots the warranty, infers the breakdown code, links the return visit to its origin, feeds the register, starts the quote and informs the customer.

---

## 7. The levers (without hiring, without investing more than €10k)

| # | Lever | Impact (checked estimate) | Type | Who uses it on Monday |
|---|---|---|---|---|
| 1 | Chase receivables automatically and by stages, starting with the 966 invoices never chased | **€800k** overdue; bringing the time down to 50 d ≈ **€1.06M** of cash | One-off cash | Collection officer, CFO |
| 2 | Invoice before the 6-week limit (automatic job sheet ↔ invoice matching) | **€64k right away**, then ≈ €110–130k/year (pure margin: the work is already done) | Cash + recurring | Invoicing, data entry assistant in Lyon |
| 3 | Send renewal offers automatically at D−60 | 65 contracts within 90 d (**€85k**); ≈ €120k/year of contracts kept (rate from 33% → 84%) | Recurring | Contract manager |
| 4 | Check the invoice against the contract before sending, especially in Lyon | End of the 421 disputes and of the time lost; proactive refund of the €43k overbilled | Trust, loyalty | Lyon, accounting |
| 5 | Sell the refrigerant check as a recurring service (reminder, certificate, register) | Ceiling ≈ **€473k/year**; at 25% uptake, ≈ €120k/year | New revenue | Sales reps, customer service, quality manager |
| 6 | Offer a contract to the 1,887 customers who often break down | 708 "immediate winners"; recurring revenue invoiced in advance | Recurring + cash | Sales reps |
| 7 | Send quotes within 48 h (replacement quotes pre-filled by the AI) | Acceptance rate from 33% to 42–47% depending on the type; theoretical ceiling ≈ €1.8M/year of extra orders (correlation, not causation) | Revenue | Sales administration, sales reps |
| 8 | Rework the van kit from the real breakdowns (50 references = 70%) | Up to ≈ 7,300 h/year of return visits; each return visit avoided frees ≈ 1.7 h, reusable for overdue preventive visits and the refrigerant checks sold | Capacity | Operations director, warehouse, technicians |
| 9 | Detect warranties automatically and pre-fill the claim before D+60 | ≥ €18k/year (lower bound) and 22 pending claims to chase | Pure margin | Buyer |
| 10 | Tell the customer the arrival time by SMS or WhatsApp | Absorbs at least 25% of the calls and 44% of the chase e-mails, i.e. the 2 positions refused | Capacity | Customer service, schedulers |
| 11 | Make the schedule keep the promised time (Premium 4 h, Confort 24 h) | Protects the contracts (129 terminations, €171k/year) | Loyalty | Schedulers |
| 12 | Roll the app out in Lyon (€8.4k/year), with our system as the bridge to EBP | Invoice at D+2 instead of D+15, i.e. ≈ €130k of cash recovered once; loss from 8.6% → ≈ 1.8%, i.e. ≈ €65k/year. **Fixes neither the overbilling, nor the warranties, nor the calls** (§6.13) | Cash + recurring | Lyon technicians, Lyon accountant |

**Reading against the "€1M target"** (orders of magnitude, with cautious assumptions)

| Lever | Estimated annual gain |
|---|---|
| Complete invoicing | ≈ €0.12M |
| Renewals kept | ≈ €0.12M |
| Refrigerant checks | €0.1 to €0.15M |
| Warranties | ≈ €0.02M |
| Margin on the extra quotes won (25 to 50% of the ceiling, ≈ 35% margin) | ≈ €0.15 to €0.3M |
| Freed capacity sold again (≈ 2,500 h at €92) | ≈ €0.2M |
| **Total** | **≈ €0.7 to €0.9M/year** |

On top of that come the new contracts, and **≈ €1M of one-off cash** from the receivables. The amounts don't add up with certainty: it is an estimate to be presented as such.

**What can change from January** (answer to the CEO's question 2): levers 1, 2, 3, 4, 9 and 10. They need no hardware and no hiring, only rules applied automatically on the existing data.

---

## 8. Brévane 2.0: what would make it exceptional

### 8.1 The principle
**Every leak is a known rule applied too late, or by nobody.** The internal documents (rate card, contract conditions, warranties, refrigerant memo, kit) are rules. The data shows they are broken at the moment of acting: the technician at the customer's, the scheduler, accounting. Brévane 2.0:

1. **A single brain.** It reconciles Paris and Lyon: duplicate customers, ambiguous initials, equipment described as free text linked to the right machine, the real contract and scope. It knows the rules and answers at every moment: "Is this customer under contract for **this** machine? What must be invoiced? Is it under warranty? Is this refrigerant check due?"
2. **Agents that act, not dashboards.** Every morning, a queue of ready actions is approved in one click by a person: "196 job sheets to invoice before D+42", "14 reminders ready", "10 renewals to send", "6 warranty claims to file before D+60", "40 refrigerant checks to offer".
3. **Human interfaces, in French, where people already are.**
   - The **technician**: nothing new to fill in. He keeps the app for his report. As an option, a **voice assistant** answers his questions on site: "under contract for this machine?", "which part is likely?".
   - The **customer**: an SMS "your technician arrives at 2:20 p.m." and a refrigerant check certificate without having to call.
   - The **CEO**: "where we lose money, with a figure, and what to do on Monday".

### 8.2 Product ideas (each backed by a checked figure)

| Idea | For whom | Data that justifies it | Demo effect |
|---|---|---|---|
| **After-visit copilot: report → right invoice + warranty + quote + register + customer information** | Office, customers, technicians (Paris and Lyon) | 8.6% of job sheets lost in Lyon; 605 wrong invoices; 70% of warranties missed; quote 8 d after the visit; the app changed nothing outside invoicing (§6.13) | A report comes in, and up come: "Confort customer → parts only", "20-month-old Polarys → warranty pre-filled", "replacement quote ready", SMS to the customer |
| **"Money to recover" queue every morning** | Accounting, CEO | €64k billable, €800k never chased, €85k of renewals | One click: the reminder or the offer goes out, with the real amount and the real customer |
| **"Where is my visit?" agent** (SMS, WhatsApp, phone) | Customer, customer service | ≥ 25% of the calls, 44% of the chase e-mails, 32% of calls lost on Mondays | A customer writes: an immediate answer drawn from the December 1 to 5 planning |
| **Smart van kit** | Operations director, warehouse | 95% of the missing parts outside the kit; 50 references = 70%; 43 visits waiting for a part this week | "Tomorrow, Pierre has 3 visits on Inoxa: load the REGUL-INO-100 board" |
| **Refrigerant check as a service** (+ heat wave alert through a weather API) | Sales reps, quality manager | 3,552 pieces of equipment overdue, €473k/year, 1,084 certificate requests, breakdown peak in July | Bulk sending "your check is due" and a generated certificate |
| **A schedule that respects the contract** | Schedulers | 52% of Premium late; Premium handled like no contract | Premium moves to the top of the schedule, with the deadline visible |
| **A breakdown base built on 54,000 reports** | Junior technicians | 64% fixed on the first visit against 72% for seniors; "it's all in the older technicians' heads" | "On this model, the most likely cause is the pump; here is the reference" |

### 8.3 Our recommendation
Build **the rules brain** and **a single end-to-end loop, very striking**: the **after-visit copilot**, for Paris and Lyon. A report comes in (in the app's format) and the brain triggers everything people do by hand today (§2.6):
- the job sheet linked to the right customer and the right equipment, with the Sellsy/EBP duplicates merged and the Lyon initials resolved;
- **the contract status checked in the fleet file**, so a right invoice that avoids the dispute;
- the invoice prepared for Sage, or **for EBP in Lyon**: it is the missing bridge for rolling the app out there;
- the **warranty detected** and the claim pre-filled before D+60;
- the **breakdown code** inferred from the text, and the return visit **linked to the original breakdown**;
- the **missing part** added to restocking, and the return date sent to the customer;
- the **refrigerant register** updated;
- a **quote** pre-filled if needed;
- an SMS to the customer with the **summary of what they will pay**, contract explained, to defuse disputes.

Then, if there is time, add the **morning action queue** (receivables, renewals, refrigerants) on the same brain, then the technician's **voice assistant** for questions.

**Why**:
- it hits 6 checked levers at once (invoicing, overbilling, warranties, quotes, kit, customer calls);
- it answers what the app didn't fix (§6.13) without changing tools for the technicians: the CEO wants "a phone, not one more tool";
- it respects the constraints: no hiring, and only €8.4k/year of licences for Lyon;
- it can be demonstrated in 60 seconds on **real** data.

**A real case for the demo: job sheet `LY25-0194`**, which gathers 4 problems in a single visit.
- **The context**: return visit of 01/27/2025 at customer `411LY0482`, in Lyon 1st. The **customer's name** and the **channel** are missing on the job sheet. The equipment is a **Polarys** positive cold room `EQ-250278`, commissioned on 05/20/2023, under the **Essentiel** contract `CT-LY-1192`. Technician SBL writes: "ventilateur condenseur HS. Changé (VCOND-POL-100)" (condenser fan dead, replaced).
- **Problem 1, overbilling**: invoice `LY-F2025-00328` comes to **€251.66 excl. VAT**, i.e. €86 of labour and €165.66 of part. But the labour of a return visit is invoiced only to customers without a contract: **€86 invoiced by mistake**, paid without dispute.
- **Problem 2, missed warranty**: the equipment was **20 months** old, the Polarys warranty covers 24. The part (€77.11 at purchase) plus the €65 flat fee make **≈ €142 of credit never asked for**.
- **Problem 3, refrigerants**: the R449A charge is empty in the fleet file. So nobody knows whether the equipment is subject to leak checks.
- **Problem 4, delays**: job sheet typed in 4 days after the visit, invoiced 12 days after.

**Demo in 60 seconds**:
1. We submit this job sheet as a new report, in the app's format.
2. Brévane 2.0 links the right customer and the right equipment, applies the contract ("return visit, Essentiel → part only"), pre-fills the Polarys warranty, flags the missing refrigerant charge, prepares the invoice for EBP the same day and sends the summary to the customer.
3. We do the same with a real Paris report entered in the app, to show what the app let through.
4. We end with the total figure: "× 605 wrong invoices, × 161 missed warranties, × 733 lost job sheets".

Find other cases with `research/audit_brevane.py` (same logic).

**The pitch sentence**: *"Paris digitised the paper form: that fixed invoicing, nothing else. Brévane 2.0 doesn't replace the app: it makes it smart, for Paris and for Lyon. Brévane 2.0 is finally a single company."*

### 8.4 Decisions taken as a team (and why)

| # | Decision | Why |
|---|---|---|
| D1 | **A single system for Paris and Lyon**, not one tool per site | Two tools would reproduce the underlying problem: two worlds never merged. Lyon's overbilling comes precisely from contracts managed in Paris and invisible in Lyon. A single system also finally gives comparable figures between the sites. |
| D2 | **The off-the-shelf app is used everywhere for data entry** (report, photos, signature), Lyon included | It works: invoice at D+2, 1.8% of losses. It isn't in Lyon for reasons of budget (€8.4k/year) and of the link with EBP, not because of a flaw. Rebuilding data entry (by voice, for instance) would be rebuilding, less well, what it already does. |
| D3 | **Our product = the brain behind the app**: it connects the tools, applies the rules and triggers the actions | Everything that doesn't work happens after data entry (§6.13) and relies today on people acting as cables (§2.6). |
| D4 | **For the demo, the input is a new report in the app's format** | We don't have the real app, only its exports. The jury wants to see the system process new data, not precomputed results. |
| D5 | **The signature stays in the app.** If we show a data entry page, we add a signature area to it, and the customer receives by SMS the summary of what they will pay | A simple electronic signature is valid proof, which is what the app already does in Paris (to be validated by Brévane's lawyer). The signed summary defuses the 421 disputes. It also replaces the lost paper job sheets: 248 e-mails "left at the customer's". |
| D6 | **The voice assistant becomes an option**: answering the technician's questions on site, not filling in the report | It isn't data entry that costs (5 min per report), it's the lack of information at the right moment (contract, warranty, likely part). It is also what keeps the technician at the centre, as the hackathon wants. |

---

## 9. The current week (December 1 to 5, 2026), for a live demo
- **190 visits**: 131 scheduled, 16 in progress, 43 waiting for a part. Paris 143, Lyon 47.
- By type: **95 return visits (half the load!)**, 50 breakdown calls, 45 preventive visits. By priority: 68 P1, 61 P2, 61 P3.
- By contract (according to the fleet file): 108 without contract, 39 Essentiel, 28 Confort, 15 Premium.
- Expected parts: mostly control boards (23), then compressors, solenoid valves and pumps (11 each).
- The technicians' planning also covers the week: 235 days worked, 19 days of leave, 5 of training, 3 sick days.

---

## 10. Method, assumptions and limits
- A visit's **contract status** comes from the **fleet file** (the equipment's `contrat_id`, valid on the date). For Lyon job sheets with free text, it comes from the customer's contract on the date: 277 of the 605 overbillings rely on this less certain case.
- The **valuation** uses the 2026 rate card and the parts of `pieces_utilisees`. This model reproduces more than 95% of the existing invoices. Amounts are **excluding VAT**, except receivables (including VAT).
- A visit is called "**lost**" if it has no invoice more than 6 weeks after it took place (accounting rule), and "**still billable**" otherwise.
- **Warranties** are a lower bound: only 12.6% of repairs have a part entered.
- For **quotes**, the link between time and acceptance is a **correlation**. It holds type by type, but it is not proof of causation.
- The **payment time** is approximated by unpaid receivables divided by revenue including VAT over 12 months, multiplied by 365.
- **Promised times** are computed in working hours, Monday to Friday from 8 a.m. to 6 p.m.
- "**No written answer**" in the e-mails may hide an answer by phone.
- **Effect of the app**: before/after comparison around 06/02/2025 in Paris, with Lyon (still on paper) as the control group to neutralise the seasons. The "time spent linking things together" (§2.6) is **stated** in the interviews, not measured.
- **Gains of the app in Lyon** (lever 12), computed from the figures of §6.1:
  - losses: €82k in 2025 at the 8.6% rate; at the app's rate (1.8%), about €17k, i.e. ≈ €65k/year avoided;
  - cash: 13 days of invoicing gained × €3.6M of Lyon revenue incl. VAT a year ÷ 365 ≈ €130k, once.

---

## 11. Corrections compared with the first analysis (done in chat, before checking)

| First figure | Checked figure | Why |
|---|---|---|
| Lyon: 2,060 job sheets not invoiced, ≈ €376k | **733 lost (€151k) + 196 still billable (€38k)** | 1,721 invoices without a job sheet reference, matched by customer and date |
| Paris: 608 not invoiced, €120k | **944 lost (€206k) + 110 still billable (€27k)** | Contract scope read in the fleet file, refrigerant checks and absent customers included |
| Fixed on the first visit: 66% | **69%** (Paris and Lyon) | Only completed breakdown calls |
| Missing parts outside the kit: 60% | **95%** | Compared with the real 2019 kit list, not with the whole van stock |
| Premium: 65% beyond 4 h, median 16.5 h | **52%**, median 4.4 working hours | Working hours and only Premium contracts valid on the date |
| Preventive visits missed: 26% | **17.5%** | Only contracts active over the full 12 months, Lyon included |
| 90 duplicate SIRET numbers, 133 Lyon customers in Sellsy | **53 groups, 37 Lyon customers** | Empty SIRET numbers formed a fake group of duplicates |
| Refrigerants: 3,789 pieces of equipment without contract, €543k | **3,552 overdue or never checked, €473k** | Equipment already up to date and inactive customers excluded |
| "Nobody offers renewals" | **Offer sent 304 times**; the problem is the **173** forgotten and sending too late | Reading the contrats@ mailbox |
| 487 suspicious Confort/Premium invoices in Lyon | **605 wrong invoices (€92k)**, recomputed line by line by plan | Parts invoiced to a Confort customer are legitimate |

---

## 12. Glossary
- **Breakdown call / return visit**: a visit for a breakdown, then a second visit, often after ordering a part. In the data: `depannage` / `revisite` (Lyon: `DEP` / `RETOUR`).
- **P1, P2, P3**: urgency. P1 = loss of cooling or kitchen stopped, target the same day; P2 = 24 h; P3 = the rest.
- **Job sheet** (`bon d'intervention`): paper report, in 3 copies, signed by the customer (Lyon).
- **Leak check** (`contrôle d'étanchéité`): regulatory check for refrigerant leaks, recorded in a register inspected by the **DREAL** (regional environment authority).
- **Credit note** (`avoir`): a negative invoice. A manufacturer's refund under warranty, or the correction of a customer invoice.
- **Payment time (DSO)**: average number of days to get paid.
- **Sales administration** (`ADV`): the team that writes the quotes.
- **Safeguard proceedings** (`procédure de sauvegarde`): court protection before insolvency. Debts from before 10/14/2026 are frozen and a recovery plan must be presented.
- **Renewal on request / automatic renewal** (`exprès` / `tacite`): the contract ends without the customer's signature / the contract renews by itself.
