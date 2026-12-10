import { expect, type Page } from '@playwright/test'
import { CHOICE_LABELS, ROUND_PUZZLES, SET_FIXTURES, type Choice, type PuzzleId, type RoundId, type SetId } from './fixtures'

export async function loginParticipant(page: Page, code: string): Promise<void> {
  await page.goto('/')
  await page.getByLabel('Investigator access code').fill(code)
  await page.getByRole('button', { name: 'Enter the timeline' }).click()
  await expect(page.getByLabel('Investigator access code')).toBeHidden()
}

export async function loginParticipantExpectFailure(page: Page, code: string, expectedText: string | RegExp): Promise<void> {
  await page.goto('/')
  await page.getByLabel('Investigator access code').fill(code)
  await page.getByRole('button', { name: 'Enter the timeline' }).click()
  await expect(page.getByRole('alert')).toContainText(expectedText)
  await expect(page.getByLabel('Investigator access code')).toBeVisible()
}

export async function continueToBriefing(page: Page): Promise<void> {
  const briefing = page.getByRole('button', { name: 'Continue to mission briefing' })
  await expect(briefing).toBeEnabled()
  await briefing.click()
}

export async function beginRound(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Begin investigation' }).click()
}

export async function startCurrentPuzzle(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Start puzzle' }).click()
}

export async function readHudScore(page: Page): Promise<number> {
  const readout = page.locator('.score-readout')
  await expect(readout).toBeVisible()
  const label = (await readout.getAttribute('aria-label')) ?? (await readout.innerText())
  const match = label.match(/(\d+)/)
  if (!match) throw new Error(`Could not parse HUD score from: ${label}`)
  return Number(match[1])
}

export async function expectHudScore(page: Page, expectedScore: number): Promise<void> {
  const readout = page.locator('.score-readout')
  await expect(readout).toBeVisible()
  await expect(readout).toHaveAttribute('aria-label', `${expectedScore} points`)
}

export async function buyHint(page: Page, expectedText?: string | RegExp): Promise<string> {
  await page.getByRole('button', { name: 'Hint', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  const requestBtn = dialog.getByRole('button', { name: 'Request hint' })
  await expect(requestBtn).toBeEnabled()
  await requestBtn.click()
  const status = dialog.getByRole('status')
  if (expectedText) {
    await expect(dialog).toContainText(expectedText)
  } else {
    await expect(status).toBeVisible()
  }
  const revealed = (await dialog.locator('p').allInnerTexts()).join('\n')
  await dialog.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(dialog).toBeHidden()
  return revealed
}

export async function requestAssistance(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Assistance', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Request assistance' }).click()
  await expect(dialog.getByRole('status')).toBeVisible()
  await dialog.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(dialog).toBeHidden()
}

export async function confirmDecision(page: Page, choice: Choice, useTap = false): Promise<void> {
  const label = CHOICE_LABELS[choice]
  const choiceBtn = page.getByRole('button', { name: label })
  const confirmBtn = page.getByRole('button', { name: 'Confirm decision' })
  if (useTap) {
    await choiceBtn.tap()
    await confirmBtn.tap()
  } else {
    await choiceBtn.click()
    await confirmBtn.click()
  }
}

export async function reorderSequence(page: Page, legendTitle: string, targetOrder: string[]): Promise<void> {
  const fieldset = page.getByRole('group', { name: legendTitle, exact: true })
  await expect(fieldset).toBeVisible()
  const readCurrent = () => fieldset.locator('.sequence-record strong').allInnerTexts()

  for (let targetIndex = 0; targetIndex < targetOrder.length; targetIndex++) {
    const id = targetOrder[targetIndex]!
    let current = await readCurrent()
    let currentIndex = current.indexOf(id)
    if (currentIndex === -1) throw new Error(`Record ${id} missing from ${legendTitle}`)
    while (currentIndex > targetIndex) {
      await fieldset.getByRole('button', { name: `Move ${id} up` }).click()
      currentIndex -= 1
    }
    current = await readCurrent()
    expect(current[targetIndex]).toBe(id)
  }
  expect(await readCurrent()).toEqual(targetOrder)
}

