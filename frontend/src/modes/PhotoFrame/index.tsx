import { ModeScreen } from '../../components/ModeScreen';
import type { ModeScreenProps } from '../types';

/** Placeholder until this mode's phase ships. */
export function PhotoFrame({ timeZone }: ModeScreenProps) {
  return <ModeScreen mode="photo_frame" timeZone={timeZone} tone="bg-slate-900 text-neutral-50" />;
}
