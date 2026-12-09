import { expect, test } from '@playwright/test'
import { signIn } from './helpers.ts'

test('wrong password is refused', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Username').fill('operator')
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: 'Live' })).toHaveCount(0)
})

test('operator sees live tracks, events and restricted areas', async ({ page }) => {
  await signIn(page, 'operator')

  // Ten simulated entities (UAVs, ground units, targets), plus any camera tracks.
  await expect.poll(() => page.locator('.track-marker').count()).toBeGreaterThanOrEqual(10)
  await expect(page.locator('.event-row').first()).toBeVisible()
  await expect(page.locator('path.geofence').first()).toBeVisible()

  // Selecting a track from the list opens its details.
  await page.locator('.track-row', { hasText: 'KARTAL-1' }).click()
  await expect(page.getByRole('heading', { name: 'KARTAL-1' })).toBeVisible()

  // Operators have no user administration.
  await expect(page.getByRole('tab', { name: 'Users' })).toHaveCount(0)
})

test('session survives a page reload and sign out returns to the login page', async ({ page }) => {
  await signIn(page, 'admin')
  await page.reload()
  await expect(page.getByRole('status').filter({ hasText: 'Live' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'Users' })).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
})
