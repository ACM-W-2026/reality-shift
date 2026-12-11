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

  await expect(page.getByText('1 · Normalize timestamps')).toBeVisible()
  for (const [recordId, utc] of Object.entries(fixture.timestampsUtc)) {
    await page.getByLabel(`UTC timestamp for ${recordId}`).fill(utc)
  }
  await reorderSequence(page, 'Chronological order', fixture.chronologicalOrder)
  await page.getByLabel('Latest timestamp belongs to').selectOption(fixture.latestRecord)
  await page.getByRole('button', { name: 'Submit stage' }).click()

  await expect(page.getByText('2 · Reconstruct dependencies')).toBeVisible()
  for (const edge of fixture.edges) {
    await page.getByLabel('From prerequisite').selectOption(edge.from)
    await page.getByLabel('To dependent').selectOption(edge.to)
    await page.getByRole('button', { name: 'Add edge' }).click()
  }
  await expect(page.getByText('6 of 6 edges')).toBeVisible()
  await reorderSequence(page, 'Dependency order', fixture.dependencyOrder)
  await page.getByRole('button', { name: 'Submit stage' }).click()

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

export async function solveDeepDive(
  page: Page,
  setId: SetId,
  options: {
    tier?: keyof (typeof SET_FIXTURES)['A']['deepDive']['answers']
    unlistedAnswers?: Record<number, string>
    skipQuestions?: number[]
  } = {},
): Promise<void> {
  const fixture = SET_FIXTURES[setId].deepDive
  const tierKey = options.tier ?? 'tier15'
  for (let index = 1; index <= 4; index++) {
    await expect(page.getByText(new RegExp(`^Question ${index} of 4`))).toBeVisible()
    if (options.skipQuestions?.includes(index)) {
      await page.getByRole('button', { name: 'Skip question' }).click()
    } else {
      const answer = options.unlistedAnswers?.[index] ?? fixture.answers[tierKey][index - 1]!
      await page.getByLabel('Your answer').fill(answer)
      await page.getByRole('button', { name: 'Submit answer' }).click()
    }
  }
  await expect(page.getByLabel('Your answer')).toBeHidden()
}

async function waitForForensicImageReady(page: Page): Promise<void> {
  const img = page.locator('.forensic-viewport img')
  await expect(img).toBeVisible()
  await expect.poll(() => img.evaluate(el => (el as HTMLImageElement).complete && (el as HTMLImageElement).naturalWidth > 0)).toBe(true)
}