export async function submitWordleGuess(page: Page, word: string, viaVirtualKeyboard = false): Promise<void> {
  if (viaVirtualKeyboard) {
    const keyboard = page.getByRole('group', { name: 'On-screen keyboard' })
    for (const letter of word) {
      await keyboard.getByRole('button', { name: new RegExp(`^${letter}(?:,|$)`) }).click()
    }
    await keyboard.getByRole('button', { name: 'Enter', exact: true }).click()
  } else {
    await page.getByLabel('Five-letter guess').fill(word)
    await page.getByRole('button', { name: 'Enter', exact: true }).click()
  }
}

export async function solveWordle(
  page: Page,
  setId: SetId,
  options: { wrongGuesses?: number; buyFirstHint?: boolean } = {},
): Promise<void> {
  const fixture = SET_FIXTURES[setId].wordle
  await expect(page.getByLabel('Five-letter guess')).toBeVisible()
  const wrongCount = options.wrongGuesses ?? 0
  for (let index = 0; index < wrongCount; index++) {
    const guess = fixture.wrongGuesses[index]!
    await submitWordleGuess(page, guess, index === 0)
    await expect(page.locator('.r1-wordle .notice').first()).toContainText(`${index + 1} of 6 guesses used`)
  }
  if (options.buyFirstHint) {
    await buyHint(page, fixture.hints[0])
  }
  await submitWordleGuess(page, fixture.answer)
  await expect(page.getByLabel('Five-letter guess')).toBeHidden()
}

export async function solveTopologicalSort(page: Page, setId: SetId): Promise<void> {
  const fixture = SET_FIXTURES[setId].topologicalSort

  // Stage 1: Normalize timestamps & chronological order
  await expect(page.getByText('1 · Normalize timestamps')).toBeVisible()
  for (const [recordId, utc] of Object.entries(fixture.timestampsUtc)) {
    await page.getByLabel(`UTC timestamp for ${recordId}`).fill(utc)
  }
  await reorderSequence(page, 'Chronological order', fixture.chronologicalOrder)
  await page.getByLabel('Latest timestamp belongs to').selectOption(fixture.latestRecord)
  await page.getByRole('button', { name: 'Submit stage' }).click()

  // Stage 2: Reconstruct directed dependencies & topological order
  await expect(page.getByText('2 · Reconstruct dependencies')).toBeVisible()
  for (const edge of fixture.edges) {
    await page.getByLabel('From prerequisite').selectOption(edge.from)
    await page.getByLabel('To dependent').selectOption(edge.to)
    await page.getByRole('button', { name: 'Add edge' }).click()
  }
  await expect(page.getByText('6 of 6 edges')).toBeVisible()
  await reorderSequence(page, 'Dependency order', fixture.dependencyOrder)
  await page.getByRole('button', { name: 'Submit stage' }).click()

  // Stage 3: Identify graph properties
  await expect(page.getByText('3 · Identify graph properties')).toBeVisible()
  await page.getByLabel('Source (no incoming edges)').selectOption(fixture.properties.source)
  await page.getByLabel('Sink (no outgoing edges)').selectOption(fixture.properties.sink)
  await page.getByLabel('Record with two incoming edges').selectOption(fixture.properties.in_degree_2_record)
  await page.getByRole('button', { name: 'Submit stage' }).click()
  await expect(page.getByText('3 · Identify graph properties')).toBeHidden()
}

export async function selectConnectionsTiles(page: Page, tiles: string[]): Promise<void> {
  const grid = page.getByRole('group', { name: 'Archive tiles' })
  for (const tile of tiles) {
    await grid.getByRole('button', { name: tile, exact: true }).click()
  }
  await page.getByRole('button', { name: /Submit group \(4\/4\)/ }).click()
}

