import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { attachDiagnostics } from './helpers/diagnostics'
import { getApiOrigin, loadQaCredentials } from './helpers/fixtures'
import { expectStandingsRow, loginLeaderboardStaff } from './helpers/leaderboard'
import { finalizeEvent, loginOrganiser, setLeaderboardVisibility } from './helpers/organiser'
import { loginParticipant, playRound } from './helpers/participant'

test.describe('End-to-end completion, final_only publication, finalization, and CSV export', () => {
  test('finalizing event reveals final_only standings and enables organiser CSV export', async ({
    page,
    browser,
  }) => {
    const creds = loadQaCredentials()
    const api = `${getApiOrigin()}/api/v1`
    const adminDiag = attachDiagnostics(page)

    await page.setViewportSize({ width: 1440, height: 900 })
    await loginOrganiser(page, creds.organiser_alt)
    await setLeaderboardVisibility(page, 'final_only', 'Prepare final-only release')

    // Projector confirms standings remain gated before finalization
    const boardPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const boardDiag = attachDiagnostics(boardPage)
    try {
      await loginLeaderboardStaff(boardPage, creds.projector)
      await expect(boardPage.getByText('Standings will appear after the event is finalized.')).toBeVisible()

      // Complete Set A main investigator through R3 & R4 placeholders
      const playerPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
      const playerDiag = attachDiagnostics(playerPage)
      try {
        await loginParticipant(playerPage, creds.participants.r12_a!.code)
        await playRound(playerPage, 'r3', 'A', { choice: 'content' })
        await playRound(playerPage, 'r4', 'A')
        await expect(playerPage.getByRole('heading', { name: 'Investigation complete' })).toBeVisible()
        await expect(playerPage.getByText('Accusation outcome confirmed')).toBeVisible()
        await expect(playerPage.getByText('Deep Dive depth 12')).toBeVisible()
        playerDiag.assertClean()
      } finally {
        await playerPage.close()
      }

      // Reset any other active test participants via organiser API so event can finalize cleanly
      const authRes = await page.request.post(`${api}/auth/organiser`, {
        data: creds.organiser_ops,
      })
      expect(authRes.ok()).toBe(true)
      const { access_token } = (await authRes.json()) as { access_token: string }
      const headers = { Authorization: `Bearer ${access_token}` }
      const stateRes = await page.request.get(`${api}/organiser/state`, { headers })
      const organiserState = (await stateRes.json()) as {
        revision: number
        teams: { team_id: string; phase: string; revision: number }[]
      }
      let rev = organiserState.revision
      for (const team of organiserState.teams) {
        if (team.phase === 'active') {
          const resetRes = await page.request.post(`${api}/organiser/actions`, {
            headers,
            data: {
              request_id: crypto.randomUUID(),
              expected_revision: rev,
              action: 'reset_team',
              reason: 'Clear incomplete QA runs before finalization check',
              confirmed: true,
              parameters: {},
              team_id: team.team_id,
              expected_team_revision: team.revision,
            },
          })
          expect(resetRes.ok()).toBe(true)
          rev = ((await resetRes.json()) as { revision: number }).revision
        }
      }

      await page.getByRole('button', { name: 'Refresh', exact: true }).click()
      await finalizeEvent(page, 'Finalize QA rehearsal results')

      // Final-only leaderboard unlocks live with Final results badge on next poll
      await expect(boardPage.getByText('Final results')).toBeVisible({ timeout: 20_000 })
      await expectStandingsRow(boardPage, creds.participants.r12_a!.display_name)

      // Organiser exports final CSV
      const csvDownload = page.waitForEvent('download')
      await page.getByRole('button', { name: 'Export final CSV' }).click()
      const csvFile = await csvDownload
      expect(csvFile.suggestedFilename()).toBe('reality-shift-results.csv')
      const csvContent = readFileSync((await csvFile.path())!, 'utf8')
      expect(csvContent).toContain(creds.participants.r12_a!.display_name)

      boardDiag.assertClean()
    } finally {
      await boardPage.close()
    }

    adminDiag.assertClean()
  })
})