export async function solveImageForensics(
  page: Page,
  setId: SetId,
  options: {
    expectedPresentation?: 'quarantine' | 'unified'
    verifyAnalysisViews?: boolean
  } = {},
): Promise<void> {
  const fixture = SET_FIXTURES[setId]
  const lab = page.getByRole('region', { name: 'Image forensics laboratory' })
  await expect(lab).toBeVisible()
  if (options.expectedPresentation) {
    await expect(lab).toContainText(
      options.expectedPresentation === 'quarantine' ? 'Quarantine report' : 'Unified archive report',
    )
  }

  // Stage 1: calibration
  await waitForForensicImageReady(page)
  if (options.verifyAnalysisViews) {
    const viewGroup = page.locator('[aria-label="Analysis view"]')
    for (const viewLabel of ['ELA', 'Noise residual', 'FFT', 'Original']) {
      await viewGroup.getByRole('button', { name: viewLabel, exact: true }).click()
      await waitForForensicImageReady(page)
    }
  }
  for (const sample of fixture.imageForensics.calibrationSamples) {
    await page.locator('[aria-label="Select image"]').getByRole('button', { name: sample.label }).click()
    await waitForForensicImageReady(page)
    await page.getByLabel(sample.label).selectOption(sample.classification)
  }
  await page.getByRole('combobox', { name: 'ELA', exact: true }).selectOption('false_positives')
  await page.getByRole('combobox', { name: 'Noise residual', exact: true }).selectOption('local_corroboration')
  await page.getByRole('combobox', { name: 'FFT', exact: true }).selectOption('supporting_context')
  await page.getByLabel('Archive hash fragment').fill(fixture.metadataTrail.currentHash)
  await page.getByRole('button', { name: 'File findings' }).click()

  // Stage 2: compare-localize
  await expect(page.getByText('Supporting readings for the selected image')).toBeVisible()
  await page.locator('[aria-label="Select image"]').getByRole('button', { name: fixture.imageForensics.manipulatedImageLabel }).click()
  await waitForForensicImageReady(page)
  if (options.verifyAnalysisViews) {
    const viewGroup = page.locator('[aria-label="Analysis view"]')
    for (const viewLabel of ['ELA', 'Noise residual', 'FFT', 'Original']) {
      await viewGroup.getByRole('button', { name: viewLabel, exact: true }).click()
      await waitForForensicImageReady(page)
    }
  }

  await page.getByRole('button', { name: 'Mark region' }).click()
  const viewport = page.locator('.forensic-viewport')
  const imageSurface = page.locator('.forensic-image')
  const [x1, y1, x2, y2] = fixture.imageForensics.localizationRect
  const midY = (y1 + y2) / 2
  // Ensure the target normalized Y region is scrolled into the visible .forensic-viewport area
  await viewport.evaluate((vp, fractionY) => {
    const imgEl = vp.querySelector('.forensic-image') as HTMLElement | null
    if (!imgEl) return
    const targetTop = imgEl.offsetHeight * fractionY - vp.clientHeight / 2
    vp.scrollTop = Math.max(0, targetTop)
  }, midY)
  await imageSurface.scrollIntoViewIfNeeded()
  const box = await imageSurface.boundingBox()
  if (!box) throw new Error('Missing .forensic-image bounding box')
  const startX = box.x + box.width * (x1 - 0.01)
  const startY = box.y + box.height * (y1 - 0.01)
  const endX = box.x + box.width * (x2 + 0.01)
  const endY = box.y + box.height * (y2 + 0.01)
  await page.mouse.move(startX, startY)
  await page.mouse.down()
  await page.mouse.move(endX, endY, { steps: 6 })
  await page.mouse.up()
  await expect(page.locator('.forensic-mark')).toHaveCount(1)

  const readingSet = page.getByRole('group', { name: 'Supporting readings for the selected image' })
  await readingSet.getByLabel('ELA').check()
  await readingSet.getByLabel('Noise residual').check()
  await readingSet.getByLabel('FFT').check()
  await page.getByRole('button', { name: 'File findings' }).click()

  // Stage 3: provenance-classification
  await expect(page.getByLabel('Archive file')).toBeVisible()
  for (const item of fixture.imageForensics.classifications) {
    await page.getByLabel(`Image ${item.imageId}`).selectOption(item.value)
  }
  await page.getByLabel('Archive file').fill(fixture.metadataTrail.suspectFile)
  await page.getByLabel('Modifying account').fill(fixture.metadataTrail.accountId)
  await page.getByLabel('Current game hash fragment').fill(fixture.metadataTrail.currentHash)
  await page.getByLabel('Modification timestamp (UTC)').fill(fixture.metadataTrail.modifiedUtcIso)
  await page.getByRole('button', { name: 'File findings' }).click()

  // Stage 4: restore-panel
  const restoreBtn = page.getByRole('button', { name: 'Restore breach-origin marker' })
  await expect(restoreBtn).toBeVisible()
  await restoreBtn.click()
  await expect(lab).toBeHidden()
}

export async function solveAccessNetwork(page: Page, setId: SetId): Promise<void> {
  const fixture = SET_FIXTURES[setId].accessNetwork
  const section = page.getByRole('region', { name: 'Access network' })
  await expect(section).toBeVisible()

  for (const edge of fixture.genuine) {
    await section.getByRole('group', { name: `Connection ${edge.from} to ${edge.to}` }).getByRole('button', { name: 'Genuine' }).click()
  }
  for (const edge of fixture.rejected) {
    await section.getByRole('group', { name: `Connection ${edge.from} to ${edge.to}` }).getByRole('button', { name: 'Reject' }).click()
  }
  await section.getByLabel('Breach origin').selectOption(fixture.source)
  await section.getByRole('button', { name: 'File network' }).click()
  await expect(section).toBeHidden()
}

async function fillDijkstraTable(
  page: Page,
  distances: Record<string, number | null>,
  predecessors: Record<string, string | null>,
): Promise<void> {
  for (const node of ['A', 'B', 'C', 'D', 'E', 'F']) {
    const dist = distances[node]
    await page.getByLabel(`${node} distance, blank for infinity`).fill(dist === null || dist === undefined ? '' : String(dist))
    await page.getByLabel(`${node} predecessor`).selectOption(predecessors[node] ?? '')
  }
}