export async function solveConnections(
  page: Page,
  setId: SetId,
  options: { makeOneAwayMistake?: boolean; buyHints?: boolean } = {},
): Promise<void> {
  const { groups } = SET_FIXTURES[setId].connections
  await expect(page.getByRole('group', { name: 'Archive tiles' })).toBeVisible()

  if (options.makeOneAwayMistake) {
    const oneAway = [...groups[0]!.tiles.slice(0, 3), groups[1]!.tiles[0]!]
    await selectConnectionsTiles(page, oneAway)
    await expect(page.locator('.r2-feedback')).toContainText('One away.')
    await expect(page.getByText('3 mistakes remaining')).toBeVisible()
  }

  // Solve first group before optional hint purchase so score is visibly positive before deduction
  await selectConnectionsTiles(page, groups[0]!.tiles)
  await expect(page.getByText('1 / 4 sectors recovered')).toBeVisible()

  if (options.buyHints) {
    await buyHint(page, `Unsolved category: ${groups[1]!.title}`)
    await buyHint(page, 'Tile in an unsolved category:')
  }

  for (const [index, group] of groups.slice(1).entries()) {
    await selectConnectionsTiles(page, group.tiles)
    if (index < 2) {
      await expect(page.getByText(`${index + 2} / 4 sectors recovered`)).toBeVisible()
    }
  }
  await expect(page.getByRole('group', { name: 'Archive tiles' })).toBeHidden()
}

export async function solveMetadataTrail(
  page: Page,
  setId: SetId,
  expectedPresentation?: 'original' | 'divergent',
): Promise<void> {
  const fixture = SET_FIXTURES[setId].metadataTrail
  const archive = page.getByRole('region', { name: 'Classified archive' })
  await expect(archive).toBeVisible()
  if (expectedPresentation) {
    await expect(archive).toHaveAttribute('data-presentation', expectedPresentation)
  }
  await page.getByLabel('Archive lock (UTC)').fill(fixture.lockTimeUtc)
  await page.getByLabel('Content-changing file').selectOption(fixture.suspectFile)
  await page.getByLabel('Unchanged backup touch').selectOption(fixture.backupFile)
  await page.getByLabel('Modifying account').selectOption(fixture.accountId)
  await page.getByRole('button', { name: 'File findings' }).click()
  await expect(archive).toBeHidden()
}

export async function solveSyntheticPlaceholder(page: Page): Promise<void> {
  const operandsText = await page.getByTestId('operands').innerText()
  const sum = operandsText
    .split('+')
    .map(part => Number(part.trim()))
    .reduce((acc, value) => acc + value, 0)
  await page.getByLabel('Answer', { exact: true }).fill(String(sum))
  const responsePromise = page.waitForResponse(
    response => response.url().includes('/submissions') && response.ok(),
  )
  await page.getByRole('button', { name: 'Submit answer' }).click()
  await responsePromise
}

export type PuzzleSolver = (page: Page, setId: SetId) => Promise<void>

/**
 * Extensible puzzle solver registry.
 * Round 3 (`deep-dive`, `image-forensics`) and Round 4 (`access-network`, `dijkstra`, `evidence-seal`)
 * currently route to the synthetic placeholder solver and can be swapped to real UI solvers once integrated.
 */
export const PUZZLE_SOLVERS: Record<PuzzleId, PuzzleSolver> = {
  wordle: (page, setId) => solveWordle(page, setId),
  'topological-sort': (page, setId) => solveTopologicalSort(page, setId),
  connections: (page, setId) => solveConnections(page, setId),
  'metadata-trail': (page, setId) => solveMetadataTrail(page, setId),
  'deep-dive': page => solveSyntheticPlaceholder(page),
  'image-forensics': page => solveSyntheticPlaceholder(page),
  'access-network': page => solveSyntheticPlaceholder(page),
  dijkstra: page => solveSyntheticPlaceholder(page),
  'evidence-seal': page => solveSyntheticPlaceholder(page),
}

export async function playRound(
  page: Page,
  roundId: RoundId,
  setId: SetId,
  options: { choice?: Choice; overrides?: Partial<Record<PuzzleId, PuzzleSolver>> } = {},
): Promise<void> {
  await beginRound(page)
  for (const puzzleId of ROUND_PUZZLES[roundId]) {
    await startCurrentPuzzle(page)
    const solver = options.overrides?.[puzzleId] ?? PUZZLE_SOLVERS[puzzleId]
    await solver(page, setId)
  }
  if (options.choice) {
    await confirmDecision(page, options.choice)
  }
}
