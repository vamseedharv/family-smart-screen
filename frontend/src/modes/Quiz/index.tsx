import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function Quiz({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="quiz" timeZone={timeZone} tone="bg-purple-950 text-neutral-50" />;
}
