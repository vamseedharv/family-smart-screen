import { useCallback, useEffect, useRef } from 'react';
import { toKioskEvent } from '../api/events';
import type { KioskEvent } from '../api/events';
import { defaultSocketUrl, KioskSocket } from '../api/kioskSocket';

export interface UseWebSocketOptions {
  onEvent: (event: KioskEvent) => void;
  onDisconnect: () => void;
  url?: string;
}

/** Connects the kiosk socket for the lifetime of the component. Returns the throttled activity reporter. */
export function useWebSocket({ onEvent, onDisconnect, url }: UseWebSocketOptions): {
  sendActivity: (kind?: 'touch' | 'key') => void;
} {
  const socketRef = useRef<KioskSocket | null>(null);
  const handlers = useRef({ onEvent, onDisconnect });
  useEffect(() => {
    handlers.current = { onEvent, onDisconnect };
  });

  useEffect(() => {
    const socket = new KioskSocket({
      url: url ?? defaultSocketUrl(window.location),
      onFrame: (envelope) => {
        handlers.current.onEvent(toKioskEvent(envelope));
      },
      onDisconnect: () => {
        handlers.current.onDisconnect();
      },
    });
    socketRef.current = socket;
    socket.start();
    return () => {
      socket.stop();
      socketRef.current = null;
    };
  }, [url]);

  const sendActivity = useCallback((kind: 'touch' | 'key' = 'touch') => {
    socketRef.current?.sendActivity(kind);
  }, []);

  return { sendActivity };
}
