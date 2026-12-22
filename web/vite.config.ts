import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Uma página por idioma: lang, título e canonical já saem certos do servidor.
  build: { rolldownOptions: { input: ['index.html', 'en/index.html', 'pt/index.html'] } },
  server: {
    proxy: {
      // Em desenvolvimento o adaptador roda em outro processo.
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
