# astro-ptz Behavioral Specification

## 1. Purpose

`astro-ptz` is a standalone Python application that builds and maintains a chronological PTZ camera schedule based on solar and lunar events, resolves astronomical targets through camera calibration, and can apply those targets through ONVIF.

The project originated as a migration of an already-working Node-RED prototype into Python. Its astronomy-cache and schedule behavior continues to preserve the proven behavior of these former Node-RED components:

1. Astronomy Data flow
2. Camera Schedule flow

ONVIF PTZ control and calibration are implemented as separate layers over the camera-independent astronomy schedule.

---

# 2. External Astronomy API

The astronomy calculations are provided by a separate existing HTTP API.

The API is not part of this repository and must remain architecturally independent.

Example base endpoint:

```text
https://example.net/sun-moon-api/v2
```

The base URL must be configurable.

The API is compatible with Sunrise-Sunset.org API v2 and contains additional fields used by this project.

Example five-day request:

```text
https://example.net/sun-moon-api/v2?lat=35.00000&lng=-120.00000&date_start=2026-08-01&date_end=2026-08-05&time_format=iso8601
```

The API determines the timezone from latitude and longitude.

Do not require a timezone configuration value for this request.

---

# 3. Configuration

The application must use a normal Python configuration file for local settings.

At minimum configure:

```python
ASTRONOMY_API_BASE_URL = "https://example.org/sun-moon-api/v2"

LATITUDE = 35.00000
LONGITUDE = -120.00000

MOONRISE_BEFORE_MINUTES = 5
MOONRISE_AFTER_MINUTES = 20

STATE_DIRECTORY = "..."

# Camera/ONVIF, calibration/framing, autonomous cadence, and astronomical
# targeting-preference settings are also configured here.
```

The exact configuration structure may be improved, but it must remain simple and appropriate for a locally administered Raspberry Pi application.

Do not store runtime state in the configuration file.

Do not put secrets in version-controlled example configuration.

Camera/ONVIF connection, calibration, framing, executor cadence, and astronomical targeting-preference settings are configuration concerns and remain separate from mutable state.

---

# 4. Rolling Astronomy Window

The astronomy cache covers exactly five relative dates:

```text
today - 1
today
today + 1
today + 2
today + 3
```

Conceptually these correspond to:

```text
yesterday
today
tomorrow
day_after_tomorrow
three_days_ahead
```

Future dates are intentionally favored over historical dates because the camera scheduler needs upcoming sunrise, sunset, and moonrise information.

The application must calculate these dates according to the observer's local timezone.

The timezone may be learned from a successful astronomy API response rather than hard-coded in configuration.

---

# 5. Astronomy State Initialization

The astronomy state must exist even before the first API request completes.

This is important because downstream commands must be able to inspect predictable state rather than failing because the state object/file does not yet exist.

An initially empty state should conceptually resemble:

```json
{
  "days": {},
  "required_dates": [],
  "missing_dates": [],
  "stale": true,
  "refresh_in_progress": false,
  "last_attempt": null,
  "last_refresh": null,
  "last_request_url": null,
  "last_successful_request_url": null,
  "last_error": null
}
```

Relative aliases may either be persisted explicitly or calculated by accessor functions.

If aliases are persisted, they should include:

```text
yesterday
today
tomorrow
day_after_tomorrow
three_days_ahead
```

A missing date must be represented cleanly, such as `null`, rather than causing an exception.

Initialization must be idempotent.

Existing valid cached data must not be cleared simply because initialization runs again.

---

# 6. Astronomy Refresh

An astronomy refresh performs these operations in this order:

1. Open or initialize astronomy state.
2. Determine the current five-date window.
3. Recompute relative aliases/accessors from already cached data.
4. Determine which required dates are missing.
5. Record that a refresh attempt is starting.
6. Build the range-request URL.
7. Perform one HTTP request for the full five-day range.
8. Validate the HTTP response.
9. Parse JSON.
10. Validate that the response contains a `days` array.
11. Merge returned day records into the cache keyed by their `date`.
12. Remove cached day records outside the current five-day window.
13. Recompute relative aliases/accessors.
14. Recompute missing dates and stale state.
15. Save state atomically.
16. Record successful refresh metadata.

Use one range request rather than five individual requests.

