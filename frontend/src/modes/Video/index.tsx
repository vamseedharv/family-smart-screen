import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function Video({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="video" timeZone={timeZone} tone="bg-zinc-900 text-neutral-50" />;
}
