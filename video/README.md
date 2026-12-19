# Brévane 2.0 demo video (< 2 min)

Voice: ElevenLabs, "Arthur" voice (American English), one MP3 per scene in `voice/`.
Text and screen notes: [`script.json`](script.json).

```bash
cd video
python3 generate_voice.py               # generates every scene again
python3 generate_voice.py 03_phone      # a single scene
```

Configuration in `video/.env` (not versioned): `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, `ELEVENLABS_OUTPUT_FORMAT`.

**Voice length: 1 min 58 s.** Scenes back to back (≤ 0.25 s between them), otherwise it goes over 2 min.

---

## Script and shots to film

Filming: 1920×1080, browser zoomed to 110–125%, URL visible in the bar at least once. Open each page once before recording (no loading on screen). Film each screen in one slow take (2–3 s on each figure), then fit it to the voice in editing. Start with the phone call, the most likely to need a retake.

### 1 · Hook: `01_hook.mp3` (19.8 s)

> Brévane repairs commercial refrigeration and kitchens for restaurants in Paris and Lyon. Since October, it has been under court safeguard, and the administrator denied the two hires it asked for. One call in seven is never picked up. Nine hundred sixty-six overdue invoices, eight hundred thousand euros, were never even reminded.

**On screen (editing, no capture)**: 3 title cards: "Court safeguard since Oct 14, 2026" · "1 call in 7 never picked up" · "966 invoices never reminded — €800,434". Optional: a shot of a restaurant kitchen.

### 2 · Promise: `02_promise.mp3` (14.5 s)

> Its president told us: if AI can do the work of the two people I can't recruit, I'll sign tomorrow. So we built Brévane 2.0, live, on the real data. The AI understands and writes; every amount, date and contract comes from a rules engine.

**On screen**: quote card: *"If AI can do the work of the two people I'm not allowed to recruit for the call center, I'll sign tomorrow." — President*. Then a new tab: type `brevane-production.up.railway.app`, the app opens on **Call-backs**.

### 3 · Phone line, service request: `03_phone.mp3` (17.6 s)

> When every advisor is busy, the AI answers the overflow line: from a real phone, at the number on screen, or with the call button built into the app. A restaurant reports a breakdown. The AI finds the machine, checks the contract, gives the guaranteed deadline and the price, and leaves the advisor a call-back card.

**On screen**:
1. Title card: "Call the AI from any phone: **+1 (628) 239-9340**" (ideally, a close-up of a real phone dialling the number).
2. Title card: "Or one click in the app" on the green button (bottom left) → **Call**.
3. Say: *"Hi, this is Sushi Kumo in Nanterre. Our walk-in cold room in the kitchen stopped cooling, and we have fish inside."* (Premium contract, Kalda cold room: the AI must answer urgent, included in the contract, with a deadline). Keep 3–4 s of the AI's voice under the narration.
4. Hang up → open the new card in **Call-backs** (request, summary, transcript).

From a personal phone, the number isn't on file: the AI asks for the restaurant's name, which is expected.

### 4 · Inbox: `04_inbox.mp3` (10.6 s)

> An e-mail asks when the technician is coming. One click drafts the reply from the customer file: Friday afternoon, and the part hasn't arrived yet. The employee rereads it, and sends.

**On screen**: **Inbox** → first e-mail → **Prepare reply** → the draft (Friday, December 5, 1:30–3:30 p.m., part not arrived) → **Send**. Then 2 s of **Customer file** (type `Fratelli Paris 15`).

### 5 · Morning work: `05_morning.mp3` (13.9 s)

> Every morning, the engine builds the work queues, like three hundred and five invoices to issue before the six-week limit. Payment reminders and renewal offers go out on their own, from fixed templates. A quote priced by the AI waits for a person to approve it.

**On screen**: **Invoices to issue** (counter 305 visible) → first card → the invoice page `/invoice/…` → **Renewals**: the top panel + an open "Sent automatically" row → **Quotes to send**: a quote from the AI with the name field and **Approve and send** (don't click).

### 6 · What the engine sees: `06_sees.mp3` (14.1 s)

> And the engine sees what nobody had time to see. This week, forty-three visits need attention: a part still in the warehouse, or not in stock at all. And three thousand eight hundred machines are due a leak check: over five hundred thousand euros of billable work.

**On screen**: **Planning** → Thu 3 → **Only visits that need attention** → a visit whose part is not in stock (warehouse and van counters) → **Checks & warranties**: counters 3,818 machines / €507k.

### 7 · Impact and price: `07_impact.mp3` (17.7 s)

> The CFO believes customers pay in fifty days. The data says seventy-three. Bringing that back to fifty frees over a million euros of cash, plus around half a million a year no longer lost. Our price: two thousand five hundred dollars a month. The first invoice queue alone pays for two years of it.

**On screen**: **Morning brief** → scroll down to **What people say vs what the data shows**, stop on the DSO row (50 → 73). Then title card: "€1M+ cash freed · ~€0.5M/year · $2,500/month".

### 8 · Close: `08_close.mp3` (9.6 s)

> Built in one day by two people and a team of Claude Code agents, with every figure tested against the raw data. Brévane couldn't hire. So we gave its office a second pair of hands.

**On screen**: `docs/assets/ai-orchestration-chart.png` (slow zoom), then a final card: logo + URL + "Forward Deployed Builders".

---

## To check before filming

- The figures on screen (Friday time slot, 305 invoices, 43 visits, 3,818 machines) come from the root README: check them on the live app.
- The root README (section 4) still announces €790/month and the "under the administrator's €10k threshold" argument: to align with $2,500/month.
