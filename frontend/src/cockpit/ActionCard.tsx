import { useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { dateHeure, formatDateCourte, formatEur, phrase } from '../format'
import { Avatar } from '../ui'
import { label } from '../labels'
import type { Action, ActionRules, FileAction, OutboxMessage } from '../types'

const MONTANT: Record<FileAction, string> = {
  factures: 'Montant attendu HT',
  recouvrement: 'Reste dû TTC',
  renouvellements: 'Prix annuel HT',
  devis: 'Montant du devis HT',
  relances: 'Montant du devis HT',
}

const ECHEANCE: Record<FileAction, string> = {
  factures: 'À facturer avant le',
  recouvrement: 'Échue le',
  renouvellements: 'Renouvellement le',
  devis: 'À envoyer avant le',
  relances: 'À relancer le',
}

const SOURCE: Record<string, string> = {
  facture: 'Facture',
  contrat: 'Contrat',
  intervention: 'Intervention',
  devis: 'Devis',
  fichier: 'Fichier',
  page: 'Page',
}

type Props = {
  action: Action
  onSent: (m: OutboxMessage) => void
  onIgnored: () => void
  onNext: () => void
}

export default function ActionCard({ action, onSent, onIgnored, onNext }: Props) {
  const [rules, setRules] = useState<ActionRules | null>(null)
  const [message, setMessage] = useState(action.message ?? '')
  const [validePar, setValidePar] = useState('')
  const [busy, setBusy] = useState<'draft' | 'send' | 'ignore' | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState<OutboxMessage | null>(null)

  useEffect(() => {
    get<ActionRules>(`/api/actions/${encodeURIComponent(action.id)}/rules`)
      .then(setRules)
      .catch((e: Error) => setErreur(e.message))
  }, [action.id])

  const preparer = async () => {
    setBusy('draft')
    setErreur(null)
    try {
      const a = await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/draft`)
      setMessage(a.message ?? '')
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'La préparation du message a échoué.')
    } finally {
      setBusy(null)
    }
  }

  const envoyer = async () => {
    setBusy('send')
    setErreur(null)
    try {
      const m = await post<OutboxMessage>(`/api/actions/${encodeURIComponent(action.id)}/send`, {
        message,
        valide_par: validePar.trim() || null,
      })
      setEnvoi(m)
      onSent(m)
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : "L'envoi a échoué.")
    } finally {
      setBusy(null)
    }
  }

  const ignorer = async () => {
    setBusy('ignore')
    setErreur(null)
    try {
      await post<Action>(`/api/actions/${encodeURIComponent(action.id)}/ignore`)
      onIgnored()
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : "L'action n'a pas pu être ignorée.")
      setBusy(null)
    }
  }

  const validation = rules?.validation_requise ?? null
  const peutEnvoyer = message.trim() !== '' && (!validation || validePar.trim() !== '') && busy === null
  const client = action.client

  return (
    <article className="fil" aria-labelledby="fil-titre">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1 id="fil-titre">{action.titre}</h1>
          <p className="fil-sous">
            <span>{client.nom}</span>
            {client.enseigne && client.enseigne !== client.nom && <span>{client.enseigne}</span>}
            <span className="tag">{client.site}</span>
            {validation && <span className="tag tag-validation">Validation requise</span>}
          </p>
        </div>
        <div className="fil-actions">
          {!envoi && (
            <button type="button" className="btn" onClick={ignorer} disabled={busy !== null}>
              {busy === 'ignore' ? 'Ignorer…' : 'Ignorer'}
            </button>
          )}
          <button type="button" className="btn" onClick={onNext}>
            Suivante
          </button>
        </div>
      </header>

      <div className="fil-corps">
        <section className="message">
          <dl className="chiffres">
            <div>
              <dt>{MONTANT[action.file]}</dt>
              <dd className="chiffre-fort">{formatEur(action.montant_eur)}</dd>
            </div>
            {action.echeance && (
              <div>
                <dt>{ECHEANCE[action.file]}</dt>
                <dd>{formatDateCourte(action.echeance)}</dd>
              </div>
            )}
            {rules?.jours_retard ? (
              <div>
                <dt>Retard</dt>
                <dd className="chiffre-alerte">{rules.jours_retard} jours</dd>
              </div>
            ) : null}
            {rules?.palier && (
              <div>
                <dt>Palier de relance</dt>
                <dd>{label(rules.palier)}</dd>
              </div>
            )}
          </dl>
          <p className="message-texte">{phrase(action.raison)}</p>
          {Object.keys(action.sources).length > 0 && (
            <table className="sources">
              <caption>Pièces du dossier</caption>
              <tbody>
                {Object.entries(action.sources).map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">{SOURCE[k] ?? label(k)}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        {envoi && (
          <section className="message message-sortant" role="status">
            <header className="message-tete">
              <Avatar nom="Brévane" />
              <div className="message-qui">
                <strong>{envoi.livre ? 'Message envoyé' : 'Message non envoyé'}</strong>
                <span>
                  {envoi.livre ? `Envoyé à ${envoi.destinataire_demo} par ${label(envoi.canal)}` : envoi.erreur}
                </span>
              </div>
              <time className="message-date">{dateHeure(envoi.envoye_le)}</time>
            </header>
            <p className="message-texte">{envoi.corps}</p>
            <div className="message-pied">
              {envoi.livre ? (
                <button type="button" className="btn btn-primaire" onClick={onNext}>
                  Action suivante
                </button>
              ) : (
                <button type="button" className="btn" onClick={() => setEnvoi(null)}>
                  Revenir au message
                </button>
              )}
            </div>
          </section>
        )}
      </div>

      {!envoi && (
        <div className="redaction">
          <div className="redaction-tete">
            <span>
              À <strong>{rules?.destinataire_prevu ?? 'destinataire inconnu'}</strong>
            </span>
            {message && (
              <button type="button" className="lien" onClick={preparer} disabled={busy !== null}>
                {busy === 'draft' ? 'Rédaction…' : 'Rédiger à nouveau'}
              </button>
            )}
          </div>
          {!message && busy !== 'draft' ? (
            <div className="redaction-vide">
              <p>L'assistant rédige le message avec les seuls chiffres du dossier. Vous pouvez tout modifier.</p>
              <button type="button" className="btn btn-primaire" onClick={preparer} disabled={busy !== null}>
                Préparer le message
              </button>
            </div>
          ) : (
            <>
              <textarea
                className="redaction-texte"
                aria-label="Message au client"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                disabled={busy === 'draft'}
                placeholder={busy === 'draft' ? 'Rédaction…' : undefined}
                rows={9}
              />
              {validation && (
                <div className="redaction-validation">
                  <label htmlFor="valide-par">
                    Validation requise ({validation}). Validé par
                  </label>
                  <input
                    id="valide-par"
                    className="champ"
                    value={validePar}
                    onChange={(e) => setValidePar(e.target.value)}
                    placeholder="Votre nom"
                    autoComplete="name"
                  />
                </div>
              )}
              <div className="redaction-pied">
                <button type="button" className="btn btn-primaire" onClick={envoyer} disabled={!peutEnvoyer}>
                  {busy === 'send' ? 'Envoi…' : 'Envoyer'}
                </button>
                <span className="redaction-note">Les envois partent vers l'adresse de test.</span>
              </div>
            </>
          )}
          {erreur && (
            <p className="erreur" role="alert">
              {erreur}
            </p>
          )}
        </div>
      )}
    </article>
  )
}
