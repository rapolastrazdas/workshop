import { defineConfig } from '@playwright/test'

// Projektai (docs/testavimas/README.md):
//   unit – testai be naršyklės ir be veikiančios sistemos (tests/unit, būdas V);
//   e2e  – naršyklės testai su visa sistema (būdas E).
// Testo pavadinimas prasideda atvejo ir reikalavimų ID: test('TA-021 MSG-10: …').
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  use: {
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:5173',
    headless: true,
    screenshot: 'off',
    trace: 'off',
    launchOptions: process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {},
  },
  projects: [
    { name: 'unit', testDir: './tests/unit' },
    { name: 'e2e', testIgnore: ['unit/**'] },
  ],
})
