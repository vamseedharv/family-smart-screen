import { useEffect } from 'react';

/** SEC-26: no context menu, text selection or drag-and-drop on any kiosk screen. */
export function useKioskLockdown(): void {
  useEffect(() => {
    const block = (event: Event) => {
      event.preventDefault();
    };
    const events = ['contextmenu', 'selectstart', 'dragstart'] as const;
    for (const name of events) document.addEventListener(name, block);
    return () => {
      for (const name of events) document.removeEventListener(name, block);
    };
  }, []);
}
