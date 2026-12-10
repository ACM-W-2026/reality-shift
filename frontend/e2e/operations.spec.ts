import { mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from '@playwright/test'
import type { components } from '../src/types/api.generated'

const credentials = process.env.REHEARSAL_ORGANISER_FILE
const artifacts = process.env.OPERATIONS_SCREENSHOTS
const api = (process.env.VITE_API_ORIGIN ?? 'http://127.0.0.1:8000') + '/api/v1'
type Credential = components['schemas']['Credential']
type State = components['schemas']['TeamState']

test('organiser manages a rehearsal roster and projects the authoritative standings', async ({ page, browser }) => {
  test.skip(!credentials, 'Provision an organiser in a fresh synthetic event and set REHEARSAL_ORGANISER_FILE')
  test.setTimeout(60_000)
  const account = JSON.parse(readFileSync(credentials!, 'utf8'))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.route('**/api/v1/stream/admin', route => route.abort(), { times: 1 })
  await page.goto('/admin')
  await expect(page.getByRole('heading', { name: 'Organiser sign-in' })).toBeVisible()
  await page.getByLabel('Username').fill(account.username)
  await page.getByLabel('Password').fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Organiser console' })).toBeVisible()
  await expect(page.getByText('Live', { exact: true })).toBeVisible()

  const teams = ['Meridian Archive', 'Signal Division', 'Prism Unit', 'Parallax Bureau', 'Northstar Relay', 'Vector Assembly', 'Cipher Collective', 'Veridian Watch', 'Helix Syndicate', 'Lucent Council']
  await page.getByRole('button', { name: '+ Create participants' }).click()
  const creation = page.getByRole('dialog')
  await creation.getByLabel('Participant names').fill(teams.map((name, i) => name + (i === 0 ? ' | A' : '')).join('\n'))
  await creation.getByLabel('Audit reason').fill('Allocate synthetic rehearsal roster')
  await creation.getByLabel('I confirm this action.').check()
  const saved = page.waitForResponse(response => response.url().endsWith('/organiser/actions') && response.ok())
  await creation.getByRole('button', { name: 'Create participants', exact: true }).click()
  const delivered: Credential[] = (await (await saved).json()).credentials
  expect(new Set(delivered.map(credential => credential.set_id))).toEqual(new Set(['A', 'B', 'C']))
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download credentials CSV' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('reality-shift-participant-credentials.csv')
  const csv = readFileSync((await file.path())!, 'utf8')
  expect(csv).toContain('participant_id,display_name,set_id,code')
  expect(csv.includes(delivered[0].code)).toBeTruthy()
  await page.getByRole('button', { name: 'Dismiss codes' }).click()
  await expect(page.getByRole('heading', { name: 'One-time participant credentials' })).toHaveCount(0)
  await page.getByRole('searchbox', { name: 'Search participants' }).fill('meridian')
  await expect(page.getByRole('rowheader', { name: /Meridian Archive/ }).first()).toBeVisible()
  await expect(page.getByRole('rowheader', { name: /Prism Unit/ })).toHaveCount(0)
  await page.getByRole('searchbox', { name: 'Search participants' }).clear()

  const investigator = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  try {
    await investigator.goto('/')
    await investigator.getByLabel('Investigator access code').fill(delivered[0].code)
    const session = investigator.waitForResponse(response => response.url().endsWith('/auth/team') && response.ok())
    await investigator.getByRole('button', { name: 'Enter the timeline' }).click()
    const { access_token } = await (await session).json()
    const headers = { Authorization: 'Bearer ' + access_token }
    const initial: State = await (await investigator.request.get(api + '/state', { headers })).json()
    const briefing = investigator.getByRole('button', { name: 'Continue to mission briefing' })
    await expect(investigator.getByRole('heading', { name: 'Investigator lobby' })).toBeVisible()
    await expect(briefing).toBeDisabled()
    const blocked = await investigator.request.post(api + '/puzzles/wordle/start', {
      headers, data: { request_id: crypto.randomUUID(), expected_revision: initial.revision },
    })
    expect(blocked.status()).toBe(409)
    expect((await blocked.json()).error.code).toBe('event_closed')
    await expect(page.getByText('Ready in lobby').locator('..')).toContainText('1')
    if (artifacts) {
      mkdirSync(artifacts, { recursive: true })
      await investigator.screenshot({ path: resolve(artifacts, 'investigator-lobby-closed.png') })
    }

    await page.getByRole('button', { name: 'Open investigation', exact: true }).click()
    const opening = page.getByRole('dialog')
    await opening.getByLabel('Audit reason').fill('Open synthetic rehearsal')
    await opening.getByLabel('I confirm this action.').check()
    await opening.getByRole('button', { name: 'Open investigation', exact: true }).click()
    await expect(briefing).toBeEnabled()
    const ready: State = await (await investigator.request.get(api + '/state', { headers })).json()
    expect(ready.round_timer?.status).toBe('idle')
    if (artifacts) await investigator.screenshot({ path: resolve(artifacts, 'investigator-lobby-open.png') })
  } finally {
    await investigator.close()
  }

  async function startTeam(credential: Credential, index: number) {
    const signedIn = await page.request.post(api + '/auth/team', { data: { code: credential.code } })
    expect(signedIn.status()).toBe(200)
    const token = (await signedIn.json()).access_token
    const headers = { Authorization: 'Bearer ' + token }
    const initial: State = await (await page.request.get(api + '/state', { headers })).json()
    const started = await page.request.post(api + '/puzzles/wordle/start', {
      headers, data: { request_id: crypto.randomUUID(), expected_revision: initial.revision },
    })
    expect(started.status()).toBe(200)
    const state: State = await started.json()
    const operands = state.question!.payload.operands as number[]
    if (index > 1) {
      const submitted = await page.request.post(api + '/puzzles/wordle/submissions', {
        headers, data: { request_id: crypto.randomUUID(), expected_revision: state.revision,
          step_id: state.question!.step_id, answer: { answer: operands[0] + operands[1] + (index % 3 === 0 ? 1 : 0) } },
      })
      expect(submitted.status()).toBe(200)
    }
  }
  for (const [index, credential] of delivered.slice(0, 9).entries()) await startTeam(credential, index)

  const med = page.getByRole('row', { name: /Meridian Archive/ })
  await expect(med).toContainText('Running')
  await page.getByRole('combobox', { name: 'Status', exact: true }).selectOption('registered')
  await expect(page.getByRole('rowheader', { name: /Lucent Council/ })).toBeVisible()
  await expect(med).toHaveCount(0)
  await page.getByRole('combobox', { name: 'Status', exact: true }).selectOption('all')
  await med.getByRole('button', { name: 'Manage Meridian Archive' }).click()
  await page.getByRole('button', { name: 'Pause timer', exact: true }).click()
  const pause = page.getByRole('dialog')
  await pause.getByLabel('Audit reason').fill('Verify paused clock from the console')
  await pause.getByLabel('I confirm this action.').check()
  await pause.getByRole('button', { name: 'Pause timer', exact: true }).click()
  await expect(med).toContainText('Paused')
  await med.getByRole('button', { name: 'Manage Meridian Archive' }).click()

  await page.getByRole('button', { name: 'Standings', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Competition standings' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Organiser standings' }).getByRole('rowheader', { name: 'Prism Unit' })).toBeVisible()
  await page.getByRole('button', { name: 'Participants', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Participant progress' })).toBeVisible()
  if (artifacts) {
    mkdirSync(artifacts, { recursive: true })
    await page.screenshot({ path: resolve(artifacts, 'organiser-desktop.png') })
  }

  await page.getByRole('button', { name: 'Projector view', exact: false }).click()
  await page.setViewportSize({ width: 1920, height: 1080 })
  await expect(page.getByRole('heading', { name: 'Leaderboard' })).toBeVisible()
  await expect(page.getByRole('rowheader', { name: 'Prism Unit' })).toBeVisible()
  await expect(page.getByText('Live', { exact: true })).toBeVisible()
  if (artifacts) await page.screenshot({ path: resolve(artifacts, 'leaderboard-projector.png') })

  await page.getByRole('button', { name: 'Exit board' }).click()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('heading', { name: 'Organiser console' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
