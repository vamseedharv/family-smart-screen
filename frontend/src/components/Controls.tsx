import { messages } from '../i18n/messages';
import { isBaseMode } from '../api/types';
import type { Mode } from '../api/types';
import { LongPressButton } from './LongPressButton';

interface ControlsProps {
  mode: Mode;
  pending: boolean;
  error: string | null;
  onCycle: () => void;
  onHome: () => void;
  onEnterAdmin: () => void;
}

const BUTTON =
  'min-h-20 min-w-32 rounded-2xl border-2 border-neutral-500 bg-neutral-800/90 px-8 text-2xl font-semibold text-neutral-50 select-none ' +
  'focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-white active:bg-neutral-600 disabled:opacity-50';

/** MODE cycle, Home/Exit and the 3 s long-press Settings entry (A-21). Not rendered during a reminder alert. */
export function Controls({ mode, pending, error, onCycle, onHome, onEnterAdmin }: ControlsProps) {
  const showHome = !isBaseMode(mode);
  return (
    <nav
      aria-label={messages.controls.label}
      className="pointer-events-none fixed inset-x-0 bottom-0 z-10 flex flex-col items-center gap-3 p-[2vmin]"
    >
      {error ? (
        <p
          role="alert"
          data-testid="control-error"
          className="pointer-events-auto rounded-xl bg-red-900 px-6 py-3 text-xl text-white"
        >
          {error}
        </p>
      ) : null}
      <div className="pointer-events-auto flex flex-wrap items-center justify-center gap-4">
        <button
          type="button"
          data-testid="mode-cycle-button"
          className={BUTTON}
          disabled={pending}
          onClick={onCycle}
        >
          {messages.controls.mode}
        </button>
        {showHome ? (
          <button
            type="button"
            data-testid="home-button"
            className={BUTTON}
            disabled={pending}
            onClick={onHome}
          >
            {mode === 'admin' ? messages.controls.exit : messages.controls.home}
          </button>
        ) : null}
        {mode !== 'admin' ? (
          <LongPressButton
            testId="admin-entry-button"
            label={`${messages.controls.settings}. ${messages.controls.settingsHint}`}
            className={BUTTON}
            disabled={pending}
            onLongPress={onEnterAdmin}
          >
            {messages.controls.settings}
          </LongPressButton>
        ) : null}
      </div>
    </nav>
  );
}
