import { useEffect, useState } from 'react'
import { get } from './api'
import BureauPage from './bureau/BureauPage'
import { usePath } from './router'
import type { Health } from './types'

export default function App() {
  usePath() // re-rend l'app à chaque changement d'adresse
  const [serveurKo, setServeurKo] = useState(false)

  useEffect(() => {
    get<Health>('/api/health').then(
      () => setServeurKo(false),
      () => setServeurKo(true),
    )
  }, [])

  return <BureauPage serveurKo={serveurKo} />
}
