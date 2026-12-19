import { useCallback, useEffect, useState } from 'react'
import { get } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { FILE_LABELS } from '../labels'
import type { Action, FileAction, QueueSummary } from '../types'
import { LigneBoite, Squelette, Vide, Vue } from '../ui'
import ActionCard from './ActionCard'
import RelancesAuto from './RelancesAuto'

const PAGE = 30

type Props = { file: FileAction; resume: QueueSummary | null; onChange: () => void }

/** Une file du travail du matin, présentée comme une boîte de réception. */
export default function FileView({ file, resume, onChange }: Props) {
  const [limit, setLimit] = useState(PAGE)
  const [actions, setActions] = useState<Action[] | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const auto = resume?.automatique ?? false

  // File automatique : on montre aussi ce qui est parti et ce qui est exclu, pas seulement ce qui reste à faire.
  const charger = useCallback(() => {
    get<Action[]>(`/api/actions?file=${file}&limit=${limit}${auto ? '&statut=tout' : ''}`).then(
      (a) => {
        setActions(a)
        setErreur(null)
      },
      (e: Error) => setErreur(e.message),
    )
  }, [file, limit, auto])

  useEffect(() => {
    charger()
  }, [charger])

  const courant = actions?.find((a) => a.id === sel) ?? actions?.[0] ?? null
  const total = (auto ? resume?.total : resume?.nb) ?? 0

  const suivante = () => {
    const i = actions && courant ? actions.findIndex((a) => a.id === courant.id) : -1
    const next = actions && i >= 0 ? (actions[i + 1] ?? actions[i - 1]) : undefined
    setSel(next?.id ?? null)
    charger()
  }

  return (
    <Vue
      ouvert={sel !== null}
      onRetour={() => setSel(null)}
      liste={
        <>
          <header className="liste-tete">
            <h1>{FILE_LABELS[file]}</h1>
            {resume && (!auto || resume.nb > 0) && (
              <p className="liste-sous">
                {resume.nb.toLocaleString('en-US')} {resume.nb > 1 ? 'actions' : 'action'} for{' '}
                {formatEur(resume.montant_eur, true)}
                {resume.validation > 0 && (
                  <span className="tag tag-validation">{resume.validation.toLocaleString('en-US')} to approve</span>
                )}
              </p>
            )}
            {auto && <RelancesAuto file={file} onChange={charger} />}
          </header>
          {erreur && !actions ? (
            <Vide titre="The queue could not be loaded">{erreur}</Vide>
          ) : !actions ? (
            <Squelette />
          ) : actions.length === 0 ? (
            <Vide titre="Nothing to do in this queue">
              {auto ? 'Every message in this queue goes out on its own.' : null}
            </Vide>
          ) : (
            <div className="liste">
              {actions.map((a) => (
                <LigneBoite
                  key={a.id}
                  active={a.id === courant?.id}
                  onClick={() => setSel(a.id)}
                  l={{
                    id: a.id,
                    nom: a.client.nom,
                    quand: formatEur(a.montant_eur, true),
                    objet: a.titre,
                    fort: a.statut === 'a_faire' && !a.auto,
                    etiquettes: (
                      <>
                        <span className="tag">{a.client.site}</span>
                        {a.echeance && <span className="tag">{formatDateCourte(a.echeance)}</span>}
                        {a.statut === 'envoye' && (
                          <span className="tag tag-traite">{auto ? 'Sent automatically' : 'Sent'}</span>
                        )}
                        {a.auto && a.statut === 'a_faire' && <span className="tag tag-en_cours">Automatic</span>}
                        {a.auto && a.statut === 'ignore' && <span className="tag">Excluded</span>}
                      </>
                    ),
                  }}
                />
              ))}
              {actions.length < total && (
                <button type="button" className="liste-plus" onClick={() => setLimit((l) => l + PAGE)}>
                  Show {Math.min(PAGE, total - actions.length)} more ({actions.length} of{' '}
                  {total.toLocaleString('en-US')})
                </button>
              )}
            </div>
          )}
        </>
      }
      detail={
        courant ? (
          <ActionCard
            key={courant.id}
            action={courant}
            onSent={onChange}
            onIgnored={() => {
              onChange()
              suivante()
            }}
            onNext={suivante}
          />
        ) : (
          <Vide titre="No action selected" />
        )
      }
    />
  )
}
