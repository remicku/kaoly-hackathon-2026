// Formats français partagés (montants, dates).

const eur = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR' })
const eurRond = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const dateLongue = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
const dateCourte = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' })

/** 1176.38 → « 1 176,38 € » ; arrondi à l'euro si rond = true. */
export function formatEur(montant: number, rond = false): string {
  return (rond ? eurRond : eur).format(montant)
}

function parse(iso: string): Date {
  // Une date seule (2026-12-01) est lue en heure locale, pas en UTC.
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
}

/** « 2026-12-01 » → « 1er décembre 2026 » */
export function formatDate(iso: string): string {
  const d = parse(iso)
  const texte = dateLongue.format(d)
  return d.getDate() === 1 ? texte.replace(/^1 /, '1er ') : texte
}

/** « 2026-12-01 » → « 01/12/2026 » */
export function formatDateCourte(iso: string): string {
  return dateCourte.format(parse(iso))
}

/** Horodatage de liste : heure si aujourd'hui, sinon « 12 déc. », sinon date complète. */
export function quand(iso: string): string {
  const d = parse(iso)
  const now = new Date()
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  }
  if (d.getFullYear() === now.getFullYear()) {
    return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
  }
  return d.toLocaleDateString('fr-FR')
}

/** Date et heure complètes, pour l'en-tête d'un message. */
export function dateHeure(iso: string): string {
  return parse(iso).toLocaleString('fr-FR', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Texte du moteur (« a · b · c ») rendu en phrase : « A, b, c. » */
export function phrase(texte: string): string {
  const s = texte
    .split(' · ')
    .map((x) => x.trim())
    .filter(Boolean)
    .join(', ')
  if (!s) return s
  return s.charAt(0).toUpperCase() + s.slice(1) + (/[.!?]$/.test(s) ? '' : '.')
}
