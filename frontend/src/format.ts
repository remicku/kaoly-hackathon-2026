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
