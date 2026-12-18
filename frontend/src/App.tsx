import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import { Controls } from './components/Controls';
import { StartingScreen } from './components/StartingScreen';
import { useKiosk } from './hooks/useKiosk';
import { useKioskLockdown } from './hooks/useKioskLockdown';
import { useModeActions } from './hooks/useModeActions';
import { MODE_SCREENS } from './modes';
import { ReminderAlert } from './modes/ReminderAlert';

const FADE = { duration: 0.15 } as const;

/** Kiosk shell: renders whichever mode the backend reports; the Starting screen until a snapshot arrives. */
export default function App() {
  useKioskLockdown();
  const { state, applyModeState } = useKiosk();
  const actions = useModeActions(applyModeState);
  const { snapshot } = state;
  const mode = snapshot?.mode.mode;
  const timeZone = snapshot?.timezone;

  let screen;
  if (!snapshot || !mode) {
    screen = <StartingScreen />;
  } else if (mode === 'reminder_alert') {
    // Pre-empts everything: no other screen and no controls while an alert is shown.
    screen = <ReminderAlert timeZone={timeZone} alert={snapshot.active_alerts[0]} />;
  } else {
    const Screen = MODE_SCREENS[mode];
    screen = <Screen timeZone={timeZone} />;
  }

  return (
    <MotionConfig reducedMotion="user">
      <main className="fixed inset-0 cursor-none overflow-hidden bg-black text-neutral-50 select-none">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={snapshot ? (mode ?? 'starting') : 'starting'}
            className="h-full w-full"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={FADE}
          >
            {screen}
          </motion.div>
        </AnimatePresence>
        {snapshot && mode !== 'reminder_alert' ? (
          <Controls
            mode={mode ?? 'photo_frame'}
            pending={actions.pending}
            error={actions.error}
            onCycle={actions.cycle}
            onHome={actions.home}
            onEnterAdmin={actions.enterAdmin}
          />
        ) : null}
      </main>
    </MotionConfig>
  );
}
