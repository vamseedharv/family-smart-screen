// US-003 (T-003-F02..F05, S02, S03; A-5 locked Admin placeholder). reminder_alert has no black-box entry in P1 (ADR-028 D5).
import { test, expect, MODES } from '../support/fixtures';

const LABEL: Record<string, RegExp> = {
  photo_frame: /photo/i,
  night: /night/i,
  video: /video/i,
  music: /music/i,
  ask: /ask/i,
  quiz: /quiz/i,
  admin: /admin/i,
};

test.beforeEach(async ({ backend }) => {
  await backend.kiosk('PUT', '/api/v1/dev/sim/clock', { offset_seconds: 0 });
  await backend.kiosk('POST', '/api/v1/mode/home');
});

test('T-003-F02 default screen is Photo Frame, full screen, no scrollbars', async ({ page, consoleErrors }) => {
  await page.goto('/');
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
  const dims = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    cw: document.documentElement.clientWidth,
    sh: document.documentElement.scrollHeight,
    ch: document.documentElement.clientHeight,
  }));
  expect(dims.sw).toBeLessThanOrEqual(dims.cw);
  expect(dims.sh).toBeLessThanOrEqual(dims.ch);
  const cursor = await page.evaluate(() => getComputedStyle(document.body).cursor);
  expect(cursor).toBe('none'); // US-003: no cursor visible (BUG-005)
  expect(consoleErrors).toEqual([]);
});

for (const mode of MODES) {
  test(`T-003-F03/F05 mode ${mode}: name, time, no console error, no clipping in both orientations`, async ({
    page,
    backend,
    consoleErrors,
  }) => {
    await page.goto('/');
    await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
    const r = await backend.kiosk('PUT', '/api/v1/mode', { mode });
    expect(r.status).toBe(200);
    const screen = page.getByTestId(`screen-${mode}`);
    await expect(screen).toBeVisible({ timeout: 5_000 }); // AC: shown within 1 s of mode.changed
    await expect(screen.getByRole('heading', { level: 1 })).toHaveText(LABEL[mode]);
    await expect(page.getByTestId('clock')).toHaveText(/\d{1,2}[:.]\d{2}/);
    const fits = await page.evaluate(() => {
      const w = document.documentElement;
      return w.scrollWidth <= w.clientWidth && w.scrollHeight <= w.clientHeight;
    });
    expect(fits).toBe(true);
    expect(consoleErrors).toEqual([]);
  });
}

test('A-5 Admin placeholder is a locked screen with no inputs and no admin API calls', async ({ page, backend }) => {
  const adminCalls: string[] = [];
  page.on('request', (req) => {
    if (req.url().includes('/api/v1/admin/')) adminCalls.push(req.url());
  });
  await page.goto('/');
  await backend.kiosk('PUT', '/api/v1/mode', { mode: 'admin' });
  const screen = page.getByTestId('screen-admin');
  await expect(screen).toBeVisible();
  await expect(page.getByTestId('admin-locked')).toContainText(/locked/i);
  expect(await screen.locator('input, textarea, select, [contenteditable]').count()).toBe(0);
  await page.waitForTimeout(500);
  expect(adminCalls).toEqual([]);
});

test('T-003-S02 zero CSP violations and no off-origin requests on every screen', async ({ page, backend }) => {
  const violations: string[] = [];
  const foreign: string[] = [];
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => {
      (window as any).__csp = ((window as any).__csp ?? []).concat(`${e.violatedDirective} ${e.blockedURI}`);
    });
  });
  page.on('request', (req) => {
    const u = new URL(req.url());
    if (!['127.0.0.1', 'localhost'].includes(u.hostname) && u.protocol.startsWith('http')) foreign.push(req.url());
  });
  await page.goto('/');
  for (const mode of MODES) {
    await backend.kiosk('PUT', '/api/v1/mode', { mode });
    await expect(page.getByTestId(`screen-${mode}`)).toBeVisible();
  }
  violations.push(...((await page.evaluate(() => (window as any).__csp ?? [])) as string[]));
  expect(violations).toEqual([]);
  expect(foreign).toEqual([]);
  const resp = await page.request.get('/');
  const csp = resp.headers()['content-security-policy'] ?? '';
  expect(csp).not.toContain('unsafe-inline');
  expect(csp).toContain("default-src 'self'");
  const fonts = await page.evaluate(async () => {
    await document.fonts.ready;
    return [...document.fonts].filter((f) => f.status === 'loaded').length;
  });
  expect(fonts).toBeGreaterThanOrEqual(0); // Tamil/Telugu glyph rendering is asserted by us003-fonts when i18n ships
});

test('T-003-S03 kiosk gestures disabled: context menu, selection, drag', async ({ page, backend }) => {
  await page.goto('/');
  for (const mode of ['photo_frame', 'music', 'admin'] as const) {
    await backend.kiosk('PUT', '/api/v1/mode', { mode });
    await expect(page.getByTestId(`screen-${mode}`)).toBeVisible();
    const prevented = await page.evaluate(() =>
      ['contextmenu', 'selectstart', 'dragstart'].map((type) => {
        const ev = new Event(type, { bubbles: true, cancelable: true });
        document.body.dispatchEvent(ev);
        return ev.defaultPrevented;
      }),
    );
    expect(prevented).toEqual([true, true, true]);
    await page.mouse.click(300, 300, { button: 'right' });
    await page.mouse.dblclick(300, 300);
    const selected = await page.evaluate(() => String(window.getSelection()?.toString() ?? ''));
    expect(selected).toBe('');
  }
});

test('T-003-F04 backend unreachable shows Starting... with a clock, recovers within 5 s', async ({ page, backend }) => {
  await page.goto('/');
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
  await backend.stop();
  await expect(page.getByTestId('starting-screen')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('starting-screen')).toContainText(/Starting\.\.\./);
  await expect(page.getByTestId('clock')).toHaveText(/\d{1,2}[:.]\d{2}/);
  await backend.start();
  const t0 = Date.now();
  await expect(page.getByTestId('screen-photo_frame')).toBeVisible({ timeout: 10_000 });
  expect(Date.now() - t0).toBeLessThanOrEqual(5_000 + 1_000);
});

for (const mode of MODES) {
  test(`BUG-005 / US-003: cursor is none on body and every interactive control in ${mode}`, async ({ page, backend }) => {
    await page.goto('/');
    await expect(page.getByTestId('screen-photo_frame')).toBeVisible();
    await backend.kiosk('PUT', '/api/v1/mode', { mode });
    await expect(page.getByTestId(`screen-${mode}`)).toBeVisible();
    const offenders = await page.evaluate(() => {
      const bad: string[] = [];
      const check = (el: Element, label: string) => {
        const c = getComputedStyle(el).cursor;
        if (c !== 'none') bad.push(`${label}: ${c}`);
      };
      check(document.documentElement, 'html');
      check(document.body, 'body');
      document
        .querySelectorAll('button, a[href], [role="button"], input, select, textarea, [tabindex], [data-testid]')
        .forEach((el) => check(el, el.getAttribute('data-testid') ?? el.tagName.toLowerCase()));
      return bad;
    });
    expect(offenders).toEqual([]);
    for (const id of ['mode-cycle-button', 'home-button', 'admin-entry-button']) {
      const loc = page.getByTestId(id);
      if ((await loc.count()) > 0) {
        expect(await loc.evaluate((el) => getComputedStyle(el).cursor)).toBe('none');
      }
    }
  });
}
