import { readFileSync } from 'node:fs'
import { expect, type Page } from '@playwright/test'
import type { OrganiserCredential, SetId } from './fixtures'

export interface CreatedParticipant {
  team_id: string
  display_name: string
  set_id: SetId
  code: string
}

export async function loginOrganiser(page: Page, account: OrganiserCredential): Promise<void> {
  await page.goto('/admin')
  await expect(page.getByRole('heading', { name: 'Organiser sign-in' })).toBeVisible()
  await page.getByLabel('Username').fill(account.username)
  await page.getByLabel('Password').fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Organiser console' })).toBeVisible()
}

export async function loginOrganiserExpectFailure(
  page: Page,
  account: OrganiserCredential,
  expectedText: string | RegExp,
): Promise<void> {
  await page.goto('/admin')
  await page.getByLabel('Username').fill(account.username)
  await page.getByLabel('Password').fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText(expectedText)
  await expect(page.getByRole('heading', { name: 'Organiser sign-in' })).toBeVisible()
}

export async function createParticipants(
  page: Page,
  lines: string[],
  reason: string,
): Promise<CreatedParticipant[]> {
  await page.getByRole('button', { name: '+ Create participants' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Participant names').fill(lines.join('\n'))
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  const responsePromise = page.waitForResponse(
    response => response.url().endsWith('/organiser/actions') && response.ok(),
  )
  await dialog.getByRole('button', { name: 'Create participants', exact: true }).click()
  const body = (await (await responsePromise).json()) as { credentials: CreatedParticipant[] }

  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download credentials CSV' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('reality-shift-participant-credentials.csv')
  const csv = readFileSync((await download.path())!, 'utf8')
  expect(csv).toContain('participant_id,display_name,set_id,code')
  for (const cred of body.credentials) {
    expect(csv).toContain(cred.code)
  }
  await page.getByRole('button', { name: 'Dismiss codes' }).click()
  await expect(page.getByRole('heading', { name: 'One-time participant credentials' })).toHaveCount(0)
  return body.credentials
}

export async function openInvestigation(page: Page, reason: string): Promise<void> {
  await page.getByRole('button', { name: 'Open investigation', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  await dialog.getByRole('button', { name: 'Open investigation', exact: true }).click()
  await expect(page.getByText('Investigation open')).toBeVisible()
}

export async function setLeaderboardVisibility(
  page: Page,
  visibility: 'hidden' | 'visible' | 'final_only',
  reason: string,
): Promise<void> {
  await page.getByRole('button', { name: 'Board visibility', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Visibility').selectOption(visibility)
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  await dialog.getByRole('button', { name: 'Set leaderboard visibility', exact: true }).click()
  await expect(dialog).toBeHidden()
}

export async function freezeSubmissions(page: Page, reason: string): Promise<void> {
  await page.getByRole('button', { name: 'Freeze submissions', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  await dialog.getByRole('button', { name: 'Freeze submissions', exact: true }).click()
  await expect(page.getByText('Submissions frozen')).toBeVisible()
}

export async function unfreezeSubmissions(page: Page, reason: string): Promise<void> {
  await page.getByRole('button', { name: 'Unfreeze submissions', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  await dialog.getByRole('button', { name: 'Unfreeze submissions', exact: true }).click()
  await expect(page.getByText('Investigation open')).toBeVisible()
}

export async function runTeamAction(
  page: Page,
  displayName: string,
  actionButtonName: string,
  reason: string,
  configureDialog?: (dialog: ReturnType<Page['getByRole']>) => Promise<void>,
): Promise<Record<string, unknown>> {
  const row = page.getByRole('row', { name: new RegExp(displayName) })
  const manage = row.getByRole('button', { name: `Manage ${displayName}` })
  const expanded = await manage.getAttribute('aria-expanded')
  if (expanded !== 'true') {
    await manage.click()
  }
  await page.getByRole('button', { name: actionButtonName, exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  if (configureDialog) {
    await configureDialog(dialog)
  }
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  const responsePromise = page.waitForResponse(
    response => response.url().endsWith('/organiser/actions') && response.ok(),
  )
  await dialog.getByRole('button', { name: actionButtonName, exact: true }).click()
  const result = (await (await responsePromise).json()) as Record<string, unknown>
  await expect(dialog).toBeHidden()
  return result
}

export async function finalizeEvent(page: Page, reason: string): Promise<void> {
  await page.getByRole('button', { name: 'Finalize results', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Audit reason').fill(reason)
  await dialog.getByLabel('I confirm this action.').check()
  await dialog.getByRole('button', { name: 'Finalize results', exact: true }).click()
  await expect(page.getByText('Results finalized')).toBeVisible()
}

export async function reviewDeepDiveEntry(
  page: Page,
  displayName: string,
  decision: { action: 'approve'; tier: '1' | '3' | '6' | '10' | '15' } | { action: 'reject' },
  reason: string,
): Promise<void> {
  await page.getByRole('button', { name: /Review queue/ }).click()
  const card = page.locator('article.ops-review', { hasText: displayName }).first()
  await expect(card).toBeVisible()
  if (decision.action === 'approve') {
    await card.getByRole('button', { name: 'Approve', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await dialog.getByLabel('Rarity tier').selectOption(decision.tier)
    await dialog.getByLabel('Audit reason').fill(reason)
    await dialog.getByLabel('I confirm this action.').check()
    await dialog.getByRole('button', { name: 'Approve answer', exact: true }).click()
    await expect(dialog).toBeHidden()
  } else {
    await card.getByRole('button', { name: 'Reject', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await dialog.getByLabel('Audit reason').fill(reason)
    await dialog.getByLabel('I confirm this action.').check()
    await dialog.getByRole('button', { name: 'Reject answer', exact: true }).click()
    await expect(dialog).toBeHidden()
  }
}

export async function downloadParticipantReport(page: Page, displayName: string): Promise<Record<string, unknown>> {
  const row = page.getByRole('row', { name: new RegExp(displayName) })
  const downloadPromise = page.waitForEvent('download')
  await row.getByRole('button', { name: 'Download report', exact: true }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/^investigation-.*\.json$/)
  return JSON.parse(readFileSync((await download.path())!, 'utf8')) as Record<string, unknown>
}
