// Morning brief for management: key figures, today's risks, decisions waiting, the queues. Same numbers as the
// e-mail (computed by the engine, no AI), and a real send to the demo inbox.
import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { formatEur } from '../format'
import { QUEUE_LABELS } from '../labels'
import { Link } from '../router'
import type { QueueName, OutboxMessage } from '../types'
import { Skeleton, Empty } from '../ui'
import './brief.css'

type Row = { title: string; count?: number; amount_eur: number | null; unit?: string | null; link: string }
type Risk = Row & { type: string; detail: string }
type QueueRow = { queue: QueueName; count: number; amount_eur: number; auto?: number; link: string }
type Brief = {
  subject: string
  figures: {
    kpis: {
      ai_calls: number
      to_call_back: number
      messages_sent: number
      auto_messages: number
      decisions: number
      to_collect_eur: number
      overdue_invoices: number
    }
    decisions: Row[]
    risks: Risk[]
    queues: QueueRow[]
    auto_send: boolean
  }
}

const TINT: Record<string, string> = {
  'Part missing': 'br-t-red',
  'Overdue invoice': 'br-t-orange',
  'Contract expiring': 'br-t-blue',
  'Invoice deadline': 'br-t-violet',
}

const n = (x: number) => x.toLocaleString('en-US')

