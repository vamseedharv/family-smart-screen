import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, modeApi } from '../api/client';
import type { ModeState } from '../api/types';
import { messages } from '../i18n/messages';

const ERROR_VISIBLE_MS = 5000;

/** REST mode controls with double-submit protection and a transient error message. */
export function useModeActions(onModeState: (modeState: ModeState) => void): {
  pending: boolean;
  error: string | null;
  cycle: () => void;
  home: () => void;
  enterAdmin: () => void;
} {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  useEffect(() => {
    if (error === null) return;
    const id = setTimeout(() => {
      setError(null);
    }, ERROR_VISIBLE_MS);
    return () => {
      clearTimeout(id);
    };
  }, [error]);

  const run = useCallback(
    (call: () => Promise<ModeState>) => {
      if (inFlight.current) return;
      inFlight.current = true;
      setPending(true);
      setError(null);
      call()
        .then(onModeState)
        .catch((cause: unknown) => {
          const blocked = cause instanceof ApiError && cause.status === 409;
          setError(blocked ? messages.errors.cycleBlocked : messages.errors.generic);
        })
        .finally(() => {
          inFlight.current = false;
          setPending(false);
        });
    },
    [onModeState],
  );

  return {
    pending,
    error,
    cycle: useCallback(() => {
      run(modeApi.cycle);
    }, [run]),
    home: useCallback(() => {
      run(modeApi.home);
    }, [run]),
    enterAdmin: useCallback(() => {
      run(() => modeApi.set('admin', 'touch'));
    }, [run]),
  };
}
