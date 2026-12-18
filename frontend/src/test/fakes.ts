import type { StateSnapshot } from '../api/types';

/** Minimal WebSocket double. Tests drive it with open(), receive() and serverClose(). */
export class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  static reset(): void {
    FakeWebSocket.instances = [];
  }
  static get last(): FakeWebSocket {
    const socket = FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
    if (!socket) throw new Error('no socket was created');
    return socket;
  }

  readyState = 0;
  sent: Record<string, unknown>[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(JSON.parse(data) as Record<string, unknown>);
  }
  close(): void {
    this.readyState = 3;
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }
  receiveRaw(data: unknown): void {
    this.onmessage?.({ data });
  }
  receive(
    type: string,
    payload: Record<string, unknown>,
    extra: Record<string, unknown> = {},
  ): void {
    this.receiveRaw(
      JSON.stringify({
        v: 1,
        type,
        id: '01JF0Y6Q3V8K2C9T4N7B5R1M0Z',
        ts: '2026-12-10T06:30:00.000Z',
        boot_id: 'boot-1',
        seq: 1,
        payload,
        ...extra,
      }),
    );
  }
  serverClose(): void {
    this.readyState = 3;
    this.onclose?.();
  }
  sentOfType(type: string): Record<string, unknown>[] {
    return this.sent.filter((frame) => frame['type'] === type);
  }
}

export function makeSnapshot(
  mode: StateSnapshot['mode']['mode'] = 'photo_frame',
  overrides: Partial<StateSnapshot> = {},
): StateSnapshot {
  return {
    mode: {
      mode,
      base: 'photo_frame',
      stack: [],
      inactivity_deadline: null,
    },
    night: { active: false, brightness: 1 },
    dnd: false,
    mic: { available: false, capturing: false, muted: false },
    active_alerts: [],
    voice_state: 'idle',
    capabilities: {} as StateSnapshot['capabilities'],
    server_time: '2026-12-10T06:30:00.000Z',
    timezone: 'Asia/Kolkata',
    settings_version: 1,
    boot_id: 'boot-1',
    seq: 1,
    ...overrides,
  };
}