---

# 7. Astronomy Refresh Failure Behavior

A failed refresh must never destroy the last valid cached astronomy data.

Failure includes at least:

* connection error
* timeout
* non-2xx HTTP status
* invalid JSON
* JSON without a valid `days` array
* malformed returned day records

On failure:

* preserve existing `days`
* preserve existing usable data
* set `refresh_in_progress` to false
* record `last_error`
* retain `last_refresh` as the time of the last successful refresh
* retain `last_successful_request_url`
* update aliases/accessors based on the current calendar date and whatever cached records already exist
* recompute `missing_dates`
* recompute `stale`

Example midnight behavior:

Before midnight the cache might contain:

```text
2026-08-01
2026-08-02
2026-08-03
2026-08-04
2026-08-05
```

After midnight, if the new request fails, the required window may become:

```text
2026-08-02
2026-08-03
2026-08-04
2026-08-05
2026-08-06
```

The application must immediately recognize:

```text
yesterday = 2026-08-02
today = 2026-08-03
tomorrow = 2026-08-04
day_after_tomorrow = 2026-08-05
three_days_ahead = missing
```

The cached data remains usable even though the newest date is unavailable.

---

# 8. Meaning of `stale`

`stale` does not mean "the data is several hours old."

Astronomical data for a fixed date does not become invalid merely because time passes.

For the current implementation:

```text
stale = one or more required dates are missing
```

Therefore:

```text
all five required dates available -> stale = false
one or more required dates missing -> stale = true
```

Do not maintain a continuously updated `age_seconds` field.

Consumers can calculate age from `last_refresh` when needed.

---

# 9. Request Metadata

Astronomy state should retain:

```text
last_attempt
last_refresh
last_request_url
last_successful_request_url
last_error
```

Definitions:

### `last_attempt`

When the most recent API request began.

### `last_refresh`

When the most recent valid response was successfully merged into state.

### `last_request_url`

The URL used for the most recent attempted request.

### `last_successful_request_url`

The URL used for the most recent successful request.

### `last_error`

Diagnostic information about the most recent failed refresh.

After a successful refresh, `last_error` should be cleared.

---

# 10. Astronomy Input Fields Used by Scheduling

The scheduler currently depends on these fields from each astronomy day:

```text
date

blue_hour.morning.begin
golden_hour.morning.end

golden_hour.evening.begin
blue_hour.evening.end

solar_position.sunrise_azimuth
solar_position.sunset_azimuth

moonrise
lunar_position.moonrise_azimuth
```

Other fields must remain available in the stored astronomy cache even if the scheduler does not yet use them.

Do not discard API fields unnecessarily.

---

# 11. Solar Planning Boundaries

For every cached astronomy day, extract four camera planning boundaries.

## 11.1 Morning blue-hour begin

Source:

```text
blue_hour.morning.begin
```

Meaning:

```text
Camera must have arrived at the sunrise position.
```

Position:

```text
kind = sunrise
azimuth = solar_position.sunrise_azimuth
```

---

## 11.2 Morning golden-hour end

Source:

```text
golden_hour.morning.end
```

Meaning:

```text
Camera begins transition away from the sunrise position.
```

Position:

```text
kind = sunrise
azimuth = solar_position.sunrise_azimuth
```

---

## 11.3 Evening golden-hour begin

Source:

```text
golden_hour.evening.begin
```

Meaning:

```text
Camera must have arrived at the sunset position.
```

Position:

```text
kind = sunset
azimuth = solar_position.sunset_azimuth
```

---

## 11.4 Evening blue-hour end

Source:

```text
blue_hour.evening.end
```

Meaning:

```text
Camera begins transition away from the sunset position toward the next sunrise position.
```

Position:

```text
kind = sunset
azimuth = solar_position.sunset_azimuth
```

---

# 12. Boundary Representation

Each extracted solar boundary should conceptually contain:

```json
{
  "time": "2026-08-03T05:45:22-07:00",
  "timestamp": 1785751522000,
  "type": "morning_blue_begin",
  "position_kind": "sunrise",
  "azimuth": 67.91,
  "source_date": "2026-08-03"
}
```

The Python implementation does not need to use this exact JSON structure internally.

A dataclass or typed model is encouraged.

The important semantics are:

