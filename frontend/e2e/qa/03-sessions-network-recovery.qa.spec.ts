import { expect, test } from '@playwright/test'
import { attachDiagnostics } from './helpers/diagnostics'
import { loadQaCredentials, SET_FIXTURES } from './helpers/fixtures'
import { loginLeaderboardParticipant } from './helpers/leaderboard'
import { loginOrganiser } from './helpers/organiser'
import {
  beginRound,
  continueToBriefing,
  loginParticipant,
  startCurrentPuzzle,
  submitWordleGuess,
} from './helpers/participant'

test.describe('Duplicate devices, session persistence, and network interruption recovery', () => {
  test('duplicate gameplay login takes over session while board-only login keeps gameplay alive', async ({
    page,
    browser,
  }) => {
    const creds = loadQaCredentials()
    const participant = creds.participants.sessions!
    const fixture = SET_FIXTURES[participant.set_id].wordle
    const diagA = attachDiagnostics(page)

    await page.setViewportSize({ width: 1440, height: 900 })
    await loginParticipant(page, participant.code)
    await continueToBriefing(page)
    await beginRound(page)
    await startCurrentPuzzle(page)
    await submitWordleGuess(page, fixture.wrongGuesses[0]!)
    await expect(page.locator('.r1-wordle .notice').first()).toContainText('1 of 6 guesses used')

    // Board-only participant login on /leaderboard must NOT revoke gameplay session
    const boardPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const boardDiag = attachDiagnostics(boardPage)
    try {
      await loginLeaderboardParticipant(boardPage, participant.code)
      await expect(page.getByLabel('Five-letter guess')).toBeVisible()
      await expect(page.getByText('Connected', { exact: false })).toBeVisible()
      boardDiag.assertClean()
    } finally {
      await boardPage.close()
    }

    // Second gameplay device logs in with same code -> revokes first device & restores state on second
    const deviceB = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const diagB = attachDiagnostics(deviceB)
    try {
      await loginParticipant(deviceB, participant.code)
      await expect(deviceB.locator('.r1-wordle .notice').first()).toContainText('1 of 6 guesses used')
      await expect(page.getByText('Your session ended.', { exact: false })).toBeVisible()
      await expect(page.getByLabel('Investigator access code')).toBeVisible()

      // Refresh on Device B requires re-entering code and restores server-side progress
      await deviceB.reload()
      await loginParticipant(deviceB, participant.code)
      await expect(deviceB.locator('.r1-wordle .notice').first()).toContainText('1 of 6 guesses used')
      diagB.assertClean()
    } finally {
      await deviceB.close()
    }

    diagA.assertClean()
  })

  test('SSE drops, initial state outages, and aborted submissions recover cleanly', async ({ page, browser }) => {
    const creds = loadQaCredentials()
    const participant = creds.participants.network!
    const fixture = SET_FIXTURES[participant.set_id].wordle
    const diag = attachDiagnostics(page)
    diag.allowConsoleError(/Failed to load resource|ERR_FAILED|Failed to fetch/)

    await page.setViewportSize({ width: 1440, height: 900 })

    // 1. Simulate initial /api/v1/state failure -> Connection interrupted -> RETRY recovers
    let blockState = true
    await page.route('**/api/v1/state', route => (blockState ? route.abort() : route.continue()))
    await loginParticipant(page, participant.code)
    await expect(page.getByRole('heading', { name: 'Connection interrupted.' })).toBeVisible()
    blockState = false
    await page.unroute('**/api/v1/state')
    await page.getByRole('button', { name: 'RETRY' }).click()
    await expect(page.getByRole('heading', { name: 'Investigator lobby' })).toBeVisible()

    // 2. Simulate SSE disconnect -> Reconnecting -> Connected
    await page.route('**/api/v1/stream/team', route => route.abort(), { times: 1 })
    await page.reload()
    await loginParticipant(page, participant.code)
    await continueToBriefing(page)
    await beginRound(page)
    await expect(page.getByText('Connected', { exact: false })).toBeVisible()

    // 3. Simulate aborted submission after backend accepts (idempotent retry succeeds cleanly)
    await startCurrentPuzzle(page)
    await page.route('**/puzzles/wordle/submissions', async route => {
      const response = await route.fetch()
      expect(response.ok()).toBe(true)
      await route.abort()
    }, { times: 1 })
    await submitWordleGuess(page, fixture.wrongGuesses[0]!)
    await expect(page.getByText(/Failed to fetch|NetworkError/)).toBeVisible()
    await submitWordleGuess(page, fixture.wrongGuesses[0]!)
    await expect(page.locator('.r1-wordle .notice').first()).toContainText('1 of 6 guesses used')

    // 4. Organiser admin SSE interruption recovers to Live
    const adminPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const adminDiag = attachDiagnostics(adminPage)
    adminDiag.allowConsoleError(/Failed to load resource|ERR_FAILED|Failed to fetch/)
    try {
      await adminPage.route('**/api/v1/stream/admin', route => route.abort(), { times: 1 })
      await loginOrganiser(adminPage, creds.organiser_alt)
      await expect(adminPage.getByText('Live', { exact: true })).toBeVisible()
      adminDiag.assertClean()
    } finally {
      await adminPage.close()
    }

    diag.assertClean()
  })
})
