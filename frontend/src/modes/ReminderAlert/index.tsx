import { ModeScreen } from '../../components/ModeScreen';
import type { ReminderAlert as ReminderAlertData } from '../../api/types';
import type { ModeScreenProps } from '../types';

interface ReminderAlertProps extends ModeScreenProps {
  /** The active alert, when the snapshot or a reminder.alert event has delivered one. */
  alert?: ReminderAlertData;
}

/**
 * Placeholder for the reminder alert. It pre-empts every other screen. Text is rendered as text
 * (SEC-19), so a title like "<b>x</b>" is shown literally. Acknowledge/snooze arrive in P3 (US-024).
 */
export function ReminderAlert({ timeZone, alert }: ReminderAlertProps) {
  return (
    <ModeScreen mode="reminder_alert" timeZone={timeZone} tone="bg-red-950 text-neutral-50">
      {alert ? (
        <div data-testid="alert-details" className="flex flex-col gap-[2vmin]">
          <p className="text-[clamp(1.75rem,6vmin,4.5rem)] font-medium">{alert.member.name}</p>
          <p className="text-[clamp(1.75rem,6vmin,4.5rem)]">{alert.title}</p>
        </div>
      ) : null}
    </ModeScreen>
  );
}