export async function solveDijkstra(page: Page, setId: SetId): Promise<void> {
  const fixture = SET_FIXTURES[setId].dijkstra
  const section = page.getByRole('region', { name: 'Dijkstra calculation' })
  await expect(section).toBeVisible()
  const stage = section.locator('form fieldset[data-step]')
  const submit = section.locator('form > button[type=submit], form > button:not([type])')

  // Step 1: initialize
  await expect(stage).toHaveAttribute('data-step', 'initialize')
  await fillDijkstraTable(
    page,
    { A: 0, B: null, C: null, D: null, E: null, F: null },
    { A: null, B: null, C: null, D: null, E: null, F: null },
  )
  await submit.click()
  await expect(stage).not.toHaveAttribute('data-step', 'initialize')

  // Steps 2+: settlements and relaxation checkpoints
  let settleIdx = 0
  while (true) {
    const stepName = await stage.getAttribute('data-step') ?? ''
    if (stepName === 'final-route') break
    if (stepName.startsWith('settle-')) {
      const targetNode = fixture.settlementOrder[settleIdx]!
      await section.getByLabel('Next node').selectOption(targetNode)
      settleIdx += 1
      await submit.click()
      await expect(stage).not.toHaveAttribute('data-step', stepName)
    } else if (stepName.startsWith('relaxation-')) {
      const expected = fixture.relaxationSteps[stepName]
      if (!expected) throw new Error(`Missing Dijkstra relaxation fixture for ${stepName}`)
      await fillDijkstraTable(page, expected.distances, expected.predecessors)
      await submit.click()
      await expect(stage).not.toHaveAttribute('data-step', stepName)
    } else {
      throw new Error(`Unexpected Dijkstra step: ${stepName}`)
    }
  }

  // Final route step
  for (const node of ['A', 'B', 'C', 'D', 'E', 'F']) {
    await page.getByLabel(`${node} predecessor`).selectOption(fixture.finalPredecessors[node] ?? '')
  }
  await section.getByLabel('Route (nodes separated by spaces)').fill(fixture.route.join(' '))
  await section.getByLabel('Total cost').fill(String(fixture.cost))
  await submit.click()
  await expect(section).toBeHidden()
}

export async function solveEvidenceSeal(page: Page, setId: SetId): Promise<void> {
  const fixture = SET_FIXTURES[setId]
  const board = page.getByRole('region', { name: 'Evidence board' })
  await expect(board).toBeVisible()

  // Step 1: evidence-selection
  await expect(board.locator('legend')).toHaveText('Select five evidence records')
  for (const title of fixture.evidenceSeal.validCardTitles) {
    const card = board.locator('article', { has: page.locator('summary', { hasText: title }) })
    await card.getByRole('checkbox', { name: `Select ${title}` }).check()
  }
  await board.getByRole('button', { name: 'Record finding' }).click()

  // Step 2: accusation
  await expect(board.locator('legend')).toHaveText('Who controlled the account at the time of the modification?')
  await board.getByLabel('Responsible individual').fill(fixture.evidenceSeal.culprit)
  await board.getByRole('button', { name: 'Record finding' }).click()

  // Step 3: original-codeword
  await expect(board.locator('legend')).toHaveText('Seal the investigation')
  await board.getByLabel('Original Round 1 codeword').fill(fixture.wordle.answer)
  await board.getByRole('button', { name: 'Record finding' }).click()
  await expect(board).toBeHidden()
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

export const PUZZLE_SOLVERS: Record<PuzzleId, PuzzleSolver> = {
  wordle: (page, setId) => solveWordle(page, setId),
  'topological-sort': (page, setId) => solveTopologicalSort(page, setId),
  connections: (page, setId) => solveConnections(page, setId),
  'metadata-trail': (page, setId) => solveMetadataTrail(page, setId),
  'deep-dive': (page, setId) => solveDeepDive(page, setId),
  'image-forensics': (page, setId) => solveImageForensics(page, setId),
  'access-network': (page, setId) => solveAccessNetwork(page, setId),
  dijkstra: (page, setId) => solveDijkstra(page, setId),
  'evidence-seal': (page, setId) => solveEvidenceSeal(page, setId),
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
