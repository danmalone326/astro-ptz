# astro-ptz Development Instructions

## Project purpose

`astro-ptz` is a standalone Python application for planning and eventually controlling an ONVIF PTZ camera based on solar and lunar events.

The application runs on a Raspberry Pi and is designed to be invoked manually or from cron. It does not require a persistent daemon.

The project consumes an existing, separate Sun/Moon HTTP API. That API is not part of this repository.

The initial implementation must reproduce the astronomy caching and camera-schedule functionality previously developed and tested in Node-RED before any PTZ control is added.

## Current development scope

Implement these phases first:

1. Configuration loading.
2. Astronomy API retrieval.
3. Persistent astronomy cache.
4. Rolling date-window management.
5. Camera-boundary extraction.
6. Solar-only schedule generation.
7. Moonrise candidate evaluation.
8. Moonrise schedule insertion.
9. Schedule validation.
10. Persistent camera schedule storage.
11. Command-line entry points for manual and cron execution.

Do not implement actual ONVIF camera movement until the above functionality is complete, tested, and documented.

PTZ calibration tools and ONVIF control will be later phases.

## Runtime environment

* Target platform: Raspberry Pi OS.
* Language: Python 3.
* Use a project-local virtual environment named `.venv` for development.
* Do not install project dependencies globally.
* The application must not require Node-RED or Home Assistant.
* The application must not require a database.
* The application must not require a persistent service or daemon.
* Commands must be suitable for execution manually or from cron.
* Normal runtime must not depend on the current working directory.

## Python environment

When working in this repository:

* Create `.venv` if it does not exist.
* Install required dependencies into `.venv`.
* Use `.venv/bin/python` for testing and validation.
* Add `.venv/` to `.gitignore`.
* Record direct runtime dependencies in an appropriate dependency file.
* Record development/test dependencies separately if useful.
* Do not install dependencies globally.

## Architecture

Keep these concerns separate:

### Configuration

Static user configuration, including:

* Astronomy API base URL.
* Observer latitude.
* Observer longitude.
* Future camera configuration.
* Future ONVIF connection information.
* Moonrise capture timing parameters.
* Cache/state paths.

Use a normal Python configuration file suitable for a locally administered Raspberry Pi application.

Do not place mutable runtime state in the configuration file.

### Astronomy API client

The astronomy API is an external dependency.

Initial base URL will be configurable.

The API is compatible with Sunrise-Sunset.org API v2 and includes additional solar/lunar position fields.

The project should request a rolling date range:

* yesterday
* today
* tomorrow
* today + 2 days
* today + 3 days

The API can infer timezone from latitude and longitude, so do not require a hard-coded timezone unless later functionality requires one.

Use ISO-8601 timestamp output from the API.

### Persistent astronomy state

Replace the Node-RED global `astronomy` context with persistent file-backed state.

The stored data should conceptually contain:

* `days`: astronomy records keyed by `YYYY-MM-DD`
* relative aliases or equivalent access for:

  * yesterday
  * today
  * tomorrow
  * day after tomorrow
  * three days ahead
* required dates
* missing dates
* stale state
* refresh-in-progress state where useful
* last attempt time
* last successful refresh time
* last request URL
* last successful request URL
* last error

The persistent format should be human-readable JSON unless there is a strong technical reason to choose otherwise.

Runtime state files must use safe locking so concurrent cron/manual invocations cannot corrupt them.

File updates should be atomic: write to a temporary file and replace the destination only after the new content has been completely written and flushed.

A failed API refresh must not destroy previously valid cached astronomy data.

Relative-date aliases must be recomputed from already cached date records even when a refresh fails.

Keep only the rolling date window from yesterday through three days ahead unless a later requirement changes this.

### Camera boundary extraction

From every available astronomy day, extract these solar planning boundaries:

* Morning blue-hour begin:

  * camera must have arrived at the sunrise position.
* Morning golden-hour end:

  * begin transition away from sunrise position.
* Evening golden-hour begin:

  * camera must have arrived at sunset position.