* timezone-aware event time
* sortable instant
* boundary type
* position kind
* azimuth
* source astronomy date

---

# 13. Chronological Boundary List

Combine the four solar boundaries from all available astronomy days into one list.

Sort the entire list by absolute timestamp.

After extraction, schedule construction must not care whether an event is "today" or "tomorrow."

Calendar-day boundaries are not special to the camera schedule.

Example ordering:

```text
yesterday morning blue begin
yesterday morning golden end
yesterday evening golden begin
yesterday evening blue end
today morning blue begin
today morning golden end
today evening golden begin
today evening blue end
tomorrow morning blue begin
...
```

This chronological representation is what naturally handles overnight camera movement.

---

# 14. Base Schedule Segments

Create one segment between every adjacent pair of usable solar boundaries.

A segment conceptually contains:

```json
{
  "id": "2026-08-03-evening_blue_end-to-morning_blue_begin",
  "type": "transition",
  "purpose": "evening_blue_end_to_morning_blue_begin",

  "start_time": "2026-08-03T20:30:54-07:00",
  "start_timestamp": 1785804654000,

  "end_time": "2026-08-04T05:46:12-07:00",
  "end_timestamp": 1785837972000,

  "start_position": {
    "kind": "sunset",
    "azimuth": 291.9
  },

  "end_position": {
    "kind": "sunrise",
    "azimuth": 68.25
  },

  "source_start_boundary": "evening_blue_end",
  "source_end_boundary": "morning_blue_begin"
}
```

Exact serialization may evolve, but preserve these semantics.

---

# 15. Capture vs Transition Segments

Use one segment representation for both behaviors.

A segment is a fixed-position capture when:

```text
start position == end position
```

Example:

```text
morning_blue_begin -> morning_golden_end
```

Both positions use the same sunrise azimuth.

Therefore:

```text
type = capture
```

A segment is a transition when:

```text
start position != end position
```

Example:

```text
morning_golden_end -> evening_golden_begin
```

This transitions from sunrise azimuth to sunset azimuth.

Therefore:

```text
type = transition
```

Expected repeating solar pattern:

```text
morning blue begin
    ↓
CAPTURE at sunrise position

morning golden end
    ↓
TRANSITION sunrise -> sunset

evening golden begin
    ↓
CAPTURE at sunset position

evening blue end
    ↓
TRANSITION sunset -> next sunrise

next morning blue begin
```

---

# 16. Segment Naming Convention

Keep IDs and purposes deterministic and consistent.

Base schedule convention:

```text
ID:
<source-date>-<start-boundary>-to-<end-boundary>

Purpose:
<start-boundary>_to_<end-boundary>
```

Example:

```text
ID:
2026-08-03-evening_blue_end-to-morning_blue_begin

Purpose:
evening_blue_end_to_morning_blue_begin
```

Do not invent a different naming rule merely because a segment contains a moonrise.

Moonrise-created segments must follow the same boundary-based convention.

---

# 17. Moonrise Candidates

Moonrise is initially treated as a candidate schedule modification.

For every astronomy day with:

```text
moonrise
lunar_position.moonrise_azimuth
```

create a candidate.

Default capture window:

```text
window_start = moonrise - 5 minutes
window_end   = moonrise + 20 minutes
```

The offsets must come from configuration.

Candidate information should include:

```text
source date
moonrise time
moonrise timestamp
window start time
window start timestamp
window end time
window end timestamp
moonrise azimuth
included
reason
containing segment ID
```

---

# 18. Moonrise Inclusion Rule

Start with the solar-only base schedule.

A moonrise is included only when its **entire capture window fits inside one existing transition segment**.

The test is conceptually:

```text
candidate.window_start >= transition.start
AND
candidate.window_end <= transition.end
```

The containing segment must have:

```text
type = transition
```

If no single transition contains the entire Moon window:

```text
included = false
```

Reason example:

```text
Moonrise window does not fit inside one transition segment
```

If it fits:

```text
included = true
```

Reason example:

```text
Moonrise window fits inside transition segment
```

This prevents Moon capture from interfering with fixed sunrise or sunset capture periods.

---

# 19. Additional Moonrise Eligibility Rules

Do not implement these unless needed for clean architecture, but leave room for them:

