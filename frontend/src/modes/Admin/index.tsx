import { ModeScreen } from '../../components/ModeScreen';
import { messages } from '../../i18n/messages';
import type { ModeScreenProps } from '../types';

/**
 * P1 Admin placeholder (US-003): title, time and "Locked" only. No settings, data or input fields,
 * and no /api/v1/admin/* calls (SEC-02). The PIN pad arrives with US-094.
 */
export function Admin({ timeZone }: ModeScreenProps) {
  return (
    <ModeScreen mode="admin" timeZone={timeZone} tone="bg-neutral-900 text-neutral-50">
      <p data-testid="admin-locked" className="text-[clamp(1.5rem,5vmin,3.5rem)] text-neutral-300">
        {messages.admin.locked}
      </p>
    </ModeScreen>
  );
}
