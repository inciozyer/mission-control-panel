import { expect, test } from '@playwright/test'
import { clickMap, newSession, unique } from './helpers.ts'

test('a second person reviews a mission and the planner sees it live', async ({
  browser,
}) => {
  const name = unique('E2E recon')
  const operator = await newSession(browser, 'operator')

  await operator.getByRole('tab', { name: 'Missions' }).click()
  await operator.getByRole('button', { name: '+ New mission' }).click()
  await operator.getByLabel('Name').fill(name)
  await clickMap(operator, [
    [0.3, 0.4],
    [0.4, 0.35],
    [0.5, 0.45],
  ])
  await operator.getByRole('button', { name: 'Save as draft' }).click()
  const details = operator.getByRole('region', { name: `Mission ${name}` })
  await expect(details.locator('.status')).toHaveText('Draft')
  await operator.getByRole('button', { name: 'Submit for approval' }).click()
  await expect(details.locator('.status')).toHaveText('Awaiting approval')
  // Four-eyes rule: the planner cannot approve their own mission.
  await expect(details.getByRole('button', { name: 'Approve', exact: true })).toHaveCount(0)

  const commander = await newSession(browser, 'commander')
  await commander.getByRole('tab', { name: 'Missions' }).click()
  await commander.locator('.mission-row', { hasText: name }).click()
  const review = commander.getByRole('region', { name: `Mission ${name}` })
  await expect(review.getByRole('button', { name: 'Approve', exact: true })).toBeVisible()
  // Rejecting needs a reason.
  await review.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(review.getByRole('button', { name: 'Reject mission' })).toBeDisabled()
  await review.getByLabel('Reason for rejection').fill('Route crosses the restricted area')
  await review.getByRole('button', { name: 'Reject mission' }).click()

  // The operator's screen follows without a reload.
  await expect(details.locator('.status')).toHaveText('Rejected')
  await expect(details).toContainText('Route crosses the restricted area')
  await expect(operator.locator('.event-row', { hasText: `Mission '${name}' rejected` })).toBeVisible()

  // The author can delete a rejected plan; the commander's list follows.
  await details.getByRole('button', { name: 'Delete' }).click()
  await expect(commander.locator('.mission-row', { hasText: name })).toHaveCount(0)
})