* camera reachable azimuth
* minimum travel time before moonrise
* minimum travel time after moonrise
* camera mechanical limits
* elevation/terrain visibility
* moon illumination threshold
* weather/cloud conditions

The current rule is that the full Moon window must fit inside one transition.

---

# 20. Moonrise Schedule Insertion

An accepted Moon candidate splits one existing transition into three segments.

Original:

```text
A -> B
```

Becomes:

```text
A -> moonrise
moonrise capture
moonrise -> B
```

Specifically:

## Before Moon

```text
original transition start
    ->
moonrise capture start
```

Start position:

```text
original start position
```

End position:

```text
moonrise position
```

---

## Moon Capture

```text
moonrise - configured before interval
    ->
moonrise + configured after interval
```

Start and end positions:

```text
moonrise position
```

This is initially a fixed hold.

Future versions may track the Moon during this interval.

---

## After Moon

```text
moonrise capture end
    ->
original transition end
```

Start position:

```text
moonrise position
```

End position:

```text
original destination
```

This effectively recalculates the remaining sweep rather than trying to "catch up" to the original unsplit motion path.

---

# 21. Moonrise Segment Names

Apply the normal boundary naming convention.

Example original segment:

```text
evening_blue_end -> morning_blue_begin
```

After insertion:

```text
evening_blue_end -> moonrise_capture_start
moonrise_capture_start -> moonrise_capture_end
moonrise_capture_end -> morning_blue_begin
```

IDs:

```text
2026-08-03-evening_blue_end-to-moonrise_capture_start

2026-08-03-moonrise_capture_start-to-moonrise_capture_end

2026-08-03-moonrise_capture_end-to-morning_blue_begin
```

Purposes:

```text
evening_blue_end_to_moonrise_capture_start

moonrise_capture_start_to_moonrise_capture_end

moonrise_capture_end_to_morning_blue_begin
```

Keep this naming style consistent with unsplit segments.

---

# 22. Multiple Moonrise Candidates

Process Moon candidates chronologically.

The five-day cache may contain several Moon events.

Each accepted Moon candidate modifies its containing transition.

Rejected candidates remain recorded diagnostically.

The final segment list must remain globally chronological.

If future behavior allows more than one optional event inside one transition, candidate evaluation must remain deterministic.

---

# 23. Timestamp Formatting

All astronomical event timestamps from the API are timezone-aware ISO-8601 strings.

For example:

```text
2026-08-03T22:43:19-07:00
```

Calculated Moon window times should preserve the same local offset representation when serialized:

```text
2026-08-03T22:38:19-07:00
2026-08-03T23:03:19-07:00
```

Do not unnecessarily convert those human-readable schedule event strings to:

```text
2026-08-04T05:38:19Z
```

Internally, absolute instants may be UTC or timezone-aware Python datetime values.

Always compare actual instants, never timestamp strings.

Generated metadata timestamps such as:

```text
generated_at
previous_generated_at
source_astronomy_refresh
```

use local-offset ISO-8601 representation where human-readable metadata is stored. Epoch values and timezone-aware datetime values remain appropriate for comparison and ordering.

---

# 24. Schedule Validation

The generated final schedule must be validated before replacing the previously stored valid schedule.

Validate at least:

## Segment-level checks

For every segment:

* start timestamp is valid
* end timestamp is valid
* end is strictly after start
* start position exists
* end position exists
* start azimuth is numeric
* end azimuth is numeric

## Adjacent-segment checks

For every adjacent pair:

```text
current.start_time == previous.end_time
```

There must be no:

* time gaps
* time overlaps

Also verify:

```text
current.start_position == previous.end_position
```

The camera path must be position-continuous.

## Schedule-level checks

* schedule is not empty
* segments are sorted chronologically
* no unexpected overlap exists

If validation fails:

* return a failure exit code
* report validation errors
* do not overwrite the last known valid stored schedule

---

# 25. Camera Schedule Persistent State

Persist the final validated camera schedule.

Conceptually:

```json
{
  "segments": [],
  "generated_at": "...",
  "source_astronomy_refresh": "...",
  "source_request_url": "...",
  "first_segment_start": "...",
  "last_segment_end": "...",
  "segment_count": 0,
  "moonrise_candidates": [],
  "valid": true,
  "last_error": null,
  "previous_generated_at": null
}
```

