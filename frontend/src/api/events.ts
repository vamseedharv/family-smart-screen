import { isMode } from './types';
import type { ReminderAlert, StateSnapshot, WsModeChanged } from './types';

/** WsEnvelope (openapi.yaml). Payload schemas are checked per event type in toKioskEvent. */
export interface Envelope {
  v: 1;
  type: string;
  id: string;
  seq?: number;
  boot_id?: string;
  ts: string;
  correlation_id?: string | null;
  payload: Record<string, unknown>;
}

export type KioskEvent =
  | { type: 'state.snapshot'; payload: StateSnapshot }
  | { type: 'mode.changed'; payload: WsModeChanged }
  | { type: 'reminder.alert'; payload: ReminderAlert }
  | { type: 'ping' }
  | { type: 'ignored'; name: string };

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Parses one text frame. Returns null for anything that is not a v1 WsEnvelope (dropped by the client). */
export function parseEnvelope(raw: unknown): Envelope | null {
  if (typeof raw !== 'string') return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(data)) return null;
  const { v, type, id, seq, boot_id: bootId, ts, correlation_id: correlationId, payload } = data;
  if (v !== 1 || typeof type !== 'string' || typeof id !== 'string' || typeof ts !== 'string') {
    return null;
  }
  if (!isRecord(payload)) return null;
  const envelope: Envelope = { v: 1, type, id, ts, payload };
  if (typeof seq === 'number') envelope.seq = seq;
  if (typeof bootId === 'string') envelope.boot_id = bootId;
  if (typeof correlationId === 'string' || correlationId === null) {
    envelope.correlation_id = correlationId;
  }
  return envelope;
}

function isModeStateLike(value: unknown): boolean {
  return isRecord(value) && isMode(value['mode']) && Array.isArray(value['stack']);
}

/** Maps an envelope to a typed event. Malformed payloads of known types become `ignored`. */
export function toKioskEvent(envelope: Envelope): KioskEvent {
  const { type, payload } = envelope;
  switch (type) {
    case 'state.snapshot':
      if (isModeStateLike(payload['mode'])) {
        return { type, payload: payload as unknown as StateSnapshot };
      }
      return { type: 'ignored', name: type };
    case 'mode.changed':
      if (isMode(payload['mode']) && Array.isArray(payload['stack'])) {
        return { type, payload: payload as unknown as WsModeChanged };
      }
      return { type: 'ignored', name: type };
    case 'reminder.alert':
      if (typeof payload['reminder_id'] === 'number' && typeof payload['title'] === 'string') {
        return { type, payload: payload as unknown as ReminderAlert };
      }
      return { type: 'ignored', name: type };
    case 'ping':
      return { type };
    default:
      return { type: 'ignored', name: type };
  }
}
