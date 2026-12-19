// Morning brief for management: key figures, today's risks, decisions waiting, the queues. Same numbers as the
// e-mail (computed by the engine, no AI), and a real send to the demo inbox.
import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, post } from '../api'
import { formatEur } from '../format'
import { FILE_LABELS } from '../labels'
import { Link } from '../router'
import type { FileAction, OutboxMessage } from '../types'
import { Squelette, Vide } from '../ui'
import './brief.css'

type Ligne = { titre: string; nb?: number; montant_eur: number | null; unite?: string | null; lien: string }
type Risque = Ligne & { type: string; detail: string }
type File = { file: FileAction; nb: number; montant_eur: number; auto?: number; lien: string }
type Brief = {
  objet: string
  donnees: {
    kpis: {
      appels_ia: number
      a_rappeler: number
      messages_envoyes: number
      relances_auto: number
      decisions: number
      a_encaisser_eur: number
      factures_en_retard: number
    }
    decisions: Ligne[]
    risques: Risque[]
    files: File[]
    relance_auto: boolean
  }
}

const TEINTE: Record<string, string> = {
  'Part missing': 'br-t-rouge',
  'Overdue invoice': 'br-t-orange',
  'Contract expiring': 'br-t-bleu',
  'Invoice deadline': 'br-t-violet',
}

