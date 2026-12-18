import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function Ask({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="ask" timeZone={timeZone} tone="bg-teal-950 text-neutral-50" />;
}
