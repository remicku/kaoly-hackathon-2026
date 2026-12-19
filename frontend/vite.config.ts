import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev, the front calls /api, /quote and /invoice on its own origin: Vite forwards them to the FastAPI
// server named by API_TARGET (see README, dev section). In production, FastAPI serves the build.
const apiTarget = process.env.API_TARGET

export default defineConfig({
  plugins: [react()],
  server: apiTarget ? { proxy: { '/api': apiTarget, '/quote': apiTarget, '/invoice': apiTarget } } : undefined,
})
