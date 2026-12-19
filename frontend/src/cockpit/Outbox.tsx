import { useState } from 'react'
import { dateTime, relativeTime } from '../format'
import { label } from '../labels'
import type { OutboxMessage } from '../types'
import { Avatar, InboxRow, Skeleton, Empty, View } from '../ui'

function Detail({ m }: { m: OutboxMessage }) {
  return (
    <article className="thread">
      <header className="thread-head">
        <div className="thread-titles">
          <h1>{m.subject}</h1>
          <p className="thread-sub">
            <span>{m.intended_recipient}</span>
            <span className="tag">{label(m.channel)}</span>
            {m.auto && <span className="tag tag-in_progress">Automatic reminder</span>}
            <span className={`tag ${m.delivered ? 'tag-done' : 'tag-error'}`}>{m.delivered ? 'Sent' : 'Not sent'}</span>
          </p>
        </div>
      </header>
      <div className="thread-body">
        <section className="message message-outgoing">
          <header className="message-head">
            <Avatar name="Brévane" />
            <div className="message-who">
              <strong>Brévane</strong>
              <span>{m.delivered ? `Sent to ${m.demo_recipient}` : m.error}</span>
            </div>
            <time className="message-date">{dateTime(m.sent_at)}</time>
          </header>
          <p className="message-text">{m.body}</p>
          <table className="sources">
            <tbody>
              <tr>
                <th scope="row">Intended recipient</th>
                <td>{m.intended_recipient}</td>
              </tr>
              <tr>
                <th scope="row">Delivered to</th>
                <td>{m.demo_recipient}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
    </article>
  )
}

/** History of the messages sent from the office. */
export default function SentPage({ messages }: { messages: OutboxMessage[] | null }) {
  const [sel, setSel] = useState<string | null>(null)
  const current = messages?.find((m) => m.id === sel) ?? messages?.[0] ?? null

  return (
    <View
      open={sel !== null}
      onBack={() => setSel(null)}
      list={
        <>
          <header className="list-head">
            <h1>Sent</h1>
          </header>
          {!messages ? (
            <Skeleton />
          ) : messages.length === 0 ? (
            <Empty title="No messages sent">Approved e-mails and reminders appear here.</Empty>
          ) : (
            <div className="list">
              {messages.map((m) => (
                <InboxRow
                  key={m.id}
                  active={m.id === current?.id}
                  onClick={() => setSel(m.id)}
                  l={{
                    id: m.id,
                    name: m.intended_recipient,
                    relativeTime: relativeTime(m.sent_at),
                    subject: m.subject,
                    excerpt: m.body,
                    labels: (
                      <>
                        <span className="tag">{label(m.channel)}</span>
                        {m.auto && <span className="tag tag-in_progress">Automatique</span>}
                        {!m.delivered && <span className="tag tag-error">Not sent</span>}
                      </>
                    ),
                  }}
                />
              ))}
            </div>
          )}
        </>
      }
      detail={current ? <Detail key={current.id} m={current} /> : <Empty title="No message selected" />}
    />
  )
}
