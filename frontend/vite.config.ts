import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En dev, le front appelle /api, /devis et /facture sur sa propre origine : Vite les relaie vers le serveur
// FastAPI désigné par API_TARGET (voir README, section dev). En prod, FastAPI sert le build.
const apiTarget = process.env.API_TARGET

export default defineConfig({
  plugins: [react()],
  server: apiTarget ? { proxy: { '/api': apiTarget, '/devis': apiTarget, '/facture': apiTarget } } : undefined,
})
