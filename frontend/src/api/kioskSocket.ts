import { parseEnvelope } from './events';
import type { Envelope } from './events';

/** Reconnect delays in ms (websocket-events.md section 3): 250, 500, 1000, 2000, 2000 ... +-20 % jitter. */
export const BACKOFF_MS = [250, 500, 1000, 2000] as const;
/** The server pings every 20 s; 45 s of silence counts as disconnected. */
export const SILENCE_TIMEOUT_MS = 45_000;
/** ui.activity: the server accepts at most one per 10 s (ADR-028 D4); a margin absorbs network jitter. */
export const ACTIVITY_MIN_INTERVAL_MS = 10_500;

/** WebSocket.OPEN (a constant so test doubles need not define the static). */
const WS_OPEN = 1;
const CROCKFORD = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';

/** 26-char ULID-shaped id for client frames. */
export function newId(now: number = Date.now()): string {
  let time = '';
  let rest = now;
  for (let i = 0; i < 10; i += 1) {
    time = (CROCKFORD[rest % 32] ?? '0') + time;
    rest = Math.floor(rest / 32);
  }
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  let random = '';
  for (const byte of bytes) random += CROCKFORD[byte % 32] ?? '0';
  return time + random;
}

export function defaultSocketUrl(location: Pick<Location, 'protocol' | 'host'>): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  return `${scheme}://${location.host}/ws?client=kiosk`;
}

export interface KioskSocketOptions {
  url: string;
  /** Called for every valid frame after ordering checks. The first frame of a connection is state.snapshot. */
  onFrame: (envelope: Envelope) => void;
  /** Called when a connection is lost (or a resync tears it down). The UI shows "Starting...". */
  onDisconnect: () => void;
  createSocket?: (url: string) => WebSocket;
  random?: () => number;
}

/**
 * Kiosk side of /ws: versioned envelopes, snapshot-first, reconnect with capped backoff, resync on a new
 * boot_id or a seq that goes backwards, pong replies, 45 s silence watchdog and throttled ui.activity.
 */
export class KioskSocket {
  private readonly options: KioskSocketOptions;
  private socket: WebSocket | null = null;
  private stopped = true;
  private attempt = 0;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private silenceTimer: ReturnType<typeof setTimeout> | null = null;
  private activityTimer: ReturnType<typeof setTimeout> | null = null;
  private snapshotSeen = false;
  private lastBootId: string | null = null;
  private lastSeq: number | null = null;
  private lastActivityAt = Number.NEGATIVE_INFINITY;

  constructor(options: KioskSocketOptions) {
    this.options = options;
  }

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.clearTimers();
    this.detach();
  }

  /** Reports touch/key activity. Leading edge immediately, then at most one frame per window (trailing). */
  sendActivity(kind: 'touch' | 'key' = 'touch'): void {
    if (this.socket?.readyState !== WS_OPEN || !this.snapshotSeen) return;
    const elapsed = Date.now() - this.lastActivityAt;
    if (elapsed >= ACTIVITY_MIN_INTERVAL_MS) {
      this.lastActivityAt = Date.now();
      this.send('ui.activity', { kind });
    } else if (this.activityTimer === null) {
      this.activityTimer = setTimeout(() => {
        this.activityTimer = null;
        this.sendActivity(kind);
      }, ACTIVITY_MIN_INTERVAL_MS - elapsed);
    }
  }

  private connect(): void {
    if (this.stopped) return;
    const create = this.options.createSocket ?? ((url: string) => new WebSocket(url));
    let socket: WebSocket;
    try {
      socket = create(this.options.url);
    } catch {
      this.handleLoss();
      return;
    }
    this.socket = socket;
    this.snapshotSeen = false;
    socket.onopen = () => {
      this.lastActivityAt = Number.NEGATIVE_INFINITY;
      this.armSilenceTimer();
      this.send('hello', {
        client: 'kiosk',
        last_boot_id: this.lastBootId,
        last_seq: this.lastSeq,
      });
    };
    socket.onmessage = (event: MessageEvent) => {
      this.armSilenceTimer();
      this.handleMessage(event.data);
    };
    socket.onclose = () => {
      if (this.socket === socket) this.handleLoss();
    };
    socket.onerror = () => {
      // A close event follows; reconnect is handled there.
    };
  }

  private handleMessage(raw: unknown): void {
    const envelope = parseEnvelope(raw);
    if (envelope === null) return;
    if (envelope.type === 'ping') {
      this.send('pong', {});
      return;
    }
    if (envelope.type === 'state.snapshot') {
      this.snapshotSeen = true;
      this.attempt = 0;
      this.lastBootId = envelope.boot_id ?? null;
      this.lastSeq = envelope.seq ?? null;
      this.options.onFrame(envelope);
      return;
    }
    // Delivery is at-most-once and the first frame is always the snapshot: ignore anything before it.
    if (!this.snapshotSeen) return;
    const newBoot =
      envelope.boot_id !== undefined &&
      this.lastBootId !== null &&
      envelope.boot_id !== this.lastBootId;
    const seqBackwards =
      envelope.seq !== undefined && this.lastSeq !== null && envelope.seq < this.lastSeq;
    if (newBoot || seqBackwards) {
      // Discard local state and take the next snapshot: reconnecting is the only way to get one.
      this.resync();
      return;
    }
    if (envelope.seq !== undefined) this.lastSeq = envelope.seq;
    this.options.onFrame(envelope);
  }

  private resync(): void {
    this.detach();
    this.attempt = 0;
    this.options.onDisconnect();
    this.scheduleReconnect(0);
  }

  private handleLoss(): void {
    this.detach();
    this.options.onDisconnect();
    this.scheduleReconnect();
  }

  private scheduleReconnect(delayOverride?: number): void {
    if (this.stopped || this.reconnectTimer !== null) return;
    const base = BACKOFF_MS[Math.min(this.attempt, BACKOFF_MS.length - 1)] ?? 2000;
    const random = this.options.random ?? Math.random;
    const jitter = 1 + (random() * 0.4 - 0.2);
    const delay = delayOverride ?? Math.round(base * jitter);
    this.attempt += 1;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);
  }

  private armSilenceTimer(): void {
    if (this.silenceTimer !== null) clearTimeout(this.silenceTimer);
    this.silenceTimer = setTimeout(() => {
      this.silenceTimer = null;
      this.handleLoss();
    }, SILENCE_TIMEOUT_MS);
  }

  private send(type: string, payload: Record<string, unknown>): void {
    if (this.socket?.readyState !== WS_OPEN) return;
    const frame = { v: 1, type, id: newId(), ts: new Date().toISOString(), payload };
    this.socket.send(JSON.stringify(frame));
  }

  private detach(): void {
    if (this.silenceTimer !== null) clearTimeout(this.silenceTimer);
    this.silenceTimer = null;
    if (this.activityTimer !== null) clearTimeout(this.activityTimer);
    this.activityTimer = null;
    const socket = this.socket;
    this.socket = null;
    this.snapshotSeen = false;
    if (socket) {
      socket.onopen = null;
      socket.onmessage = null;
      socket.onclose = null;
      socket.onerror = null;
      try {
        socket.close();
      } catch {
        // Already closed.
      }
    }
  }

  private clearTimers(): void {
    if (this.reconnectTimer !== null) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = null;
  }
}
