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
      {n !== undefined && n > 0 && <span className="side-compte">{n.toLocaleString('fr-FR')}</span>}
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
    <nav className="side" aria-label="Boîtes">
      <div className="side-tete">
        <span className="side-logo" aria-hidden="true">
          B
        </span>
        <span className="side-marque">
          <strong>Brévane</strong>
          <span>Bureau Paris et Lyon</span>
        </span>
      </div>

      <div className="side-groupe">
        <p className="side-titre">Clients</p>
        <Entree to="/rappels" icone="rappels" libelle="Rappels" n={aRappeler} actif={path === '/rappels'} />
        <Entree to="/mails" icone="mails" libelle="Mails" n={nbMails} actif={path === '/mails'} />
        <Entree to="/clients" icone="clients" libelle="Fiche client" actif={path.startsWith('/clients')} />
      </div>

      <div className="side-groupe">
        <p className="side-titre">Travail du matin</p>
        {queues === null ? (
          <p className="side-attente">Calcul des files…</p>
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
        <p className="side-titre">Historique</p>
        <Entree to="/envoyes" icone="envoyes" libelle="Envoyés" n={nbEnvoyes} actif={path === '/envoyes'} />
      </div>

      {serveurKo && (
        <p className="side-alerte" role="status">
          Serveur injoignable. Les données affichées peuvent dater.
        </p>
      )}
    </nav>
  )
}
