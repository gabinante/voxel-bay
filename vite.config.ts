import { defineConfig } from 'vite'
export default defineConfig({ publicDir: false, worker: { format: 'es' }, build: { target: 'es2022', chunkSizeWarningLimit: 900 },
  server: { proxy: { '/api': 'http://localhost:8787', '/tiles': 'http://localhost:8787' } } })