* Evening blue-hour end:

  * begin transition away from sunset position toward the next sunrise position.

Each boundary must include:

* event timestamp
* epoch timestamp or equivalent sortable instant
* event type
* position kind (`sunrise` or `sunset`)
* azimuth
* source astronomy date

Combine boundaries from all cached days and sort them globally by timestamp.

Do not organize schedule construction around calendar-day boundaries after the events have been extracted. Timestamps determine ordering.

### Base camera schedule

Build base segments between every pair of adjacent solar boundaries.

Each segment must contain at least:

* stable ID
* type
* purpose
* start time
* start epoch timestamp
* end time
* end epoch timestamp
* start position
* end position
* source start boundary
* source end boundary

Positions initially contain:

* position kind
* astronomical azimuth

Actual PTZ coordinates will be added later.

Use one unified segment representation for both fixed captures and transitions.

A fixed-position capture has the same start and end position.

A transition has different start and end positions.

The resulting schedule must work naturally across midnight.

### Moonrise candidate logic

For each available moonrise:

* Candidate start = moonrise time minus 5 minutes.
* Candidate end = moonrise time plus 20 minutes.

These offsets must eventually be configuration values rather than unexplained constants.

A moonrise may be inserted only when:

* moonrise exists
* moonrise azimuth exists
* the complete candidate window fits within one existing transition segment

Do not allow a moonrise capture window to overlap a fixed solar capture segment.

Camera reachable-azimuth validation will be added when camera calibration is implemented.

Keep accepted and rejected moonrise candidate information for diagnostics, including the reason for rejection.

### Moonrise insertion

When an accepted moonrise is contained within a transition, replace that transition with three segments:

1. Transition from the original start position to moonrise position.
2. Moonrise capture segment.
3. Transition from moonrise position to the original destination.

Use the same ID and purpose naming convention as ordinary schedule segments.

For example:

* `evening_blue_end_to_moonrise_capture_start`
* `moonrise_capture_start_to_moonrise_capture_end`
* `moonrise_capture_end_to_morning_blue_begin`

The final schedule remains one chronological list of segments.

### Schedule validation

Before storing a generated schedule, validate at least:

* schedule is not empty
* all timestamps are valid
* every segment ends after it starts
* segments are globally ordered
* adjacent segments have no time gap or overlap
* previous segment end position equals next segment start position
* all required position azimuths are numeric
* no unexpected overlapping segments exist

Do not replace the last known valid stored schedule with an invalid newly generated schedule.

### Persistent camera schedule

Replace Node-RED global `camera_schedule` with persistent file-backed state.

Store:

* generated schedule segments
* generation timestamp
* astronomy refresh timestamp used as input
* astronomy request URL or provenance information
* first segment start
* last segment end
* segment count
* evaluated moonrise candidates
* validation result
* previous generation information where useful
* last error

Use the same safe locking and atomic-write requirements as astronomy state.

## Timestamp handling

Use timezone-aware datetimes only.

Use epoch timestamps or timezone-aware `datetime` objects internally for comparisons and ordering.

Preserve local ISO-8601 offsets from astronomy data where practical for human readability.

Do not rely on lexical comparison of timestamp strings.

There is a known future cleanup item:

Normalize generated metadata timestamps such as `generated_at`, `previous_generated_at`, and `source_astronomy_refresh` into readable local-offset ISO-8601 form while preserving epoch/aware-datetime values for comparisons.

Do not prioritize that cleanup over functional migration.

## Command-line design

Use one primary executable/module with subcommands rather than unrelated scripts where practical.

The CLI should eventually support operations conceptually similar to:

```text
astro-ptz astronomy refresh
astro-ptz astronomy show
astro-ptz schedule build
astro-ptz schedule show
astro-ptz status
```

Exact command names may be improved during implementation.

Commands must return meaningful process exit codes suitable for cron.

Failures should be logged to stderr.

Machine-readable output should be available where useful.

## Logging

Use Python's standard `logging` package.