The exact model may be improved.

---

# 26. Persistent State Requirements

Both astronomy state and camera-schedule state must be safe against concurrent processes.

Potential writers/readers include:

```text
manual CLI execution
manual maintenance invocation
short-lived executor invocation
```

Requirements:

* Linux-compatible advisory locking
* safe reads during another process's write
* bounded lock acquisition or clear failure
* temporary-file write
* flush written data
* fsync where appropriate
* atomic replacement using filesystem rename/replace semantics
* preserve valid existing file when new data cannot be serialized/written
* reject malformed JSON gracefully
* do not silently reset corrupted state without reporting the problem

Prefer a reusable storage abstraction rather than duplicating locking logic.

---

# 27. CLI Behavior

The migration should expose functionality through one primary CLI.

Desired conceptual interface:

```text
astro-ptz astronomy refresh
astro-ptz astronomy show

astro-ptz schedule build
astro-ptz schedule show

astro-ptz status
```

It is acceptable to improve command naming if documented.

## `astronomy refresh`

* initialize state if needed
* calculate required five-day window
* refresh astronomy API
* update persistent state
* report success/failure
* use useful process exit status

## `astronomy show`

Display cached astronomy state or useful summary.

Provide a JSON output option if practical.

## `schedule build`

* read astronomy state
* extract boundaries
* build solar base schedule
* evaluate Moon candidates
* insert accepted Moon events
* validate final schedule
* persist only when valid

## `schedule show`

Display stored camera schedule or useful summary.

Provide a JSON output option if practical.

## `status`

Display concise operational state such as:

```text
astronomy last refresh
missing astronomy dates
astronomy stale
schedule generated time
schedule validity
number of segments
first schedule time
last schedule time
last errors
```

---

# 28. Manual and Maintenance Invocation

No daemon is required.

Manual or externally scheduled maintenance may invoke commands such as:

```text
astro-ptz astronomy refresh
astro-ptz schedule build
```

Autonomous camera execution uses a one-minute systemd timer heartbeat that invokes the short-lived executor; application configuration, not cron or the timer interval, owns movement and astronomy-refresh cadence.

A successful astronomy refresh should preferably also rebuild the camera schedule automatically, or provide a clearly documented way to chain the commands.

The implementation should avoid a race where astronomy state is updated while the schedule builder reads a partially written file.

The state-storage locking and atomic replacement requirements exist specifically to prevent that.

---

# 29. Scheduling Data Flow

The Python architecture should conceptually implement:

```text
CONFIGURATION
      |
      v
ASTRONOMY REFRESH
      |
      v
persistent astronomy state
      |
      v
extract solar boundaries
      |
      v
sort all boundaries chronologically
      |
      v
build solar-only base segments
      |
      v
evaluate moonrise candidates
      |
      v
insert qualifying moonrise segments
      |
      v
validate final schedule
      |
      v
persistent camera schedule
```

---

# 30. Important Design Principle: Dates vs Timestamps

Relative dates are useful for obtaining enough astronomy data:

```text
yesterday through three days ahead
```

Once boundaries are extracted, date labels should no longer drive schedule execution.

The schedule is one continuous chronological timeline.

This is intentional and critical.

For example:

```text
2026-08-03 evening blue-hour end
    ->
2026-08-04 morning blue-hour begin
```

is simply one transition segment.

No special midnight handling should be necessary in schedule execution.

---

# 31. Schedule Position Representation

Stored base schedule positions contain astronomical information rather than actual camera coordinates.

Example:

```json
{
  "kind": "sunrise",
  "azimuth": 67.91
}
```

or:

```json
{
  "kind": "moonrise",
  "azimuth": 77.05
}
```

Do not invent ONVIF pan/tilt coordinates in the stored base schedule. The implemented calibration and PTZ-resolution layers convert astronomical target positions into physical camera PTZ coordinates without mutating that schedule.

---

# 32. PTZ Architecture

The camera-control layer remains separate from schedule generation.

Implemented model:

```text
schedule target
    |
    v
astronomical azimuth
    |
    v
camera calibration mapping
    |
    v
ONVIF absolute PTZ coordinate
    |
    v
ONVIF adapter
    |
    v
camera
```

