import { test, expect } from '@playwright/test'
test.skip(!process.env.LIVE_READONLY_URL, 'For read-only verification of a running instance')
test('open every page and inspect the connected device without submitting', async ({ page: p }) => {
  const issues: string[] = []
  p.on('pageerror', (e) => issues.push(e.message))
  p.on('response', (r) => {
    if (r.status() >= 400) issues.push(r.status() + ' ' + r.url().split('?')[0])
  })
  await p.route('**/api/**', (r) => (r.request().method() === 'GET' ? r.continue() : r.abort()))
  await p.goto(process.env.LIVE_READONLY_URL! + '/#network/interfaces')
  await expect(p.locator('h1')).toHaveText('Network')
  await expect(p.locator('.port').first()).toBeVisible()
  console.log(
    'Physical ports:',
    await p.locator('.port').count(),
    '· logical',
    await p.locator('.net-row.list').count(),
  )
  await expect(p.locator('aside')).not.toContainText('2.0')
  await p.locator('.port').last().click()
  await expect(p.locator('dialog .list').first()).toBeVisible()
  await p.keyboard.press('Escape')
  for (const [page, need] of [
    ['overview', '.graph'],
    ['network/wifi', '.wifi-row'],
    ['devices', 'button.net-row'],
    ['quality', '.check-path'],
    ['quality/targets', '.list.item'],
    ['quality/wireless', '.stats'],
    ['traffic', '.graph'],
    ['network/routes', 'code.list'],
    ['settings', 'dl'],
  ]) {
    await p.goto(process.env.LIVE_READONLY_URL! + '/#' + page)
    await expect(p.locator(need).first()).toBeVisible()
    if (page === 'network/wifi' && process.env.EXPECT_WRITES) {
      await p.locator('.wifi-row button').filter({ hasText: 'Edit' }).first().click()
      await expect(p.locator('input[name=key]')).toHaveValue('')
      await p.keyboard.press('Escape')
    }
    if (page === 'network/routes' && process.env.EXPECT_WRITES) {
      await p.locator('article').first().getByRole('button', { name: 'Add' }).click()
      await expect(p.locator('input[name=target]')).toBeVisible()
      await p.keyboard.press('Escape')
    }
  }
  expect(issues).toEqual([])
})
