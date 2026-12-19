import type { ReactNode } from 'react'
import { QUEUE_LABELS } from '../labels'
import { Link } from '../router'
import type { QueueSummary } from '../types'

const strokeStyle = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

const ICONS: Record<string, ReactNode> = {
  callbacks: (
    <path
      {...strokeStyle}
      d="M5 4h3l1.5 4-2 1.2a10 10 0 0 0 5.3 5.3l1.2-2L18 14v3a2 2 0 0 1-2 2A13 13 0 0 1 3 6a2 2 0 0 1 2-2z"
    />
  ),
  mails: (
    <>
      <rect {...strokeStyle} x="3" y="5" width="16" height="12" rx="2" />
      <path {...strokeStyle} d="M3.5 6.5 11 12l7.5-5.5" />
    </>
  ),
  queue: (
    <>
      <path {...strokeStyle} d="M3 12h4l1.5 2.5h5L15 12h4" />
      <path {...strokeStyle} d="M5 5h12l2 7v4a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 3 16v-4z" />
    </>
  ),
  brief: (
    <>
      <rect {...strokeStyle} x="4" y="3" width="14" height="16" rx="2" />
      <path {...strokeStyle} d="M7.5 8h7M7.5 11.5h7M7.5 15h4" />
    </>
  ),
  planning: (
    <>
      <rect {...strokeStyle} x="3" y="4.5" width="16" height="14" rx="2" />
      <path {...strokeStyle} d="M3 9h16M7.5 2.5v4M14.5 2.5v4" />
    </>
  ),
  compliance: (
    <>
      <path {...strokeStyle} d="M11 2.5 4 5.5v5c0 4.2 3 7.6 7 8.8 4-1.2 7-4.6 7-8.8v-5z" />
      <path {...strokeStyle} d="m8 11 2.2 2.2L14.5 9" />
    </>
  ),
  clients: (
    <>
      <circle {...strokeStyle} cx="9.5" cy="9.5" r="5.5" />
      <path {...strokeStyle} d="m14 14 5 5" />
    </>
  ),
  sent: (
    <>
      <path {...strokeStyle} d="M19 3 9.5 12.5" />
      <path {...strokeStyle} d="M19 3l-6 16-3.5-6.5L3 9z" />
    </>
  ),
}

function NavEntry({ to, icon, label, n, active }: { to: string; icon: string; label: string; n?: number; active: boolean }) {
  return (
    <Link to={to} className={`side-link${active ? ' side-active' : ''}`} aria-current={active ? 'page' : undefined}>
      <svg viewBox="0 0 22 22" width="18" height="18" aria-hidden="true">
        {ICONS[icon]}
      </svg>
      <span className="side-label">{label}</span>
      {n !== undefined && n > 0 && <span className="side-count">{n.toLocaleString('en-US')}</span>}
    </Link>
  )
}

type Props = {
  path: string
  toCallBack: number
  mailCount: number
  queues: QueueSummary[] | null
  sentCount: number
  serverDown: boolean
}

export default function Sidebar({ path, toCallBack, mailCount, queues, sentCount, serverDown }: Props) {
  return (
    <nav className="side" aria-label="Inboxes">
      <div className="side-head">
        <strong className="side-brand">Brévane</strong>
      </div>

      <div className="side-group">
        <p className="side-title">Customers</p>
        <NavEntry to="/callbacks" icon="callbacks" label="Call-backs" n={toCallBack} active={path === '/callbacks'} />
        <NavEntry to="/mails" icon="mails" label="Inbox" n={mailCount} active={path === '/mails'} />
        <NavEntry to="/clients" icon="clients" label="Customer file" active={path.startsWith('/clients')} />
        <NavEntry to="/planning" icon="planning" label="Planning" active={path.startsWith('/planning')} />
        <NavEntry to="/compliance" icon="compliance" label="Checks & warranties" active={path === '/compliance'} />
      </div>

      <div className="side-group">
        <p className="side-title">Morning work</p>
        <NavEntry to="/brief" icon="brief" label="Morning brief" active={path === '/brief'} />
        {queues === null ? (
          <p className="side-waiting">Building queues…</p>
        ) : (
          queues.map((q) => (
            <NavEntry
              key={q.queue}
              to={`/work/${q.queue}`}
              icon="queue"
              label={QUEUE_LABELS[q.queue]}
              n={q.count}
              active={path === `/work/${q.queue}`}
            />
          ))
        )}
      </div>

      <div className="side-group">
        <p className="side-title">History</p>
        <NavEntry to="/sent" icon="sent" label="Sent" n={sentCount} active={path === '/sent'} />
      </div>

      {serverDown && (
        <p className="side-alert" role="status">
          Server unreachable. The data shown may be out of date.
        </p>
      )}
    </nav>
  )
}
