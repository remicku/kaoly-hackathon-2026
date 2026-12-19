import { useEffect, useState } from 'react'
import { get } from './api'
import OfficePage from './office/OfficePage'
import { usePath } from './router'
import type { Health } from './types'

export default function App() {
  usePath() // renders the app again on every address change
  const [serverDown, setServerDown] = useState(false)

  useEffect(() => {
    get<Health>('/api/health').then(
      () => setServerDown(false),
      () => setServerDown(true),
    )
  }, [])

  return <OfficePage serverDown={serverDown} />
}
