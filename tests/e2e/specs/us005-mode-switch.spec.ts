// US-005 / US-004 E2E: mode cycle from the kiosk controls, Home, reconnect keeps state (T-005-F02/F06/F08, T-004-F03/F04).
import { test, expect } from '../support/fixtures';

test.beforeEach(async ({ backend }) => {
  await backend.kiosk('PUT', '/api/v1/dev/sim/clock', { offset_seconds: 0 });
  await backend.kiosk('POST', '/api/v1/mode/home');
});

test('T-005-F08 MODE control cycles photo_frame, music, video, ask, photo_frame', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
  for (const next of ['music', 'video', 'ask', 'photo_frame']) {
    await page.getByTestId('mode-cycle-button').click();
    await expect(page.getByTestId(`screen-${next}`)).toBeVisible({ timeout: 3_000 });
  }
});

test('T-005-F06 Home returns to Photo Frame and is hidden in the base mode', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('home-button')).toHaveCount(0);
  await page.getByTestId('mode-cycle-button').click();
  await expect(page.getByTestId('screen-music')).toBeVisible();
  await page.getByTestId('home-button').click();
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
});

test('T-005-F02 a mode change made elsewhere reaches the open kiosk within 1 s', async ({ page, backend }) => {
  await page.goto('/');
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'music' });
  await expect(page.getByTestId('screen-music')).toBeVisible({ timeout: 1_000 });
});

test('T-005-F05 reminder_alert cannot be forced (409) and the screen does not change', async ({ page, backend }) => {
  await page.goto('/');
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'video' });
  await expect(page.getByTestId('screen-video')).toBeVisible();
  const r = await backend.kiosk('PUT', '/api/v1/mode', { mode: 'reminder_alert' });
  expect(r.status).toBe(409);
  await expect(page.getByTestId('screen-video')).toBeVisible();
});

test('T-005-S01 long-press Settings enters locked Admin, which is not an admin session', async ({ page, backend }) => {
  await page.goto('/');
  const btn = page.getByTestId('admin-entry-button');
  const box = (await btn.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(3_300);
  await page.mouse.up();
  await expect(page.getByTestId('screen-admin')).toBeVisible();
  const r = await backend.kiosk('GET', '/api/v1/admin/members');
  expect([401, 403, 404]).toContain(r.status);
});

test('T-004-F04 kiosk reconnects after a backend restart without a reload and shows the new mode', async ({
  page,
  backend,
}) => {
  await page.goto('/');
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'music' });
  await expect(page.getByTestId('screen-music')).toBeVisible();
  await page.evaluate(() => ((window as any).__noReload = true));
  await backend.restart();
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible({ timeout: 15_000 }); // new boot: base mode
  expect(await page.evaluate(() => (window as any).__noReload)).toBe(true);
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'video' });
  await expect(page.getByTestId('screen-video')).toBeVisible({ timeout: 3_000 });
});

test('T-004-F03 a dropped socket resyncs from the next snapshot (mode changed while offline)', async ({ page, backend }) => {
  let drop = false;
  await page.routeWebSocket(/\/ws/, (ws) => {
    if (drop) {
      ws.close();
      return;
    }
    const server = ws.connectToServer();
    ws.onMessage((m) => server.send(m));
    server.onMessage((m) => ws.send(m));
    server.onClose(() => ws.close());
  });
  await page.goto('/');
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
  drop = true;
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'ask' }); // while this client cannot connect
  await page.waitForTimeout(1_000);
  drop = false;
  await expect(page.getByTestId('screen-ask')).toBeVisible({ timeout: 10_000 });
});
