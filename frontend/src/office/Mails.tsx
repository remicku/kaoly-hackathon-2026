import { useState } from 'react'
import { post } from '../api'
import { dateTime, relativeTime } from '../format'
import { label } from '../labels'
import type { AgentReply, OutboxMessage } from '../types'
import { Avatar, InboxRow, Skeleton, Empty, View } from '../ui'
import { newSessionId } from './session'

export type MailClient = {
  id: string
  thread: string
  mailbox: string
  date: string
  sender: string
  subject: string
  body: string
  client_id: string
  client_name: string
  site: 'Paris' | 'Lyon'
}

type Reply = {
  draftText: string | null
  tools: string[]
  escalated: boolean
  result: OutboxMessage | null
  state: 'idle' | 'drafting' | 'sending'
  error: string | null
}

const EMPTY: Reply = { draftText: null, tools: [], escalated: false, result: null, state: 'idle', error: null }
const mailboxOf = (m: MailClient) => (m.mailbox.startsWith('sav-lyon') ? 'Service desk Lyon' : 'Service desk Paris')

function Detail({
  mail,
  mailReply,
  refresh,
  onSent,
}: {
  mail: MailClient
  mailReply: Reply
  refresh: (p: Partial<Reply>) => void
  onSent: () => void
}) {
  const prepare = async () => {
    refresh({ state: 'drafting', error: null })
    try {
      const r = await post<AgentReply>('/api/agent', {
        session_id: newSessionId(`mail-${mail.id}`),
        message: `Subject: ${mail.subject}\n\n${mail.body}`,
        client_id: mail.client_id,
        channel: 'email',
      })
      refresh({ draftText: r.answer, tools: r.tools_called, escalated: r.escalated, state: 'idle' })
    } catch {
      refresh({ state: 'idle', error: "The draft could not be prepared. Try again." })
    }
  }

  const send = async () => {
    if (!mailReply.draftText?.trim()) return
    refresh({ state: 'sending', error: null })
    try {
      const m = await post<OutboxMessage>(`/api/demo/emails/${encodeURIComponent(mail.id)}/reply`, {
        body: mailReply.draftText,
      })
      refresh({ result: m, state: 'idle' })
      onSent()
    } catch {
      refresh({ state: 'idle', error: "Sending failed. Try again." })
    }
  }

  const busy = mailReply.state !== 'idle'

  return (
    <article className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{mail.subject}</h1>
          <p className="thread-sub">
            <span>{mail.client_name}</span>
            <span className="tag">{mail.site}</span>
            <span className="tag">{mailboxOf(mail)}</span>
          </p>
        </div>
      </header>

      <div className="thread-body">
        <section className="message">
          <header className="message-head">
            <Avatar name={mail.client_name} />
            <div className="message-who">
              <strong>{mail.client_name}</strong>
              <span>{mail.sender}</span>
            </div>
            <time className="message-date">{dateTime(mail.date)}</time>
          </header>
          <p className="message-text">{mail.body}</p>
        </section>

        {mailReply.result && (
          <section className="message message-outgoing">
            <header className="message-head">
              <Avatar name="Brévane" />
              <div className="message-who">
                <strong>Brévane</strong>
                <span>
                  {mailReply.result.delivered
                    ? `Sent to ${mailReply.result.demo_recipient}`
                    : `Not sent: ${mailReply.result.error ?? 'channel not configured'}`}
                </span>
              </div>
              <time className="message-date">{dateTime(mailReply.result.sent_at)}</time>
            </header>
            <p className="message-text">{mailReply.result.body}</p>
          </section>
        )}
      </div>

      {!mailReply.result?.delivered && (
        <div className="draft">
          <div className="draft-head">
            <span>
              To <strong>{mail.sender}</strong>
            </span>
            {mailReply.draftText !== null && (
              <button type="button" className="link-button" onClick={prepare} disabled={busy}>
                Redraft
              </button>
            )}
          </div>
          {mailReply.draftText === null ? (
            <div className="draft-empty">
              <p>The assistant drafts a reply from the customer's file. You review it before sending.</p>
              <button type="button" className="btn btn-primary" onClick={prepare} disabled={busy}>
                {mailReply.state === 'drafting' ? 'Drafting…' : 'Prepare reply'}
              </button>
            </div>
          ) : (
            <>
              <textarea
                className="draft-text"
                aria-label="Reply"
                value={mailReply.draftText}
                onChange={(e) => refresh({ draftText: e.target.value })}
                disabled={busy}
                rows={9}
              />
              {(mailReply.tools.length > 0 || mailReply.escalated) && (
                <div className="draft-check">
                  {mailReply.tools.length > 0 && <span className="draft-check-title">Checked in the file</span>}
                  {[...new Set(mailReply.tools)].map((o) => (
                    <span key={o} className="tag">
                      {label(o)}
                    </span>
                  ))}
                  {mailReply.escalated && <span className="tag tag-to_call_back">Advisor notified</span>}
                </div>
              )}
              <div className="draft-foot">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={send}
                  disabled={busy || !mailReply.draftText.trim()}
                >
                  {mailReply.state === 'sending' ? 'Sending…' : 'Send'}
                </button>
                <span className="draft-note">Messages go to the test address.</span>
              </div>
            </>
          )}
          {mailReply.error && (
            <p className="error" role="alert">
              {mailReply.error}
            </p>
          )}
        </div>
      )}
    </article>
  )
}

type Props = { mails: MailClient[] | null; error: boolean; onSent: () => void }

export default function Mails({ mails, error, onSent }: Props) {
  const [sel, setSel] = useState<string | null>(null)
  const [replies, setReplies] = useState<Record<string, Reply>>({})

  const current = mails?.find((m) => m.id === sel) ?? mails?.[0] ?? null
  const refresh = (id: string) => (p: Partial<Reply>) =>
    setReplies((all) => ({ ...all, [id]: { ...(all[id] ?? EMPTY), ...p } }))

  return (
    <View
      open={sel !== null}
      onBack={() => setSel(null)}
      list={
        <>
          <header className="list-head">
            <h1>Inbox</h1>
            <p className="list-sub">Paris and Lyon service inboxes</p>
          </header>
          {error ? (
            <Empty title="E-mails could not be loaded">Reload the page in a moment.</Empty>
          ) : !mails ? (
            <Skeleton />
          ) : mails.length === 0 ? (
            <Empty title="Inbox empty" />
          ) : (
            <div className="list">
              {mails.map((m) => {
                const replied = replies[m.id]?.result?.delivered
                return (
                  <InboxRow
                    key={m.id}
                    active={m.id === current?.id}
                    onClick={() => setSel(m.id)}
                    l={{
                      id: m.id,
                      name: m.client_name,
                      relativeTime: relativeTime(m.date),
                      subject: m.subject,
                      excerpt: m.body,
                      bold: !replied,
                      labels: (
                        <>
                          <span className="tag">{mailboxOf(m)}</span>
                          {replied && <span className="tag tag-done">Replied</span>}
                          {!replied && replies[m.id]?.draftText && <span className="tag">Draft</span>}
                        </>
                      ),
                    }}
                  />
                )
              })}
            </div>
          )}
        </>
      }
      detail={
        current ? (
          <Detail
            key={current.id}
            mail={current}
            mailReply={replies[current.id] ?? EMPTY}
            refresh={refresh(current.id)}
            onSent={onSent}
          />
        ) : (
          <Empty title="No e-mail selected" />
        )
      }
    />
  )
}
