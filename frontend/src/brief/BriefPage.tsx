// Morning brief for management: preview computed by the engine, and a real send (to the demo inbox).
import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import type { OutboxMessage } from '../types'
import { Squelette, Vide } from '../ui'
import './brief.css'

type Brief = { objet: string; corps: string; sections: Record<string, string[]> }

export default function BriefPage({ onSent }: { onSent?: () => void }) {
  const [brief, setBrief] = useState<Brief | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [busy, setBusy] = useState<'load' | 'send' | null>('load')
  const [envoi, setEnvoi] = useState<OutboxMessage | null>(null)

  const charger = useCallback(() => {
    setBusy('load')
    setErreur(null)
    get<Brief>('/api/brief')
      .then(setBrief)
      .catch((e: Error) => setErreur(e.message))
      .finally(() => setBusy(null))
  }, [])

  useEffect(charger, [charger])

  const envoyer = async () => {
    setBusy('send')
    setErreur(null)
    setEnvoi(null)
    try {
      const m = await post<OutboxMessage>('/api/brief/send')
      setEnvoi(m)
      onSent?.()
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'The brief could not be sent.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>Morning brief</h1>
          <p className="fil-sous">
            <span>{brief ? brief.objet : 'For management, every morning at 8 a.m.'}</span>
          </p>
        </div>
        <div className="fil-actions">
          <button type="button" className="btn" onClick={charger} disabled={busy !== null}>
            {busy === 'load' ? 'Refreshing…' : 'Refresh'}
          </button>
          <button type="button" className="btn btn-primaire" onClick={envoyer} disabled={busy !== null || !brief}>
            {busy === 'send' ? 'Sending…' : 'Send to management'}
          </button>
        </div>
      </header>

      <div className="fil-corps">
        <p className="br-note">
          Computed from the engine, the call-backs and the messages sent in the last 24 hours. No AI writes it, so
          every number can be checked. In this demo it goes to the demo inbox, never to a real address.
        </p>
        {envoi && (
          <p className={`br-resultat ${envoi.livre ? 'br-ok' : 'br-ko'}`} role="status">
            {envoi.livre
              ? `Sent. Demo mode: delivered to ${envoi.destinataire_demo} (meant for ${envoi.destinataire_prevu}).`
              : `Not sent: ${envoi.erreur}.`}
          </p>
        )}
        {erreur && (
          <p className="br-resultat br-ko" role="alert">
            {erreur}
          </p>
        )}
        {!brief && busy === 'load' ? (
          <Squelette />
        ) : !brief ? (
          <Vide titre="The brief could not be computed">Try Refresh in a moment.</Vide>
        ) : (
          Object.entries(brief.sections).map(([titre, lignes], i) => (
            <section key={titre} className="br-section">
              <h2>
                {i + 1}. {titre}
              </h2>
              <ul>
                {lignes.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </section>
          ))
        )}
      </div>
    </div>
  )
}
