import { useEffect, useState } from 'react'
import { get } from '../api'
import { FileBlocks } from '../clients/ClientsPage'
import { dateTime, formatEur, relativeTime } from '../format'
import { ORIGIN_LABELS, CALLBACK_LABELS, label } from '../labels'
import { Link } from '../router'
import type { ClientSheet, Callback } from '../types'
import { Avatar, InboxRow, Skeleton, Empty, View } from '../ui'

const duration = (s: number | null) => (s === null ? null : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`)
const nameOf = (r: Callback) =>
  r.client?.name ?? r.number ?? (r.origin === 'browser' ? 'Browser call' : 'Hidden number')
/** Number to call back: the one that called, otherwise the one of the customer recognised during the call (browser call). */
const dialNumber = (r: Callback) => r.number ?? r.client?.phone ?? null

/** The file of the customer recognised during the call, to call back with everything at hand (one key per customer). */
function CallerFile({ clientId }: { clientId: string }) {
  const [sheet, setSheet] = useState<ClientSheet | null>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    get<ClientSheet>(`/api/clients/${encodeURIComponent(clientId)}`).then(setSheet, () => setError(true))
  }, [clientId])
  return (
    <section className="caller-file" aria-label="Customer file">
      <header className="caller-file-head">
        <h2 className="subheading">Customer file</h2>
        <Link to={`/clients/${encodeURIComponent(clientId)}`}>Open the full file</Link>
      </header>
      {error ? (
        <p className="note">The customer file could not be loaded.</p>
      ) : !sheet ? (
        <Skeleton />
      ) : (
        <FileBlocks s={sheet} />
      )}
    </section>
  )
}

function Detail({ r, onHandled }: { r: Callback; onHandled: (id: string) => void }) {
  const d = duration(r.duration_s)
  const tel = dialNumber(r)
  return (
    <article className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{r.reason ?? (r.status === 'in_progress' ? 'Call in progress' : 'Incoming call')}</h1>
          <p className="thread-sub">
            <span>{r.client ? r.client.name : 'Unidentified customer'}</span>
            {r.client && <span className="tag">{r.client.site}</span>}
            <span className={`tag tag-${r.status}`}>{CALLBACK_LABELS[r.status] ?? label(r.status)}</span>
            {tel && <a className="thread-phone" href={`tel:${tel.replace(/\s/g, '')}`}>{tel}</a>}
            {r.client?.email && <span>{r.client.email}</span>}
          </p>
        </div>
        {r.status !== 'done' && (
          <div className="thread-actions">
            {r.status === 'to_call_back' && (
              <button type="button" className="btn" onClick={() => onHandled(r.id)}>
                Mark as handled
              </button>
            )}
            {tel && (
              <a className="btn btn-primary" href={`tel:${tel.replace(/\s/g, '')}`}>
                Call back
              </a>
            )}
          </div>
        )}
      </header>

      <div className="thread-body">
        <section className="message">
          <header className="message-head">
            <Avatar name="Phone desk" />
            <div className="message-who">
              <strong>Phone desk</strong>
              <span>
                {r.number ? `Call from ${r.number}, ` : r.origin === 'phone' ? 'Hidden number, ' : ''}
                {ORIGIN_LABELS[r.origin] ?? label(r.origin)}
                {d ? `, ${d}` : ''}
              </span>
            </div>
            <time className="message-date">{dateTime(r.started_at)}</time>
          </header>
          {r.status === 'in_progress' ? (
            <p className="message-text waiting">The assistant is on the line with the customer.</p>
          ) : r.recap === null ? (
            <p className="message-text waiting">Summary being written.</p>
          ) : (
            <p className="message-text">{r.recap}</p>
          )}

          {r.quote && (
            <a className="attachment" href={`/quote/${r.quote.id}`} target="_blank" rel="noreferrer">
              <span className="attachment-type">Quote</span>
              <span className="attachment-body">
                <strong>
                  {r.quote.id}
                  {r.quote.estimation ? ' (estimate)' : ''}
                </strong>
                <span>
                  {formatEur(r.quote.total_excl_vat)} excl. VAT, {formatEur(r.quote.total_incl_vat)} incl. VAT
                </span>
              </span>
              <span className="tag">{label(r.quote.status)}</span>
            </a>
          )}
          {r.ticket && <p className="note">Passed to an advisor, ticket {r.ticket}.</p>}
          {!tel && r.status !== 'in_progress' && (
            <p className="note">No number to call back: the caller was not identified during the call.</p>
          )}
        </section>

        {r.client && <CallerFile key={r.client.id} clientId={r.client.id} />}

        {r.transcription.length > 0 && (
          <section className="transcription" aria-label="Transcript">
            <h2 className="subheading">Transcript</h2>
            <ol>
              {r.transcription.map((x, i) => (
                <li key={i} className={`bubble bubble-${x.speaker}`}>
                  <span className="bubble-speaker">{x.speaker === 'ai' ? 'Assistant' : 'Customer'}</span>
                  <span className="bulle-texte">{x.text}</span>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </article>
  )
}

type Props = { callbacks: Callback[] | null; error: boolean; onHandled: (id: string) => void }

export default function Callbacks({ callbacks, error, onHandled }: Props) {
  const [tab, setTab] = useState<'open' | 'handled'>('open')
  const [sel, setSel] = useState<string | null>(null)

  const openOnes = callbacks?.filter((r) => r.status !== 'done') ?? []
  const handled = callbacks?.filter((r) => r.status === 'done') ?? []
  const list = tab === 'open' ? openOnes : handled
  const current = list.find((r) => r.id === sel) ?? list[0] ?? null

  const switchTab = (o: 'open' | 'handled') => {
    setTab(o)
    setSel(null)
  }

  return (
    <View
      open={sel !== null && current !== null}
      onBack={() => setSel(null)}
      list={
        <>
          <header className="list-head">
            <h1>Call-backs</h1>
            <div className="segments" role="tablist" aria-label="Status">
              <button type="button" role="tab" aria-selected={tab === 'open'} onClick={() => switchTab('open')}>
                To call back <span className="segments-n">{openOnes.length}</span>
              </button>
              <button type="button" role="tab" aria-selected={tab === 'handled'} onClick={() => switchTab('handled')}>
                Handled <span className="segments-n">{handled.length}</span>
              </button>
            </div>
          </header>
          {error && !callbacks ? (
            <Empty title="Call-backs could not be loaded">Retrying automatically in a few seconds.</Empty>
          ) : !callbacks ? (
            <Skeleton />
          ) : list.length === 0 ? (
            <Empty title={tab === 'open' ? 'No calls to return' : 'No handled calls'}>
              {tab === 'open' ? "Calls taken while the line is busy land here." : null}
            </Empty>
          ) : (
            <div className="list">
              {list.map((r) => (
                <InboxRow
                  key={r.id}
                  active={r.id === current?.id}
                  onClick={() => setSel(r.id)}
                  l={{
                    id: r.id,
                    name: nameOf(r),
                    relativeTime: relativeTime(r.started_at),
                    subject: r.reason ?? (r.status === 'in_progress' ? 'Call in progress' : 'Summary in progress'),
                    excerpt: r.recap,
                    bold: r.status === 'to_call_back',
                    labels: (
                      <>
                        {r.status === 'in_progress' && <span className="tag tag-in_progress">On the line</span>}
                        {r.client && <span className="tag">{r.client.site}</span>}
                        {r.quote && <span className="tag">Quote {formatEur(r.quote.total_excl_vat, true)} excl. VAT</span>}
                      </>
                    ),
                  }}
                />
              ))}
            </div>
          )}
        </>
      }
      detail={
        current ? (
          <Detail key={current.id} r={current} onHandled={onHandled} />
        ) : (
          <Empty title="No call selected" />
        )
      }
    />
  )
}
