import { expect, test } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { existsSync } from 'node:fs'
const path = resolve('../build/lanternwrt-demo.html')
test.skip(!existsSync(path), 'Run npm run offline first')
test('single-file preview works offline with no external requests', async ({ page: p, context }) => {
  const errors: string[] = []
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('request', (r) => {
    if (!r.isNavigationRequest() && !r.url().startsWith('data:')) errors.push(r.url().slice(0, 60))
  })
  await context.setOffline(true)
  await p.goto(pathToFileURL(path).href)
  await expect(p.locator('h1')).toHaveText('Overview')
  await expect(p.locator('aside')).not.toContainText('2.0')
  await p.locator('nav a[href="#network"]').click()
  await expect(p.locator('.port')).toHaveCount(4)
  await p.getByRole('link', { name: 'Wi-Fi', exact: true }).click()
  await p.getByRole('button', { name: 'Share QR code' }).first().click()
  await p.fill('dialog input', 'demo-passphrase')
  await p.getByText('Generate QR code').click()
  await expect(p.locator('.qr')).toBeVisible()
  expect(await p.evaluate(() => [...document.images].every((i) => i.naturalWidth > 0))).toBeTruthy()
  expect(errors).toEqual([])
})
