// Briques d'interface partagées par toutes les boîtes (liste à gauche, fil de lecture à droite).
import type { ReactNode } from 'react'

const TEINTES = [
  ['#dce9f1', '#1f4f66'],
  ['#e5e0f3', '#4a3a7a'],
  ['#f3e3d6', '#7a4a22'],
  ['#dbefe2', '#24603b'],
  ['#f2dde2', '#7a2f43'],
  ['#e6e9d5', '#4f5a1f'],
]

function initiales(nom: string): string {
  const mots = nom.replace(/[^\p{L}\p{N} ]/gu, ' ').split(/\s+/).filter(Boolean)
  if (mots.length === 0) return '?'
  return (mots[0][0] + (mots[1]?.[0] ?? '')).toUpperCase()
}

export function Avatar({ nom, taille = 32 }: { nom: string; taille?: number }) {
  let h = 0
  for (const c of nom) h = (h * 31 + c.charCodeAt(0)) >>> 0
  const [fond, encre] = TEINTES[h % TEINTES.length]
  return (
    <span
      className="avatar"
      aria-hidden="true"
      style={{ width: taille, height: taille, background: fond, color: encre, fontSize: taille * 0.38 }}
    >
      {initiales(nom)}
    </span>
  )
}

export function Squelette() {
  return (
    <div className="squelette" aria-label="Chargement">
      {Array.from({ length: 7 }, (_, i) => (
        <div key={i} className="squelette-ligne">
          <span className="sq sq-rond" />
          <span className="sq-col">
            <span className="sq" style={{ width: '55%' }} />
            <span className="sq" style={{ width: '85%' }} />
          </span>
        </div>
      ))}
    </div>
  )
}

export function Vide({ titre, children }: { titre: string; children?: ReactNode }) {
  return (
    <div className="vide">
      <p className="vide-titre">{titre}</p>
      {children && <p className="vide-texte">{children}</p>}
    </div>
  )
}

type Ligne = {
  id: string
  nom: string
  quand?: string
  objet: string
  extrait?: string | null
  etiquettes?: ReactNode
  fort?: boolean
}

/** Une ligne de boîte de réception façon Front. */
export function LigneBoite({ l, active, onClick }: { l: Ligne; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className={`ligne${active ? ' ligne-active' : ''}${l.fort ? ' ligne-forte' : ''}`}
      aria-current={active ? 'true' : undefined}
      onClick={onClick}
    >
      <Avatar nom={l.nom} />
      <span className="ligne-corps">
        <span className="ligne-haut">
          <span className="ligne-nom">{l.nom}</span>
          {l.quand && <span className="ligne-quand">{l.quand}</span>}
        </span>
        <span className="ligne-objet">{l.objet}</span>
        {l.extrait && <span className="ligne-extrait">{l.extrait}</span>}
        {l.etiquettes && <span className="ligne-etiquettes">{l.etiquettes}</span>}
      </span>
    </button>
  )
}

/** Liste + fil de lecture. Sur petit écran, l'un ou l'autre selon qu'un élément est ouvert. */
export function Vue({
  ouvert,
  liste,
  detail,
  onRetour,
}: {
  ouvert: boolean
  liste: ReactNode
  detail: ReactNode
  onRetour: () => void
}) {
  return (
    <div className={`vue${ouvert ? ' vue-ouverte' : ''}`}>
      <section className="volet-liste">{liste}</section>
      <section className="volet-detail">
        <button type="button" className="retour" onClick={onRetour}>
          Retour à la liste
        </button>
        {detail}
      </section>
    </div>
  )
}
