# astro-ptz

astro-ptz is a standalone Python application for Raspberry Pi and Linux systems with an ONVIF PTZ camera. It consumes astronomy data from an external provider, builds a continuous camera-independent astronomy schedule, maps astronomical targets through camera calibration into ONVIF PTZ positions, and supports both manual and autonomous movement. Autonomous operation uses a short-lived executor invoked by systemd, not a persistent Python daemon.

## What it does

astro-ptz keeps a rolling five-day cache of local astronomy events, covering yesterday through three days ahead. From those events it creates sunrise and sunset capture periods with continuous transitions between targets. An optional moonrise hold is inserted when the provider supplies a usable moonrise azimuth and the configured moonrise window fits entirely inside a transition.

The stored schedule is astronomy-only: it knows event kinds and true astronomical azimuths, not camera coordinates. When a target is needed, astro-ptz can apply an automatic target-azimuth preference, resolve the result through a camera-specific calibration, add per-target tilt/zoom framing, and plan the current desired PTZ position. That plan can be inspected read-only, applied explicitly once, or used by the autonomous executor.

## Features

- Rolling yesterday-through-three-days-ahead astronomy cache with atomic persistent JSON state.
- Solar boundary extraction and a continuous chronological astronomy-only schedule.
- Optional moonrise capture, with diagnostic rejection when it cannot be safely inserted or pointed.
- Standard [Sunrise-Sunset.org v2](https://api.sunrise-sunset.org/v2) compatibility for solar scheduling, plus enhanced-provider moonrise-azimuth support.
- ONVIF camera discovery, capability/profile inspection, and position reporting.
- Persisted calibration observations and a fitted circular-pan model.
- Read-only schedule-to-PTZ resolution and shortest circular pan transitions.
- Independent sunrise, sunset, and moonrise tilt/zoom framing.
- Astronomical target-azimuth preference without changing recorded astronomy data.
- Explicit manual absolute PTZ movement and current-plan inspection.
- Compatibility-safe pan-only manual movement and explicit all-axis movement.
- Short-lived autonomous executor with pause/resume and a non-blocking single-instance lock.
- One-minute systemd heartbeat with application-controlled movement and astronomy refresh cadence.
- Offline pytest suite using fixtures, fakes, and mocks rather than a camera or network connection.

## Architecture

~~~text
astronomy provider
    ↓
astronomy cache
    ↓
astronomy-only schedule
    ↓
target azimuth preference
    ↓
calibration
    ↓
PTZ framing and current planning
    ↓
ONVIF execution
~~~

Astronomy calculations are deliberately not performed in this repository; the configured provider remains the source of astronomical truth. The stored base schedule remains camera-independent. Target preference can constrain the automatic target used for a schedule endpoint, but it does not alter the source astronomy azimuth. Calibration maps that astronomical target to the camera's circular ONVIF pan coordinate, while framing supplies tilt and zoom. ONVIF transport is isolated from astronomy acquisition and schedule construction.

## Astronomy providers

### Sunrise-Sunset.org v2

[Sunrise-Sunset.org v2](https://api.sunrise-sunset.org/v2) is supported directly. It supplies the solar data needed for normal scheduling and provides moonrise time. Its documented response does not provide the moonrise azimuth required to point a camera at moonrise. Consequently, solar scheduling works normally, while a moonrise capture without an azimuth is skipped with a diagnostic reason. Missing lunar-position data alone does not make the astronomy cache stale.

Please follow the provider's applicable attribution and usage requirements when using its service.

### Enhanced compatible API

The compatible [sun-moon-api](https://github.com/danmalone326/sun-moon-api) provider uses the same general Sunrise-Sunset-style response model and adds lunar-position data, including moonrise azimuth. That additional azimuth enables moonrise camera targeting. It is optional: an enhanced provider is not required for solar scheduling.

## How scheduling works

Each astronomy day contributes four solar boundaries: arrival at the morning sunrise position, departure from it, arrival at the evening sunset position, and departure from it toward the following sunrise. The scheduler orders all boundaries by timestamp and creates capture segments at the solar positions plus transitions between them. The result is one continuous timeline across midnight; date labels are used to obtain astronomy data, while planning and execution follow timestamps.

A moonrise candidate is eligible only when its complete configured window fits within one existing transition. An accepted candidate replaces that transition with three contiguous segments:

~~~text
transition to moonrise
moonrise hold
transition onward
~~~

This preserves solar capture periods and keeps the final schedule continuous. The complete validation rules and event naming conventions are in [SPEC.md](SPEC.md).

## PTZ calibration and framing

Real-world azimuth is not an ONVIF pan coordinate. Collect calibration points for recognizable directions, then fit a camera-specific circular pan model. The raw points and accepted fit are persisted separately from astronomy and schedule state. astro-ptz targets standard ONVIF PTZ behavior for portability; individual camera implementations can still vary.

Framing is configured independently for sunrise, sunset, and moonrise target kinds. It supplies planned tilt and zoom after calibration resolves pan. The optional target preference is an automatic astronomical-targeting policy, not a physical camera limit, PTZ capability limit, calibration limit, or manual movement restriction.

## Manual and autonomous operation

Manual commands separate inspection from movement. Read-only commands can inspect state, resolve schedule endpoints, inspect the current planned target, and resolve an azimuth without moving the camera. The schedule apply-current command compares the current plan with the camera; adding --move makes movement explicit. Its default movement mode is compatibility-safe pan-only behavior that preserves current tilt and zoom. Use --axes all to send the already planned pan, tilt, and zoom in one move.

executor run provides autonomous operation. Systemd invokes it once per minute, but the executor is short-lived and application configuration owns the actual movement and astronomy-refresh intervals. A run can perform at most one all-axis move, and it attempts movement before slower astronomy maintenance. Pause/resume blocks autonomous movement only; it does not prevent refresh or schedule rebuilding. The executor has a non-blocking lock, returns already_running for overlap, and never issues an automatic correction loop.

## Production layout

The intended production layout keeps application files and mutable state separate:

~~~text
/opt/astro-ptz
    application and virtual environment
    config/astro_ptz.py

/var/lib/astro-ptz
    mutable state
~~~

Development and local installs may instead use a relative state directory. For the installation procedure and service setup, see [INSTALL.md](INSTALL.md).

## Quick start

The typical production workflow is:

1. Install astro-ptz under /opt/astro-ptz.
2. Create a private local configuration file.
3. Configure the astronomy provider, site coordinates, and camera connection.
4. Refresh astronomy data and build a schedule.
5. Inspect ONVIF capabilities and current camera position.
6. Collect calibration points and fit the calibration model.
7. Configure framing and, if desired, automatic target preference.
8. Inspect the current planned target.
9. Perform an explicit manual movement test.
10. Install and enable the systemd timer only after validating behavior.
11. Verify executor status and use pause/resume when needed.

See [INSTALL.md](INSTALL.md) for exact setup commands and [CLI.md](CLI.md) for the full command reference.

## Safety

Camera movement deserves deliberate testing. These command categories help make the distinction clear.

Read-only or offline commands include schedule inspection, schedule resolution, current-target planning, ptz resolve-azimuth, and persistent-state inspection. They do not contact or move the camera.

Camera-contacting but non-movement commands include PTZ info, profiles, position, and capabilities; calibration-add reads the current position; calibration-fit queries capabilities; and schedule apply-current without --move reads the actual camera position.

Commands that can move the camera are ptz move-absolute, schedule apply-current --move, and executor run when a movement cycle is due. Manual movement is explicit. Enabling the systemd timer authorizes scheduled, autonomous movement. Camera-reported coordinate ranges are validated where applicable, and the executor does not make corrective retry moves.

## Configuration

Configuration is a local Python file, normally config/astro_ptz.py, and should not be committed. It includes the astronomy API, latitude/longitude, camera connection, state directory, moonrise window, movement and refresh cadence, target preference, framing, and calibration/verification tolerances. See [CONFIGURATION.md](CONFIGURATION.md) for the settings reference and the committed example configuration for safe placeholder values.

## CLI

The primary command families are astronomy, schedule, ptz, executor, and status. Start with:

~~~bash
astro-ptz --version
astro-ptz --help
~~~

Use --json where available for full diagnostic output. See [CLI.md](CLI.md) for the command reference.

## Installation

astro-ptz targets Raspberry Pi OS and Debian-like Linux systems with Python 3.10 or newer. A dedicated astro-ptz service user is recommended for production installs under /opt/astro-ptz, with mutable state in /var/lib/astro-ptz. See [INSTALL.md](INSTALL.md) for installation, systemd deployment, updates, and removal.

## Development and testing

Run the test suite from the project-local virtual environment:

~~~bash
.venv/bin/python -m pytest -q
~~~

Tests run offline; camera and network access are mocked or faked where appropriate. Contributors should read [AGENTS.md](AGENTS.md) and [SPEC.md](SPEC.md) before making behavior changes.

## Current limitations and non-goals

astro-ptz does not perform local astronomy calculations, image capture/timelapse orchestration, or weather-aware decisions. It is intentionally not a persistent Python daemon, and it has no automatic correction or retry movement loop.

## Documentation

- [INSTALL.md](INSTALL.md) — production installation and systemd deployment.
- [CLI.md](CLI.md) — command reference and movement semantics.
- [CONFIGURATION.md](CONFIGURATION.md) — local configuration settings.
- [SPEC.md](SPEC.md) — detailed behavioral specification.
- [AGENTS.md](AGENTS.md) — maintainer contract and development invariants.

## License

astro-ptz is licensed under the [MIT License](LICENSE).
