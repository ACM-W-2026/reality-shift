import { expect, test } from '@playwright/test'

test('browser reaches FastAPI, PostgreSQL, and the development stream', async ({ page }) => {
  await page.goto('/dev')
  await expect(page.getByText('Online', { exact: true })).toBeVisible()
  await expect(page.getByText('Connected', { exact: true })).toBeVisible()
  await expect(page.getByText('Received 2 events', { exact: true })).toBeVisible()
})
