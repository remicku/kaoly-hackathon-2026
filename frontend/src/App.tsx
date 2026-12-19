import { useEffect, useState } from 'react'
import AgentPage from './agent/AgentPage'
import { get } from './api'
import CockpitPage from './cockpit/CockpitPage'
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

  const section = path === '/' ? 'accueil' : path.startsWith('/client') ? 'client' : path.startsWith('/bureau') ? 'bureau' : 'inconnu'

  return (
    <>
      <header className="topbar">
        <Link to="/" className="wordmark">
          Brévane
        </Link>
        <nav aria-label="Espaces">
          <Link to="/client" aria-current={section === 'client' ? 'page' : undefined}>
            Client
          </Link>
          <Link to="/bureau" aria-current={section === 'bureau' ? 'page' : undefined}>
            Bureau
          </Link>
        </nav>
        <DemoTag health={health} />
      </header>
      <main>
        {section === 'accueil' && <Home />}
        {section === 'client' && <AgentPage />}
        {section === 'bureau' && <CockpitPage />}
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

function Home() {
  return (
    <section>
      <div className="home-intro">
        <h1>Par quelle porte entrez-vous&nbsp;?</h1>
        <p>Brévane entretient les équipements froids et les cuisines des restaurants, à Paris et à Lyon.</p>
      </div>
      <div className="doors">
        <Link to="/client" className="door">
          <span className="plaque">Chat et voix</span>
          <span className="door-title">Je suis un client</span>
          <span className="door-text">
            Savoir quand passe le technicien, demander un devis, poser une question sur une facture.
          </span>
          <span className="door-action">Poser ma question</span>
        </Link>
        <Link to="/bureau" className="door">
          <span className="plaque">Cockpit du matin</span>
          <span className="door-title">Je suis au bureau</span>
          <span className="door-text">
            Factures à émettre, relances, renouvellements et devis du jour, prêts à valider.
          </span>
          <span className="door-action">Voir le travail du jour</span>
        </Link>
      </div>
      <p className="home-note">
        Réponses et montants calculés sur les données de Brévane : Sellsy et Sage pour Paris, EBP pour Lyon. En mode
        démo, aucun message ne part vers un client.
      </p>
    </section>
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
