import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The panel is served by the backend itself on its private port (an SSH tunnel to the server), under /admin/.
// Same origin as the API -- no CORS, no tokens in URLs, nothing for the public internet to reach.
export default defineConfig({
  base: '/admin/',
  plugins: [react()],
  build: { sourcemap: false },
  server: {
    port: 5175,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8421' }, // local development against a locally running backend
  },
})
