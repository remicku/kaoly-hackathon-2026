import { useEffect, useState } from 'react'
import { get } from './api'
import BureauPage from './bureau/BureauPage'
import { formatDate } from './format'
import { Link, usePath } from './router'
import type { Health } from './types'

type HealthState = { etat: 'chargement' } | { etat: 'ok'; today: string } | { etat: 'erreur'; message: string }

export default function App() {
  const path = usePath()
  const [health, setHealth] = useState<HealthState>({ etat: 'chargement' })

  useEffect(() => {
    get<Health>('/api/health')
      .then((h) => setHealth({ etat: 'ok', today: h.today }))
      .catch((e: Error) => setHealth({ etat: 'erreur', message: e.message }))
  }, [])

  // Une seule app, pour les employés. /client et /bureau (anciennes adresses) mènent au même endroit.
  const section = path === '/' || path.startsWith('/client') || path.startsWith('/bureau') ? 'bureau' : 'inconnu'

  return (
    <>
      <header className="topbar">
        <Link to="/" className="wordmark">
          Brévane · Bureau
        </Link>
        <DemoTag health={health} />
      </header>
      <main>
        {section === 'bureau' && <BureauPage />}
        {section === 'inconnu' && <NotFound />}
      </main>
    </>
  )
}

function DemoTag({ health }: { health: HealthState }) {
  if (health.etat === 'erreur') {
    return (
      <span className="demo-tag erreur" role="status" title={health.message}>
        Mode démo · serveur injoignable
      </span>
    )
  }
  return (
    <span className="demo-tag" role="status">
      {health.etat === 'ok' ? `Mode démo · données au ${formatDate(health.today)}` : 'Mode démo'}
    </span>
  )
}

function NotFound() {
  return (
    <section className="page">
      <h1>Cette page n'existe pas</h1>
      <p className="muted">L'adresse ne correspond à aucun espace de l'application.</p>
      <Link to="/" className="btn">
        Revenir à l'accueil
      </Link>
    </section>
  )
}
