import { parseEnvelope, toKioskEvent } from './events';

const frame = (type: string, payload: unknown, extra: object = {}) =>
  JSON.stringify({ v: 1, type, id: 'x', ts: 't', payload, ...extra });

describe('parseEnvelope', () => {
  it('accepts a v1 envelope', () => {
    const env = parseEnvelope(frame('mode.changed', {}, { seq: 3, boot_id: 'b' }));
    expect(env).toMatchObject({ type: 'mode.changed', seq: 3, boot_id: 'b' });
  });

  it.each([
    ['non-JSON', 'not json'],
    ['binary', new ArrayBuffer(2)],
    ['array', '[]'],
    ['wrong version', JSON.stringify({ v: 2, type: 'x', id: 'x', ts: 't', payload: {} })],
    ['missing payload', JSON.stringify({ v: 1, type: 'x', id: 'x', ts: 't' })],
  ])('drops %s', (_name, raw) => {
    expect(parseEnvelope(raw)).toBeNull();
  });
});

describe('toKioskEvent', () => {
  const env = (type: string, payload: Record<string, unknown>) => {
    const parsed = parseEnvelope(frame(type, payload));
    if (!parsed) throw new Error('bad test frame');
    return parsed;
  };

  it('types known events and ignores malformed or unknown ones', () => {
    expect(toKioskEvent(env('mode.changed', { mode: 'music', stack: [] })).type).toBe(
      'mode.changed',
    );
    expect(toKioskEvent(env('mode.changed', { mode: 'smart_home', stack: [] }))).toEqual({
      type: 'ignored',
      name: 'mode.changed',
    });
    expect(toKioskEvent(env('state.snapshot', { mode: 'oops' })).type).toBe('ignored');
    expect(toKioskEvent(env('health.changed', {})).type).toBe('ignored');
    expect(toKioskEvent(env('ping', {})).type).toBe('ping');
  });
});
