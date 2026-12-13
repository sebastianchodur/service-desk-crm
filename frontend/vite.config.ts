import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'

const api = process.env.API_URL ?? 'http://localhost:8020'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5180, proxy: { '/api': api } },
  // Two apps from one build: the CRM for staff (index.html) and the customer portal (portal.html, P12).
  build: { rollupOptions: { input: { crm: resolve(import.meta.dirname, 'index.html'), portal: resolve(import.meta.dirname, 'portal.html') } } },
})