const n = (x: number) => x.toLocaleString('en-US')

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
      setEnvoi(await post<OutboxMessage>('/api/brief/send'))
      onSent?.()
    } catch (e) {
      setErreur(e instanceof ApiError ? e.message : 'The brief could not be sent.')
    } finally {
      setBusy(null)
    }
  }

  const d = brief?.donnees

  return (
    <div className="fil">
      <header className="fil-tete">
        <div className="fil-titres">
          <h1>Morning brief</h1>
          <p className="fil-sous">
            <span>{brief ? brief.objet.replace('Morning brief · ', '') : 'For management, every morning at 8 a.m.'}</span>
            <span className="tag">Computed by the engine, no AI</span>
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

      <div className="fil-corps br-corps">
        {envoi && (
          <p className={`br-resultat ${envoi.livre ? 'br-ok' : 'br-ko'}`} role="status">
            {envoi.livre
              ? `Sent. Demo mode: delivered to ${envoi.destinataire_demo}, not to ${envoi.destinataire_prevu}.`
              : `Not sent: ${envoi.erreur}.`}
          </p>
        )}
        {erreur && (
          <p className="br-resultat br-ko" role="alert">
            {erreur}
          </p>
        )}

        {!d && busy === 'load' ? (
          <Squelette />
        ) : !d ? (
          <Vide titre="The brief could not be computed">Try Refresh in a moment.</Vide>
        ) : (
          <>
            <div className="br-kpis">
              <Kpi
                label="Calls taken by the AI"
                valeur={n(d.kpis.appels_ia)}
                sous={d.kpis.a_rappeler ? `${n(d.kpis.a_rappeler)} to call back` : 'last 24 hours'}
                lien="/rappels"
              />
              <Kpi
                label="Messages sent"
                valeur={n(d.kpis.messages_envoyes)}
                sous={d.relance_auto ? `${n(d.kpis.relances_auto)} automatic reminders` : 'last 24 hours'}
                lien="/envoyes"
              />
              <Kpi
                label="Waiting for a decision"
                valeur={n(d.kpis.decisions)}
                sous="formal notices, large quotes, call-backs"
                accent={d.kpis.decisions > 0}
              />
              <Kpi
                label="Overdue to collect"
                valeur={formatEur(d.kpis.a_encaisser_eur, true)}
                sous={`${n(d.kpis.factures_en_retard)} invoices, incl. VAT`}
                lien="/travail/recouvrement"
              />
            </div>

            <div className="br-grille">
              <section className="br-carte">
                <h2>Today's risks</h2>
                {d.risques.length === 0 ? (
                  <p className="br-vide">No particular risk this morning.</p>
                ) : (
                  <ul className="br-lignes">
                    {d.risques.map((r, i) => (
                      <li key={i}>
                        <Link to={r.lien} className="br-ligne">
                          <span className={`br-type ${TEINTE[r.type] ?? ''}`}>{r.type}</span>
                          <span className="br-ligne-corps">
                            <strong>{r.titre}</strong>
                            <span>{r.detail}</span>
                          </span>
                          {r.montant_eur !== null && (
                            <span className="br-montant">
                              {formatEur(r.montant_eur, true)}
                              {r.unite && <small>{r.unite}</small>}
                            </span>
                          )}
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <div className="br-colonne">
                <section className="br-carte">
                  <h2>Waiting for a human</h2>
                  {d.decisions.length === 0 ? (
                    <p className="br-vide">Nothing waits for a decision.</p>
                  ) : (
                    <ul className="br-lignes">
                      {d.decisions.map((x) => (
                        <li key={x.titre}>
                          <Link to={x.lien} className="br-ligne">
                            <span className="br-nombre">{n(x.nb ?? 0)}</span>
                            <span className="br-ligne-corps">
                              <strong>{x.titre}</strong>
                            </span>
                            {x.montant_eur !== null && (
                              <span className="br-montant">
                                {formatEur(x.montant_eur, true)}
                                {x.unite && <small>{x.unite}</small>}
                              </span>
                            )}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="br-carte">
                  <h2>This morning's queues</h2>
                  <ul className="br-lignes">
                    {d.files.map((f) => (
                      <li key={f.file}>
                        <Link to={f.lien} className="br-ligne">
                          <span className="br-nombre">{n(f.nb + (f.auto ?? 0))}</span>
                          <span className="br-ligne-corps">
                            <strong>{FILE_LABELS[f.file]}</strong>
                            <span>
                              {f.auto ? `${n(f.auto)} handled automatically` : `${n(f.nb)} for the team`}
                            </span>
                          </span>
                          {f.montant_eur > 0 && <span className="br-montant">{formatEur(f.montant_eur, true)}</span>}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
            </div>

            <Realite />

            <p className="br-note">
              Sent to management every morning at 8 a.m. Every figure comes from the rules engine, the call-backs and
              the messages actually sent; in this demo the e-mail goes to the demo inbox.
            </p>
          </>
        )}
      </div>
    </div>
  )
}

type Affirmation = {
  qui: string
  source: string
  citation: string
  mesure: string
  detail: string
  verdict: 'wrong' | 'confirmed' | 'overstated'
}

const VERDICT: Record<Affirmation['verdict'], { label: string; teinte: string }> = {
  wrong: { label: 'Wrong', teinte: 'br-t-rouge' },
  overstated: { label: 'Overstated', teinte: 'br-t-orange' },
  confirmed: { label: 'Confirmed', teinte: 'br-t-bleu' },
}

// What managers said in their interviews, against the figure the engine recomputes from the raw files.
function Realite() {
  const [rows, setRows] = useState<Affirmation[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    get<Affirmation[]>('/api/brief/reality')
      .then(setRows)
      .catch((e: Error) => setErreur(e.message))
  }, [])

  if (erreur) return <p className="br-resultat br-ko">{erreur}</p>
  if (!rows) return null
  return (
    <section className="br-carte br-realite">
      <h2>What people say vs what the data shows</h2>
      <ul className="br-lignes">
        {rows.map((r) => (
          <li key={r.citation} className="br-ligne br-affirmation">
            <span className={`br-type ${VERDICT[r.verdict].teinte}`}>{VERDICT[r.verdict].label}</span>
            <span className="br-ligne-corps">
              <strong>“{r.citation}”</strong>
              <span>
                {r.qui}, interview · {r.detail}
              </span>
            </span>
            <span className="br-montant">{r.mesure}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Kpi({ label, valeur, sous, lien, accent }: { label: string; valeur: string; sous: string; lien?: string; accent?: boolean }) {
  const corps = (
    <>
      <span className="br-kpi-label">{label}</span>
      <span className="br-kpi-valeur">{valeur}</span>
      <span className="br-kpi-sous">{sous}</span>
    </>
  )
  return lien ? (
    <Link to={lien} className={`br-kpi${accent ? ' br-kpi-accent' : ''}`}>
      {corps}
    </Link>
  ) : (
    <div className={`br-kpi${accent ? ' br-kpi-accent' : ''}`}>{corps}</div>
  )
}
