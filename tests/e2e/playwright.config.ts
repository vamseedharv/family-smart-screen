import { defineConfig, devices } from '@playwright/test';

// E2E (ADR-015, TEST-PLAN section 2): Chromium against the BUILT SPA served by the backend in mock
// mode on 127.0.0.1 (not the Vite dev server), so the real CSP and prod routes are exercised.
// Owner: qa-engineer after the scaffold. Not part of the per-task quality gates (runs in CI / pre-Gate 2).
const port = Number(process.env.FC_E2E_PORT ?? 8000);
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    serviceWorkers: 'block',
  },
  projects: [
    { name: 'landscape', use: { ...devices['Desktop Chrome'], viewport: { width: 1920, height: 1080 } } },
    { name: 'portrait', use: { ...devices['Desktop Chrome'], viewport: { width: 1080, height: 1920 } } },
  ],
  // QA wires the backend start here once US-001/US-003 serve the SPA, e.g.:
  // webServer: { command: 'uv run --frozen uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers',
  //              cwd: '../..', url: `${baseURL}/api/v1/health`, reuseExistingServer: false, env: { FC_ENV: 'dev' } },
});