export default function BriefPage({ onSent }: { onSent?: () => void }) {
  const [brief, setBrief] = useState<Brief | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'load' | 'send' | null>('load')
  const [sendResult, setSendResult] = useState<OutboxMessage | null>(null)

  const load = useCallback(() => {
    setBusy('load')
    setError(null)
    get<Brief>('/api/brief')
      .then(setBrief)
      .catch((e: Error) => setError(e.message))
      .finally(() => setBusy(null))
  }, [])

  useEffect(load, [load])

  const send = async () => {
    setBusy('send')
    setError(null)
    setSendResult(null)
    try {
      setSendResult(await post<OutboxMessage>('/api/brief/send'))
      onSent?.()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The brief could not be sent.')
    } finally {
      setBusy(null)
    }
  }

  const d = brief?.figures

  return (
    <div className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>Morning brief</h1>
          <p className="thread-sub">
            <span>{brief ? brief.subject.replace('Morning brief · ', '') : 'For management, every morning at 8 a.m.'}</span>
            <span className="tag">Computed by the engine, no AI</span>
          </p>
        </div>
        <div className="thread-actions">
          <button type="button" className="btn" onClick={load} disabled={busy !== null}>
            {busy === 'load' ? 'Refreshing…' : 'Refresh'}
          </button>
          <button type="button" className="btn btn-primary" onClick={send} disabled={busy !== null || !brief}>
            {busy === 'send' ? 'Sending…' : 'Send to management'}
          </button>
        </div>
      </header>

      <div className="thread-body br-body">
        {sendResult && (
          <p className={`br-result ${sendResult.delivered ? 'br-ok' : 'br-ko'}`} role="status">
            {sendResult.delivered
              ? `Sent. Demo mode: delivered to ${sendResult.demo_recipient}, not to ${sendResult.intended_recipient}.`
              : `Not sent: ${sendResult.error}.`}
          </p>
        )}
        {error && (
          <p className="br-result br-ko" role="alert">
            {error}
          </p>
        )}

        {!d && busy === 'load' ? (
          <Skeleton />
        ) : !d ? (
          <Empty title="The brief could not be computed">Try Refresh in a moment.</Empty>
        ) : (
          <>
            <div className="br-kpis">
              <Kpi
                label="Calls taken by the AI"
                value={n(d.kpis.ai_calls)}
                sub={d.kpis.to_call_back ? `${n(d.kpis.to_call_back)} to call back` : 'last 24 hours'}
                link="/callbacks"
              />
              <Kpi
                label="Messages sent"
                value={n(d.kpis.messages_sent)}
                sub={d.auto_send ? `${n(d.kpis.auto_messages)} automatic reminders` : 'last 24 hours'}
                link="/sent"
              />
              <Kpi
                label="Waiting for a decision"
                value={n(d.kpis.decisions)}
                sub="formal notices, large quotes, call-backs"
                accent={d.kpis.decisions > 0}
              />
              <Kpi
                label="Overdue to collect"
                value={formatEur(d.kpis.to_collect_eur, true)}
                sub={`${n(d.kpis.overdue_invoices)} invoices, incl. VAT`}
                link="/work/collection"
              />
            </div>

            <div className="br-grid">
              <section className="br-card">
                <h2>Today's risks</h2>
                {d.risks.length === 0 ? (
                  <p className="br-empty">No particular risk this morning.</p>
                ) : (
                  <ul className="br-rows">
                    {d.risks.map((r, i) => (
                      <li key={i}>
                        <Link to={r.link} className="br-row">
                          <span className={`br-type ${TINT[r.type] ?? ''}`}>{r.type}</span>
                          <span className="br-row-body">
                            <strong>{r.title}</strong>
                            <span>{r.detail}</span>
                          </span>
                          {r.amount_eur !== null && (
                            <span className="br-amount">
                              {formatEur(r.amount_eur, true)}
                              {r.unit && <small>{r.unit}</small>}
                            </span>
                          )}
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <div className="br-column">
                <section className="br-card">
                  <h2>Waiting for a human</h2>
                  {d.decisions.length === 0 ? (
                    <p className="br-empty">Nothing waits for a decision.</p>
                  ) : (
                    <ul className="br-rows">
                      {d.decisions.map((x) => (
                        <li key={x.title}>
                          <Link to={x.link} className="br-row">
                            <span className="br-number">{n(x.count ?? 0)}</span>
                            <span className="br-row-body">
                              <strong>{x.title}</strong>
                            </span>
                            {x.amount_eur !== null && (
                              <span className="br-amount">
                                {formatEur(x.amount_eur, true)}
                                {x.unit && <small>{x.unit}</small>}
                              </span>
                            )}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="br-card">
                  <h2>This morning's queues</h2>
                  <ul className="br-rows">
                    {d.queues.map((f) => (
                      <li key={f.queue}>
                        <Link to={f.link} className="br-row">
                          <span className="br-number">{n(f.count + (f.auto ?? 0))}</span>
                          <span className="br-row-body">
                            <strong>{QUEUE_LABELS[f.queue]}</strong>
                            <span>
                              {f.auto ? `${n(f.auto)} handled automatically` : `${n(f.count)} for the team`}
                            </span>
                          </span>
                          {f.amount_eur > 0 && <span className="br-amount">{formatEur(f.amount_eur, true)}</span>}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
            </div>

            <Reality />

            <p className="br-note">
              Sent to management every morning at 8 a.m. Every figure comes from the rules engine, the call-backs and
              the messages actually sent; in this demo the e-mail goes to the demo inbox.
            </p>
          </>
        )}
      </div>
    </div>
  )
}

type Claim = {
  who: string
  source: string
  quote: string
  measured: string
  detail: string
  verdict: 'wrong' | 'confirmed' | 'overstated'
}

const VERDICT: Record<Claim['verdict'], { label: string; tint: string }> = {
  wrong: { label: 'Wrong', tint: 'br-t-red' },
  overstated: { label: 'Overstated', tint: 'br-t-orange' },
  confirmed: { label: 'Confirmed', tint: 'br-t-blue' },
}

// What managers said in their interviews, against the figure the engine recomputes from the raw files.
function Reality() {
  const [rows, setRows] = useState<Claim[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    get<Claim[]>('/api/brief/reality')
      .then(setRows)
      .catch((e: Error) => setError(e.message))
  }, [])

  if (error) return <p className="br-result br-ko">{error}</p>
  if (!rows) return null
  return (
    <section className="br-card br-reality">
      <h2>What people say vs what the data shows</h2>
      <ul className="br-rows">
        {rows.map((r) => (
          <li key={r.quote} className="br-row br-claim">
            <span className={`br-type ${VERDICT[r.verdict].tint}`}>{VERDICT[r.verdict].label}</span>
            <span className="br-row-body">
              <strong>“{r.quote}”</strong>
              <span>
                {r.who}, interview · {r.detail}
              </span>
            </span>
            <span className="br-amount">{r.measured}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Kpi({ label, value, sub, link, accent }: { label: string; value: string; sub: string; link?: string; accent?: boolean }) {
  const body = (
    <>
      <span className="br-kpi-label">{label}</span>
      <span className="br-kpi-value">{value}</span>
      <span className="br-kpi-sub">{sub}</span>
    </>
  )
  return link ? (
    <Link to={link} className={`br-kpi${accent ? ' br-kpi-accent' : ''}`}>
      {body}
    </Link>
  ) : (
    <div className={`br-kpi${accent ? ' br-kpi-accent' : ''}`}>{body}</div>
  )
}
