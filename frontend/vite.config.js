import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const BACKEND = 'http://127.0.0.1:8420'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Proxies the backend through the SAME origin the frontend is served from
    // (rather than the browser talking to 127.0.0.1:8420 directly). This isn't just
    // dev convenience -- it's the fix for a real bug: the Google-login session
    // cookie is SameSite=Lax, and browsers with third-party-cookie blocking on
    // (default in current Chrome, always-on in Safari) silently drop cookies set
    // by -- and never send cookies to -- a genuinely cross-site fetch(). Proxying
    // makes every request same-origin from the browser's point of view, which is
    // also exactly how the production deployment should be set up (one
    // reverse-proxy domain in front of both the static frontend build and the API
    // -- see README's deployment section).
    proxy: {
      '/api': { target: BACKEND, changeOrigin: true },
      '/media': { target: BACKEND, changeOrigin: true },
      '/media-uploads': { target: BACKEND, changeOrigin: true },
      '/media-audio': { target: BACKEND, changeOrigin: true },
      '/media-images': { target: BACKEND, changeOrigin: true },
      '/media-avatar': { target: BACKEND, changeOrigin: true },
      '/media-audio-tools': { target: BACKEND, changeOrigin: true },
      '/media-brand-kits': { target: BACKEND, changeOrigin: true },
      '/media-lipsync': { target: BACKEND, changeOrigin: true },
    },
  },
})