Reference test camera:

```text
Sunba P636 V2
```

The implementation should target standard ONVIF PTZ behavior so other compatible cameras can be supported.

Do not add Sunba-specific behavior to astronomy or scheduling modules.

---

# 33. Calibration

The relationship between real-world azimuth and ONVIF absolute pan position is established per camera by persisted calibration observations and a fitted model.

Expect multiple calibration points, conceptually:

```text
azimuth -> camera pan coordinate
```

Do not assume the mapping is linear.

Calibration tooling includes commands to:

* query current PTZ position
* move camera manually
* record calibration point
* list calibration points
* resolve target positions
* test calculated pointing

The resulting calibration remains camera-specific and logically separate from astronomy and schedule state.

---

# 34. Testing Fixtures

Create realistic offline fixtures from representative astronomy API responses.

At least one fixture should include a moonrise that fits inside the overnight transition.

Representative known example:

```text
Date: 2026-08-03

Morning blue begin:
2026-08-03T05:45:22-07:00

Morning golden end:
2026-08-03T06:48:35-07:00

Evening golden begin:
2026-08-03T19:27:50-07:00

Evening blue end:
2026-08-03T20:30:54-07:00

Sunrise azimuth:
67.91

Sunset azimuth:
291.90

Moonrise:
2026-08-03T22:43:19-07:00

Moonrise azimuth:
77.05

Moon window:
2026-08-03T22:38:19-07:00
through
2026-08-03T23:03:19-07:00
```

This Moon window belongs inside the overnight transition:

```text
2026-08-03 evening_blue_end
    ->
2026-08-04 morning_blue_begin
```

and must split that transition into three contiguous segments.

---

# 35. Important Regression Test

Using suitable adjacent-day fixture data, verify that the segment after the example Moon capture resembles:

```json
{
  "type": "transition",
  "purpose": "moonrise_capture_end_to_morning_blue_begin",
  "start_time": "2026-08-03T23:03:19-07:00",
  "end_time": "2026-08-04T05:46:12-07:00",
  "start_position": {
    "kind": "moonrise",
    "azimuth": 77.05
  },
  "end_position": {
    "kind": "sunrise",
    "azimuth": 68.25
  },
  "source_start_boundary": "moonrise_capture_end",
  "source_end_boundary": "morning_blue_begin"
}
```

The exact epoch values may be independently calculated in Python.

This regression is useful because it verifies:

* cross-midnight ordering
* Moon insertion
* local-offset timestamp preservation
* destination uses the following day's sunrise position
* continuity after Moon capture

---

# 36. Accuracy Scope

This project does not calculate astronomy itself.

Do not duplicate Skyfield calculations from the separate Sun/Moon API.

The external API has already been compared against Sunrise-Sunset.org and found sufficiently accurate for this project.

A future task remains to perform broader cross-date accuracy testing and tune strict Sunrise-Sunset.org compatibility if desired.

This remains a future accuracy-tuning task rather than a prerequisite for the current release baseline.

---

# 37. Historical Migration Acceptance Criteria

The following historical migration acceptance criteria are retained for regression and project history. They do not limit the current PTZ and executor behavior specified below:

* project installs into `.venv`
* CLI runs without Node-RED
* CLI runs without Home Assistant
* configuration loads correctly
* astronomy state initializes safely
* five-day astronomy request is generated correctly
* successful API response is cached
* failed API response preserves usable cached data
* cached dates outside the rolling window are pruned
* date aliases/accessors update correctly across midnight
* stale state reflects missing required dates
* solar planning boundaries are correctly extracted
* boundaries from all dates are globally sorted
* base capture and transition segments are generated
* transitions naturally span midnight
* qualifying moonrise is detected
* non-qualifying moonrise is rejected with a reason
* qualifying moonrise splits one transition into three segments
* final schedule is continuous
* final schedule validation succeeds
* invalid schedule cannot overwrite previous valid schedule
* astronomy state is persisted safely
* camera schedule is persisted safely
* concurrent access is protected by locking
* writes are atomic
* tests run offline
* README explains development and maintenance invocation
* explicit manual and executor camera movement is tested separately from offline scheduling tests


## Current release baseline: PTZ, calibration, and executor

