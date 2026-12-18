import { useCallback, useEffect, useRef } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';

interface LongPressButtonProps {
  onLongPress: () => void;
  durationMs?: number;
  label: string;
  className?: string;
  testId?: string;
  disabled?: boolean;
  children: ReactNode;
}

/** A button that only fires after being held (pointer or Enter/Space) for `durationMs` (default 3 s). */
export function LongPressButton({
  onLongPress,
  durationMs = 3000,
  label,
  className,
  testId,
  disabled,
  children,
}: LongPressButtonProps) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const cancel = useCallback(() => {
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = null;
  }, []);

  const begin = useCallback(() => {
    if (timer.current !== null) return;
    timer.current = setTimeout(() => {
      timer.current = null;
      onLongPress();
    }, durationMs);
  }, [onLongPress, durationMs]);

  useEffect(() => cancel, [cancel]);

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) begin();
  };
  const onKeyUp = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'Enter' || event.key === ' ') cancel();
  };

  return (
    <button
      type="button"
      aria-label={label}
      data-testid={testId}
      disabled={disabled}
      className={className}
      onPointerDown={begin}
      onPointerUp={cancel}
      onPointerLeave={cancel}
      onPointerCancel={cancel}
      onKeyDown={onKeyDown}
      onKeyUp={onKeyUp}
      onBlur={cancel}
    >
      {children}
    </button>
  );
}
