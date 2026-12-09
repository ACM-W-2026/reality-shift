import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

const credentials = process.env.REHEARSAL_TEAM_FILE
const apiOrigin = process.env.VITE_API_ORIGIN ?? 'http://127.0.0.1:8000'

async function enter(page: Page, code: string) {
  await page.getByLabel('Team access code').fill(code)
  await page.getByRole('button', { name: 'Enter system' }).click()
  await expect(page.getByRole('heading', { name: 'Two Earths. One incursion.' })).toBeVisible()
  await page.getByRole('button', { name: 'Begin investigation' }).click()
}

async function start(page: Page) {
  await page.getByRole('button', { name: 'Start puzzle' }).click()
  await expect(page.getByTestId('operands')).toBeVisible()
}

async function submit(page: Page, offset = 0) {
  const operands = (await page.getByTestId('operands').innerText()).split(' + ').map(Number)
  await page.getByLabel('Answer', { exact: true }).fill(String(operands.reduce((a, b) => a + b) + offset))
  await page.getByRole('button', { name: 'Submit answer' }).click()
}

test('team rehearses the full investigation with recovery and session takeover', async ({ page, browser }) => {
  test.skip(!credentials, 'Provision a fresh synthetic team and set REHEARSAL_TEAM_FILE')
  test.setTimeout(60_000)
  const { code } = JSON.parse(readFileSync(credentials!, 'utf8'))
  const stream = '**/api/v1/stream/team'
  await page.route(stream, route => route.abort(), { times: 1 })
  await page.goto('/')
  const login = page.waitForResponse(response => response.url().endsWith('/auth/team') && response.ok())
  await enter(page, code)
  const { access_token } = await (await login).json()
  await expect(page.getByText('Connected', { exact: false })).toBeVisible()

  // A server-side command sent outside the UI advances the workspace through SSE.
  const headers = { Authorization: `Bearer ${access_token}` }
  const state = await (await page.request.get(`${apiOrigin}/api/v1/state`, { headers })).json()
  expect(state.final_report).toBeNull()
  const started = await page.request.post(`${apiOrigin}/api/v1/puzzles/wordle/start`, {
    headers, data: { request_id: crypto.randomUUID(), expected_revision: state.revision },
  })
  expect(started.ok()).toBeTruthy()
  await expect(page.getByTestId('operands')).toBeVisible()
  await expect(page.getByText(/10:5\d|11:00/)).toBeVisible()
  await page.getByRole('button', { name: 'Hint', exact: false }).click()
  await page.getByRole('button', { name: 'Request hint' }).click()
  await expect(page.getByText('Count up from the first operand.')).toBeVisible()

  const second = await browser.newPage()
  try {
    await second.goto('/')
    await enter(second, code)
    await expect(page.getByText('Your session ended.', { exact: false })).toBeVisible()
  } finally {
    await second.close()
  }

  await enter(page, code)
  await page.reload()
  await enter(page, code)
  await page.getByRole('button', { name: 'Hint', exact: false }).click()
  await expect(page.getByText('Count up from the first operand.')).toBeVisible()
  await page.getByRole('button', { name: 'Close', exact: true }).click()

  await page.route('**/puzzles/wordle/submissions', async route => {
    expect((await route.fetch()).ok()).toBeTruthy()
    await route.abort()
  }, { times: 1 })
  await submit(page, 1)
  await expect(page.getByText(/Failed to fetch|NetworkError/)).toBeVisible()
  await submit(page, 1)
  await expect(page.getByText('Partial credit', { exact: true })).toBeVisible()
  await expect(page.getByText('ATTEMPTS REMAINING / 2')).toBeVisible()
  await submit(page)

  await page.getByRole('button', { name: 'Evidence', exact: false }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download synthetic-briefing' }).click()
  expect((await download).suggestedFilename()).toBe('synthetic-briefing.txt')
  await page.getByRole('button', { name: 'Close', exact: true }).click()

  await start(page)
  await page.getByRole('button', { name: 'Assistance', exact: false }).click()
  await page.getByRole('button', { name: 'Request assistance' }).click()
  await expect(page.getByText('Rehearsal evidence recovered.', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Close', exact: true }).click()

  const rounds = [
    ['Preserve Divergent Timeline', 'Divergence reference index', 2],
    ['Retain Complete Archive', 'Unified archive report', 2],
    ['Verify Content', 'Findings-oriented evidence map', 3],
  ] as const
  for (const [choice, perspective, count] of rounds) {
    await page.getByRole('button', { name: choice }).click()
    await page.getByRole('button', { name: 'Confirm decision' }).click()
    await expect(page.getByText(perspective)).toBeVisible()
    for (let index = 0; index < count; index++) {
      await start(page)
      await submit(page)
    }
  }
  await expect(page.getByRole('heading', { name: 'The Convergence dossier.' })).toBeVisible()
  await expect(page.getByText('Accusation outcome confirmed')).toBeVisible()
  await expect(page.getByText('Deep Dive depth 12')).toBeVisible()
  await expect(page.getByText('MARVEL / 49', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Mission context' }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByLabel('Team access code')).toBeVisible()
})
