import type { ComponentType } from 'react';
import type { Mode } from '../api/types';
import { Admin } from './Admin';
import { Ask } from './Ask';
import { Music } from './Music';
import { Night } from './Night';
import { PhotoFrame } from './PhotoFrame';
import { Quiz } from './Quiz';
import type { ModeScreenProps } from './types';
import { Video } from './Video';

/** Every mode except reminder_alert, which takes the alert as a prop and is rendered by the shell. */
export const MODE_SCREENS: Record<
  Exclude<Mode, 'reminder_alert'>,
  ComponentType<ModeScreenProps>
> = {
  photo_frame: PhotoFrame,
  night: Night,
  video: Video,
  music: Music,
  ask: Ask,
  quiz: Quiz,
  admin: Admin,
};
