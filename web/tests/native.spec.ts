import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'
test.skip(!process.env.LAB_SECRET_FILE, 'Only on disposable, loopback-bound OpenWrt guests')
for (const port of [22480, 22580]) {
  test('native login, status, ICMP, history and logout ' + port, async ({ page: p }) => {
    const errors: string[] = []
    p.on('pageerror', (err) => errors.push(err.message))
    await p.goto('http://127.0.0.1:' + port + '/lantern/')
    await p.fill('input[type=password]', readFileSync(process.env.LAB_SECRET_FILE!, 'utf8').trim())
    await p.getByRole('button', { name: 'Sign in' }).click()
    await expect(p.locator('h1')).toHaveText('Overview')
    await p.locator('nav a[href="#network"]').click()
    await expect(p.locator('main')).toContainText('br-lan')
    await expect(p.locator('.port')).toHaveCount(2)
    await p.locator('nav a[href="#quality"]').click()
    await expect(p.locator('.graph').first()).toBeVisible()
    await p.locator('[href="#quality/diagnostics"]').click()
    await p.locator('input[list]').fill('10.0.2.2')
    await p.getByText('Run', { exact: true }).click()
    await expect(p.locator('.notice')).toContainText('ms')
    await p.locator('nav a[href="#settings"]').click()
    await p.getByText('Sign out').click()
    await expect(p.locator('input[type=password]')).toBeVisible()
    expect(errors).toEqual([])
  })
}
