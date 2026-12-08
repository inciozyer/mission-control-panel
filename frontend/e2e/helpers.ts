import { type Browser, type Page, expect } from '@playwright/test'

export type DemoUser = 'operator' | 'commander' | 'admin'

/** Signs in with a demo account and waits for the live picture. */
export async function signIn(page: Page, user: DemoUser): Promise<void> {
  await page.goto('/')
  await page.getByLabel('Username').fill(user)
  await page.getByLabel('Password').fill(`${user}123`)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Live' })).toBeVisible()
}

/** A separate browser session, like a second operator at another console. */
export async function newSession(browser: Browser, user: DemoUser): Promise<Page> {
  const context = await browser.newContext({ viewport: { width: 1440, height: 860 } })
  const page = await context.newPage()
  await signIn(page, user)
  return page
}

/** Clicks points on the map, given as fractions of its width and height. */
export async function clickMap(page: Page, points: [number, number][]): Promise<void> {
  const map = page.locator('.leaflet-container')
  const box = await map.boundingBox()
  if (!box) throw new Error('Map is not visible')
  for (const [fx, fy] of points) {
    await map.click({ position: { x: box.width * fx, y: box.height * fy } })
  }
}

export const unique = (prefix: string) => `${prefix} ${Date.now().toString(36)}`
