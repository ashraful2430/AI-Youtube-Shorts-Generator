import path from 'node:path'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Built once, served as static files by the existing Python studio.py — no persistent dev server in production.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  base: '/app/',
  build: {
    outDir: 'dist',
    // The CSP has no exception for data: in img-src, and Vite would otherwise inline small
    // assets as data: URIs. Force everything to a real file so the CSP doesn't need loosening.
    assetsInlineLimit: 0,
  },
})
