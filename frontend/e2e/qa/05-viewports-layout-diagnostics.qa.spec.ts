import { expect, test } from '@playwright/test'
import { attachDiagnostics, assertHealthyLayout, VIEWPORTS } from './helpers/diagnostics'
import { loadQaCredentials } from './helpers/fixtures'
import { loginLeaderboardStaff } from './helpers/leaderboard'
import { loginOrganiser } from './helpers/organiser'
import {
  beginRound,
  confirmDecision,
  continueToBriefing,
  loginParticipant,
  solveConnections,
  solveMetadataTrail,
  solveTopologicalSort,
  solveWordle,
  startCurrentPuzzle,
} from './helpers/participant'

test.describe('Responsive viewports, overflow, layout health, and console diagnostics', () => {
  test('participant gameplay & shells pass layout and console checks on mobile (390x844) and tablet (768x1024)', async ({
    browser,
  }) => {
    const creds = loadQaCredentials()
    const participant = creds.participants.viewports!

    // Mobile context with touch enabled and reduced motion
    const mobileContext = await browser.newContext({
      viewport: VIEWPORTS.mobile,
      isMobile: true,
      hasTouch: true,
      deviceScaleFactor: 2,
      reducedMotion: 'reduce',
    })
    const mobilePage = await mobileContext.newPage()
    const mobileDiag = attachDiagnostics(mobilePage)

    try {
      await mobilePage.goto('/')
      await assertHealthyLayout(mobilePage, 'mobile-entry')

      await loginParticipant(mobilePage, participant.code)
      await expect(mobilePage.getByRole('heading', { name: 'Investigator lobby' })).toBeVisible()
      await assertHealthyLayout(mobilePage, 'mobile-lobby')

      await continueToBriefing(mobilePage)
      await expect(mobilePage.getByRole('heading', { name: 'Fractured Timeline' })).toBeVisible()
      await assertHealthyLayout(mobilePage, 'mobile-r1-intro')

      await beginRound(mobilePage)
      await startCurrentPuzzle(mobilePage)
      await assertHealthyLayout(mobilePage, 'mobile-wordle')
      await solveWordle(mobilePage, 'A')

      await startCurrentPuzzle(mobilePage)
      await assertHealthyLayout(mobilePage, 'mobile-topological-sort')
      await solveTopologicalSort(mobilePage, 'A')

      await assertHealthyLayout(mobilePage, 'mobile-r1-decision')
      await confirmDecision(mobilePage, 'original', true)

      await expect(mobilePage.getByRole('heading', { name: 'Corrupted Archive' })).toBeVisible()
      await assertHealthyLayout(mobilePage, 'mobile-r2-intro')
      await beginRound(mobilePage)

      await startCurrentPuzzle(mobilePage)
      await assertHealthyLayout(mobilePage, 'mobile-connections')

      // Check tablet viewport mid-Connections and through Metadata Trail
      await mobilePage.setViewportSize(VIEWPORTS.tablet)
      await assertHealthyLayout(mobilePage, 'tablet-connections')
      await solveConnections(mobilePage, 'A')

      await startCurrentPuzzle(mobilePage)
      await assertHealthyLayout(mobilePage, 'tablet-metadata-trail')

      await mobilePage.setViewportSize(VIEWPORTS.mobile)
      await assertHealthyLayout(mobilePage, 'mobile-metadata-trail')
      await solveMetadataTrail(mobilePage, 'A', 'original')

      await assertHealthyLayout(mobilePage, 'mobile-r2-decision')
      mobileDiag.assertClean()
    } finally {
      await mobileContext.close()
    }
  })

  test('organiser console and leaderboard pass layout & overflow checks across desktop, tablet, and mobile', async ({
    page,
    browser,
  }) => {
    const creds = loadQaCredentials()
    const adminDiag = attachDiagnostics(page)
    await page.setViewportSize(VIEWPORTS.desktop)
    await loginOrganiser(page, creds.organiser)

    for (const [name, size] of Object.entries(VIEWPORTS)) {
      await page.setViewportSize(size)
      await expect(page.getByRole('heading', { name: 'Organiser console' })).toBeVisible()
      await assertHealthyLayout(page, `admin-${name}`)
    }

    await page.setViewportSize(VIEWPORTS.desktop)
    await page.getByRole('button', { name: 'Standings', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Competition standings' })).toBeVisible()
    await assertHealthyLayout(page, 'admin-standings-desktop')

    await page.getByRole('button', { name: 'Event policy', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Event policy' })).toBeVisible()
    await assertHealthyLayout(page, 'admin-policy-desktop')

    const boardPage = await browser.newPage({ viewport: VIEWPORTS.desktop })
    const boardDiag = attachDiagnostics(boardPage)
    try {
      await loginLeaderboardStaff(boardPage, creds.projector)
      for (const [name, size] of Object.entries(VIEWPORTS)) {
        await boardPage.setViewportSize(size)
        await expect(boardPage.getByRole('heading', { name: 'Leaderboard' })).toBeVisible()
        await assertHealthyLayout(boardPage, `leaderboard-${name}`)
      }
      boardDiag.assertClean()
    } finally {
      await boardPage.close()
    }

    adminDiag.assertClean()
  })
})
