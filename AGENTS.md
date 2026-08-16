# astro-ptz Maintainer Contract

## Project status

astro-ptz has a functional release baseline.

Existing documented behavior is the compatibility baseline. Future work should be
treated as maintenance, bug fixes, refactoring, or explicitly scoped new features.

Do not treat implemented PTZ control, calibration, schedule execution, or the
autonomous executor as future milestones.

The authoritative behavioral specification is `SPEC.md`. User-facing behavior is
also documented in `README.md`, `INSTALL.md`, `CLI.md`, and `CONFIGURATION.md`.

## Architecture

Preserve the separation of concerns:

    astronomy provider
        ->
    astronomy cache
        ->
    astronomy-only schedule
        ->
    astronomical target preference
        ->
    calibration
        ->
    PTZ framing/planning
        ->
    ONVIF execution

Astronomy calculations are external to this repository.

The stored base schedule must remain astronomy-only and camera-independent. Camera
coordinates, calibration results, framing, and ONVIF transport must not be written
back into the astronomical schedule.

Astronomical target preference must preserve the true source azimuth. It changes
the automatic target used for PTZ planning; it does not change astronomy truth.

Calibration maps astronomical target azimuth to camera pan.

Framing maps target kind (`sunrise`, `sunset`, `moonrise`) to tilt and zoom.

Calibration and framing are separate concerns.

Keep ONVIF transport isolated from astronomy acquisition and schedule construction.
Prefer portable standard ONVIF behavior over camera-specific logic.

## Astronomy provider boundary

astro-ptz consumes astronomy data; it does not calculate astronomy locally.

Do not duplicate astronomy calculations from the external Sun/Moon API or add a
local astronomy library merely to fill missing provider fields unless a future
feature explicitly changes this architectural boundary.

Standard Sunrise-Sunset.org v2 is a supported provider for solar scheduling.

If moonrise time exists but moonrise azimuth is unavailable:

- astronomy refresh must still succeed when otherwise valid;
- missing lunar-position data must not by itself make the cache stale;
- solar scheduling must continue;
- moonrise capture must be skipped diagnostically.

Enhanced compatible providers may supply moonrise azimuth and enable moonrise
targeting.

## Schedule invariants

The base schedule is a continuous chronological timeline built from astronomy
timestamps.

Calendar-date labels help obtain astronomy data but must not control schedule
execution once chronological boundaries are built.

Capture and transition segments must remain time-contiguous and position-continuous.

A qualifying moonrise capture may split one transition into:

1. transition to moonrise;
2. moonrise capture;
3. transition onward.

The complete configured moonrise window must fit inside one transition before it
is inserted.

Validate a newly generated schedule before replacing the previous valid schedule.
A failed build or validation must not destroy a previously valid schedule.

## Calibration and PTZ planning

Calibration observations are camera-specific persistent state and remain separate
from astronomy and schedule state.

Do not assume astronomical azimuth is directly equal to an ONVIF pan coordinate.

Preserve raw calibration observations when fitting a model.

A rejected calibration fit must not replace a previously accepted valid model.

Schedule-to-PTZ resolution is derived state. It must not mutate the stored
astronomy schedule.

Read-only planning and resolution commands must not gain hidden ONVIF side effects.

Automatic target-azimuth preference is:

    source astronomy azimuth
        ->
    configured preferred target interval
        ->
    calibration
        ->
    camera pan

The preference is not:

- a physical camera limit;
- an ONVIF capability limit;
- a calibration validity range;
- a restriction on manual PTZ movement.

## Circular pan behavior

Camera pan is circular.

Transition planning must use the shortest signed circular path between resolved
endpoint pan positions.

Seam crossings are normal and must not produce large artificial movements.

Each transition leg, including moonrise-created legs and cross-midnight
transitions, determines its circular path independently.

Do not allow calibration's unwrapped fitting branch to dictate runtime travel
direction.

## Framing

`PTZ_FRAMING` supplies tilt and zoom independently for:

- sunrise;
- sunset;
- moonrise.

Captures hold fixed framing.

Transitions interpolate tilt and zoom between endpoint framing.

Framing is separate from pan calibration.

## Manual movement

Manual movement must remain explicit.

Read-only commands must never move the camera.

`schedule apply-current` without `--move` may read camera position but must not
move it.

`schedule apply-current --move` defaults to compatibility-safe pan-only behavior.

`--axes all` explicitly requests planned pan, tilt, and zoom in one AbsoluteMove.

`ptz move-absolute` is a direct explicit camera-coordinate command and does not
apply schedule or calibration logic automatically.

Movement verification is bounded. Do not add an automatic correction loop unless
a future feature explicitly changes that behavior.

Movement tolerances are verification tolerances, not movement deadbands.

## Autonomous executor

The executor is a short-lived process, not a persistent Python daemon.

Systemd provides a one-minute heartbeat. Application configuration owns actual:

- PTZ movement cadence;
- astronomy-refresh cadence.

Do not move cadence policy into the systemd timer.

The executor single-instance lock is non-blocking.

If another executor instance already holds the lock, return `already_running`
without performing camera movement or astronomy maintenance.

One executor invocation may issue at most one AbsoluteMove.

When movement is due, movement occurs before potentially slow astronomy
maintenance.

If movement is not due, the executor must not contact the camera merely to inspect
position.

