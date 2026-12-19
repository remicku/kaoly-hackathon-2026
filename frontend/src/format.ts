// Shared formats (amounts, dates).

const eur = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR' })
const eurRounded = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const longDate = new Intl.DateTimeFormat('en-US', { day: 'numeric', month: 'long', year: 'numeric' })
const shortDate = new Intl.DateTimeFormat('en-US', { day: '2-digit', month: '2-digit', year: 'numeric' })

/** 1176.38 → "€1,176.38"; rounded to the euro if rounded = true. */
export function formatEur(amount: number, rounded = false): string {
  return (rounded ? eurRounded : eur).format(amount)
}

function parse(iso: string): Date {
  // A date alone (2026-12-01) is read in local time, not in UTC.
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
}

/** "2026-12-01" → "December 1, 2026" */
export function formatDate(iso: string): string {
  const d = parse(iso)
  const text = longDate.format(d)
  return text
}

/** "2026-12-01" → "12/01/2026" */
export function formatShortDate(iso: string): string {
  return shortDate.format(parse(iso))
}

/** List timestamp: the time if today, otherwise "Dec 12", otherwise the full date. */
export function relativeTime(iso: string): string {
  const d = parse(iso)
  const now = new Date()
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
  }
  if (d.getFullYear() === now.getFullYear()) {
    return d.toLocaleDateString('en-US', { day: 'numeric', month: 'short' })
  }
  return d.toLocaleDateString('en-US')
}

/** Full date and time, for a message header. */
export function dateTime(iso: string): string {
  return parse(iso).toLocaleString('en-US', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Engine text ("a · b · c") turned into a sentence: "A, b, c." */
export function phrase(text: string): string {
  const s = text
    .split(' · ')
    .map((x) => x.trim())
    .filter(Boolean)
    .join(', ')
  if (!s) return s
  return s.charAt(0).toUpperCase() + s.slice(1) + (/[.!?]$/.test(s) ? '' : '.')
}
