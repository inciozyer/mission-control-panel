import { expect, test } from '@playwright/test'
import { newSession, signIn } from './helpers.ts'

test('tabs share one session, and no token is stored where scripts can read it', async ({
  page,
  context,
}) => {
  await signIn(page, 'operator')
  const second = await context.newPage()
  await second.goto('/')
  await expect(second.getByRole('status').filter({ hasText: 'Live' })).toBeVisible()

  const readable = await page.evaluate<string>(
    'JSON.stringify({ ...localStorage }) + document.cookie',
  )
  expect(readable).not.toContain('eyJ')

  // Signing out in one tab ends the live picture in the other at once.
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(second.getByRole('button', { name: 'Sign in' })).toBeVisible()
})

test('admin sees sign-ins and failed attempts in the audit log', async ({ page, browser }) => {
  await page.goto('/')
  await page.getByLabel('Username').fill('commander')
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toBeVisible()

  const admin = await newSession(browser, 'admin')
  await admin.getByRole('tab', { name: 'Audit' }).click()
  const entries = admin.getByRole('list', { name: 'Security audit' }).getByRole('listitem')
  await expect(entries.nth(0)).toContainText('Signed in')
  await expect(entries.nth(1)).toContainText('Failed sign-in')
  await expect(entries.nth(1)).toContainText('commander')
  await admin.context().close()
})
