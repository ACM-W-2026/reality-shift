import { mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

const credentials = process.env.REHEARSAL_TEAM_FILE
const mobileCredentials = process.env.REHEARSAL_MOBILE_TEAM_FILE
const apiOrigin = process.env.VITE_API_ORIGIN ?? 'http://127.0.0.1:8000'

async function enter(page: Page, code: string) {
  await page.getByLabel('Investigator access code').fill(code)
  await page.getByRole('button', { name: 'Enter the timeline' }).click()
  await expect(page.getByLabel('Investigator access code')).toBeHidden()
}

async function openRound(page: Page) {
  await page.getByRole('button', { name: 'Begin investigation' }).click()
}

async function screenshot(page: Page, name: string) {
  const directory = process.env.REHEARSAL_SCREENSHOTS
  if (!directory) return
  mkdirSync(directory, { recursive: true })
  await page.screenshot({ path: resolve(directory, name), animations: 'disabled', fullPage: true })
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

test('participant rehearses the full investigation with recovery and session takeover', async ({ page, browser }) => {
  test.skip(!credentials, 'Provision a fresh synthetic participant and set REHEARSAL_TEAM_FILE')
  test.setTimeout(60_000)
  const { code } = JSON.parse(readFileSync(credentials!, 'utf8'))
  const stream = '**/api/v1/stream/team'
  await page.route(stream, route => route.abort(), { times: 1 })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await screenshot(page, 'desktop-entry.png')
  const login = page.waitForResponse(response => response.url().endsWith('/auth/team') && response.ok())
  await enter(page, code)
  const { access_token } = await (await login).json()
  await page.getByRole('button', { name: 'Continue to mission briefing' }).click()
  await openRound(page)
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
  const timer = page.locator('.clock')
  await expect(timer).toHaveText(/10:5\d|11:00/)
  const initialTime = await timer.innerText()
  await expect(timer).not.toHaveText(initialTime)
  await screenshot(page, 'desktop-puzzle.png')
  await page.getByRole('button', { name: 'Hint', exact: false }).click()
  await expect(page.getByRole('button', { name: 'Close', exact: true })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Hint', exact: true })).toBeFocused()
  await page.getByRole('button', { name: 'Hint', exact: true }).click()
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

  await page.locator('.journal summary').first().click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download synthetic-briefing' }).click()
  expect((await download).suggestedFilename()).toBe('synthetic-briefing.txt')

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
    await openRound(page)
    await expect(page.getByText(perspective)).toBeVisible()
    for (let index = 0; index < count; index++) {
      await start(page)
      await submit(page)
    }
  }
  await expect(page.getByRole('heading', { name: 'Investigation complete' })).toBeVisible()
  await expect(page.getByText('Accusation outcome confirmed')).toBeVisible()
  await expect(page.getByText('Deep Dive depth 12')).toBeVisible()
  await expect(page.getByText('MARVEL / 49', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Return to access terminal' }).click()
  await expect(page.getByLabel('Investigator access code')).toBeVisible()
})


test.describe('mobile touch rehearsal', () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
    deviceScaleFactor: 3, reducedMotion: 'reduce' })

  test('submits and solves all nine puzzle IDs', async ({ page }) => {
    test.skip(!mobileCredentials, 'Provision another synthetic participant and set REHEARSAL_MOBILE_TEAM_FILE')
    test.setTimeout(60_000)
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const { code } = JSON.parse(readFileSync(mobileCredentials!, 'utf8'))
    await page.goto('/')
    await screenshot(page, 'mobile-entry.png')
    await enter(page, code)
    await page.getByRole('button', { name: 'Continue to mission briefing' }).click()

    const rounds = [
      { ids: ['wordle', 'topological-sort'], choice: 'Preserve original timeline' },
      { ids: ['connections', 'metadata-trail'], choice: 'Isolate anomalous records' },
      { ids: ['deep-dive', 'image-forensics'], choice: 'Verify source' },
      { ids: ['access-network', 'dijkstra', 'evidence-seal'], choice: null },
    ]
    for (const [index, { ids, choice }] of rounds.entries()) {
      await expect.poll(() => page.locator('.scene-art img').evaluate((image: HTMLImageElement) => image.currentSrc))
        .toContain(`r${index + 1}-mobile.webp`)
      await openRound(page)
      for (const id of ids) {
        await start(page)
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
        if (id === 'wordle') await screenshot(page, 'mobile-puzzle.png')
        const submission = page.waitForResponse(response => response.url().endsWith(`/puzzles/${id}/submissions`))
        await submit(page)
        const response = await submission
        expect(response.ok()).toBeTruthy()
        const result = await response.json()
        expect(result.state.progress.find((item: { puzzle_id: string }) => item.puzzle_id === id).status).toBe('solved')
      }
      if (choice) {
        await page.getByRole('button', { name: choice }).tap()
        await page.getByRole('button', { name: 'Confirm decision' }).tap()
      }
    }
    await expect(page.getByRole('heading', { name: 'Investigation complete' })).toBeVisible()
    await expect(page.getByText('MARVEL / 50 · CS / 50')).toBeVisible()
    await expect(page.locator('.asteroid-impact-canvas')).toHaveCount(0)
    expect(errors).toEqual([])
    await screenshot(page, 'mobile-results.png')
  })
})
