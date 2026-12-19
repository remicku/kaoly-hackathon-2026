import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { formatShortDate } from '../format'
import type { AutoSendState, QueueName } from '../types'

const time = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }) : null

const TITLES: Partial<Record<QueueName, string>> = {
  quotes: 'Automatic quote sending',
  collection: 'Automatic payment reminders',
  renewals: 'Automatic renewal offers',
  followups: 'Automatic quote follow-ups',
}

const NOTE: Partial<Record<QueueName, string>> = {
  quotes:
    'Quotes written by the team go out on their own. Quotes prepared by the AI wait here: they go out once a person approves them.',
  collection: 'Nothing for you to do: every stage goes out on its own, formal notice included.',
  renewals: 'Nothing for you to do: each offer goes out 60 days before the contract expires.',
  followups: 'Nothing for you to do: each quote is followed up 7 days after it was sent.',
}

type Props = { queue: QueueName; onChange?: () => void }

/** State of the messages that go out on their own, at the top of an automatic queue. Tells the queue when a batch went out. */
export default function AutoSend({ queue, onChange }: Props) {
  const [state, setState] = useState<AutoSendState | null>(null)
  const seen = useRef<number | null>(null)

  useEffect(() => {
    const load = () =>
      get<AutoSendState>('/api/auto-send').then((e) => {
        setState(e)
        const n = e.queues[queue]?.sent ?? 0
        if (seen.current !== null && n !== seen.current) onChange?.()
        seen.current = n
      }, () => {})
    load()
    const t = window.setInterval(load, 15000)
    return () => window.clearInterval(t)
  }, [queue, onChange])

  if (!state) return null
  const f = state.queues[queue]
  if (!f) return null
  const next = time(state.next_batch)

  return (
    <div className={`auto${state.last_error ? ' auto-pause' : ''}`} role="status">
      <p className="auto-title">
        {TITLES[queue] ?? 'Automatic messages'}
        <span className={`tag ${!state.enabled ? '' : state.last_error ? 'tag-error' : 'tag-done'}`}>
          {!state.enabled ? 'Off' : state.last_error ? 'Paused' : 'On'}
        </span>
      </p>
      {!state.enabled ? (
        <p>Messages are waiting in this queue.</p>
      ) : (
        <>
          <p>
            {f.sent.toLocaleString('en-US')} sent, {f.ready.toLocaleString('en-US')} ready
            {f.scheduled > 0 && `, ${f.scheduled.toLocaleString('en-US')} scheduled`}.
            {f.ready > 0 && next ? ` Next batch at ${next}, ${state.batch_size} at a time across queues.` : ''}
            {f.scheduled > 0 && f.next_date ? ` Next scheduled send: ${formatShortDate(f.next_date)}.` : ''}
          </p>
          {state.last_error && (
            <p className="error">
              Last send refused: {state.last_error}.{next ? ` Retrying at ${next}.` : ''}
            </p>
          )}
          <p className="auto-note">{NOTE[queue]}</p>
        </>
      )}
    </div>
  )
}
