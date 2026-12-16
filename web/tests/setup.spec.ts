import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'
test.skip(
  !process.env.LAB_ADMIN_FILE,
  'Requires a disposable wizard install on loopback with the VM connected',
)
test('toggle write permission and require reauthentication', async ({ page: p }) => {
  const password = readFileSync(process.env.LAB_ADMIN_FILE!, 'utf8').trim()
  const errors: string[] = []
  p.on('pageerror', (e) => errors.push(e.message))
  await p.goto('http://127.0.0.1:18888/#settings')
  await p.fill('input[type=password]', password)
  await p.getByRole('button', { name: 'Sign in' }).click()
  await expect(p.locator('h1')).toHaveText('Settings')
  await p.getByText('Change permissions').click()
  await p.fill('input[type=password]', password + 'x')
  await p.getByText('Switch to read only').click()
  await expect(p.getByRole('alert')).toContainText('credentials')
  await p.fill('input[type=password]', password)
  await p.getByText('Switch to read only').click()
  await expect(p.locator('header')).toContainText('Read only')
  await p.locator('nav a[href="#network"]').click()
  await p.getByRole('link', { name: 'Routes' }).click()
  await expect(p.locator('article').first()).toContainText('Static routes')
  await expect(p.getByText('Add', { exact: true })).toHaveCount(0)
  await p.locator('nav a[href="#settings"]').click()
  await p.getByText('Change permissions').click()
  await p.fill('input[type=password]', password)
  await p.getByText('Enable editing').click()
  await expect(p.locator('header')).not.toContainText('Read only')
  const logout = p.waitForResponse((r) => r.url().endsWith('/api/logout'))
  await p.getByText('Sign out').click()
  const response = await logout
  expect(response.request().method()).toBe('POST')
  expect(response.ok()).toBeTruthy()
  await expect(p.locator('input[type=password]')).toBeVisible()
  expect(errors).toEqual([])
})
