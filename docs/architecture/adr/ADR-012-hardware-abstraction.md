# ADR-012: Hardware abstraction layer with Pi and mock adapters (dev on Windows 11)
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect

## Context
- FR-007 and idea.md #7: development happens on Windows 11, so GPIO buttons, mic, speaker, PIR, light sensor and display must be mocked.
- On the Pi 5, `RPi.GPIO` does not work, because of the new RP1 I/O chip.
- US-009 requires:
  - the profile is selected by settings;
  - a mock press emits the same event as real GPIO;
  - a missing optional device is logged once at INFO and does not stop the backend;
  - if the GPIO chip cannot be opened, health reports the buttons as "degraded" and touch keeps working.

## Options considered
1. **`if platform == ...` checks inside services.** Cons: untestable and scattered.
2. **Ports (Protocols) + adapters selected at startup + a dev simulator.** Pros: testable, and the same services run everywhere.

## Decision
Option 2.

**Ports**:
- backend: `ButtonInput`, `AudioOutput`, `AudioInput`, `PresenceSensor`, `LightSensor`, `DisplayControl`;
- voice: `WakeWordEngine`, `SttEngine`.

**Pi adapters**:
- buttons: gpiozero with the lgpio pin factory;
- audio: sounddevice;
- light sensor: I2C via smbus2;
- display: `wlr-randr` / `wlopm`;
- wake word and STT: openWakeWord and faster-whisper.

**Mock adapters**:
- in-memory;
- driven by dev-only `/api/v1/dev/sim/*` endpoints, a dev UI panel and keyboard shortcuts;
- typed utterances replace the mic.

**Selection**: `hardware.profile: pi|mock` in `settings.yaml`, which the environment can override (ADR-009). An unknown value fails startup.

**Events**: both adapters emit an identical `button.pressed {button, press: short|long, ts}`.

**Health**:
- Each subsystem reports `ok | degraded | absent` in `/api/v1/health`.
- An absent optional device is logged once at INFO and turns the capability off.

**Configuration and packaging**:
- Pin numbers, debounce and long-press timings (≥ 2 s = long, A-15) are in `settings.yaml: hardware.*`.
- Pi-only dependencies are in the `pi` extra; the ML engines are in the `voice`/`tts`/`vision` extras.

## Consequences
- The full stack runs and is tested on Windows and in CI without hardware.
- Real-device behaviour (debounce, audio devices, Wayland output names) is only proven on the Pi. QA runs a hardware smoke checklist each phase, and `@pytest.mark.hardware` tests run on the device.

## Amendment 2026-12-10 (T6, threat model v0.1.1)
- **Dev simulator gating (SEC-21; P1-B).** `/api/v1/dev/sim/*` is mounted only with `FC_ENV=dev` + `hardware.profile=mock` + loopback bind; startup fails if dev mode is combined with a LAN bind, `hardware.profile=pi` or systemd (`INVOCATION_ID`). Even in dev these routes need `kioskClient` + `application/json` (ADR-017).
- **Buttons (SEC-39; Should, P1 part in the HAL).** Debounce; at most 5 events per second per button; long-press per A-15; no button combination grants admin or changes security settings. USBGuard is a Gate-P11 option (ADR-019).
- **USB mass storage (SEC-17, Gate-P11).** Mounted read-only, `nosuid,nodev,noexec`, by a narrow helper; import on admin action only (ADR-022).
