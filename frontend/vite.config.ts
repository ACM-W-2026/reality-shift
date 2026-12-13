import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

function isPrivateLanIPv4(host: string) {
  if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return false
  const octets = host.split('.').map(Number)
  if (
    octets.length !== 4 ||
    octets.some((part) => !Number.isInteger(part) || part < 0 || part > 255)
  ) return false
  return (
    octets[0] === 10 ||
    (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31) ||
    (octets[0] === 192 && octets[1] === 168)
  )
}

export default defineConfig(({ command, mode }) => {
  const origin = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_ORIGIN
  if (command === 'build' && !origin) {
    throw new Error('Hosted builds require VITE_API_ORIGIN')
  }
  if (origin) {
    const url = new URL(origin)
    if (url.origin !== origin || !['http:', 'https:'].includes(url.protocol)) {
      throw new Error('VITE_API_ORIGIN must be an exact HTTP(S) origin')
    }
    const host = url.hostname.replace(/\.$/, '')
    const local = /(^|\.)localhost$|^127(?:\.\d{1,3}){3}$|^0\.0\.0\.0$|^\[(?:::|::1|::ffff:7f[\da-f]{2}:[\da-f]+|::ffff:0:0)\]$/i.test(host)
    if (
      command === 'build' &&
      mode === 'lan' &&
      (url.protocol !== 'http:' || !isPrivateLanIPv4(host))
    ) {
      throw new Error('LAN builds require an HTTP API origin on a private IPv4 address')
    }
    if (command === 'build' && mode !== 'lan' && (url.protocol !== 'https:' || local)) {
      throw new Error('Hosted builds require a remote HTTPS VITE_API_ORIGIN')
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
    publicDir: 'public-results',
    server: {
      fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/private/**', '**/*.docx'] },
    },
    build: { sourcemap: false },
    test: { exclude: ['e2e/**', '**/node_modules/**', '**/dist/**'] },
  }
})
