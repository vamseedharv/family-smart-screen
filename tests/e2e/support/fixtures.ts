import { test as base, expect, type ConsoleMessage } from '@playwright/test';
import { Backend } from './backend.mjs';

export interface KioskApi {
  base: string;
  kiosk(method: string, path: string, body?: unknown): Promise<{ status: number; json: any }>;
  restart(): Promise<void>;
  stop(): Promise<void>;
  start(): Promise<void>;
}

export const MODES = ['photo_frame', 'night', 'video', 'music', 'ask', 'quiz', 'admin'] as const;

export const test = base.extend<{ consoleErrors: string[] }, { backend: KioskApi }>({
  backend: [
    async ({}, use) => {
      const b = new Backend();
      await b.start();
      await use(b as KioskApi);
      await b.stop();
    },
    { scope: 'worker', auto: true },
  ],
  consoleErrors: async ({ page }, use) => {
    const errors: string[] = [];
    page.on('console', (m: ConsoleMessage) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    page.on('pageerror', (e) => errors.push(String(e)));
    await use(errors);
  },
});

export { expect };
