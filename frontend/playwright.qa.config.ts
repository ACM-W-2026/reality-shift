import { resolve } from 'node:path'
import { defineConfig } from '@playwright/test'

const frontendPort = Number(process.env.QA_FRONTEND_PORT ?? 5183)
const backendPort = Number(process.env.QA_BACKEND_PORT ?? 8110)
const backendOrigin = `http://127.0.0.1:${backendPort}`
const frontendOrigin = `http://127.0.0.1:${frontendPort}`
const databaseUrl =
  process.env.QA_DATABASE_URL ??
  'postgresql+psycopg://reality:local-only@127.0.0.1:55432/reality_browser_qa'
const eventSlug = process.env.QA_EVENT_SLUG ?? 'browser-qa'
const credentialsDir =
  process.env.QA_CREDENTIALS_DIR ?? resolve(import.meta.dirname, '../backend/private/qa-creds')

process.env.QA_API_ORIGIN = backendOrigin
process.env.QA_CREDENTIALS_FILE = resolve(credentialsDir, 'qa-credentials.json')

export default defineConfig({
  testDir: './e2e/qa',
  workers: 1,
  fullyParallel: false,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  outputDir: './test-results/qa',
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: './playwright-report/qa' }],
  ],
  use: {
    baseURL: frontendOrigin,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'retain-on-failure',
  },
  webServer: [
    {
      command: `cd ../backend && .venv/bin/python ../scripts/qa_bootstrap.py && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port ${backendPort}`,
      url: `${backendOrigin}/health/ready`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        APP_ENV: 'development',
        DATABASE_URL: databaseUrl,
        CORS_ORIGINS: JSON.stringify([frontendOrigin, `http://localhost:${frontendPort}`]),
        PRIVATE_DATA_DIR: 'fixtures/qa_pack',
        EVENT_SLUG: eventSlug,
        ENABLE_SYNTHETIC: 'false',
        ENABLE_PARTIAL_REHEARSAL: 'false',
        QA_POLICY_FILE: 'fixtures/qa_policy.json',
        QA_CREDENTIALS_DIR: credentialsDir,
      },
    },
    {
      command: `npm run dev -- --port ${frontendPort}`,
      url: frontendOrigin,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        VITE_API_ORIGIN: backendOrigin,
      },
    },
  ],
})
