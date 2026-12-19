import { useCallback, useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatDateCourte, formatEur } from '../format'
import { FILE_LABELS } from '../labels'
import type { Action, FileAction, OutboxMessage, QueueSummary } from '../types'
import ActionCard from './ActionCard'
import Outbox from './Outbox'
import QueueTabs from './QueueTabs'
import './cockpit.css'

const PAGE = 30

export default function CockpitPage() {
  const [queues, setQueues] = useState<QueueSummary[] | null>(null)
  const [file, setFile] = useState<FileAction>('factures')
  const [limit, setLimit] = useState(PAGE)
  const [actions, setActions] = useState<Action[] | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [outbox, setOutbox] = useState<OutboxMessage[]>([])
  const [erreur, setErreur] = useState<string | null>(null)
  const detailRef = useRef<HTMLDivElement>(null)

  const loadQueues = useCallback(() => {
    get<QueueSummary[]>('/api/queues')
      .then(setQueues)
      .catch((e: Error) => setErreur(e.message))
  }, [])

  const loadActions = useCallback(
    (keepSelection: boolean) => {
      get<Action[]>(`/api/actions?file=${file}&limit=${limit}`)
        .then((acts) => {
          setActions(acts)
          setSelected((cur) => (keepSelection && cur && acts.some((a) => a.id === cur) ? cur : (acts[0]?.id ?? null)))
        })
        .catch((e: Error) => setErreur(e.message))
    },
    [file, limit],
  )

  const loadOutbox = useCallback(() => {
    get<OutboxMessage[]>('/api/outbox')
      .then(setOutbox)
      .catch(() => {})
  }, [])

  useEffect(() => {
    loadQueues()
    loadOutbox()
  }, [loadQueues, loadOutbox])

  useEffect(() => {
    loadActions(true)
  }, [loadActions])

  const choisirFile = (f: FileAction) => {
    setFile(f)
    setLimit(PAGE)
    setActions(null)
    setSelected(null)
  }

  const ouvrir = (id: string) => {
    setSelected(id)
    if (window.matchMedia('(max-width: 900px)').matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    }
  }

  const suivante = () => {
    const i = actions?.findIndex((a) => a.id === selected) ?? -1
    const next = actions && i >= 0 ? (actions[i + 1] ?? actions[i - 1]) : undefined
    setSelected(next?.id ?? null)
    loadActions(true) // garde « next » s'il est encore dans la file, sinon la première action
  }

  const current = actions?.find((a) => a.id === selected) ?? null
  const total = queues?.find((q) => q.file === file)?.nb ?? 0

  return (
    <div className="co-page">
      <header className="co-entete">
        <h1>Le travail du matin</h1>
        <p className="muted">
          Chaque ligne vient du moteur de règles, appliqué aux données de Paris (Sellsy, Sage) et de Lyon (EBP). L'IA ne
          fait que rédiger le message, avec les seuls chiffres du moteur. Rien ne part sans votre validation.
        </p>
      </header>

      {erreur && (
        <p className="co-erreur" role="alert">
          {erreur}
        </p>
      )}

      {queues ? (
        <QueueTabs queues={queues} active={file} onSelect={choisirFile} />
      ) : (
        <p className="muted">Calcul des files…</p>
      )}

      <div className="co-grille">
        <section className="co-liste" aria-label={FILE_LABELS[file]}>
          {actions === null ? (
            <p className="muted co-pad">Chargement…</p>
          ) : actions.length === 0 ? (
            <p className="muted co-pad">Rien à faire dans cette file.</p>
          ) : (
            <>
              <ol className="co-lignes">
                {actions.map((a) => (
                  <li key={a.id}>
                    <button
                      type="button"
                      className={`co-ligne${a.id === selected ? ' co-ligne-active' : ''}`}
                      aria-current={a.id === selected ? 'true' : undefined}
                      onClick={() => ouvrir(a.id)}
                    >
                      <span className="co-ligne-client">{a.client.nom}</span>
                      <span className="co-ligne-montant data">{formatEur(a.montant_eur, true)}</span>
                      <span className="co-ligne-titre">
                        <span className="co-ligne-site">{a.client.site}</span> · {a.titre}
                      </span>
                      {a.echeance && <span className="co-ligne-date data">{formatDateCourte(a.echeance)}</span>}
                    </button>
                  </li>
                ))}
              </ol>
              {actions.length < total && (
                <button type="button" className="btn co-plus" onClick={() => setLimit((l) => l + PAGE)}>
                  Afficher {Math.min(PAGE, total - actions.length)} de plus ({actions.length} sur{' '}
                  {total.toLocaleString('fr-FR')})
                </button>
              )}
            </>
          )}
        </section>

        <div ref={detailRef} className="co-detail-zone">
          {current ? (
            <ActionCard
              key={current.id}
              action={current}
              onSent={(m) => {
                loadOutbox()
                if (m.livre) loadQueues()
              }}
              onIgnored={() => {
                loadQueues()
                suivante()
              }}
              onNext={suivante}
            />
          ) : (
            actions && actions.length > 0 && <p className="muted co-pad">Choisissez une action dans la liste.</p>
          )}
        </div>
      </div>

      <Outbox messages={outbox} />
    </div>
  )
}
