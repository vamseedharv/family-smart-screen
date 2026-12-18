import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function Night({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="night" timeZone={timeZone} tone="bg-black text-amber-500" />;
}
