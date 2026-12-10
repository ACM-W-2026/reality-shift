import { expect, test } from '@playwright/test'
import { attachDiagnostics, assertHealthyLayout } from './helpers/diagnostics'
import { getApiOrigin, loadQaCredentials } from './helpers/fixtures'
import {
  createParticipants,
  loginOrganiser,
  loginOrganiserExpectFailure,
  openInvestigation,
  runTeamAction,
} from './helpers/organiser'
import {
  beginRound,
  continueToBriefing,
  loginParticipant,
  loginParticipantExpectFailure,
} from './helpers/participant'

test.describe('Authentication, lobby & organiser event opening', () => {
  test('participant login validates invalid codes and enters closed lobby before event opens', async ({ page }) => {
    const creds = loadQaCredentials()
    const diagnostics = attachDiagnostics(page)
    const participant = creds.participants.lobby!

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/')
    await assertHealthyLayout(page, 'entry-screen')

    // Too short (< 10 chars) triggers native browser validation without submitting
    const input = page.getByLabel('Investigator access code')
    await input.fill('SHORT')
    await page.getByRole('button', { name: 'Enter the timeline' }).click()
    const tooShort = await input.evaluate(el => (el as HTMLInputElement).validity.tooShort)
    expect(tooShort).toBe(true)

    // Invalid >= 10 char code hits /auth/team -> 401
    diagnostics.allowConsoleError(/status of 401/)
    await loginParticipantExpectFailure(
      page,
      'INVALID-QA-ACCESS-CODE-9999',
      'Access denied. Verify your investigator access code.',
    )

    // Valid code enters closed lobby
    const authResponse = page.waitForResponse(
      response => response.url().endsWith('/api/v1/auth/team') && response.ok(),
    )
    await loginParticipant(page, participant.code)
    const { access_token } = (await (await authResponse).json()) as { access_token: string }

    await expect(page.getByRole('heading', { name: 'Investigator lobby' })).toBeVisible()
    await expect(page.getByText(participant.display_name)).toBeVisible()
    await expect(page.getByText('Waiting for the organiser to open gameplay')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Continue to mission briefing' })).toBeDisabled()
    await assertHealthyLayout(page, 'closed-lobby')

    // Server-side guard also rejects start before event opens
    const stateRes = await page.request.get(`${getApiOrigin()}/api/v1/state`, {
      headers: { Authorization: `Bearer ${access_token}` },
    })
    const state = (await stateRes.json()) as { revision: number }
    const startRes = await page.request.post(`${getApiOrigin()}/api/v1/puzzles/wordle/start`, {
      headers: { Authorization: `Bearer ${access_token}` },
      data: { request_id: crypto.randomUUID(), expected_revision: state.revision },
    })
    expect(startRes.status()).toBe(409)
    expect(((await startRes.json()) as { error: { code: string } }).error.code).toBe('event_closed')

    diagnostics.assertClean()
  })

  test('organiser manages roster, reassigns set, and opens gameplay live to waiting lobby', async ({ page, browser }) => {
    const creds = loadQaCredentials()
    const adminDiag = attachDiagnostics(page)
    adminDiag.allowConsoleError(/status of 401/)

    await page.setViewportSize({ width: 1440, height: 900 })
    await loginOrganiserExpectFailure(
      page,
      { username: creds.organiser.username, password: 'wrong-password-for-qa' },
      /Invalid|Authentication|credentials/i,
    )

    await loginOrganiser(page, creds.organiser)
    await expect(page.getByText('Lobby open · Gameplay closed')).toBeVisible()
    await assertHealthyLayout(page, 'admin-console')

    // Batch-create participants across explicit & auto-balanced sets and verify CSV export
    const created = await createParticipants(
      page,
      ['QA Roster One | A', 'QA Roster Two | B', 'QA Roster Three | C', 'QA Roster Four', 'QA Roster Five', 'QA Roster Six'],
      'Create balanced QA roster',
    )
    expect(created).toHaveLength(6)
    expect(new Set(created.map(item => item.set_id))).toEqual(new Set(['A', 'B', 'C']))

    // Filter & search participant table
    await page.getByRole('searchbox', { name: 'Search participants' }).fill('QA Roster One')
    await expect(page.getByRole('rowheader', { name: /QA Roster One/ })).toBeVisible()
    await expect(page.getByRole('rowheader', { name: /QA Roster Two/ })).toHaveCount(0)
    await page.getByRole('searchbox', { name: 'Search participants' }).clear()

    await page.getByRole('combobox', { name: 'Set', exact: true }).selectOption('C')
    await expect(page.getByRole('rowheader', { name: /QA Roster Three/ })).toBeVisible()
    await page.getByRole('combobox', { name: 'Set', exact: true }).selectOption('all')

    // Reassign set before play starts
    await runTeamAction(page, 'QA Roster One', 'Reassign set', 'Verify set reassignment', async dialog => {
      await dialog.getByLabel('New set').selectOption('B')
    })
    await expect(page.getByRole('row', { name: /QA Roster One/ })).toContainText('Set B')

    // Open waiting participant in second browser page
    const participantPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const participantDiag = attachDiagnostics(participantPage)
    try {
      await loginParticipant(participantPage, creds.participants.lobby!.code)
      const briefingButton = participantPage.getByRole('button', { name: 'Continue to mission briefing' })
      await expect(briefingButton).toBeDisabled()
      await expect(page.getByText('Ready in lobby').locator('..')).toContainText('1')

      // Organiser opens event -> lobby enables live via SSE without reload
      await openInvestigation(page, 'Open QA investigation')
      await expect(briefingButton).toBeEnabled()
      await expect(participantPage.getByText('Ready to investigate')).toBeVisible()

      // Enter briefing & R1 intro; clock remains idle until Start puzzle is clicked
      await continueToBriefing(participantPage)
      await beginRound(participantPage)
      await expect(participantPage.locator('.clock')).toHaveText('--:--')
      await expect(participantPage.getByRole('button', { name: 'Start puzzle' })).toBeVisible()
    } finally {
      participantDiag.assertClean()
      await participantPage.close()
    }

    adminDiag.assertClean()
  })
})
