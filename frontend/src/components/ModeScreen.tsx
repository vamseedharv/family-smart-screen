import type { ReactNode } from 'react';
import type { Mode } from '../api/types';
import { useClock } from '../hooks/useClock';
import { modeLabel } from '../i18n/messages';

interface ModeScreenProps {
  mode: Mode;
  timeZone?: string;
  /** Tailwind classes for the background / text colour of this mode. */
  tone: string;
  children?: ReactNode;
}

/** Shared placeholder layout: mode name in large text, the current time, optional extra content. */
export function ModeScreen({ mode, timeZone, tone, children }: ModeScreenProps) {
  const time = useClock(timeZone);
  const headingId = `mode-heading-${mode}`;
  return (
    <section
      aria-labelledby={headingId}
      data-testid={`screen-${mode}`}
      className={`flex h-full w-full flex-col items-center justify-center gap-[3vmin] px-[4vmin] text-center ${tone}`}
    >
      <h1 id={headingId} className="text-[clamp(3rem,12vmin,9rem)] leading-none font-semibold">
        {modeLabel(mode)}
      </h1>
      <p
        data-testid="clock"
        className="text-[clamp(2rem,8vmin,6rem)] leading-none font-light tabular-nums"
      >
        <time>{time}</time>
      </p>
      {children}
    </section>
  );
}
