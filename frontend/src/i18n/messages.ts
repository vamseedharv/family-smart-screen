import type { Mode } from '../api/types';

/** Central message catalogue (English only in P1; ta/te arrive with the i18n story). */
export const messages = {
  app: { name: 'Family Companion' },
  starting: { title: 'Starting...', hint: 'The device is getting ready' },
  modes: {
    photo_frame: 'Photo Frame',
    night: 'Night',
    video: 'Video',
    music: 'Music',
    ask: 'Ask',
    reminder_alert: 'Reminder',
    quiz: 'Quiz',
    admin: 'Admin',
  } satisfies Record<Mode, string>,
  admin: { locked: 'Locked' },
  reminder: { attempt: 'Reminder' },
  controls: {
    label: 'Screen controls',
    mode: 'Mode',
    home: 'Home',
    exit: 'Exit',
    settings: 'Settings',
    settingsHint: 'Press and hold for 3 seconds',
  },
  errors: {
    generic: 'Something went wrong. Please try again.',
    cycleBlocked: 'Please answer the reminder first.',
  },
} as const;

export function modeLabel(mode: Mode): string {
  return messages.modes[mode];
}