The current release includes astronomy caching and schedule generation, ONVIF/PTZ calibration and movement infrastructure, and short-lived autonomous executor orchestration.

Implemented capabilities and invariants:

1. Integrate a maintained Python ONVIF client library.
2. Discover and report camera ONVIF/PTZ capabilities and current PTZ position.
3. Discover supported pan, tilt, and zoom coordinate ranges where available.
4. Keep camera-facing behavior behind a camera-independent PTZ abstraction.
5. Persist calibration data separately and provide CLI tools for inspecting the camera and collecting calibration data.
6. Cover camera-facing behavior with mocked ONVIF unit tests.
7. Keep all camera credentials, addresses, and device-specific private values out of committed files.

The reference test camera is a Sunba P636 V2, but the implementation should remain portable to standard ONVIF PTZ cameras.

Calibration is required. Do not assume that astronomical azimuth maps directly or linearly to the camera's ONVIF pan coordinate.

Manual movement remains explicit; the executor is the supported autonomous movement path.

Any camera movement command must be clearly explicit in the CLI and must not be invoked as a side effect of read-only inspection commands.

Calibration persistence should remain logically separate from astronomy state and schedule state.

Do not couple schedule generation directly to ONVIF transport logic.

## Calibration fitting and azimuth resolution

Calibration observations are approximate visual landmark measurements. Preserve raw points, normalize physical azimuth to 0–360°, then fit a single least-squares linear model to an algorithmically unwrapped circular ONVIF pan branch. This keeps the runtime azimuth representation ordinary and moves circular handling to the camera coordinate where it belongs.

Persist the accepted model with its slope, intercept, pan range/period, pan-unwrapping method, residual statistics, timestamp, status, and warning summary in the separate calibration state file. Keep raw points intact. Warn about residual outliers; a fit exceeding the configured RMS acceptance threshold must not replace a previously valid model.

Provide explicit fitting and read-only azimuth-resolution commands. Resolution normalizes physical azimuth to the 0–360° circle, calculates raw pan, then wraps it into the saved reported camera pan range. It must never move the camera. Schedule execution consumes this resolution through separately explicit planning and movement paths.

## Schedule-to-PTZ target resolution

Keep stored schedule segments camera-independent and expressed as astronomical positions. A separate read-only resolution layer may derive start/end PTZ targets using the persisted calibration model. The derived view must retain source kind/azimuth, resolved pan, raw-pan/wrap diagnostics, and calibration model provenance without mutating or persisting the base schedule.

Schedule target resolution must not fit calibration, query ONVIF, or move a camera. It validates endpoint continuity; current planning/execution consume this derived result separately.

## Current schedule state and desired target

A pure, read-only planning layer may select the active persisted segment for a timezone-aware evaluation instant using `start_timestamp <= now < end_timestamp`. It must report no active segment before the schedule begins or after it ends. For captures, the desired pan is the fixed resolved target. For transitions, interpolate the resolved endpoint raw-pan values by timestamp progress, then wrap the interpolated value into the persisted circular camera pan range. Do not interpolate wrapped endpoint pan values directly and do not invent an independent shortest-path rule.

This layer exposes a read-only CLI inspection command; it does not persist current state, fit calibration, instantiate ONVIF transport, query the camera, or move it.

## Shortest circular transition paths

Calibration resolves astronomical endpoints to circular pan coordinates, but its raw fitting branch must not determine travel direction. For every transition, derive the shortest signed circular delta between wrapped endpoint pans using the saved pan range/period, interpolate that delta by progress, then wrap the result. The delta magnitude must not exceed half a period. At an exact half-period tie, preserve the direct signed endpoint difference for deterministic behavior.

Seam crossings are normal. Each moonrise transition leg and each cross-midnight transition independently chooses its shortest circular path; date, astronomy event kind, and raw calibration branch must not influence direction. Capture segments remain fixed. This remains read-only planning with no camera transport or execution.

## Explicit one-shot current-pan application

An explicit manual command may bridge the current-state planner to the ONVIF adapter. Its default mode reads actual camera position and reports circular desired-versus-actual pan error without movement. A separate, obvious movement flag issues exactly one absolute pan move, then performs bounded polling and final verification. The default timeout is 15 seconds and the default polling interval is 0.25 seconds; both are configuration values. It may use normalized ONVIF MoveStatus (`moving`, `idle`, `unknown`, or `unsupported`) when supplied, but an in-tolerance measured position is sufficient because MoveStatus is optional and may be unreliable. A timeout reports the last observed position and fails without issuing another movement command.

