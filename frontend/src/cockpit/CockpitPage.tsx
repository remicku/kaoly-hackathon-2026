import { useCallback, useEffect, useState } from 'react'
import { get } from '../api'
import { formatShortDate, formatEur } from '../format'
import { QUEUE_LABELS } from '../labels'
import type { Action, QueueName, QueueSummary } from '../types'
import { InboxRow, Skeleton, Empty, View } from '../ui'
import ActionCard from './ActionCard'
import AutoSend from './AutoSend'

const PAGE = 30

type Props = { queue: QueueName; summary: QueueSummary | null; onChange: () => void }

/** A queue of the morning work, shown as an inbox. */
export default function QueueView({ queue, summary, onChange }: Props) {
  const [limit, setLimit] = useState(PAGE)
  const [actions, setActions] = useState<Action[] | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const auto = summary?.automatic ?? false

  // Automatic queue: also show what went out and what was excluded, not only what is left to do.
  const load = useCallback(() => {
    get<Action[]>(`/api/actions?queue=${queue}&limit=${limit}${auto ? '&status=all' : ''}`).then(
      (a) => {
        setActions(a)
        setError(null)
      },
      (e: Error) => setError(e.message),
    )
  }, [queue, limit, auto])

  useEffect(() => {
    load()
  }, [load])

  const current = actions?.find((a) => a.id === sel) ?? actions?.[0] ?? null
  const total = (auto ? summary?.total : summary?.count) ?? 0

  const nextOne = () => {
    const i = actions && current ? actions.findIndex((a) => a.id === current.id) : -1
    const next = actions && i >= 0 ? (actions[i + 1] ?? actions[i - 1]) : undefined
    setSel(next?.id ?? null)
    load()
  }

  return (
    <View
      open={sel !== null}
      onBack={() => setSel(null)}
      list={
        <>
          <header className="list-head">
            <h1>{QUEUE_LABELS[queue]}</h1>
            {summary && (!auto || summary.count > 0) && (
              <p className="list-sub">
                {summary.count.toLocaleString('en-US')} {summary.count > 1 ? 'actions' : 'action'} for{' '}
                {formatEur(summary.amount_eur, true)}
                {summary.approval > 0 && (
                  <span className="tag tag-approval">{summary.approval.toLocaleString('en-US')} to approve</span>
                )}
              </p>
            )}
            {auto && <AutoSend queue={queue} onChange={load} />}
          </header>
          {error && !actions ? (
            <Empty title="The queue could not be loaded">{error}</Empty>
          ) : !actions ? (
            <Skeleton />
          ) : actions.length === 0 ? (
            <Empty title="Nothing to do in this queue">
              {auto ? 'Every message in this queue goes out on its own.' : null}
            </Empty>
          ) : (
            <div className="list">
              {actions.map((a) => (
                <InboxRow
                  key={a.id}
                  active={a.id === current?.id}
                  onClick={() => setSel(a.id)}
                  l={{
                    id: a.id,
                    name: a.client.name,
                    relativeTime: formatEur(a.amount_eur, true),
                    subject: a.title,
                    bold: a.status === 'todo' && !a.auto,
                    labels: (
                      <>
                        <span className="tag">{a.client.site}</span>
                        {a.due_date && <span className="tag">{formatShortDate(a.due_date)}</span>}
                        {a.status === 'sent' && (
                          <span className="tag tag-done">{auto ? 'Sent automatically' : 'Sent'}</span>
                        )}
                        {a.auto && a.status === 'todo' && <span className="tag tag-in_progress">Automatic</span>}
                        {a.auto && a.status === 'ignored' && <span className="tag">Excluded</span>}
                      </>
                    ),
                  }}
                />
              ))}
              {actions.length < total && (
                <button type="button" className="list-more" onClick={() => setLimit((l) => l + PAGE)}>
                  Show {Math.min(PAGE, total - actions.length)} more ({actions.length} of{' '}
                  {total.toLocaleString('en-US')})
                </button>
              )}
            </div>
          )}
        </>
      }
      detail={
        current ? (
          <ActionCard
            key={current.id}
            action={current}
            onSent={onChange}
            onIgnored={() => {
              onChange()
              nextOne()
            }}
            onNext={nextOne}
          />
        ) : (
          <Empty title="No action selected" />
        )
      }
    />
  )
}
