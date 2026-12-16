import { test, expect } from '@playwright/test'
const errors: string[] = []
test.afterEach(() => expect(errors).toEqual([]))
test.beforeEach(async ({ page }) => {
  errors.length = 0
  page.on('pageerror', (e) => {
    errors.push(e.message)
    console.error('page error', e.message)
  })
  page.on('console', (m) => {
    if (m.type() === 'error') {
      errors.push(m.text())
      console.error('console', m.text())
    }
  })
  await page.goto('/')
  await expect(page.locator('h1')).toHaveText('Overview')
  await expect(page.locator('aside')).not.toContainText('2.0')
  expect(errors).toEqual([])
})
test('ports, bridge, system interfaces, routes and settings', async ({ page: p }) => {
  await p.goto('/#network/interfaces')
  await expect(p.locator('.port')).toHaveCount(4)
  await p.locator('.port').last().click()
  await expect(p.locator('dialog')).toContainText('wan6')
  await p.locator('dialog .list').first().click()
  await expect(p.locator('dialog')).toContainText('DHCP')
  await p.keyboard.press('Escape')
  await p.keyboard.press('Escape')
  await p.locator('button.net-row').filter({ hasText: 'br-lan' }).click()
  await expect(p.locator('dialog')).toContainText('Bridge members')
  await p.keyboard.press('Escape')
  await p.locator('.subtle').click()
  await expect(p.locator('main')).toContainText('loopback')
  await p.locator('header select').selectOption('wired')
  await expect(p.locator('.tabs')).not.toContainText('Wi-Fi')
  await expect(p.locator('.port.live')).toHaveCount(3)
  await p.getByRole('link', { name: 'Routes', exact: true }).click()
  await p.getByRole('button', { name: 'Add', exact: true }).click()
  await p.locator('dialog select').selectOption('lan')
  await p.fill('[name=target]', '198.51.100.0/24')
  await p.getByText('Review changes').click()
  await p.getByText('Apply to demo').click()
  await expect(p.locator('main')).toContainText('198.51.100.0')
  await p.getByText('Revert', { exact: true }).click()
  await expect(p.locator('main')).not.toContainText('198.51.100.0')
})
test('editor survives fresh samples, QR rendering is local', async ({ page: p }) => {
  await p.goto('/#network/wifi')
  await p.locator('.wifi-row button').filter({ hasText: 'Edit' }).first().click()
  await p.fill('[name=ssid]', 'Kitchen')
  await p.waitForTimeout(2600)
  await expect(p.locator('[name=ssid]')).toHaveValue('Kitchen')
  await p.getByText('Review changes').click()
  await p.getByText('Apply to demo').click()
  await p.getByText('Keep changes').click()
  await expect(p.locator('main')).toContainText('Kitchen')
  await p.getByRole('button', { name: 'Share QR code' }).first().click()
  await p.fill('dialog input', 'demo-passphrase')
  await p.getByText('Generate QR code').click()
  await expect(p.locator('img.qr')).toBeVisible()
})
test('layouts, history and localization', async ({ page: p }) => {
  const errors: string[] = []
  p.on('pageerror', (e) => errors.push(e.message))
  for (const width of [1440, 980, 768, 390, 320]) {
    await p.setViewportSize({ width, height: 900 })
    for (const path of [
      'overview',
      'devices',
      'quality',
      'quality/wireless',
      'quality/targets',
      'quality/diagnostics',
      'traffic',
      'network/interfaces',
      'network/wifi',
      'network/dhcp',
      'network/routes',
      'network/firewall',
      'settings',
    ]) {
      await p.goto('/#' + path)
      await p.waitForTimeout(400)
      expect(await p.evaluate(() => document.body.scrollWidth <= innerWidth), path + ' ' + width).toBeTruthy()
    }
  }
  await p.locator('header .tools button').nth(1).click()
  await expect(p.locator('h1')).toHaveText('设置')
  await p.locator('header .tools button').last().click()
  await expect(p.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(errors).toEqual([])
})
test('drill into an event and switch time ranges', async ({ page: p }) => {
  await p.goto('/#quality')
  await expect(p.locator('.check-path')).toHaveCount(4)
  await p.locator('.check-path').last().click()
  await expect(p.locator('select[aria-label=Target]')).toHaveValue('resolver')
  await p.locator('.timeline').first().hover()
  await expect(p.locator('.paths')).toContainText('Failure')
  await p.getByText('24 hr').click()
  await p.locator('.list.item').first().click()
  await expect(p.locator('dialog .graph').first()).toBeVisible()
  await p.keyboard.press('Escape')
  await p.goto('/#devices')
  await p.locator('input[type=search]').fill('Phone')
  await expect(p.locator('button.net-row')).toHaveCount(1)
  await p.locator('button.net-row').click()
  await expect(p.locator('dialog .graph')).toHaveCount(2)
  await p.locator('dialog input').fill('Work phone')
  await p.getByRole('button', { name: 'Save alias' }).click()
  await p.keyboard.press('Escape')
  await p.reload()
  await expect(p.locator('main')).toContainText('Work phone')
})
test('keyboard tabs, reduced motion and page recovery', async ({ page: p }) => {
  await p.setViewportSize({ width: 320, height: 760 })
  await p.emulateMedia({ reducedMotion: 'reduce' })
  await p.goto('/#network/interfaces')
  await p.locator('.tabs a').first().focus()
  await p.keyboard.press('End')
  await expect(p.locator('.tabs a').last()).toHaveAttribute('aria-current', 'page')
  await expect(p.locator('.tabs a').last()).toBeInViewport()
  await p.keyboard.press('Home')
  await expect(p.locator('.port')).toHaveCount(4)
  await expect(p.locator('aside')).not.toContainText('2.0')
})
