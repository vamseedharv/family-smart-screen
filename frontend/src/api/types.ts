import type { components } from './schema';

/** Contract types, derived from openapi.yaml (src/api/schema.d.ts). */
export type Mode = components['schemas']['Mode'];
export type ModeState = components['schemas']['ModeState'];
export type ModeChangeRequest = components['schemas']['ModeChangeRequest'];
export type StateSnapshot = components['schemas']['StateSnapshot'];
export type ReminderAlert = components['schemas']['ReminderAlert'];
export type WsModeChanged = components['schemas']['WsModeChanged'];

export const MODES: readonly Mode[] = [
  'photo_frame',
  'night',
  'video',
  'music',
  'ask',
  'reminder_alert',
  'quiz',
  'admin',
];

export function isMode(value: unknown): value is Mode {
  return typeof value === 'string' && (MODES as readonly string[]).includes(value);
}

/** Modes that are the resting state of the device (ModeState.base). */
export function isBaseMode(mode: Mode): boolean {
  return mode === 'photo_frame' || mode === 'night';
}
