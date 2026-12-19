import { useCallback, useEffect, useState } from 'react'
import { get, post } from '../api'
import BriefPage from '../brief/BriefPage'
import ClientsPage from '../clients/ClientsPage'
import PlanningPage from '../planning/PlanningPage'
import CompliancePage from '../compliance/CompliancePage'
import FileView from '../cockpit/CockpitPage'
import Envoyes from '../cockpit/Outbox'
import { FILE_LABELS } from '../labels'
import type { FileAction, OutboxMessage, QueueSummary, Rappel } from '../types'
import Mails, { type MailClient } from './Mails'
import Rappels from './Rappels'
import Sidebar from './Sidebar'
import Telephone from './Telephone'

const FILES = Object.keys(FILE_LABELS) as FileAction[]

/** Chemin canonique de la boîte affichée : les anciennes adresses (/, /bureau, /client) mènent aux rappels. */
function boite(path: string): string {
  if (path === '/mails' || path === '/envoyes') return path
  if (path === '/clients' || /^\/clients\/[\w-]+$/.test(path)) return path
  if (path === '/brief' || path === '/compliance') return path
  if (path === '/planning' || /^\/planning\/[\w-]+$/.test(path)) return path
  const f = path.match(/^\/travail\/(\w+)$/)?.[1]
  if (f && FILES.includes(f as FileAction)) return path
  return '/rappels'
}

export default function BureauPage({ serveurKo }: { serveurKo: boolean }) {
  const [rappels, setRappels] = useState<Rappel[] | null>(null)
  const [rappelsKo, setRappelsKo] = useState(false)
  const [mails, setMails] = useState<MailClient[] | null>(null)
  const [mailsKo, setMailsKo] = useState(false)
  const [queues, setQueues] = useState<QueueSummary[] | null>(null)
  const [outbox, setOutbox] = useState<OutboxMessage[] | null>(null)

  const chargerRappels = useCallback(() => {
    get<Rappel[]>('/api/rappels').then(
      (r) => {
        setRappels(r)
        setRappelsKo(false)
      },
      () => setRappelsKo(true),
    )
  }, [])
  const chargerQueues = useCallback(() => {
    get<QueueSummary[]>('/api/queues').then(setQueues, () => {})
  }, [])
  const chargerOutbox = useCallback(() => {
    get<OutboxMessage[]>('/api/outbox').then(setOutbox, () => {})
  }, [])

  useEffect(() => {
    chargerRappels()
    chargerQueues()
    chargerOutbox()
    get<MailClient[]>('/api/demo/emails').then(setMails, () => setMailsKo(true))
    const t = window.setInterval(chargerRappels, 5000)
    const u = window.setInterval(chargerOutbox, 30000) // les relances automatiques partent en arrière-plan
    return () => {
      window.clearInterval(t)
      window.clearInterval(u)
    }
  }, [chargerRappels, chargerQueues, chargerOutbox])

  const traiter = (id: string) => {
    post<Rappel>(`/api/rappels/${encodeURIComponent(id)}/traite`).then(chargerRappels, () => setRappelsKo(true))
  }

  const path = boite(window.location.pathname)
  const file = path.startsWith('/travail/') ? (path.slice('/travail/'.length) as FileAction) : null
  const aRappeler = rappels?.filter((r) => r.statut !== 'traite').length ?? 0

  return (
    <div className="coque">
      <Sidebar
        path={path}
        aRappeler={aRappeler}
        nbMails={mails?.length ?? 0}
        queues={queues}
        nbEnvoyes={outbox?.length ?? 0}
        serveurKo={serveurKo}
      />
      <main className="espace">
        {path === '/rappels' && <Rappels rappels={rappels} erreur={rappelsKo} onTraite={traiter} />}
        {path === '/mails' && <Mails mails={mails} erreur={mailsKo} onEnvoye={chargerOutbox} />}
        {path === '/envoyes' && <Envoyes messages={outbox} />}
        {path.startsWith('/clients') && <ClientsPage clientId={path.split('/')[2]} />}
        {path === '/brief' && <BriefPage onSent={chargerOutbox} />}
        {path.startsWith('/planning') && <PlanningPage planifId={path.split('/')[2]} />}
        {path === '/compliance' && <CompliancePage />}
        {file && (
          <FileView
            key={file}
            file={file}
            resume={queues?.find((q) => q.file === file) ?? null}
            onChange={() => {
              chargerQueues()
              chargerOutbox()
            }}
          />
        )}
      </main>
      <Telephone />
    </div>
  )
}
