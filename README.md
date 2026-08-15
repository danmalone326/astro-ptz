# astro-ptz

Planning-only migration of the Node-RED Sun/Moon cache and camera scheduler. It consumes an external astronomy API; it does not calculate astronomy, run a daemon, or control ONVIF/PTZ hardware.

PTZ discovery and calibration tooling is available, but autonomous schedule execution is deliberately not implemented.

## Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
cp config/astro_ptz.example.py config/astro_ptz.py
```

Edit the untracked local configuration. `STATE_DIRECTORY` may be relative to the configuration file. State is saved as `astronomy.json` and `camera_schedule.json`; writes use an advisory lock plus fsync and atomic replacement.

## Commands

```bash
.venv/bin/astro-ptz astronomy refresh
.venv/bin/astro-ptz astronomy show --json
.venv/bin/astro-ptz schedule build
.venv/bin/astro-ptz schedule show --json
.venv/bin/astro-ptz status
```

The normal test suite is offline: `.venv/bin/python -m pytest`. Representative API data, including the documented August 3, 2026 moonrise, is kept under `tests/fixtures/`.

An opt-in live refresh with the local private configuration is:

```bash
.venv/bin/astro-ptz --config config/astro_ptz.py astronomy refresh
```

Suggested cron entries (chain build only after a successful refresh):

```cron
5 0,6,12,18 * * * cd /opt/astro-ptz && .venv/bin/astro-ptz astronomy refresh && .venv/bin/astro-ptz schedule build
```

The cache window is yesterday through three days ahead. Scheduling constructs a continuous timestamp-ordered solar schedule, adds moonrise captures only when the entire configured window fits one transition, validates continuity, and persists only valid schedules.

Astronomy event times and all generated state metadata (`last_attempt`, `last_refresh`, `generated_at`, `previous_generated_at`, and `source_astronomy_refresh`) are serialized with the host's local UTC offset. Existing valid astronomy metadata is converted on the next astronomy-state update; existing schedule metadata is converted when the schedule is next rebuilt.

## PTZ inspection and calibration

The runtime dependency is `onvif-python` (v0.2.10 or newer), selected for its maintained Python 3 ONVIF client, built-in WSDL/service discovery, and PTZ support on Linux/Raspberry Pi. It is isolated behind `astro_ptz.ptz.OnvifPtzAdapter` so no ONVIF-library objects enter scheduling or calibration state.

Configure `CAMERA_HOST`, `CAMERA_PORT`, `CAMERA_USERNAME`, and `CAMERA_PASSWORD` only in the ignored `config/astro_ptz.py`. These read-only commands do not move the camera:

```bash
.venv/bin/astro-ptz ptz info --json
.venv/bin/astro-ptz ptz profiles --json
.venv/bin/astro-ptz ptz capabilities --json
.venv/bin/astro-ptz ptz position --json
```

`ptz move-absolute` is the only movement command and validates every supplied coordinate against camera-reported absolute ranges before sending it:

```bash
.venv/bin/astro-ptz ptz move-absolute --pan 0.0 --tilt 0.0 --zoom 0.0
```

Calibration points are stored separately in `ptz_calibration.json`. After manually aiming and visually identifying the real-world azimuth, record the *current* reported ONVIF position:

```bash
.venv/bin/astro-ptz ptz calibration-add --azimuth 123.4 --note "ridge marker"
.venv/bin/astro-ptz ptz calibration-show --json
.venv/bin/astro-ptz ptz calibration-remove POINT_ID
```

Points retain an ID, local-offset timestamp, observed azimuth, reported pan/tilt/zoom, note, and collection method. No interpolation or automated camera movement is performed.

Calibration observations are approximate visual landmark estimates. Fit the retained raw points with a single least-squares linear model against ordinary normalized azimuth (0–360°). The fitter unwraps the circular ONVIF pan observations instead, so points on opposite sides of the pan range remain continuous without an azimuth branch seam.

```bash
.venv/bin/astro-ptz ptz calibration-fit --json
.venv/bin/astro-ptz ptz calibration-show --json
.venv/bin/astro-ptz ptz resolve-azimuth 291.9 --json
```

The model is saved in `ptz_calibration.json` alongside the raw points. It includes slope, intercept, the camera-reported circular pan range and period, pan-unwrapping method, residual statistics, and warnings. Fitting therefore requires the camera to report its absolute pan range. Runtime resolution always wraps the raw linear pan prediction into that saved circular range. Points exceeding the default 4° residual warning remain included; a fit whose RMS exceeds the default 8° acceptance limit does not replace the previous valid model. `resolve-azimuth` uses the saved range and never contacts or moves the camera.

## Schedule endpoint PTZ resolution

The stored camera schedule remains astronomy-only. Resolve it through the saved calibration model as a derived, in-memory inspection view; this neither persists a camera-specific schedule nor contacts ONVIF hardware.

```bash
.venv/bin/astro-ptz --config config/astro_ptz.py schedule resolve-ptz --json
.venv/bin/astro-ptz --config config/astro_ptz.py schedule resolve-ptz --segment-id SEGMENT_ID --json
```

Each endpoint retains its astronomical position and adds a project-owned PTZ target with source kind/azimuth, raw and wrapped pan, wrap diagnostic, and calibration model metadata. The resolver validates capture and adjacent-segment continuity using circular pan equivalence. It resolves endpoints only; it does not interpolate, connect to a camera, or execute a schedule.

## Current planned schedule state

Inspect the active persisted schedule segment and its desired endpoint/interpolated PTZ target without contacting the camera:

```bash
.venv/bin/astro-ptz --config config/astro_ptz.py schedule current --json
.venv/bin/astro-ptz --config config/astro_ptz.py schedule current --at 2026-08-14T12:00:00-07:00 --json
```

Segments use half-open intervals: `start <= now < end`. Captures keep their fixed target. Transitions use the shortest signed circular displacement between their resolved wrapped endpoint pans, then wrap the intermediate result into the camera range. This handles the `-1/+1` seam without imposing a calibration-fit raw-pan branch or extra rotation. Moonrise legs and overnight transitions each choose their own shortest path. The command is a planning layer only: it does not fit calibration, query ONVIF, or move a camera.

## Explicit one-shot pan application

`apply-current` is manual-only. By default it reads the camera position and compares it to the current planned pan; it does not move the camera. `--move` performs exactly one absolute move, then polls the camera for bounded completion and verifies the final circular pan error. The defaults are a 15-second timeout, a 0.25-second polling interval, and a 3-degree tolerance. A timeout reports the last observed position and returns failure; it never sends a correction move.

```bash
# Read-only desired-versus-actual inspection.
.venv/bin/astro-ptz --config config/astro_ptz.py schedule apply-current --json

