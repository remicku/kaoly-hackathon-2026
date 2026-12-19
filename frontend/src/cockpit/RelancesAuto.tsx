import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatDateCourte } from '../format'
import type { FileAction, RelancesAuto as Etat } from '../types'

const heure = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }) : null

const TITRE: Partial<Record<FileAction, string>> = {
  devis: 'Automatic quote sending',
  recouvrement: 'Automatic payment reminders',
  renouvellements: 'Automatic renewal offers',
  relances: 'Automatic quote follow-ups',
}

const NOTE: Partial<Record<FileAction, string>> = {
  devis:
    'Quotes written by the team go out on their own. Quotes prepared by the AI wait here: they go out once a person approves them.',
  recouvrement: 'Nothing for you to do: every stage goes out on its own, formal notice included.',
  renouvellements: 'Nothing for you to do: each offer goes out 60 days before the contract expires.',
  relances: 'Nothing for you to do: each quote is followed up 7 days after it was sent.',
}

type Props = { file: FileAction; onChange?: () => void }

/** État des messages qui partent seuls, en tête d'une file automatique. Prévient la file quand un lot est parti. */
export default function RelancesAuto({ file, onChange }: Props) {
  const [etat, setEtat] = useState<Etat | null>(null)
  const vus = useRef<number | null>(null)

  useEffect(() => {
    const charger = () =>
      get<Etat>('/api/relances/auto').then((e) => {
        setEtat(e)
        const n = e.files[file]?.envoyees ?? 0
        if (vus.current !== null && n !== vus.current) onChange?.()
        vus.current = n
      }, () => {})
    charger()
    const t = window.setInterval(charger, 15000)
    return () => window.clearInterval(t)
  }, [file, onChange])

  if (!etat) return null
  const f = etat.files[file]
  if (!f) return null
  const prochain = heure(etat.prochain_lot)

  return (
    <div className={`auto${etat.derniere_erreur ? ' auto-pause' : ''}`} role="status">
      <p className="auto-titre">
        {TITRE[file] ?? 'Automatic messages'}
        <span className={`tag ${!etat.actif ? '' : etat.derniere_erreur ? 'tag-erreur' : 'tag-traite'}`}>
          {!etat.actif ? 'Off' : etat.derniere_erreur ? 'Paused' : 'On'}
        </span>
      </p>
      {!etat.actif ? (
        <p>Messages are waiting in this queue.</p>
      ) : (
        <>
          <p>
            {f.envoyees.toLocaleString('en-US')} sent, {f.en_attente.toLocaleString('en-US')} ready
            {f.planifiees > 0 && `, ${f.planifiees.toLocaleString('en-US')} scheduled`}.
            {f.en_attente > 0 && prochain ? ` Next batch at ${prochain}, ${etat.lot} at a time across queues.` : ''}
            {f.planifiees > 0 && f.prochaine_date ? ` Next scheduled send: ${formatDateCourte(f.prochaine_date)}.` : ''}
          </p>
          {etat.derniere_erreur && (
            <p className="erreur">
              Last send refused: {etat.derniere_erreur}.{prochain ? ` Retrying at ${prochain}.` : ''}
            </p>
          )}
          <p className="auto-note">{NOTE[file]}</p>
        </>
      )}
    </div>
  )
}
