// Page provisoire : remplacée par le cockpit (tâche B5).
import { Link } from '../router'

export default function CockpitPage() {
  return (
    <section className="page">
      <h1>Je suis au bureau</h1>
      <p className="muted">Le cockpit du matin est en cours de construction.</p>
      <Link to="/" className="btn">
        Revenir à l'accueil
      </Link>
    </section>
  )
}
