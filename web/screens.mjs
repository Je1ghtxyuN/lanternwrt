import { chromium } from '@playwright/test'
import { mkdirSync } from 'node:fs'
const out = process.env.OUT || '../docs/images'
mkdirSync(out, { recursive: true })
const b = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' })
try {
  const p = await b.newPage({ viewport: { width: 1400, height: 1040 } })
  p.on('pageerror', (e) => console.log(e.message))
  p.on('console', (m) => {
    if (m.type() === 'error') console.log(m.text())
  })
  await p.goto('http://127.0.0.1:18885')
  await p.waitForSelector('.port', { timeout: 5000 })
  for (const [hash, name] of [
    ['overview', 'overview'],
    ['network/interfaces', 'interfaces'],
    ['quality', 'quality'],
    ['network/wifi', 'wifi'],
    ['devices', 'devices'],
  ]) {
    await p.goto('http://127.0.0.1:18885/#' + hash)
    await p.waitForTimeout(650)
    await p.mouse.move(0, 0)
    await p.screenshot({ path: out + '/' + name + '.png', fullPage: true })
  }
  await p.locator('.tools button').nth(1).click()
  await p.goto('http://127.0.0.1:18885/#network/interfaces')
  await p.waitForTimeout(600)
  await p.mouse.move(0, 0)
  await p.screenshot({ path: out + '/zh.png', fullPage: true })
  await p.goto('http://127.0.0.1:18885/#quality')
  await p.waitForTimeout(650)
  await p.screenshot({ path: out + '/quality-zh.png', fullPage: true })
  await p.goto('http://127.0.0.1:18885/#network/interfaces')
  await p.waitForTimeout(450)
  await p.setViewportSize({ width: 390, height: 844 })
  await p.screenshot({ path: out + '/mobile.png' })
  await p.setViewportSize({ width: 1320, height: 960 })
  await p.locator('.tools button').last().click()
  await p.goto('http://127.0.0.1:18885/#overview')
  await p.waitForTimeout(600)
  await p.screenshot({ path: out + '/dark.png', fullPage: true })
} finally {
  await b.close()
}
