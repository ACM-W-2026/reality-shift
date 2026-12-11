import { expect, test } from '@playwright/test'
import { attachDiagnostics, assertHealthyLayout } from './helpers/diagnostics'
import { getApiOrigin, loadQaCredentials, SET_FIXTURES } from './helpers/fixtures'
import {
  downloadParticipantReport,
  loginOrganiser,
  reviewDeepDiveEntry,
} from './helpers/organiser'
import {
  beginRound,
  confirmDecision,
  expectHudScore,
  loginParticipant,
  requestAssistance,
  solveAccessNetwork,
  solveDeepDive,
  solveDijkstra,
  solveEvidenceSeal,
  solveImageForensics,
  startCurrentPuzzle,
} from './helpers/participant'

test.describe('Round 3 and Round 4 gameplay, reviews, assets, recovery, and final report', () => {
  test('Set A completes Round 3 & Round 4 with Deep Dive review, Image Forensics localisation, Dijkstra, Evidence Seal, and reports', async ({
    page,
    browser,
  }) => {
    test.setTimeout(120_000)
    const creds = loadQaCredentials()
    const participant = creds.participants.r12_a!
    const fixture = SET_FIXTURES.A
    const api = `${getApiOrigin()}/api/v1`
    const diagnostics = attachDiagnostics(page)
    diagnostics.allowConsoleError(/status of 404/)

    await page.setViewportSize({ width: 1440, height: 900 })
    const authPromise = page.waitForResponse(
      response => response.url().endsWith('/api/v1/auth/team') && response.ok(),
    )
    await loginParticipant(page, participant.code)
    const { access_token } = (await (await authPromise).json()) as { access_token: string }
    const headers = { Authorization: `Bearer ${access_token}` }

    // r12_a finished Round 2 in 02-round1-round2-gameplay at Deception Protocol intro (42 pts)
    await expect(page.getByRole('heading', { name: 'Deception Protocol' })).toBeVisible()
    await expect(page.getByText('Quarantine report')).toHaveCount(0)
    await beginRound(page)

    // --- Round 3 / Deep Dive ---
    await startCurrentPuzzle(page)
    await assertHealthyLayout(page, 'r3-deep-dive')
    await expect(page.getByText('STEP TIME')).toBeVisible()
    await expect(page.locator('.clock')).toHaveText(/00:(1\d|20)/)

    // Submit canonical tier-6 (Q1), unlisted for review (Q2), canonical tier-6 (Q3, Q4)
    // Depth = 6 + 2 + 6 + 6 = 20 -> round_score(20) = 9 pts -> total 42 + 9 = 51
    await solveDeepDive(page, 'A', {
      tier: 'tier6',
      unlistedAnswers: { 2: 'Synthetic Unlisted QA Answer' },
    })
    await expectHudScore(page, 51)
    await expect(page.locator('.journal')).toContainText('Deep Dive Record')

    // Organiser reviews and approves Q2 unlisted entry at tier 15 -> depth 33 -> 15 pts -> total 57
    const adminPage = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const adminDiag = attachDiagnostics(adminPage)
    try {
      await loginOrganiser(adminPage, creds.organiser)
      await reviewDeepDiveEntry(
        adminPage,
        participant.display_name,
        { action: 'approve', tier: '15' },
        'Approve QA Deep Dive unlisted response',
      )
      await expectHudScore(page, 57)

      // --- Round 3 / Image Forensics ---
      // Before starting Image Forensics, calibration and comparison assets are gated (404)
      const lockedCal = await page.request.get(`${api}/evidence/assets/qa-cal-1-orig/grant`, { headers })
      expect(lockedCal.status()).toBe(404)

      await startCurrentPuzzle(page)
      await assertHealthyLayout(page, 'r3-image-forensics-calibration')
      await expect(page.getByText('Quarantine report')).toBeVisible()

      // Calibration opened -> lab-controls asset unlocked (200), lab-views still gated (404)
      const unlockedCal = await page.request.get(`${api}/evidence/assets/qa-cal-1-orig/grant`, { headers })
      expect(unlockedCal.status()).toBe(200)
      const lockedView = await page.request.get(`${api}/evidence/assets/qa-img-2-orig/grant`, { headers })
      expect(lockedView.status()).toBe(404)

      await solveImageForensics(page, 'A', {
        expectedPresentation: 'quarantine',
        verifyAnalysisViews: true,
      })
      await expectHudScore(page, 71) // 57 + 14
      await expect(page.locator('.journal')).toContainText('Forensic Report')
      await expect(page.locator('.journal')).toContainText('Breach Origin')

      // Protected breach-origin marker asset downloads cleanly via Journal
      const journal = page.locator('.journal')
      await journal.locator('summary', { hasText: 'Breach Origin' }).click()
      const markerDownload = page.waitForEvent('download')
      await journal.getByRole('button', { name: 'Download qa-origin-marker' }).click()
      expect((await markerDownload).suggestedFilename()).toBe('qa-origin-marker.png')

      // --- Round 3 Butterfly Decision ---
      await expect(page.getByRole('heading', { name: 'Butterfly decision' })).toBeVisible()
      await confirmDecision(page, 'source')

      // --- Round 4 Intro ---
      await expect(page.getByRole('heading', { name: 'System Restoration' })).toBeVisible()
      await beginRound(page)

      // --- Round 4 / Access Network ---
      await startCurrentPuzzle(page)
      await assertHealthyLayout(page, 'r4-access-network')
      await expect(page.getByText('Recovered breach-origin marker:')).toBeVisible()
      await solveAccessNetwork(page, 'A')
      await expectHudScore(page, 74) // 71 + 3
      await expect(page.locator('.journal')).toContainText('Restored Network')

      // --- Round 4 / Dijkstra ---
      await startCurrentPuzzle(page)
      await assertHealthyLayout(page, 'r4-dijkstra')
      await expect(page.getByText('Source A · Destination F · Mistakes 0/3')).toBeVisible()
      await solveDijkstra(page, 'A')
      await expectHudScore(page, 85) // 74 + 11
      await expect(page.locator('.journal')).toContainText('Breach Route')

      // --- Round 4 / Evidence Seal ---
      await startCurrentPuzzle(page)
      await assertHealthyLayout(page, 'r4-evidence-seal')
      await expect(page.getByRole('heading', { name: 'Source and provenance' })).toBeVisible()
      await expect(page.getByText('Recorded route A → B → D → E → F · Cost 4')).toBeVisible()

      // Verify cross-round provenance linkage unlocked match_status: verified on Card 1
      const card1 = page.locator('article', {
        has: page.locator('summary', { hasText: fixture.evidenceSeal.validCardTitles[0]! }),
      })
      await card1.locator('summary').click()
      await expect(card1).toContainText('verified')

      await solveEvidenceSeal(page, 'A')

      // --- Final Investigation Report (Participant view) ---
      await expect(page.getByRole('heading', { name: 'Investigation complete' })).toBeVisible()
      await assertHealthyLayout(page, 'final-investigation-report')
      await expect(page.getByText(`Investigator ${participant.display_name} · Set A`)).toBeVisible()
      await expect(page.getByText('Source A')).toBeVisible()
      await expect(page.getByText('Route A → B → D → E → F · Cost 4')).toBeVisible()
      await expect(page.getByText('Evidence cards selected 5')).toBeVisible()
      await expect(page.getByText(`Accusation ${fixture.evidenceSeal.culprit}`)).toBeVisible()
      await expect(page.getByText('Codeword Verified')).toBeVisible()
      await expect(page.getByText('Accusation outcome confirmed')).toBeVisible()
      await expect(page.getByText('Deep Dive depth 33')).toBeVisible()
      await expect(page.getByText('91')).toBeVisible()

      // Organiser extended participant report download & security boundary check
      const participantDownloadAttempt = await page.request.get(
        `${api}/organiser/participants/${participant.team_id}/final-report`,
        { headers },
      )
      expect(participantDownloadAttempt.status()).toBe(403)

      await adminPage.getByRole('button', { name: 'Participants', exact: true }).click()
      await adminPage.getByRole('button', { name: 'Refresh', exact: true }).click()
      const extendedReport = await downloadParticipantReport(adminPage, participant.display_name)
      expect(extendedReport.participant_id).toBe(participant.team_id)
      const finalReport = extendedReport.report as Record<string, unknown>
      expect(finalReport.assigned_set).toBe('A')
      expect(finalReport.deep_dive_depth).toBe(33)
      expect(finalReport.route).toEqual(['A', 'B', 'D', 'E', 'F'])
      expect(finalReport.codeword_correct).toBe(true)
      expect(extendedReport.dijkstra_mistakes).toBe(0)
      expect((extendedReport.score as Record<string, unknown>).total).toBe(91)

      adminDiag.assertClean()
    } finally {
      await adminPage.close()
    }

    diagnostics.assertClean()
  })

  test('Round 3 & Round 4 support Deep Dive step timeout, Dijkstra mistake exhaustion, and recovery without permanent gates', async ({
    page,
  }) => {
    test.setTimeout(120_000)
    const creds = loadQaCredentials()
    const participant = creds.participants.r34_recovery!
    const api = `${getApiOrigin()}/api/v1`
    const diagnostics = attachDiagnostics(page)

    await page.setViewportSize({ width: 1440, height: 900 })

    // Advance participant cleanly through R1 and R2 via organiser unlock_round so R1/R2 handoffs exist
    const adminAuth = await page.request.post(`${api}/auth/organiser`, {
      data: creds.organiser_alt,
    })
    expect(adminAuth.ok()).toBe(true)
    const { access_token: adminToken } = (await adminAuth.json()) as { access_token: string }
    const adminHeaders = { Authorization: `Bearer ${adminToken}` }
    for (const [roundId, choice] of [
      ['r2', 'original'],
      ['r3', 'retain'],
    ] as const) {
      const currentOrgRes = await page.request.get(`${api}/organiser/state`, { headers: adminHeaders })
      const currentOrg = (await currentOrgRes.json()) as {
        revision: number
        teams: { team_id: string; revision: number }[]
      }
      const currentTeam = currentOrg.teams.find(t => t.team_id === participant.team_id)!
      const unlockRes = await page.request.post(`${api}/organiser/actions`, {
        headers: adminHeaders,
        data: {
          request_id: crypto.randomUUID(),
          expected_revision: currentOrg.revision,
          action: 'unlock_round',
          reason: `Advance QA recovery participant to ${roundId}`,
          confirmed: true,
          parameters: { round_id: roundId, choice },
          team_id: participant.team_id,
          expected_team_revision: currentTeam.revision,
        },
      })
      expect(unlockRes.ok()).toBe(true)
    }

    await loginParticipant(page, participant.code)
    await expect(page.getByRole('heading', { name: 'Deception Protocol' })).toBeVisible()
    await beginRound(page)

    // 1. Deep Dive 20s step timeout advances Q1 -> Q2 automatically, then Assistance recovers puzzle
    await startCurrentPuzzle(page)
    await expect(page.getByText('Question 1 of 4')).toBeVisible()
    await expect(page.getByText('Question 2 of 4')).toBeVisible({ timeout: 28_000 })
    await expect(page.getByRole('status')).toContainText('Time expired · 0 raw points')
    await requestAssistance(page)
    await expect(page.locator('.journal')).toContainText('Deep Dive Record')

    // 2. Image Forensics still starts & recovers via Assistance cleanly
    await startCurrentPuzzle(page)
    await expect(page.getByText('Unified archive report')).toBeVisible()
    await requestAssistance(page)
    await expect(page.locator('.journal')).toContainText('Breach Origin')

    await confirmDecision(page, 'content')
    await beginRound(page)

    // 3. Access Network via assistance -> Dijkstra 3 wrong settlements -> exhausted -> Assistance recovers -> Evidence Seal finishes
    await startCurrentPuzzle(page)
    await requestAssistance(page)

    await startCurrentPuzzle(page)
    const section = page.getByRole('region', { name: 'Dijkstra calculation' })
    await expect(section.locator('form fieldset legend')).toHaveText('Initialize distances')
    // Make 3 wrong initialize attempts (A distance left blank) -> exhausts Dijkstra (3/3 mistakes)
    for (let attempt = 1; attempt <= 3; attempt++) {
      await section.getByRole('button', { name: 'Initialize distances' }).click()
      await expect(section.getByText(`Mistakes ${attempt}/3`)).toBeVisible()
    }
    await requestAssistance(page)
    await expect(page.locator('.journal')).toContainText('Breach Route')

    // Evidence Seal finishes cleanly even after upstream recoveries
    await startCurrentPuzzle(page)
    await solveEvidenceSeal(page, 'B')
    await expect(page.getByRole('heading', { name: 'Investigation complete' })).toBeVisible()
    await expect(page.getByText('Accusation outcome confirmed')).toBeVisible()

    diagnostics.assertClean()
  })
})
