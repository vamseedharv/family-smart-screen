import type { KioskEvent } from '../api/events';
import type { ModeState, StateSnapshot } from '../api/types';

/**
 * The UI is a projection of server state (websocket-events.md section 3 rule 2). `snapshot === null`
 * means "not connected / no snapshot yet": the kiosk shows the Starting clock screen.
 */
export interface KioskState {
  snapshot: StateSnapshot | null;
}

export type KioskAction =
  | { type: 'disconnected' }
  | { type: 'event'; event: KioskEvent }
  /** ModeState returned by a successful REST call (setMode, cycleMode, goHome). */
  | { type: 'mode_state'; modeState: ModeState };

export const initialKioskState: KioskState = { snapshot: null };

export function kioskReducer(state: KioskState, action: KioskAction): KioskState {
  switch (action.type) {
    case 'disconnected':
      return initialKioskState;
    case 'mode_state':
      if (!state.snapshot) return state;
      return { snapshot: { ...state.snapshot, mode: action.modeState } };
    case 'event':
      return applyEvent(state, action.event);
  }
}

function applyEvent(state: KioskState, event: KioskEvent): KioskState {
  switch (event.type) {
    case 'state.snapshot':
      // Replaces all local state.
      return { snapshot: event.payload };
    case 'mode.changed': {
      const { snapshot } = state;
      if (!snapshot) return state;
      const { mode, stack } = event.payload;
      const leavingAlert = snapshot.mode.mode === 'reminder_alert' && mode !== 'reminder_alert';
      return {
        snapshot: {
          ...snapshot,
          mode: { ...snapshot.mode, mode, stack },
          active_alerts: leavingAlert ? [] : snapshot.active_alerts,
        },
      };
    }
    case 'reminder.alert': {
      const { snapshot } = state;
      if (!snapshot) return state;
      const others = snapshot.active_alerts.filter(
        (alert) => alert.reminder_id !== event.payload.reminder_id,
      );
      return { snapshot: { ...snapshot, active_alerts: [...others, event.payload] } };
    }
    case 'ping':
    case 'ignored':
      return state;
  }
}
