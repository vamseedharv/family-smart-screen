// T-010-F04: disabled cloud integrations leave no trace on any kiosk screen.
import { test, expect, MODES } from '../support/fixtures';

const WORDS = /google|youtube|spotify|weather|claude|cloud|unavailable|not available|error|loading/i;

test('no integration card, spinner, error or empty block on any screen; no calls to third parties', async ({
  page,
  backend,
}) => {
  const external: string[] = [];
  page.on('request', (r) => {
    const u = new URL(r.url());
    if (!['127.0.0.1', 'localhost'].includes(u.hostname)) external.push(r.url());
  });
  await page.goto('/');
  for (const mode of MODES) {
    await backend.kiosk('PUT', '/api/v1/mode', { mode });
    const screen = page.getByTestId(`screen-${mode}`);
    await expect(screen).toBeVisible();
    await expect(screen).not.toContainText(WORDS);
    expect(await page.locator('[role="progressbar"], [aria-busy="true"]').count()).toBe(0);
  }
  expect(external).toEqual([]);
});
