import { useEffect, useState } from 'react'
import { get } from '../api'
import type { RelancesAuto as Etat } from '../types'

const heure = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }) : null

/** État des relances de paiement qui partent seules, en tête de la file recouvrement. */
export default function RelancesAuto() {
  const [etat, setEtat] = useState<Etat | null>(null)

  useEffect(() => {
    const charger = () => get<Etat>('/api/relances/auto').then(setEtat, () => {})
    charger()
    const t = window.setInterval(charger, 30000)
    return () => window.clearInterval(t)
  }, [])

  if (!etat) return null
  const prochain = heure(etat.prochain_lot)

  return (
    <div className={`auto${etat.derniere_erreur ? ' auto-pause' : ''}`} role="status">
      <p className="auto-titre">
        Automatic reminders
        <span className={`tag ${!etat.actif ? '' : etat.derniere_erreur ? 'tag-erreur' : 'tag-traite'}`}>
          {!etat.actif ? 'Off' : etat.derniere_erreur ? 'Paused' : 'On'}
        </span>
      </p>
      {!etat.actif ? (
        <p>Reminders are waiting in this queue.</p>
      ) : (
        <>
          <p>
            {etat.envoyees.toLocaleString('en-US')} sent, {etat.en_attente.toLocaleString('en-US')} scheduled.
            {etat.en_attente > 0 && prochain ? ` Next batch at ${prochain}, ${etat.lot} at a time.` : ''}
          </p>
          {etat.derniere_erreur && (
            <p className="erreur">
              Last send refused: {etat.derniere_erreur}.{prochain ? ` Retrying at ${prochain}.` : ''}
            </p>
          )}
          <p className="auto-note">Nothing for you to do: every stage goes out on its own, formal notice included.</p>
        </>
      )}
    </div>
  )
}
