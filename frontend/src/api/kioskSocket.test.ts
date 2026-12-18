import { afterEach, beforeEach, vi } from 'vitest';
import type { Envelope } from './events';
import {
  ACTIVITY_MIN_INTERVAL_MS,
  BACKOFF_MS,
  KioskSocket,
  SILENCE_TIMEOUT_MS,
} from './kioskSocket';
import { FakeWebSocket, makeSnapshot } from '../test/fakes';

function setup() {
  const frames: Envelope[] = [];
  const onDisconnect = vi.fn();
  const socket = new KioskSocket({
    url: 'ws://localhost/ws?client=kiosk',
    onFrame: (e) => {
      frames.push(e);
    },
    onDisconnect,
    createSocket: (url) => new FakeWebSocket(url) as unknown as WebSocket,
    random: () => 0.5, // jitter factor 1.0
  });
  return { socket, frames, onDisconnect };
}

const snapshot = (extra: Record<string, unknown> = {}) => {
  FakeWebSocket.last.receive('state.snapshot', { ...makeSnapshot('night') }, extra);
};

describe('KioskSocket', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.reset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('connects as kiosk, says hello and delivers the snapshot first', () => {
    const { socket, frames } = setup();
    socket.start();
    const ws = FakeWebSocket.last;
    expect(ws.url).toContain('/ws?client=kiosk');
    ws.open();
    expect(ws.sentOfType('hello')[0]).toMatchObject({ v: 1, payload: { client: 'kiosk' } });
    ws.receive('mode.changed', { mode: 'music', previous: 'night', reason: 'api', stack: [] });
    expect(frames).toHaveLength(0); // ignored until the snapshot
    snapshot();
    expect(frames.map((f) => f.type)).toEqual(['state.snapshot']);
    socket.stop();
  });

  it('answers ping with pong and drops malformed frames', () => {
    const { socket, frames } = setup();
    socket.start();
    const ws = FakeWebSocket.last;
    ws.open();
    ws.receive('ping', {});
    ws.receiveRaw('garbage');
    expect(ws.sentOfType('pong')).toHaveLength(1);
    expect(frames).toHaveLength(0);
    socket.stop();
  });

  it('reconnects with 250, 500, 1000, 2000, 2000 ms backoff and resets after a snapshot', () => {
    const { socket, onDisconnect } = setup();
    socket.start();
    const expected = [...BACKOFF_MS, 2000];
    for (const delay of expected) {
      const count = FakeWebSocket.instances.length;
      FakeWebSocket.last.serverClose();
      vi.advanceTimersByTime(delay - 1);
      expect(FakeWebSocket.instances).toHaveLength(count);
      vi.advanceTimersByTime(1);
      expect(FakeWebSocket.instances).toHaveLength(count + 1);
    }
    expect(onDisconnect).toHaveBeenCalledTimes(expected.length);
    FakeWebSocket.last.open();
    snapshot();
    const count = FakeWebSocket.instances.length;
    FakeWebSocket.last.serverClose();
    vi.advanceTimersByTime(250);
    expect(FakeWebSocket.instances).toHaveLength(count + 1);
    socket.stop();
  });

  it('applies the snapshot of every reconnect', () => {
    const { socket, frames } = setup();
    socket.start();
    FakeWebSocket.last.open();
    snapshot();
    FakeWebSocket.last.serverClose();
    vi.advanceTimersByTime(250);
    FakeWebSocket.last.open();
    snapshot({ boot_id: 'boot-2' });
    expect(frames.filter((f) => f.type === 'state.snapshot')).toHaveLength(2);
    socket.stop();
  });

  it('resyncs (reconnects for a new snapshot) on a new boot_id or a seq that goes backwards', () => {
    const { socket, frames, onDisconnect } = setup();
    socket.start();
    FakeWebSocket.last.open();
    snapshot({ seq: 10 });
    FakeWebSocket.last.receive(
      'mode.changed',
      { mode: 'music', previous: 'night', reason: 'api', stack: [] },
      { seq: 11 },
    );
    expect(frames).toHaveLength(2);

    FakeWebSocket.last.receive(
      'mode.changed',
      { mode: 'ask', previous: 'music', reason: 'api', stack: [] },
      { seq: 3 },
    );
    expect(frames).toHaveLength(2);
    expect(onDisconnect).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(0);
    expect(FakeWebSocket.instances).toHaveLength(2);

    FakeWebSocket.last.open();
    snapshot({ seq: 1 });
    FakeWebSocket.last.receive(
      'mode.changed',
      { mode: 'ask', previous: 'night', reason: 'api', stack: [] },
      { seq: 2, boot_id: 'boot-9' },
    );
    expect(onDisconnect).toHaveBeenCalledTimes(2);
    socket.stop();
  });

  it('treats 45 s of silence as a disconnect', () => {
    const { socket, onDisconnect } = setup();
    socket.start();
    FakeWebSocket.last.open();
    snapshot();
    vi.advanceTimersByTime(SILENCE_TIMEOUT_MS);
    expect(onDisconnect).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(300);
    expect(FakeWebSocket.instances).toHaveLength(2);
    socket.stop();
  });

  it('throttles ui.activity to one per 10 s (leading, then one trailing)', () => {
    const { socket } = setup();
    socket.start();
    const ws = FakeWebSocket.last;
    ws.open();
    socket.sendActivity('touch'); // before the snapshot: not sent
    expect(ws.sentOfType('ui.activity')).toHaveLength(0);
    snapshot();
    socket.sendActivity('touch');
    expect(ws.sentOfType('ui.activity')).toHaveLength(1);
    for (let i = 0; i < 50; i += 1) socket.sendActivity('touch');
    expect(ws.sentOfType('ui.activity')).toHaveLength(1);
    vi.advanceTimersByTime(ACTIVITY_MIN_INTERVAL_MS - 1);
    expect(ws.sentOfType('ui.activity')).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(ws.sentOfType('ui.activity')).toHaveLength(2);
    expect(ACTIVITY_MIN_INTERVAL_MS).toBeGreaterThanOrEqual(10_000);
    vi.advanceTimersByTime(60_000);
    expect(ws.sentOfType('ui.activity')).toHaveLength(2);
    socket.stop();
  });

  it('stops reconnecting after stop()', () => {
    const { socket } = setup();
    socket.start();
    FakeWebSocket.last.serverClose();
    socket.stop();
    vi.advanceTimersByTime(10_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});
