import { defineConfig } from '@playwright/test'

const frontendPort = Number(process.env.PLAYWRIGHT_FRONTEND_PORT ?? 5173)
const backendPort = Number(process.env.PLAYWRIGHT_BACKEND_PORT ?? 8000)

export default defineConfig({
  testDir: './e2e',
  testIgnore: ['**/qa/**'],
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: `cd ../backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port ${backendPort}`,
      url: `http://127.0.0.1:${backendPort}/health/live`,
    },
    {
      command: `npm run dev -- --port ${frontendPort}`,
      url: `http://127.0.0.1:${frontendPort}`,
    },
  ],
})
