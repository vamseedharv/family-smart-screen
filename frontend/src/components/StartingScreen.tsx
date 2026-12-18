import { useClock } from '../hooks/useClock';
import { messages } from '../i18n/messages';

/** Shown while the backend is unreachable or no snapshot has arrived yet (US-003). */
export function StartingScreen() {
  const time = useClock();
  return (
    <section
      aria-labelledby="starting-heading"
      data-testid="starting-screen"
      className="flex h-full w-full flex-col items-center justify-center gap-[3vmin] bg-neutral-950 px-[4vmin] text-center text-neutral-50"
    >
      <h1
        id="starting-heading"
        className="text-[clamp(3rem,12vmin,9rem)] leading-none font-semibold"
      >
        {messages.starting.title}
      </h1>
      <p
        data-testid="clock"
        className="text-[clamp(2rem,8vmin,6rem)] leading-none font-light tabular-nums"
      >
        <time>{time}</time>
      </p>
      <p role="status" className="text-[clamp(1.25rem,3vmin,2rem)] text-neutral-400">
        {messages.starting.hint}
      </p>
    </section>
  );
}