`--no-wait` is an explicit fast-return movement option. It sends the same one move but performs no post-move polling or final verification, and reports `within_tolerance` as null. It must reuse planner output and the existing ONVIF movement primitive rather than duplicating schedule/calibration logic.

Pan-only movement preserves current tilt/zoom; `--axes all` explicitly commands planned pan/tilt/zoom. Validation uses camera ranges and bounded verification; historical overrides remain required. No correction loop or Python daemon exists.

## Target-type tilt and zoom framing

Static `PTZ_FRAMING` policy provides finite numeric tilt and zoom values for each required kind: `sunrise`, `sunset`, and `moonrise`. It is separate from calibration: calibration maps azimuth to pan, while framing maps target kind to tilt/zoom. Derived schedule endpoints include all three coordinates without mutating the stored astronomy schedule. Captures hold identical framing at both endpoints; transitions linearly interpolate tilt and zoom, including each moonrise leg independently. Planning remains offline and camera-independent. Explicit one-shot movement defaults to compatibility-safe pan-only behavior, while `--axes all` and the autonomous executor use the planned tilt and zoom as well.

## Automatic astronomical targeting preference

`ASTRO_TARGET_AZIMUTH_MIN_DEGREES` and `ASTRO_TARGET_AZIMUTH_MAX_DEGREES` are automatic astronomical targeting preferences, not physical ONVIF limits, PTZ capability limits, calibration limits, or manual movement restrictions. The resolver preserves true source azimuth and applies the simple inclusive linear preference interval before calibration: source azimuth → target azimuth → calibration → pan. Base astronomy and stored schedule positions remain unchanged. With `0..215`, source sunset `287.52` yields target sunset `215.0` and `azimuth_preference_applied: true`. The existing shortest circular pan algorithm then operates on those resolved endpoint pans.

## Explicit manual three-axis movement

`schedule apply-current --move` remains compatibility-safe pan-only movement and is equivalent to `--axes pan`: it commands planned pan with the camera's current tilt and zoom. `--axes all` is the explicit opt-in for one AbsoluteMove containing the already-planned pan, tilt, and zoom. Live movement validates every commanded axis against ONVIF-reported ranges without clamping. Waited verification uses circular pan tolerance plus configured linear tilt and zoom tolerances for all-axis moves; pan-only verification remains pan-only. `--no-wait` still performs one move and no post-move verification. No correction movement is issued; the executor uses the existing all-axis movement path and has no autonomous correction loop.

## Short-lived autonomous executor

`executor run` is a short-lived, one-minute-systemd-heartbeat invocation, not a daemon. Application minute intervals control movement and refresh with a five-second early tolerance. It has a non-blocking lock, performs at most one all-axis move before maintenance, persists status, and returns `already_running` on overlap without doing work. `last_move_cycle` is separate from attempts; failed and no-active-segment due cycles advance it, while paused cycles do not. Not-due cycles avoid camera access but still check maintenance. Pause blocks autonomous movement only. Missing, malformed, stale, incomplete, or due astronomy refreshes; successful refresh rebuilds schedule. The executor has no autonomous correction loop.

Failed post-move verification includes the final reported tilt and zoom, absolute error for each axis, and whether polling timed out in the executor's default output. Pan error is in degrees. Tilt and zoom errors use camera coordinates. The output identifies unavailable readings and includes the last polling read error when present. These diagnostics use the existing verification polls and require no configuration.

## Standard Sunrise-Sunset.org v2 compatibility

Standard v2 supports solar scheduling. Missing lunar position/moonrise azimuth does not make state stale; moonrise capture is skipped diagnostically. Enhanced compatible APIs can provide azimuth and enable moonrise targeting.

---

# 38. Future feature areas

## Capture and operational extensions

* manual override policy beyond the existing explicit movement commands
* timelapse/capture orchestration after camera movement
* weather-aware operational decisions

## Timelapse integration

* settle time after movement
* image capture
* storage/file naming
* capture diagnostics
* optional weather/cloud/fog integration
