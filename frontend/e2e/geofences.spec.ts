import { expect, test } from '@playwright/test'
import { clickMap, signIn, unique } from './helpers.ts'

test('commander draws, disables and deletes a restricted area', async ({ page }) => {
  const name = unique('E2E no-fly')
  await signIn(page, 'commander')
  await page.getByRole('tab', { name: 'Areas' }).click()
  await expect(page.locator('.geofence-row', { hasText: 'R-1 Restricted area (demo)' })).toBeVisible()
  const before = await page.locator('path.geofence').count()
  const inactiveBefore = await page.locator('path.geofence--inactive').count()

  await page.getByRole('button', { name: '+ New restricted area' }).click()
  await page.getByLabel('Name').fill(name)
  await clickMap(page, [
    [0.15, 0.7],
    [0.25, 0.7],
    [0.25, 0.85],
    [0.15, 0.85],
  ])
  await page.getByRole('button', { name: 'Save area' }).click()

  const row = page.locator('.geofence-row', { hasText: name })
  await expect(row).toBeVisible()
  await expect(page.locator('path.geofence')).toHaveCount(before + 1)

  await row.getByRole('button', { name: 'Disable' }).click()
  await expect(row).toContainText('inactive')
  await expect(page.locator('path.geofence--inactive')).toHaveCount(inactiveBefore + 1)

  await row.getByRole('button', { name: `Delete ${name}` }).click()
  await expect(row).toHaveCount(0)
})

test('operators cannot manage restricted areas', async ({ page }) => {
  await signIn(page, 'operator')
  await page.getByRole('tab', { name: 'Areas' }).click()

  await expect(page.locator('.geofence-row', { hasText: 'R-1 Restricted area (demo)' })).toBeVisible()
  await expect(page.getByRole('button', { name: '+ New restricted area' })).toHaveCount(0)
})
