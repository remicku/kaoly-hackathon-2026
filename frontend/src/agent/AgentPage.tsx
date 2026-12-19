// Page provisoire : remplacée par la console agent (tâche A4).
import { Link } from '../router'

export default function AgentPage() {
  return (
    <section className="page">
      <h1>Je suis un client</h1>
      <p className="muted">La console de l'agent client est en cours de construction.</p>
      <Link to="/" className="btn">
        Revenir à l'accueil
      </Link>
    </section>
  )
}
