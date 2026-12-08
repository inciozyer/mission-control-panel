import { expect, test } from '@playwright/test'
import { signIn } from './helpers.ts'

test('replay plays back the recorded picture and returns to live', async ({ page }) => {
  await signIn(page, 'operator')
  // Give the recorder a few seconds of history.
  await page.waitForTimeout(3_000)

  await page.getByRole('button', { name: 'Replay' }).click()
  const bar = page.getByRole('region', { name: 'Replay controls' })
  await expect(bar).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: 'Replay' })).toBeVisible()
  await expect(bar).toContainText(/\d+ tracks · \d+ events/)

  await bar.getByRole('button', { name: '5 min', exact: true }).click()
  await expect(bar).toContainText('Last 5 min')
  // Jump to the end of the window, where every simulated track has been recorded.
  const slider = bar.getByLabel('Replay position')
  await slider.focus()
  await page.keyboard.press('End')
  await expect(page.locator('.track-marker').first()).toBeVisible()

  await page.keyboard.press('Home')
  const startTime = await bar.getByLabel('Replay time').textContent()
  await bar.getByRole('button', { name: '16×' }).click()
  await bar.getByRole('button', { name: 'Play' }).click()
  await expect(bar.getByLabel('Replay time')).not.toHaveText(startTime ?? '')
  await bar.getByRole('button', { name: 'Pause' }).click()

  await page.getByRole('button', { name: 'Back to live' }).click()
  await expect(bar).toHaveCount(0)
  await expect(page.getByRole('status').filter({ hasText: 'Live' })).toBeVisible()
})
