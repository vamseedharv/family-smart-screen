import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';
import App from './App.tsx';
import { MODES } from './api/types';
import type { Mode } from './api/types';
import { messages } from './i18n/messages';
import { FakeWebSocket, makeSnapshot } from './test/fakes';

function connect(snapshot = makeSnapshot('photo_frame')) {
  const ws = FakeWebSocket.last;
  act(() => {
    ws.open();
    ws.receive('state.snapshot', { ...snapshot });
  });
  return ws;
}

function changeMode(ws: FakeWebSocket, mode: Mode, stack: Mode[] = []) {
  act(() => {
    ws.receive('mode.changed', { mode, previous: 'photo_frame', reason: 'api', stack });
  });
}

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('Kiosk shell', () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    FakeWebSocket.reset();
    vi.stubGlobal('WebSocket', FakeWebSocket);
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it('shows the Starting state with the time until a snapshot arrives', () => {
    render(<App />);
    expect(screen.getByTestId('starting-screen')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Starting...' })).toBeInTheDocument();
    expect(screen.getByTestId('clock')).toHaveTextContent(/\d\d:\d\d/);
    expect(screen.queryByTestId('mode-cycle-button')).not.toBeInTheDocument();
  });

  it('shows the Photo Frame from the snapshot and returns to Starting when the socket drops', async () => {
    render(<App />);
    const ws = connect();
    expect(await screen.findByTestId('screen-photo_frame')).toBeInTheDocument();
    act(() => {
      ws.serverClose();
    });
    expect(await screen.findByTestId('starting-screen')).toBeInTheDocument();
  });

  it.each(MODES.filter((m) => m !== 'reminder_alert' && m !== 'photo_frame'))(
    'renders the %s screen with its name and the time when mode.changed arrives',
    async (mode) => {
      render(<App />);
      const ws = connect();
      await screen.findByTestId('screen-photo_frame');
      changeMode(ws, mode);
      expect(await screen.findByTestId(`screen-${mode}`)).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(messages.modes[mode]);
      expect(screen.getByTestId('clock')).toHaveTextContent(/\d\d:\d\d/);
    },
  );

  it('Admin is a locked placeholder: no input fields, no admin API calls', async () => {
    render(<App />);
    const ws = connect();
    await screen.findByTestId('screen-photo_frame');
    changeMode(ws, 'admin');
    expect(await screen.findByTestId('admin-locked')).toHaveTextContent('Locked');
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(document.querySelector('input, textarea, select')).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByTestId('home-button')).toHaveTextContent('Exit');
    expect(screen.queryByTestId('admin-entry-button')).not.toBeInTheDocument();
  });

  it('reminder_alert pre-empts every screen and hides all controls; the previous screen returns after', async () => {
    render(<App />);
    const ws = connect(
      makeSnapshot('video', {
        mode: { mode: 'video', base: 'photo_frame', stack: [], inactivity_deadline: null },
      }),
    );
    await screen.findByTestId('screen-video');
    act(() => {
      ws.receive('mode.changed', {
        mode: 'reminder_alert',
        previous: 'video',
        reason: 'reminder',
        stack: ['video'],
      });
      ws.receive('reminder.alert', {
        reminder_id: 7,
        member: { id: 1, name: '<b>Amma</b>' },
        title: 'Take tablet',
        priority: 'critical',
        attempt: 1,
        max_attempts: 3,
        text: 'Amma, take your tablet',
        lang: 'en',
        status: 'active',
      });
    });
    expect(await screen.findByTestId('screen-reminder_alert')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByTestId('screen-video')).not.toBeInTheDocument();
    });
    // SEC-19: literal text, not markup.
    expect(screen.getByTestId('alert-details')).toHaveTextContent('<b>Amma</b>');
    expect(document.querySelector('b')).toBeNull();
    expect(screen.queryByTestId('mode-cycle-button')).not.toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();

    act(() => {
      ws.receive('mode.changed', {
        mode: 'video',
        previous: 'reminder_alert',
        reason: 'resolved',
        stack: [],
      });
    });
    expect(await screen.findByTestId('screen-video')).toBeInTheDocument();
    expect(screen.getByTestId('mode-cycle-button')).toBeInTheDocument();
  });

  it('MODE button calls POST /mode/cycle with the kiosk header and applies the response', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({ mode: 'music', base: 'photo_frame', stack: [], inactivity_deadline: null }),
    );
    render(<App />);
    connect();
    await screen.findByTestId('screen-photo_frame');
    fireEvent.click(screen.getByTestId('mode-cycle-button'));
    expect(screen.getByTestId('mode-cycle-button')).toBeDisabled(); // double-submit protection
    fireEvent.click(screen.getByTestId('mode-cycle-button'));
    expect(await screen.findByTestId('screen-music')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/mode/cycle');
    expect(init.method).toBe('POST');
    expect(init.headers).toMatchObject({ 'X-FC-Client': 'kiosk' });
  });

  it('shows an announced error when the cycle is blocked (409) and re-enables the button', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({ code: 'mode.cycle_blocked', title: 'Blocked' }, 409),
    );
    render(<App />);
    connect();
    await screen.findByTestId('screen-photo_frame');
    fireEvent.click(screen.getByTestId('mode-cycle-button'));
    expect(await screen.findByRole('alert')).toHaveTextContent(messages.errors.cycleBlocked);
    expect(screen.getByTestId('mode-cycle-button')).toBeEnabled();
  });

  it('Home button returns via POST /mode/home outside the base modes', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        mode: 'photo_frame',
        base: 'photo_frame',
        stack: [],
        inactivity_deadline: null,
      }),
    );
    render(<App />);
    const ws = connect();
    await screen.findByTestId('screen-photo_frame');
    expect(screen.queryByTestId('home-button')).not.toBeInTheDocument();
    changeMode(ws, 'music');
    await screen.findByTestId('screen-music');
    fireEvent.click(screen.getByTestId('home-button'));
    expect(await screen.findByTestId('screen-photo_frame')).toBeInTheDocument();
    expect((fetchMock.mock.calls[0] as [string])[0]).toBe('/api/v1/mode/home');
  });

  it('admin entry needs a 3 s long-press (PUT /mode admin); a short press does nothing', async () => {
    render(<App />);
    connect();
    await screen.findByTestId('screen-photo_frame');
    fetchMock.mockResolvedValue(
      jsonResponse({ mode: 'admin', base: 'photo_frame', stack: [], inactivity_deadline: null }),
    );
    vi.useFakeTimers();
    const button = screen.getByTestId('admin-entry-button');
    fireEvent.pointerDown(button);
    vi.advanceTimersByTime(2900);
    fireEvent.pointerUp(button);
    vi.advanceTimersByTime(5000);
    expect(fetchMock).not.toHaveBeenCalled();

    fireEvent.pointerDown(button);
    vi.advanceTimersByTime(3000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/mode');
    expect(init.method).toBe('PUT');
    expect(JSON.parse(init.body as string)).toEqual({ mode: 'admin', reason: 'touch' });
  });

  it('disables the context menu and text selection', async () => {
    render(<App />);
    connect();
    await screen.findByTestId('screen-photo_frame');
    const menu = new Event('contextmenu', { cancelable: true, bubbles: true });
    document.body.dispatchEvent(menu);
    expect(menu.defaultPrevented).toBe(true);
    const select = new Event('selectstart', { cancelable: true, bubbles: true });
    document.body.dispatchEvent(select);
    expect(select.defaultPrevented).toBe(true);
  });

  it('reports touch activity over the socket, throttled', async () => {
    render(<App />);
    const ws = connect();
    await screen.findByTestId('screen-photo_frame');
    for (let i = 0; i < 5; i += 1) fireEvent.pointerDown(document.body);
    expect(ws.sentOfType('ui.activity')).toHaveLength(1);
  });
});
