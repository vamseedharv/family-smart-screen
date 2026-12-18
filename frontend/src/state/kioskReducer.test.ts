import { makeSnapshot } from '../test/fakes';
import { initialKioskState, kioskReducer } from './kioskReducer';
import type { ReminderAlert } from '../api/types';

const alert = (id: number): ReminderAlert => ({
  reminder_id: id,
  member: { id: 1, name: 'Amma' },
  title: 'Tablet',
  priority: 'critical',
  attempt: 1,
  max_attempts: 3,
  text: 'Take your tablet',
  lang: 'en',
  status: 'active',
});

describe('kioskReducer', () => {
  const live = kioskReducer(initialKioskState, {
    type: 'event',
    event: { type: 'state.snapshot', payload: makeSnapshot('night') },
  });

  it('replaces all state with a snapshot', () => {
    expect(live.snapshot?.mode.mode).toBe('night');
  });

  it('ignores mode.changed before a snapshot', () => {
    const next = kioskReducer(initialKioskState, {
      type: 'event',
      event: {
        type: 'mode.changed',
        payload: { mode: 'music', previous: 'night', reason: 'api', stack: [] },
      },
    });
    expect(next).toBe(initialKioskState);
  });

  it('applies mode.changed and tracks the stack', () => {
    const next = kioskReducer(live, {
      type: 'event',
      event: {
        type: 'mode.changed',
        payload: {
          mode: 'reminder_alert',
          previous: 'night',
          reason: 'reminder',
          stack: ['night'],
        },
      },
    });
    expect(next.snapshot?.mode).toMatchObject({ mode: 'reminder_alert', stack: ['night'] });
  });

  it('upserts alerts and clears them when the alert mode ends', () => {
    let state = kioskReducer(live, {
      type: 'event',
      event: {
        type: 'mode.changed',
        payload: { mode: 'reminder_alert', previous: 'night', reason: 'reminder', stack: [] },
      },
    });
    state = kioskReducer(state, {
      type: 'event',
      event: { type: 'reminder.alert', payload: alert(1) },
    });
    state = kioskReducer(state, {
      type: 'event',
      event: { type: 'reminder.alert', payload: { ...alert(1), attempt: 2 } },
    });
    expect(state.snapshot?.active_alerts).toHaveLength(1);
    expect(state.snapshot?.active_alerts[0]?.attempt).toBe(2);
    state = kioskReducer(state, {
      type: 'event',
      event: {
        type: 'mode.changed',
        payload: { mode: 'night', previous: 'reminder_alert', reason: 'resolved', stack: [] },
      },
    });
    expect(state.snapshot?.active_alerts).toEqual([]);
  });

  it('returns to the Starting state on disconnect', () => {
    expect(kioskReducer(live, { type: 'disconnected' }).snapshot).toBeNull();
  });
});
