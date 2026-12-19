import { useEffect, useState } from 'react'
import { get } from '../api'
import type { RelancesAuto as Etat } from '../types'

const heure = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : null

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
        Relances automatiques
        <span className={`tag ${!etat.actif ? '' : etat.derniere_erreur ? 'tag-erreur' : 'tag-traite'}`}>
          {!etat.actif ? 'Désactivées' : etat.derniere_erreur ? 'En pause' : 'Actives'}
        </span>
      </p>
      {!etat.actif ? (
        <p>Les relances attendent dans cette file.</p>
      ) : (
        <>
          <p>
            {etat.envoyees.toLocaleString('fr-FR')} envoyées, {etat.en_attente.toLocaleString('fr-FR')} programmées.
            {etat.en_attente > 0 && prochain ? ` Prochain envoi à ${prochain}, par lots de ${etat.lot}.` : ''}
          </p>
          {etat.derniere_erreur && (
            <p className="erreur">
              Dernier envoi refusé : {etat.derniere_erreur}.{prochain ? ` Nouvel essai à ${prochain}.` : ''}
            </p>
          )}
          <p className="auto-note">Aucune action de votre part : tous les paliers partent seuls, mise en demeure comprise.</p>
        </>
      )}
    </div>
  )
}
