import { defineConfig } from '@playwright/test'

const url = 'http://127.0.0.1:5174' // not the dev port, so a running dev server is left alone

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  timeout: 30_000,
  reporter: 'list',
  use: {
    baseURL: url,
    trace: 'retain-on-failure',
    // locally the Edge that Windows ships with, so there is no browser to download
    channel: process.env.CI ? undefined : 'msedge',
  },
  // the production build, since that is what ships
  webServer: { command: 'npm run build && npx vite preview --host 127.0.0.1 --port 5174 --strictPort', url },
})
