import { useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { dateTime, formatShortDate, formatEur, phrase } from '../format'
import { Avatar } from '../ui'
import { label } from '../labels'
import type { Action, ActionRules, QueueName, OutboxMessage } from '../types'

const AMOUNT_LABEL: Record<QueueName, string> = {
  invoices: 'Expected amount excl. VAT',
  collection: 'Balance due incl. VAT',
  renewals: 'Annual price excl. VAT',
  quotes: 'Quote amount excl. VAT',
  followups: 'Quote amount excl. VAT',
}

const DUE_DATE_LABEL: Record<QueueName, string> = {
  invoices: 'Invoice before',
  collection: 'Due on',
  renewals: 'Renewal on',
  quotes: 'Send before',
  followups: 'Follow up on',
}

const SOURCE: Record<string, string> = {
  invoice: 'Invoice',
  contract: 'Contract',
  plan: 'Plan',
  recommended_plan: 'Recommended plan',
  intervention: 'Visit',
  quote: 'Quote',
  subject: 'Subject',
  sent_on: 'Sent on',
  valid_until: 'Valid until',
  file: 'Source file',
  page: 'Page',
  lines: 'Line sources',
}

const time = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }) : null

/** What becomes of an action of an automatic queue: sent, upcoming (with the exact message), or excluded. */
function AutoMessage({ action, rules }: { action: Action; rules: ActionRules | null }) {
  if (action.status === 'sent') {
    return (
      <section className="message message-outgoing">
        <header className="message-head">
          <Avatar name="Brévane" />
          <div className="message-who">
            <strong>Sent automatically</strong>
            <span>No one had to click: the message below went out on its own.</span>
          </div>
        </header>
        <p className="message-text">{action.message}</p>
      </section>
    )
  }
  if (action.status === 'ignored') {
    return (
      <section className="message" role="status">
        <p className="message-text">
          Excluded from automatic sending. Use “Send automatically again” to put it back in a later batch.
        </p>
      </section>
    )
  }
  const a = rules?.auto
  if (!a) return null
  const relativeTime = a.ready
    ? `Goes out on its own in the next batch${time(a.next_batch) ? `, at ${time(a.next_batch)}` : ''}.`
    : `Scheduled: goes out on its own on ${formatShortDate(a.sends_on)}.`
  return (
    <section className="message message-outgoing" role="status">
      <header className="message-head">
        <Avatar name="Brévane" />
        <div className="message-who">
          <strong>Automatic message</strong>
          <span>{relativeTime}</span>
        </div>
      </header>
      <p className="message-text">{`Subject: ${a.subject}\n\n${a.body}`}</p>
    </section>
  )
}

type Props = {
  action: Action
  onSent: (m: OutboxMessage) => void
  onIgnored: () => void
  onNext: () => void
}

