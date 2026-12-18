import { useEffect, useState } from 'react';

function formatTime(now: Date, timeZone: string | undefined): string {
  try {
    return new Intl.DateTimeFormat('en-GB', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
      ...(timeZone ? { timeZone } : {}),
    }).format(now);
  } catch {
    // Unknown time zone name: fall back to the device's local time.
    return formatTime(now, undefined);
  }
}

/** Current local time as HH:mm in the device time zone from the snapshot (or the browser's). */
export function useClock(timeZone?: string): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => {
      setNow(new Date());
    }, 5000);
    return () => {
      clearInterval(id);
    };
  }, []);
  return formatTime(now, timeZone);
}
