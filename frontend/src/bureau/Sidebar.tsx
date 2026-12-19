import type { ReactNode } from 'react'
import { FILE_LABELS } from '../labels'
import { Link } from '../router'
import type { QueueSummary } from '../types'

const trait = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

const ICONES: Record<string, ReactNode> = {
  rappels: (
    <path
      {...trait}
      d="M5 4h3l1.5 4-2 1.2a10 10 0 0 0 5.3 5.3l1.2-2L18 14v3a2 2 0 0 1-2 2A13 13 0 0 1 3 6a2 2 0 0 1 2-2z"
    />
  ),
  mails: (
    <>
      <rect {...trait} x="3" y="5" width="16" height="12" rx="2" />
      <path {...trait} d="M3.5 6.5 11 12l7.5-5.5" />
    </>
  ),
  file: (
    <>
      <path {...trait} d="M3 12h4l1.5 2.5h5L15 12h4" />
      <path {...trait} d="M5 5h12l2 7v4a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 3 16v-4z" />
    </>
  ),
  brief: (
    <>
      <rect {...trait} x="4" y="3" width="14" height="16" rx="2" />
      <path {...trait} d="M7.5 8h7M7.5 11.5h7M7.5 15h4" />
    </>
  ),
  planning: (
    <>
      <rect {...trait} x="3" y="4.5" width="16" height="14" rx="2" />
      <path {...trait} d="M3 9h16M7.5 2.5v4M14.5 2.5v4" />
    </>
  ),
  conformite: (
    <>
      <path {...trait} d="M11 2.5 4 5.5v5c0 4.2 3 7.6 7 8.8 4-1.2 7-4.6 7-8.8v-5z" />
      <path {...trait} d="m8 11 2.2 2.2L14.5 9" />
    </>
  ),
  clients: (
    <>
      <circle {...trait} cx="9.5" cy="9.5" r="5.5" />
      <path {...trait} d="m14 14 5 5" />
    </>
  ),
  envoyes: (
    <>
      <path {...trait} d="M19 3 9.5 12.5" />
      <path {...trait} d="M19 3l-6 16-3.5-6.5L3 9z" />
    </>
  ),
}

function Entree({ to, icone, libelle, n, actif }: { to: string; icone: string; libelle: string; n?: number; actif: boolean }) {
  return (
    <Link to={to} className={`side-lien${actif ? ' side-actif' : ''}`} aria-current={actif ? 'page' : undefined}>
      <svg viewBox="0 0 22 22" width="18" height="18" aria-hidden="true">
        {ICONES[icone]}
      </svg>
      <span className="side-libelle">{libelle}</span>
      {n !== undefined && n > 0 && <span className="side-compte">{n.toLocaleString('en-US')}</span>}
    </Link>
  )
}

type Props = {
  path: string
  aRappeler: number
  nbMails: number
  queues: QueueSummary[] | null
  nbEnvoyes: number
  serveurKo: boolean
}

export default function Sidebar({ path, aRappeler, nbMails, queues, nbEnvoyes, serveurKo }: Props) {
  return (
    <nav className="side" aria-label="Inboxes">
      <div className="side-tete">
        <strong className="side-marque">Brévane</strong>
      </div>

      <div className="side-groupe">
        <p className="side-titre">Customers</p>
        <Entree to="/rappels" icone="rappels" libelle="Call-backs" n={aRappeler} actif={path === '/rappels'} />
        <Entree to="/mails" icone="mails" libelle="Inbox" n={nbMails} actif={path === '/mails'} />
        <Entree to="/clients" icone="clients" libelle="Customer file" actif={path.startsWith('/clients')} />
        <Entree to="/planning" icone="planning" libelle="Planning" actif={path.startsWith('/planning')} />
        <Entree to="/compliance" icone="conformite" libelle="Checks & warranties" actif={path === '/compliance'} />
      </div>

      <div className="side-groupe">
        <p className="side-titre">Morning work</p>
        <Entree to="/brief" icone="brief" libelle="Morning brief" actif={path === '/brief'} />
        {queues === null ? (
          <p className="side-attente">Building queues…</p>
        ) : (
          queues.map((q) => (
            <Entree
              key={q.file}
              to={`/travail/${q.file}`}
              icone="file"
              libelle={FILE_LABELS[q.file]}
              n={q.nb}
              actif={path === `/travail/${q.file}`}
            />
          ))
        )}
      </div>

      <div className="side-groupe">
        <p className="side-titre">History</p>
        <Entree to="/envoyes" icone="envoyes" libelle="Sent" n={nbEnvoyes} actif={path === '/envoyes'} />
      </div>

      {serveurKo && (
        <p className="side-alerte" role="status">
          Server unreachable. The data shown may be out of date.
        </p>
      )}
    </nav>
  )
}
