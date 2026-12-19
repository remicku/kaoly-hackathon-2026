import { label } from '../labels'
import type { OutboxMessage } from '../types'

const heure = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' })

export default function Outbox({ messages }: { messages: OutboxMessage[] }) {
  return (
    <section className="co-outbox" aria-labelledby="co-outbox-titre">
      <h2 id="co-outbox-titre">Messages envoyés</h2>
      <p className="muted">
        Mode démo : chaque message part vers l'adresse de démonstration, jamais vers le client réel.
      </p>
      {messages.length === 0 ? (
        <p className="co-outbox-vide">Aucun message pour l'instant. Validez une action pour la voir apparaître ici.</p>
      ) : (
        <ul className="co-outbox-liste">
          {messages.map((m) => (
            <li key={m.id} className="co-outbox-item">
              <div className="co-outbox-tete">
                <span className={`tag ${m.livre ? 'tag-ok' : 'tag-alerte'}`}>{m.livre ? 'Envoyé' : 'Non envoyé'}</span>
                <span className="co-outbox-objet">{m.objet}</span>
                <span className="muted data">{heure.format(new Date(m.envoye_le))}</span>
              </div>
              <p className="co-outbox-dest">
                {label(m.canal)} · {m.livre ? `mode démo : envoyé à ${m.destinataire_demo}` : m.erreur}
                <span className="muted"> · destinataire réel : {m.destinataire_prevu} (non contacté)</span>
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