export default function ActionCard({ action, onSent, onIgnored, onNext }: Props) {
  const [rules, setRules] = useState<ActionRules | null>(null)
  const [message, setMessage] = useState(action.message ?? '')
  const [approvedBy, setApprovedBy] = useState('')
  const [busy, setBusy] = useState<'draft' | 'send' | 'ignore' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sendResult, setSendResult] = useState<OutboxMessage | null>(null)

  useEffect(() => {
    get<ActionRules>(`/api/actions/${encodeURIComponent(action.id)}/rules`)
      .then((r) => {
        setRules(r)
        // Quote prepared by the AI: the fixed e-mail is ready, it only needs approving.
        if (r.template) setMessage((m) => m || (r.template ?? ''))
      })
      .catch((e: Error) => setError(e.message))
  }, [action.id])

  const prepare = async () => {
    setBusy('draft')
    setError(null)
    try {
      const a = await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/draft`)
      setMessage(a.message ?? '')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Preparing the message failed.')
    } finally {
      setBusy(null)
    }
  }

  const send = async () => {
    setBusy('send')
    setError(null)
    try {
      const m = await post<OutboxMessage>(`/api/actions/${encodeURIComponent(action.id)}/send`, {
        message,
        approved_by: approvedBy.trim() || null,
      })
      setSendResult(m)
      onSent(m)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Sending failed.")
    } finally {
      setBusy(null)
    }
  }

  const restore = async () => {
    setBusy('ignore')
    setError(null)
    try {
      await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/restore`)
      onIgnored()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The action could not be restored.')
      setBusy(null)
    }
  }

  const ignore = async () => {
    setBusy('ignore')
    setError(null)
    try {
      await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/ignore`)
      onIgnored()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The action could not be ignored.")
      setBusy(null)
    }
  }

  const approval = rules?.approval_required ?? null
  const canSend = message.trim() !== '' && (!approval || approvedBy.trim() !== '') && busy === null
  const client = action.client
  const auto = rules?.automatic ?? false

  return (
    <article className="thread" aria-labelledby="fil-titre">
      <header className="thread-head">
        <div className="thread-titles">
          <h1 id="fil-titre">{action.title}</h1>
          <p className="thread-sub">
            <span>{client.name}</span>
            {client.chain && client.chain !== client.name && <span>{client.chain}</span>}
            <span className="tag">{client.site}</span>
            {approval && <span className="tag tag-approval">Approval required</span>}
          </p>
        </div>
        <div className="thread-actions">
          {auto ? (
            action.status === 'todo' ? (
              <button type="button" className="btn" onClick={ignore} disabled={busy !== null}>
                {busy === 'ignore' ? 'Excluding…' : "Don't send"}
              </button>
            ) : action.status === 'ignored' ? (
              <button type="button" className="btn" onClick={restore} disabled={busy !== null}>
                {busy === 'ignore' ? 'Restoring…' : 'Send automatically again'}
              </button>
            ) : null
          ) : (
            !sendResult && (
              <button type="button" className="btn" onClick={ignore} disabled={busy !== null}>
                {busy === 'ignore' ? 'Ignoring…' : 'Ignore'}
              </button>
            )
          )}
          <button type="button" className="btn" onClick={onNext}>
            Next
          </button>
        </div>
      </header>

      <div className="thread-body">
        <section className="message">
          <dl className="figures">
            <div>
              <dt>{AMOUNT_LABEL[action.queue]}</dt>
              <dd className="figure-strong">{formatEur(action.amount_eur)}</dd>
            </div>
            {action.due_date && (
              <div>
                <dt>{DUE_DATE_LABEL[action.queue]}</dt>
                <dd>{formatShortDate(action.due_date)}</dd>
              </div>
            )}
            {rules?.days_late ? (
              <div>
                <dt>Overdue</dt>
                <dd className="figure-alert">{rules.days_late} days</dd>
              </div>
            ) : null}
            {rules?.step && (
              <div>
                <dt>Reminder stage</dt>
                <dd>{label(rules.step)}</dd>
              </div>
            )}
          </dl>
          <p className="message-text">{phrase(action.reason)}</p>
          {Object.keys(action.sources).length > 0 && (
            <table className="sources">
              <caption>File documents</caption>
              <tbody>
                {Object.entries(action.sources).map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">{SOURCE[k] ?? label(k)}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        {auto && <AutoMessage action={action} rules={rules} />}
        {(auto || !rules) && error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        {sendResult && (
          <section className="message message-outgoing" role="status">
            <header className="message-head">
              <Avatar name="Brévane" />
              <div className="message-who">
                <strong>{sendResult.delivered ? 'Message sent' : 'Message not sent'}</strong>
                <span>
                  {sendResult.delivered ? `Sent to ${sendResult.demo_recipient} by ${label(sendResult.channel)}` : sendResult.error}
                </span>
              </div>
              <time className="message-date">{dateTime(sendResult.sent_at)}</time>
            </header>
            <p className="message-text">{sendResult.body}</p>
            <div className="message-foot">
              {sendResult.delivered ? (
                <button type="button" className="btn btn-primary" onClick={onNext}>
                  Next action
                </button>
              ) : (
                <button type="button" className="btn" onClick={() => setSendResult(null)}>
                  Back to the message
                </button>
              )}
            </div>
          </section>
        )}
      </div>

      {!sendResult && rules && !auto && (
        <div className="draft">
          <div className="draft-head">
            <span>
              To <strong>{rules?.intended_recipient ?? 'unknown recipient'}</strong>
            </span>
            {message && (
              <button type="button" className="link-button" onClick={prepare} disabled={busy !== null}>
                {busy === 'draft' ? 'Drafting…' : 'Redraft'}
              </button>
            )}
          </div>
          {!message && busy !== 'draft' ? (
            <div className="draft-empty">
              <p>The assistant drafts the message using only figures from the file. You can edit everything.</p>
              <button type="button" className="btn btn-primary" onClick={prepare} disabled={busy !== null}>
                Prepare message
              </button>
            </div>
          ) : (
            <>
              <textarea
                className="draft-text"
                aria-label="Message to the customer"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                disabled={busy === 'draft'}
                placeholder={busy === 'draft' ? 'Drafting…' : undefined}
                rows={9}
              />
              {approval && (
                <div className="draft-approval">
                  <label htmlFor="approved-by">
                    Approval required ({approval}). Approved by
                  </label>
                  <input
                    id="approved-by"
                    className="field"
                    value={approvedBy}
                    onChange={(e) => setApprovedBy(e.target.value)}
                    placeholder="Your name"
                    autoComplete="name"
                  />
                </div>
              )}
              <div className="draft-foot">
                <button type="button" className="btn btn-primary" onClick={send} disabled={!canSend}>
                  {busy === 'send' ? 'Sending…' : approval ? 'Approve and send' : 'Send'}
                </button>
                <span className="draft-note">Messages go to the test address.</span>
              </div>
            </>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </article>
  )
}
