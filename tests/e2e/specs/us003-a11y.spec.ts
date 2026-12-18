// WCAG 2.2 AA scan of the placeholder screens (TEST-PLAN section 2). Needs @axe-core/playwright (devDependency).
import { test, expect, MODES } from '../support/fixtures';

const AXE = '@axe-core/playwright';

test.beforeEach(async ({ backend }) => {
  await backend.kiosk('PUT', '/api/v1/dev/sim/clock', { offset_seconds: 0 });
  await backend.kiosk('POST', '/api/v1/mode/home');
});

for (const mode of MODES) {
  test(`axe: ${mode} has no serious or critical violations`, async ({ page, backend }) => {
    let AxeBuilder: any;
    try {
      AxeBuilder = (await import(AXE as string)).default;
    } catch {
      test.skip(true, '@axe-core/playwright not installed: run `npm --prefix tests/e2e install`');
    }
    await page.goto('/');
    await backend.kiosk('PUT', '/api/v1/mode', { mode });
    await expect(page.getByTestId(`screen-${mode}`)).toBeVisible();
    const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
    const bad = result.violations.filter((v: any) => ['serious', 'critical'].includes(v.impact));
    expect(bad.map((v: any) => `${v.id}: ${v.help}`)).toEqual([]);
  });
}
