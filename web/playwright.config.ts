import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig, devices } from '@playwright/test'

// Uses the built app: run `npm run build` first.
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  forbidOnly: true,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:8001',
    trace: 'retain-on-failure',
    channel: 'chromium', // the full browser: the small headless one has no microphone
    launchOptions: { args: ['--use-fake-device-for-media-stream'] }, // a microphone that beeps
  },
  projects: [
    { name: 'pc', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } },
    { name: 'phone', use: { ...devices['Pixel 7'] } },
  ],
  webServer: [
    { command: 'uv run python tests/fake_provider.py', cwd: '..', url: 'http://127.0.0.1:8099' },
    {
      command: 'uv run uvicorn backend.main:app --port 8001',
      cwd: '..',
      url: 'http://127.0.0.1:8001/health',
      env: {
        ADDA_LLM_URL: 'http://127.0.0.1:8099',
        ADDA_LLM_KEY: '',
        ADDA_ACCESS_CODE: 'e2e-access-code',
        ADDA_DB: join(mkdtempSync(join(tmpdir(), 'adda-')), 'adda.db'),
      },
    },
    {
      command: 'uv run uvicorn backend.main:app --port 8002',
      cwd: '..',
      url: 'http://127.0.0.1:8002/health',
      env: { ADDA_LLM_URL: 'http://127.0.0.1:8099', ADDA_LLM_KEY: '', ADDA_DEMO: 'yes' },
    },
  ],
})
