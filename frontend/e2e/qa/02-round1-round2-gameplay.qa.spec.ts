import { expect, test } from '@playwright/test'
import { attachDiagnostics, assertHealthyLayout } from './helpers/diagnostics'
import { loadQaCredentials, SET_FIXTURES } from './helpers/fixtures'
import {
  beginRound,
  buyHint,
  confirmDecision,
  continueToBriefing,
  expectHudScore,
  loginParticipant,
  requestAssistance,
  selectConnectionsTiles,
  solveConnections,
  solveMetadataTrail,
  solveTopologicalSort,
  solveWordle,
  startCurrentPuzzle,
  submitWordleGuess,
} from './helpers/participant'

test.describe('Round 1 and Round 2 gameplay, hints, score updates, and recovery', () => {
  test('Set A completes Round 1 & Round 2 with hints, score deltas, reload persistence, and divergent branch', async ({
    page,
  }) => {
    const creds = loadQaCredentials()
    const participant = creds.participants.r12_a!
    const diagnostics = attachDiagnostics(page)
    const fixture = SET_FIXTURES.A

    await page.setViewportSize({ width: 1440, height: 900 })
    await loginParticipant(page, participant.code)
    await continueToBriefing(page)

    // Round 1 Intro
    await expect(page.getByRole('heading', { name: 'Fractured Timeline' })).toBeVisible()
    await beginRound(page)
    await startCurrentPuzzle(page)

    // --- Round 1 / Wordle ---
    await expect(page.getByText('Starting clue')).toBeVisible()
    // Hint button should not be available before guess 3
    await expect(page.getByRole('button', { name: 'Hint', exact: true })).toHaveCount(0)

    // Make 3 wrong guesses (first via on-screen keyboard)
    for (let index = 0; index < 3; index++) {
      await submitWordleGuess(page, fixture.wordle.wrongGuesses[index]!, index === 0)
      await expect(page.locator('.r1-wordle .notice').first()).toContainText(`${index + 1} of 6 guesses used`)
    }
    await assertHealthyLayout(page, 'r1-wordle')

    // Hint unlocks after 3rd guess; test keyboard Escape & focus restoration first
    const hintButton = page.getByRole('button', { name: 'Hint', exact: true })
    await expect(hintButton).toBeVisible()
    await hintButton.click()
    await expect(page.getByRole('button', { name: 'Close', exact: true })).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(hintButton).toBeFocused()

    // Purchase paid hint 1
    await buyHint(page, fixture.wordle.hints[0])

    // Reload browser mid-Wordle and re-login -> guesses & revealed hint persist server-side
    await page.reload()
    await loginParticipant(page, participant.code)
    await expect(page.locator('.r1-wordle .notice').first()).toContainText('3 of 6 guesses used')
    await expect(page.getByText(fixture.wordle.hints[0])).toBeVisible()

    // Solve Wordle on 4th guess -> 12 base + 2 speed bonus - 1 hint = 13 pts
    await submitWordleGuess(page, fixture.wordle.answer)
    await expectHudScore(page, 13)

    // Evidence unlocked & asset downloadable
    const journal = page.locator('.journal')
    await expect(journal).toContainText('Access Codeword Recovered')
    await journal.locator('summary', { hasText: 'Access Codeword Recovered' }).click()
    const downloadPromise = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Download qa-briefing' }).click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe('qa-briefing.txt')

    // --- Round 1 / Topological Sort ---
    await startCurrentPuzzle(page)
    await assertHealthyLayout(page, 'r1-topological-sort')

    // Stage 1: Verify invalid edge removal works in Stage 2 and solve all 3 stages
    await solveTopologicalSort(page, 'A')
    await expectHudScore(page, 23) // 13 + (2 + 5 + 3)
    await expect(journal).toContainText('Timeline Key')
    await expect(journal).toContainText('Normalized Timeline')

    // --- Round 1 Butterfly Decision ---
    await expect(page.getByRole('heading', { name: 'Butterfly decision' })).toBeVisible()
    await confirmDecision(page, 'divergent')

    // --- Round 2 Intro ---
    await expect(page.getByRole('heading', { name: 'Corrupted Archive' })).toBeVisible()
    await beginRound(page)
    await expect(journal.getByRole('button', { name: 'Timeline' })).toBeVisible()
    await journal.getByRole('button', { name: 'Timeline' }).click()
    await expect(journal).toContainText('Preserve divergent timeline')
    await journal.getByRole('button', { name: 'Records' }).click()

    // --- Round 2 / Connections ---
    await startCurrentPuzzle(page)
    await assertHealthyLayout(page, 'r2-connections')

    const tiles = page.getByRole('group', { name: 'Archive tiles' })
    const tile = tiles.getByRole('button').first()
    await tile.click()
    await expect(tile).toHaveAttribute('aria-pressed', 'true')
    await expect(tile.getByText('✓')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Submit group (1/4)' })).toBeDisabled()
    await tile.press('Space')
    await expect(tile).toHaveAttribute('aria-pressed', 'false')
    await expect(page.getByRole('button', { name: 'Submit group (0/4)' })).toBeDisabled()
    await tile.press('Enter')
    await expect(tile).toHaveAttribute('aria-pressed', 'true')
    await tile.click()
    await expect(tile).toHaveAttribute('aria-pressed', 'false')

    // Make one-away mistake + solve 1st sector + buy 2 hints (immediate -1 score each)
    const groups = fixture.connections.groups
    await selectConnectionsTiles(page, [...groups[0]!.tiles.slice(0, 3), groups[1]!.tiles[0]!])
    await expect(page.locator('.r2-feedback')).toContainText('One away.')
    await expect(page.getByText('3 mistakes remaining')).toBeVisible()

    await selectConnectionsTiles(page, groups[0]!.tiles)
    await expect(page.getByText('1 / 4 sectors recovered')).toBeVisible()
    await expectHudScore(page, 26) // 23 + 3

    await buyHint(page, `Unsolved category: ${groups[1]!.title}`)
    await expectHudScore(page, 25)

    await buyHint(page, 'Tile in an unsolved category:')
    await expectHudScore(page, 24)

    // Reload mid-Connections -> solved sector, mistakes remaining, and hints persist
    await page.reload()
    await loginParticipant(page, participant.code)
    await expect(page.getByText('1 / 4 sectors recovered')).toBeVisible()
    await expect(page.getByText('3 mistakes remaining')).toBeVisible()
    await page.getByRole('button', { name: 'Hint', exact: true }).click()
    await expect(page.getByRole('dialog')).toContainText(`Unsolved category: ${groups[1]!.title}`)
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    // Finish remaining 3 sectors: +9 + 3 completion bonus (3 mistakes remaining) = 36 total
    for (const group of groups.slice(1)) {
      await selectConnectionsTiles(page, group.tiles)
    }
    await expectHudScore(page, 36)
    await expect(journal).toContainText('Archive Sectors')

    // --- Round 2 / Metadata Trail ---
    await startCurrentPuzzle(page)
    await assertHealthyLayout(page, 'r2-metadata-trail')
    await expect(page.getByText('Divergent archive mirror')).toBeVisible()
    await page.locator('summary', { hasText: 'Normalized Round 1 timeline' }).click()
    await page.locator('summary', { hasText: 'qa-file-6.txt' }).click()
    await expect(page.getByText(fixture.metadataTrail.currentHash)).toBeVisible()

    await solveMetadataTrail(page, 'A', 'divergent')
    await expectHudScore(page, 42) // 36 + 6
    await expect(journal).toContainText('File Provenance')
    await expect(journal).toContainText('Lab Access Hash')

    // --- Round 2 Butterfly Decision ---
    await confirmDecision(page, 'isolate')
    await expect(page.getByRole('heading', { name: 'Deception Protocol' })).toBeVisible()

    diagnostics.assertClean()
  })

  test('Set B exercises original branch presentation and Set C verifies emergency assistance recovery', async ({
    browser,
  }) => {
    const creds = loadQaCredentials()

    // Set B: Original branch flows into Metadata Trail data-presentation="original"
    const pageB = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const diagB = attachDiagnostics(pageB)
    try {
      await loginParticipant(pageB, creds.participants.r12_b!.code)
      await continueToBriefing(pageB)
      await beginRound(pageB)
      await startCurrentPuzzle(pageB)
      await solveWordle(pageB, 'B')
      await startCurrentPuzzle(pageB)
      await solveTopologicalSort(pageB, 'B')
      await confirmDecision(pageB, 'original')
      await beginRound(pageB)
      await startCurrentPuzzle(pageB)
      await solveConnections(pageB, 'B')
      await startCurrentPuzzle(pageB)
      await solveMetadataTrail(pageB, 'B', 'original')
      await expect(pageB.getByRole('heading', { name: 'Butterfly decision' })).toBeVisible()
      diagB.assertClean()
    } finally {
      await pageB.close()
    }

    // Set C: Exhausting Wordle & Connections recovers cleanly via Emergency Assistance (never a permanent gate)
    const pageC = await browser.newPage({ viewport: { width: 1440, height: 900 } })
    const diagC = attachDiagnostics(pageC)
    try {
      const fixtureC = SET_FIXTURES.C
      await loginParticipant(pageC, creds.participants.recovery!.code)
      await continueToBriefing(pageC)
      await beginRound(pageC)
      await startCurrentPuzzle(pageC)

      // Exhaust all 6 Wordle guesses
      for (const guess of fixtureC.wordle.wrongGuesses) {
        await submitWordleGuess(pageC, guess)
      }
      await expect(pageC.getByRole('status')).toContainText('Use emergency assistance to continue.')
      await requestAssistance(pageC)
      await expect(pageC.locator('.journal')).toContainText('Access Codeword Recovered')

      // Topological Sort completes normally after Wordle assistance
      await startCurrentPuzzle(pageC)
      await solveTopologicalSort(pageC, 'C')
      await confirmDecision(pageC, 'original')

      // Round 2 Connections: exhaust 4 mistakes -> recover via assistance -> Metadata Trail remains solvable
      await beginRound(pageC)
      await startCurrentPuzzle(pageC)
      const groups = fixtureC.connections.groups
      for (let mistake = 0; mistake < 4; mistake++) {
        await selectConnectionsTiles(pageC, [...groups[0]!.tiles.slice(0, 3), groups[1]!.tiles[mistake]!])
      }
      await expect(pageC.locator('.r2-feedback')).toContainText('No mistakes remain.')
      await requestAssistance(pageC)
      await expect(pageC.locator('.journal')).toContainText('Archive Sectors')

      await startCurrentPuzzle(pageC)
      await solveMetadataTrail(pageC, 'C', 'original')
      await expect(pageC.getByRole('heading', { name: 'Butterfly decision' })).toBeVisible()
      diagC.assertClean()
    } finally {
      await pageC.close()
    }
  })
})
