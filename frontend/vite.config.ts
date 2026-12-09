import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ command, mode }) => {
  const origin = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_ORIGIN
  if (origin) {
    const url = new URL(origin)
    if (url.origin !== origin || !['http:', 'https:'].includes(url.protocol)) {
      throw new Error('VITE_API_ORIGIN must be an exact HTTP(S) origin')
    }
    if (command === 'build' && url.protocol !== 'https:') {
      throw new Error('Production builds require an HTTPS VITE_API_ORIGIN')
    }
  }

  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'production-csp',
        apply: 'build',
        transformIndexHtml() {
          return [{
            tag: 'meta',
            attrs: {
              'http-equiv': 'Content-Security-Policy',
              content: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:${origin ? ` ${origin}` : ''}; font-src 'self'; connect-src 'self'${origin ? ` ${origin}` : ''}; base-uri 'none'; form-action 'none'`,
            },
            injectTo: 'head-prepend',
          }]
        },
      },
    ],
    publicDir: false,
    server: {
      fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/private/**', '**/*.docx'] },
    },
    build: { sourcemap: false },
    test: { exclude: ['e2e/**', '**/node_modules/**', '**/dist/**'] },
  }
})