# Explicit one-shot movement using actual current time.
.venv/bin/astro-ptz --config config/astro_ptz.py schedule apply-current --move --json

# Explicit planned pan, tilt, and zoom movement.
.venv/bin/astro-ptz --config config/astro_ptz.py schedule apply-current --move --axes all --json

# Send the same single move but return immediately, without final verification.
.venv/bin/astro-ptz --config config/astro_ptz.py schedule apply-current --move --no-wait --json
```

The command uses optional normalized ONVIF MoveStatus (`moving`, `idle`, `unknown`, or `unsupported`) as a signal, but a measured in-tolerance position is sufficient because cameras vary in their status support. `--no-wait` performs no post-move position read and reports `within_tolerance: null`. The command uses circular pan error rather than naive numeric subtraction at the `-1/+1` seam. Pan error in degrees is an approximation derived from calibration slope. During a pan-only move, the camera's currently reported tilt and zoom are reused; no tilt/zoom defaults are invented. If tilt is unavailable, movement is refused. `--move` with `--at` additionally requires `--allow-historical-time`. There is no daemon, cron movement, correction loop, or autonomous schedule execution.

## Target framing

`PTZ_FRAMING` configures independent `tilt` and `zoom` policy for `sunrise`, `sunset`, and `moonrise`. Pan remains calibrated from astronomical azimuth. Schedule resolution and current planning are camera-independent: captures hold their framing and transitions linearly interpolate tilt/zoom while pan follows its circular path. Planned framing is displayed but is not yet sent by `apply-current --move`, which intentionally preserves the camera's current tilt/zoom.

## Automatic astronomical targeting preference

`ASTRO_TARGET_AZIMUTH_MIN_DEGREES` and `ASTRO_TARGET_AZIMUTH_MAX_DEGREES` define an inclusive, linear (not circular) preference window for automatic astronomical targets. The flow is `true astronomical azimuth → preference → target azimuth → calibration → pan`. It does not alter cached astronomy, stored astronomical schedule positions, calibration, ONVIF capability limits, or manual PTZ movement. For example, with `0..215`, a sunset source azimuth of `287.52` resolves to target azimuth `215.0` with `azimuth_preference_applied: true`. Source and target azimuths remain visible in resolved JSON.

## Executor and systemd

`executor run` is a short-lived command for a one-minute systemd heartbeat, not a daemon. `PTZ_MOVE_INTERVAL_MINUTES` (default 1) controls actual movement cadence and `ASTRONOMY_REFRESH_INTERVAL_MINUTES` (default 360) controls refresh cadence; changing either needs no systemd reload. `executor pause` creates the persistent `state/paused` marker; `executor resume` removes it. Pause blocks only executor movement, not maintenance or manual commands. The shipped service uses the explicit `astro-ptz` account; either use that account for pause/resume (`sudo -u astro-ptz ...`) or grant an operator group write access to the state directory.

Install after manual validation: copy `deploy/systemd/*.service` and `*.timer` to `/etc/systemd/system/`, edit the `/opt/astro-ptz` paths if needed, then run `sudo systemctl daemon-reload`, `sudo systemctl enable --now astro-ptz-executor.timer`, `systemctl list-timers astro-ptz-executor.timer`, `systemctl status astro-ptz-executor.service`, and `journalctl -u astro-ptz-executor.service`. Use `.venv/bin/astro-ptz --config config/astro_ptz.py executor status|pause|resume` to inspect/control automation.

To disable without losing state: `sudo systemctl disable --now astro-ptz-executor.timer`. To uninstall automation only, disable it, remove both unit files, run `sudo systemctl daemon-reload`, and optionally `sudo systemctl reset-failed`; this preserves app, config, calibration, and state. Full uninstall additionally removes the application, `.venv`, private config, and state directory only if intentionally desired. Journald is used for logs; optional system-wide retention can be set in `/etc/systemd/journald.conf.d/astro-ptz.conf` with `[Journal]`, `SystemMaxUse=250M`, `SystemKeepFree=1G`, and `MaxRetentionSec=30day`, then restart `systemd-journald`. Choose values for local storage. Manual maintenance: `journalctl --rotate`, `journalctl --vacuum-size=250M`, or `journalctl --vacuum-time=30d`.
