import { useCallback, useEffect, useReducer } from 'react';
import type { ModeState } from '../api/types';
import { initialKioskState, kioskReducer } from '../state/kioskReducer';
import type { KioskState } from '../state/kioskReducer';
import { useWebSocket } from './useWebSocket';

/** Server-driven kiosk state plus activity reporting (touch and key presses -> ui.activity). */
export function useKiosk(url?: string): {
  state: KioskState;
  applyModeState: (modeState: ModeState) => void;
} {
  const [state, dispatch] = useReducer(kioskReducer, initialKioskState);
  const { sendActivity } = useWebSocket({
    url,
    onEvent: (event) => {
      dispatch({ type: 'event', event });
    },
    onDisconnect: () => {
      dispatch({ type: 'disconnected' });
    },
  });

  useEffect(() => {
    const onPointer = () => {
      sendActivity('touch');
    };
    const onKey = () => {
      sendActivity('key');
    };
    window.addEventListener('pointerdown', onPointer, { passive: true });
    window.addEventListener('keydown', onKey, { passive: true });
    return () => {
      window.removeEventListener('pointerdown', onPointer);
      window.removeEventListener('keydown', onKey);
    };
  }, [sendActivity]);

  const applyModeState = useCallback((modeState: ModeState) => {
    dispatch({ type: 'mode_state', modeState });
  }, []);

  return { state, applyModeState };
}
