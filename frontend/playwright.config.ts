import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: {
    baseURL: 'http://localhost:8081',
    channel: process.env.BROWSER_CHANNEL || 'chrome',
  },
  webServer: {
    command: 'npm run dev -- --port 8081',
    url: 'http://localhost:8081',
    env: { VITE_DATA_MODE: 'demo' },
  },
})
