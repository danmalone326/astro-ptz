# astro-ptz

Planning-only migration of the Node-RED Sun/Moon cache and camera scheduler. It consumes an external astronomy API; it does not calculate astronomy, run a daemon, or control ONVIF/PTZ hardware.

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
