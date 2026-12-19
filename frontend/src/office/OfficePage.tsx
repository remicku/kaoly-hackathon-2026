import { useCallback, useEffect, useState } from 'react'
import { get, post } from '../api'
import BriefPage from '../brief/BriefPage'
import ClientsPage from '../clients/ClientsPage'
import PlanningPage from '../planning/PlanningPage'
import CompliancePage from '../compliance/CompliancePage'
import QueueView from '../cockpit/CockpitPage'
import SentPage from '../cockpit/Outbox'
import { QUEUE_LABELS } from '../labels'
import type { QueueName, OutboxMessage, QueueSummary, Callback } from '../types'
import Mails, { type MailClient } from './Mails'
import Callbacks from './Callbacks'
import Sidebar from './Sidebar'
import Telephone from './Telephone'

const QUEUES = Object.keys(QUEUE_LABELS) as QueueName[]

/** Canonical path of the view shown: any other address (/, old links) leads to the call-backs. */
function viewPath(path: string): string {
  if (path === '/mails' || path === '/sent') return path
  if (path === '/clients' || /^\/clients\/[\w-]+$/.test(path)) return path
  if (path === '/brief' || path === '/compliance') return path
  if (path === '/planning' || /^\/planning\/[\w-]+$/.test(path)) return path
  const q = path.match(/^\/work\/(\w+)$/)?.[1]
  if (q && QUEUES.includes(q as QueueName)) return path
  return '/callbacks'
}

export default function OfficePage({ serverDown }: { serverDown: boolean }) {
  const [callbacks, setCallbacks] = useState<Callback[] | null>(null)
  const [callbacksFailed, setCallbacksFailed] = useState(false)
  const [mails, setMails] = useState<MailClient[] | null>(null)
  const [mailsFailed, setMailsFailed] = useState(false)
  const [queues, setQueues] = useState<QueueSummary[] | null>(null)
  const [outbox, setOutbox] = useState<OutboxMessage[] | null>(null)

  const loadCallbacks = useCallback(() => {
    get<Callback[]>('/api/callbacks').then(
      (r) => {
        setCallbacks(r)
        setCallbacksFailed(false)
      },
      () => setCallbacksFailed(true),
    )
  }, [])
  const loadQueues = useCallback(() => {
    get<QueueSummary[]>('/api/queues').then(setQueues, () => {})
  }, [])
  const loadOutbox = useCallback(() => {
    get<OutboxMessage[]>('/api/outbox').then(setOutbox, () => {})
  }, [])

  useEffect(() => {
    loadCallbacks()
    loadQueues()
    loadOutbox()
    get<MailClient[]>('/api/demo/emails').then(setMails, () => setMailsFailed(true))
    const t = window.setInterval(loadCallbacks, 5000)
    const u = window.setInterval(loadOutbox, 30000) // automatic messages go out in the background
    return () => {
      window.clearInterval(t)
      window.clearInterval(u)
    }
  }, [loadCallbacks, loadQueues, loadOutbox])

  const handle = (id: string) => {
    post<Callback>(`/api/callbacks/${encodeURIComponent(id)}/done`).then(loadCallbacks, () => setCallbacksFailed(true))
  }

  const path = viewPath(window.location.pathname)
  const queue = path.startsWith('/work/') ? (path.slice('/work/'.length) as QueueName) : null
  const toCallBack = callbacks?.filter((r) => r.status !== 'done').length ?? 0

  return (
    <div className="shell">
      <Sidebar
        path={path}
        toCallBack={toCallBack}
        mailCount={mails?.length ?? 0}
        queues={queues}
        sentCount={outbox?.length ?? 0}
        serverDown={serverDown}
      />
      <main className="workspace">
        {path === '/callbacks' && <Callbacks callbacks={callbacks} error={callbacksFailed} onHandled={handle} />}
        {path === '/mails' && <Mails mails={mails} error={mailsFailed} onSent={loadOutbox} />}
        {path === '/sent' && <SentPage messages={outbox} />}
        {path.startsWith('/clients') && <ClientsPage clientId={path.split('/')[2]} />}
        {path === '/brief' && <BriefPage onSent={loadOutbox} />}
        {path.startsWith('/planning') && <PlanningPage visitId={path.split('/')[2]} />}
        {path === '/compliance' && <CompliancePage />}
        {queue && (
          <QueueView
            key={queue}
            queue={queue}
            summary={queues?.find((q) => q.queue === queue) ?? null}
            onChange={() => {
              loadQueues()
              loadOutbox()
            }}
          />
        )}
      </main>
      <Telephone />
    </div>
  )
}