Support useful logging for cron execution.

Normal successful cron runs should not produce unnecessary noise.

Errors should include enough context for troubleshooting but must not expose secrets.

## File locking and atomic updates

Persistent state will potentially be accessed by:

* cron invocations
* manual invocations
* future PTZ-control commands

Implement a small reusable state-storage layer.

Requirements:

* advisory file locking appropriate for Linux/Raspberry Pi OS
* bounded lock acquisition or clear failure behavior
* atomic file replacement
* JSON validation on read
* graceful recovery from missing state files
* never silently replace valid state with malformed data

Prefer standard-library mechanisms when reasonable.

## ONVIF/PTZ phase

The astronomy-cache and schedule-generation migration milestone is complete.

The next development phase is ONVIF/PTZ integration and calibration.

Preserve architectural separation between:

- astronomy data acquisition
- schedule generation
- camera/PTZ communication
- camera calibration
- schedule execution

Initial PTZ work should focus on capability discovery, position inspection,
calibration infrastructure, and test tooling.

Do not implement autonomous schedule execution or unattended camera movement
until ONVIF behavior and calibration have been tested and documented.

Use a maintained Python ONVIF library rather than implementing the ONVIF
protocol directly unless there is a demonstrated compatibility reason not to.

The initial test camera is a Sunba P636 V2, but camera-facing abstractions
should remain portable to standard ONVIF PTZ cameras.

Do not assume astronomical azimuth maps directly or linearly to ONVIF pan
coordinates. Calibration is required.

## Testing

Use `pytest`.

Tests must run without:

* Home Assistant
* Node-RED
* Apache
* the physical camera
* Internet access, except explicitly opt-in integration tests

Use fixtures containing representative astronomy API responses.

Tests must cover:

* five-day rolling date calculation
* API success
* API failure while preserving cache
* relative aliases/date lookup after midnight
* stale/missing-date behavior
* solar boundary extraction
* chronological sorting across midnight
* base capture segments
* base transition segments
* moonrise candidate inclusion
* moonrise rejection when the window crosses a fixed capture
* splitting a transition around moonrise
* cross-midnight moonrise transitions
* schedule continuity
* schedule validation failures
* state-file locking
* atomic state updates
* corrupted/missing state-file handling

Keep astronomy calculations out of this repository when they belong to the external Sun/Moon API.

## Engineering requirements

* Use type hints.
* Prefer `pathlib.Path`.
* Use timezone-aware datetime handling.
* Use dataclasses or similarly explicit domain models where they improve clarity.
* Separate HTTP transport, persistence, schedule logic, configuration, CLI, and future PTZ code.
* Validate all external input.
* Do not shell out with unsanitized values.
* Do not embed credentials in source control.
* Do not duplicate the Sun/Moon API's astronomy calculations.
* Keep functions deterministic where possible.
* Favor testable pure functions for schedule generation.
* Avoid hidden global mutable Python state.
* Persistent state files are the equivalent of the former Node-RED global context.

## Initial repository organization

A reasonable initial organization is:

```text
astro-ptz/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── .gitignore
├── config/
│   └── astro_ptz.example.py
├── src/
│   └── astro_ptz/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── models.py
│       ├── astronomy_client.py
│       ├── state.py
│       ├── boundaries.py
│       ├── schedule.py
│       ├── validation.py
│       └── ptz/
│           └── __init__.py
└── tests/
```

Codex may improve this structure if it has a clear reason, but must preserve separation of concerns.

## Development process

For substantial work:

1. Read this entire `AGENTS.md`.
2. Inspect the repository before changing it.
3. Present a short implementation plan.
4. Implement in small, coherent steps.
5. Add or update tests with each behavior change.
6. Run tests before declaring work complete.
7. Do not silently change documented schedule semantics.
8. Report uncertainties rather than guessing.

The initial milestone is complete when the Python application can fetch/cache astronomy data and generate the same conceptual multi-day camera schedule that the existing Node-RED implementation produces.

Actual camera control is a separate milestone.
