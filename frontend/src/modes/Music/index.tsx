import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function Music({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="music" timeZone={timeZone} tone="bg-indigo-950 text-neutral-50" />;
}