Astronomy maintenance must still be evaluated when movement is not due.

`last_move_cycle` is distinct from `last_move_attempt`.

A due cycle with:
- successful movement;
- failed movement; or
- no active schedule segment

advances the movement cycle according to current documented behavior.

A paused cycle does not advance movement cadence.

Do not create retry storms by repeating a failed movement every one-minute
heartbeat.

Missing, malformed, stale, incomplete, or due astronomy state may cause an
astronomy refresh according to current executor semantics.

A successful required astronomy refresh is followed by schedule rebuilding.

The executor has no autonomous correction loop.

## Pause and resume

Pause is persistent state.

Pause blocks autonomous movement only.

It must not disable:
- manual commands;
- astronomy refresh;
- schedule rebuilding;
- other maintenance operations.

Resume permits the next due autonomous movement cycle to run.

Production pause/resume may be performed as the `astro-ptz` service account.

Do not assume the interactive administrator and systemd service account are the
same Unix user.

## Persistent state

Persistent state must remain safe for multiple short-lived processes.

Use the existing state abstraction rather than introducing one-off file handling.

Preserve:
- advisory locking;
- bounded acquisition where applicable;
- temporary-file writes;
- flushing/fsync where appropriate;
- atomic replacement;
- preservation of valid existing state on failed writes;
- clear handling of malformed JSON.

Do not silently discard or reset corrupted state.

The executor-run single-instance lock is intentionally different from normal
bounded persistent-state locks: it is non-blocking.

## Production deployment

The documented production layout is:

    /opt/astro-ptz
        application
        virtual environment
        private configuration

    /var/lib/astro-ptz
        mutable persistent state

The shipped production systemd service runs as:

    User=astro-ptz

Do not change the default production service to root.

Relative `STATE_DIRECTORY` values remain supported for development and local use.

Do not hard-code production paths into runtime logic where configuration already
provides the path.

## Privacy and repository hygiene

Never commit:

- camera passwords;
- private camera addresses;
- private astronomy endpoints;
- private site coordinates;
- private deployment-specific configuration;
- real calibration values that are intended to remain private.

Use safe placeholders in examples, fixtures, and documentation.

Check `.gitignore` and repository changes before handoff when work touches config,
state, credentials, or generated files.

## Testing

Tests must run offline by default.

Unit and regression tests must not require:

- Internet access;
- a live camera;
- Node-RED;
- Home Assistant;
- Apache;
- systemd.

Use fixtures, fakes, and mocks for external systems.

Do not perform live camera movement, network access, or systemd changes during a
coding task unless the task explicitly requests live validation.

When fixing a bug, add a regression test when practical.

Existing tests encode compatibility behavior and should not be weakened merely to
make a change pass.

## Bug-fix workflow

For a bug fix:

1. inspect the relevant implementation, tests, and specification;
2. reproduce or characterize the problem;
3. add a regression test when practical;
4. make the smallest safe change;
5. run focused tests;
6. run the full suite;
7. update documentation if externally visible behavior changed.

Do not mix unrelated refactoring or feature work into a bug fix.

## Maintenance and refactoring workflow

For maintenance or refactoring:

1. identify the affected architectural layer;
2. preserve existing behavior;
3. preserve public interfaces unless change is explicitly required;
4. keep architectural boundaries intact;
5. compare tests before and after;
6. avoid opportunistic feature additions;
7. update documentation if structure or maintenance instructions change.

## New-feature workflow

For a new feature:

1. identify which architectural layer owns the behavior;
2. define intended semantics in `SPEC.md` before or alongside implementation;
3. identify compatibility and persistence implications;
4. preserve unrelated existing invariants;
5. add focused tests;
6. run the complete offline test suite;
7. update all affected user documentation.

Depending on the feature, review:

- `README.md`
- `INSTALL.md`
- `CLI.md`
- `CONFIGURATION.md`
- `SPEC.md`
- example configuration
- systemd units

Do not silently introduce public behavior that exists only in source code and not
in the documentation.

## CLI and configuration changes

When changing CLI behavior, inspect both:

    src/astro_ptz/cli.py
    CLI.md

Keep command names, options, side effects, and exit-status documentation aligned.

When changing configuration, inspect:

    config/astro_ptz.example.py
    src/astro_ptz/config.py
    CONFIGURATION.md

Requiredness, defaults, units, validation, and path behavior must agree.

Read-only CLI commands must remain read-only unless a behavior change is explicitly
designed and documented.

## Development process

Before substantial work:

1. inspect the relevant code;
2. inspect `SPEC.md`;
3. inspect existing tests;
4. inspect affected public documentation;
5. present a short implementation plan.

Prefer small, coherent changes over broad rewrites.

Do not silently change documented semantics.

If current behavior is unclear, inspect the implementation and tests rather than
guessing.

If implementation and documentation disagree, identify the conflict explicitly
before choosing which behavior to change.

Use the project `.venv`. Do not install project dependencies globally.

## Validation before handoff

For code changes, normally run:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q src
git diff --check
```

For documentation-only changes, at minimum run:

```bash
git diff --check
```

Run relevant safe CLI help/version checks when CLI or packaging metadata changes.

Before handoff, report:

- files changed;
- behavioral changes, if any;
- tests/validation run;
- anything intentionally left unresolved.

Do not commit automatically unless explicitly requested.