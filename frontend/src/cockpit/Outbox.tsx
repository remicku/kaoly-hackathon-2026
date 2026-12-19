import { useState } from 'react'
import { dateHeure, quand } from '../format'
import { label } from '../labels'
import type { OutboxMessage } from '../types'
import { Avatar, LigneBoite, Squelette, Vide, Vue } from '../ui'

function Detail({ m }: { m: OutboxMessage }) {
  return (
    <article className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>{m.objet}</h1>
          <p className="fil-sous">
            <span>{m.destinataire_prevu}</span>
            <span className="tag">{label(m.canal)}</span>
            {m.auto && <span className="tag tag-en_cours">Automatic reminder</span>}
            <span className={`tag ${m.livre ? 'tag-traite' : 'tag-erreur'}`}>{m.livre ? 'Sent' : 'Not sent'}</span>
          </p>
        </div>
      </header>
      <div className="fil-corps">
        <section className="message message-sortant">
          <header className="message-tete">
            <Avatar nom="Brévane" />
            <div className="message-qui">
              <strong>Brévane</strong>
              <span>{m.livre ? `Sent to ${m.destinataire_demo}` : m.erreur}</span>
            </div>
            <time className="message-date">{dateHeure(m.envoye_le)}</time>
          </header>
          <p className="message-texte">{m.corps}</p>
          <table className="sources">
            <tbody>
              <tr>
                <th scope="row">Intended recipient</th>
                <td>{m.destinataire_prevu}</td>
              </tr>
              <tr>
                <th scope="row">Delivered to</th>
                <td>{m.destinataire_demo}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
    </article>
  )
}

/** Historique des messages partis depuis le bureau. */
export default function Envoyes({ messages }: { messages: OutboxMessage[] | null }) {
  const [sel, setSel] = useState<string | null>(null)
  const courant = messages?.find((m) => m.id === sel) ?? messages?.[0] ?? null

  return (
    <Vue
      ouvert={sel !== null}
      onRetour={() => setSel(null)}
      liste={
        <>
          <header className="liste-tete">
            <h1>Sent</h1>
          </header>
          {!messages ? (
            <Squelette />
          ) : messages.length === 0 ? (
            <Vide titre="No messages sent">Approved e-mails and reminders appear here.</Vide>
          ) : (
            <div className="liste">
              {messages.map((m) => (
                <LigneBoite
                  key={m.id}
                  active={m.id === courant?.id}
                  onClick={() => setSel(m.id)}
                  l={{
                    id: m.id,
                    nom: m.destinataire_prevu,
                    quand: quand(m.envoye_le),
                    objet: m.objet,
                    extrait: m.corps,
                    etiquettes: (
                      <>
                        <span className="tag">{label(m.canal)}</span>
                        {m.auto && <span className="tag tag-en_cours">Automatique</span>}
                        {!m.livre && <span className="tag tag-erreur">Not sent</span>}
                      </>
                    ),
                  }}
                />
              ))}
            </div>
          )}
        </>
      }
      detail={courant ? <Detail key={courant.id} m={courant} /> : <Vide titre="No message selected" />}
    />
  )
}
