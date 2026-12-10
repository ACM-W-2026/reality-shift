import { expect, test } from '@playwright/test'
import { attachDiagnostics } from './helpers/diagnostics'
import { loadQaCredentials, SET_FIXTURES } from './helpers/fixtures'
import { expectStandingsRow, loginLeaderboardStaff } from './helpers/leaderboard'
import {
  freezeSubmissions,
  loginOrganiser,
  runTeamAction,
  setLeaderboardVisibility,
  unfreezeSubmissions,
} from './helpers/organiser'
import {
  beginRound,
  continueToBriefing,
  loginParticipant,
  loginParticipantExpectFailure,
  startCurrentPuzzle,
  submitWordleGuess,
} from './helpers/participant'

test.describe('Organiser participant controls & live leaderboard visibility', () => {
  test('organiser pauses, extends, resumes, freezes, rotates code, revokes, recovers, unlocks, and resets', async ({
    page,
    browser,
  }) => {
    const creds = loadQaCredentials()
    const managed = creds.participants.admin_ops!
    const fixture = SET_FIXTURES[managed.set_id].wordle
    const adminDiag = attachDiagnostics(page)
    const teamPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const teamDiag = attachDiagnostics(teamPage)
    teamDiag.allowConsoleError(/status of (401|409)/)

    try {
      await page.setViewportSize({ width: 1440, height: 900 })
      await loginOrganiser(page, creds.organiser_ops)
      await loginParticipant(teamPage, managed.code)
      await continueToBriefing(teamPage)
      await beginRound(teamPage)
      await startCurrentPuzzle(teamPage)
      await submitWordleGuess(teamPage, fixture.wrongGuesses[0]!)
      await expect(teamPage.locator('.r1-wordle .notice').first()).toContainText('1 of 6 guesses used')

      // Once started, Reassign set is no longer offered
      const row = page.getByRole('row', { name: new RegExp(managed.display_name) })
      await expect(row).toContainText('Running')
      await expect(row.locator('td').nth(2)).toHaveText('1')
      await row.getByRole('button', { name: `Manage ${managed.display_name}` }).click()
      await expect(page.getByRole('button', { name: 'Reassign set', exact: true })).toHaveCount(0)

      // Pause, extend, and resume timer
      await runTeamAction(page, managed.display_name, 'Pause timer', 'QA pause clock')
      await expect(row).toContainText('Paused')
      await expect(teamPage.locator('.clock')).toContainText('PAUSED')

      await runTeamAction(page, managed.display_name, 'Extend timer', 'QA extend clock', async dialog => {
        await dialog.getByLabel('Additional seconds').fill('120')
      })
      await runTeamAction(page, managed.display_name, 'Resume timer', 'QA resume clock')
      await expect(row).toContainText('Running')
      await expect(teamPage.locator('.clock')).not.toContainText('PAUSED')

      // Freeze & unfreeze submissions (always unfreeze in finally so subsequent tests stay unblocked)
      await freezeSubmissions(page, 'QA freeze check')
      try {
        await submitWordleGuess(teamPage, fixture.wrongGuesses[1]!)
        await expect(teamPage.locator('.r1-wordle .notice').last()).toContainText(
          'Participant commands are currently suspended.',
        )
      } finally {
        await unfreezeSubmissions(page, 'QA unfreeze check')
      }
      await submitWordleGuess(teamPage, fixture.wrongGuesses[1]!)
      await expect(teamPage.locator('.r1-wordle .notice').first()).toContainText('2 of 6 guesses used')
      // Wait for organiser console snapshot to reflect the new attempt revision before issuing team command
      await expect(row.locator('td').nth(2)).toHaveText('2')

      // Revoke active session
      await runTeamAction(page, managed.display_name, 'Revoke session', 'QA revoke session')
      await expect(teamPage.getByText('Your session ended.', { exact: false })).toBeVisible()

      // Rotate access code -> old code fails 401, new code logs in with 2 guesses preserved
      const rotated = await runTeamAction(page, managed.display_name, 'Replace access code', 'QA rotate code')
      const credentials = (rotated.credentials as { code: string }[] | undefined) ?? []
      expect(credentials).toHaveLength(1)
      const newCode = credentials[0]!.code
      await page.getByRole('button', { name: 'Dismiss codes' }).click()

      await loginParticipantExpectFailure(
        teamPage,
        managed.code,
        'Access denied. Verify your investigator access code.',
      )
      await loginParticipant(teamPage, newCode)
      await expect(teamPage.locator('.r1-wordle .notice').first()).toContainText('2 of 6 guesses used')
      await expect(row).toContainText('Stream open')

      // Recover current puzzle -> advances to Topological Sort
      await runTeamAction(page, managed.display_name, 'Recover current puzzle', 'QA recover wordle')
      await expect(teamPage.getByRole('button', { name: 'Start puzzle' })).toBeVisible()
      await expect(teamPage.locator('.journal')).toContainText('Access Codeword Recovered')

      // Unlock next round -> advances straight to Round 2
      await runTeamAction(page, managed.display_name, 'Unlock next round', 'QA unlock r2', async dialog => {
        await dialog.getByLabel('Decision for R1').selectOption('divergent')
      })
      await expect(teamPage.getByRole('heading', { name: 'Corrupted Archive' })).toBeVisible()
      await expect(row).toContainText('R2')

      // Reset participant -> returns to lobby with 0 pts and current code valid
      await runTeamAction(page, managed.display_name, 'Reset participant', 'QA reset team')
      await expect(teamPage.getByText('Your session ended.', { exact: false })).toBeVisible()
      await loginParticipant(teamPage, newCode)
      await expect(teamPage.getByRole('heading', { name: 'Investigator lobby' })).toBeVisible()

      teamDiag.assertClean()
      adminDiag.assertClean()
    } finally {
      await teamPage.close()
    }
  })

  test('leaderboard respects hidden, final_only, and visible modes with live score updates', async ({
    page,
    browser,
  }) => {
    const creds = loadQaCredentials()
    const participant = creds.participants.board_live!
    const adminDiag = attachDiagnostics(page)
    const boardPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const boardDiag = attachDiagnostics(boardPage)
    const playerPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const playerDiag = attachDiagnostics(playerPage)

    try {
      await page.setViewportSize({ width: 1440, height: 900 })
      await loginOrganiser(page, creds.organiser_ops)

      // Projector logs in while visibility is hidden
      await loginLeaderboardStaff(boardPage, creds.projector)
      await expect(boardPage.getByText('Standings are currently hidden.')).toBeVisible()

      // Toggle to final_only -> reload projector view (hidden boards poll every 60s)
      await setLeaderboardVisibility(page, 'final_only', 'QA check final_only')
      await loginLeaderboardStaff(boardPage, creds.projector)
      await expect(boardPage.getByText('Standings will appear after the event is finalized.')).toBeVisible()

      // Toggle to visible -> projector connects live SSE stream
      await setLeaderboardVisibility(page, 'visible', 'QA enable live standings')
      await loginLeaderboardStaff(boardPage, creds.projector)
      await expect(boardPage.getByText('Live', { exact: true })).toBeVisible()
      await expectStandingsRow(boardPage, creds.participants.r12_a!.display_name, 42)

      // Live score update when Set C participant solves Wordle (16 pts)
      await loginParticipant(playerPage, participant.code)
      await continueToBriefing(playerPage)
      await beginRound(playerPage)
      await startCurrentPuzzle(playerPage)
      await submitWordleGuess(playerPage, SET_FIXTURES[participant.set_id].wordle.answer)

      await expectStandingsRow(boardPage, participant.display_name, 16)

      // Organiser Standings tab also shows live row
      await page.getByRole('button', { name: 'Standings', exact: true }).click()
      await expect(
        page.getByRole('region', { name: 'Organiser standings' }).getByRole('rowheader', { name: participant.display_name }),
      ).toBeVisible()

      playerDiag.assertClean()
      boardDiag.assertClean()
      adminDiag.assertClean()
    } finally {
      await playerPage.close()
      await boardPage.close()
    }
  })
})
