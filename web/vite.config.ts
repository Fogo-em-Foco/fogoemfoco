import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

// Em produção quem faz isto é a API (SiteFiles): /pt/20122026 abre a página do idioma.
const dayPages: Plugin = {
  name: 'day-pages',
  configureServer(server) {
    server.middlewares.use((request, _response, next) => {
      request.url = request.url?.replace(/^\/(en|pt)\/[0-9-]+\/?(?=\?|$)/, '/$1/')
      next()
    })
  },
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), dayPages],
  // Uma página por idioma: lang, título e canonical já saem certos do servidor.
  build: { rolldownOptions: { input: ['index.html', 'en/index.html', 'pt/index.html'] } },
  server: {
    proxy: {
      // Em desenvolvimento o adaptador roda em outro processo.
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
