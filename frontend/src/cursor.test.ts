import { readFileSync } from 'node:fs';
import { join } from 'node:path';

// Vitest runs with `css: false`, so the stylesheet is read as text (cwd is the frontend package root).
const css = readFileSync(join(process.cwd(), 'src', 'index.css'), 'utf8');

describe('kiosk cursor (US-003, U-4)', () => {
  it('hides the cursor on every element, including buttons, with an unlayered important rule', () => {
    expect(css).toMatch(/\*\s*,\s*\*::before\s*,\s*\*::after\s*\{[^}]*cursor:\s*none\s*!important/);
  });

  it('never sets a visible cursor (pointer, default, ...) in app CSS', () => {
    const values = [...css.matchAll(/cursor:\s*([a-z-]+)/g)].map((m) => m[1]);
    expect(values.length).toBeGreaterThan(0);
    expect(values.every((v) => v === 'none')).toBe(true);
  });
});
