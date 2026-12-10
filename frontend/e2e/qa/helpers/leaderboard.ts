import { expect, type Page } from '@playwright/test'
import type { OrganiserCredential } from './fixtures'

export async function loginLeaderboardStaff(page: Page, account: OrganiserCredential): Promise<void> {
  await page.goto('/leaderboard')
  await expect(page.getByRole('heading', { name: 'Leaderboard access' })).toBeVisible()
  await page.getByLabel('Username').fill(account.username)
  await page.getByLabel('Password').fill(account.password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Leaderboard' })).toBeVisible()
}

export async function loginLeaderboardParticipant(page: Page, code: string): Promise<void> {
  await page.goto('/leaderboard')
  await expect(page.getByRole('heading', { name: 'Leaderboard access' })).toBeVisible()
  await page.getByRole('button', { name: 'Participant', exact: true }).click()
  await page.getByLabel('Investigator access code').fill(code)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Leaderboard' })).toBeVisible()
}

export async function expectStandingsRow(
  page: Page,
  handle: string,
  expectedScore?: number,
): Promise<void> {
  const row = page.getByRole('row', { name: new RegExp(handle) })
  await expect(row).toBeVisible()
  if (expectedScore !== undefined) {
    await expect(row.locator('.rs-board-score')).toHaveText(String(expectedScore))
  }
}
