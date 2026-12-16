import { defineConfig } from '@playwright/test'
export default defineConfig({
  use: {
    channel: process.env.CHROME_CHANNEL || 'chrome',
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:18885',
    locale: 'en-US',
    viewport: { width: 1440, height: 1060 },
    trace: 'off',
  },
  testDir: 'tests',
  workers: 1,
  timeout: 60000,
  expect: { timeout: 10000 },
})
