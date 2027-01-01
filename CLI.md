# CLI reference

The general command form is:
~~~text
astro-ptz [--config PATH] [--version] GROUP COMMAND [options]
~~~
`--config PATH` loads a specific local Python configuration file. `--version` prints the installed package version and exits. `--json` is available on most operational commands and emits full structured diagnostic output instead of concise text.
Production invocations commonly begin with:
~~~bash
/opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    ...
~~~
The examples below use the shorter `astro-ptz ...` form. See [INSTALL.md](INSTALL.md) for production setup and [CONFIGURATION.md](CONFIGURATION.md) for settings.

## Side-effect legend

Each command below uses these labels:

- **SAFE / OFFLINE** — no astronomy-provider request and no camera contact.
- **ASTRONOMY API** — may contact the configured external astronomy provider.
- **CAMERA READ** — contacts the camera but does not issue movement.
- **MOVES CAMERA** — may issue an ONVIF movement command.
- **WRITES STATE** — creates or changes persistent application state.
A command can have more than one label. “Safe” refers to camera and provider contact; some safe commands still write local state as noted.

## Help and version

### `astro-ptz --help`

Shows top-level command groups and exits.
~~~bash
astro-ptz --help
~~~
**Side effects:** SAFE / OFFLINE.
**Exit status:** 0 when help is displayed; parser errors use the command-error status.

### `astro-ptz --version`

Prints the installed `astro-ptz` package version and exits.
~~~bash
astro-ptz --version
~~~
**Side effects:** SAFE / OFFLINE.
**Exit status:** 0 when the version is displayed.
Each group also accepts `--help`, for example `astro-ptz schedule --help`. Command-specific help is available after a group and command.

## Top-level status

### `astro-ptz status`

Reports concise astronomy-cache and stored-schedule state together.
~~~bash
astro-ptz status [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Initializes and normalizes local astronomy state if necessary, then reads schedule state. It does not contact the provider or camera. Default output is concise; `--json` shows the combined structured summaries.
**Options:** `--json`.
**Exit status:** 0 on normal reporting; configuration or state errors return the command-error status.

## Astronomy commands

### `astro-ptz astronomy refresh`

Requests one rolling astronomy date range from the configured provider and updates the persistent astronomy cache.
~~~bash
astro-ptz astronomy refresh [--json]
~~~
**Side effects:** ASTRONOMY API; WRITES STATE.
**Behavior:** Calculates the required yesterday-through-three-days-ahead window, makes one provider request, updates returned date records, and refreshes aliases and stale status. If refresh fails, existing usable cached data is retained according to [SPEC.md](SPEC.md).
**Options:** `--json`.
**Exit status:** 0 on refresh success; 1 on a handled provider refresh failure; 2 for configuration, state, or other caught command errors.
~~~bash
astro-ptz astronomy refresh
~~~

### `astro-ptz astronomy show`

Shows local astronomy-cache status without requesting the provider.
~~~bash
astro-ptz astronomy show [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Initializes and normalizes local astronomy state and prints a concise summary by default. `--json` prints the full cached state. It does not make an astronomy API request or contact the camera.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught configuration or state errors.
~~~bash
astro-ptz astronomy show --json
~~~

## Schedule commands

### `astro-ptz schedule build`

Builds a new schedule from cached astronomy data.
~~~bash
astro-ptz schedule build [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Reads and normalizes cached astronomy, extracts solar boundaries, builds the solar schedule, evaluates moonrise candidates, validates the result, and persists only a valid schedule. It never contacts the astronomy provider or camera. A failed validation does not replace a previous valid schedule.
**Options:** `--json`.
**Exit status:** 0 on a successful build; 1 on build or validation failure; 2 for caught configuration or state errors.
~~~bash
astro-ptz schedule build
~~~

### `astro-ptz schedule show`

Shows the stored camera schedule summary or full stored state.
~~~bash
astro-ptz schedule show [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Reads the persisted schedule only. It does not contact the provider or camera and does not build a replacement schedule.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught configuration or state errors.
~~~bash
astro-ptz schedule show --json
~~~

### `astro-ptz schedule resolve-ptz`

Resolves stored astronomy-only schedule endpoints through saved calibration, framing, and target preference.
~~~bash
astro-ptz schedule resolve-ptz [--segment-id ID] [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Produces a derived resolution view without mutating the base schedule. It applies the configured automatic target preference before calibration and includes resolved PTZ diagnostics. It never contacts the camera.
**Options:** `--segment-id ID` limits output to one stored segment; `--json` emits full diagnostics.
**Exit status:** 0 for a valid resolution; 1 when the resolution result is invalid; 2 for caught configuration, calibration, or state errors.
~~~bash
astro-ptz schedule resolve-ptz --segment-id SEGMENT_ID --json
~~~

### `astro-ptz schedule current`

Selects the active schedule segment and calculates the desired PTZ target at an evaluation time.
~~~bash
astro-ptz schedule current [--at OFFSET_ISO] [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Uses the persisted schedule, saved calibration, framing, and target preference to calculate a capture target or interpolated transition target. It does not contact the camera or change the schedule.
**Options:** `--at OFFSET_ISO` chooses an explicit timezone-aware evaluation time; `--json` emits the full plan.
**Exit status:** 0 on a computed result; 2 for invalid timestamps, configuration, calibration, or state errors.
~~~bash
astro-ptz schedule current --at 2026-08-15T19:30:00-07:00
~~~

### `astro-ptz schedule apply-current`

Compares the current planned target with the camera and can explicitly apply it once.
~~~bash
astro-ptz schedule apply-current \
    [--at OFFSET_ISO] \
    [--move] \
    [--axes pan|all] \
    [--no-wait] \
    [--allow-historical-time] \
    [--json]
~~~
**Side effects:** CAMERA READ by default; MOVES CAMERA with `--move`.
**Default behavior:** Reads the stored schedule, calculates the current desired target, contacts the camera for its actual position, and reports the comparison. It does not move without `--move`.
**`--move`:** Sends exactly one AbsoluteMove.
**`--axes pan`:** The default. Commands planned pan while preserving the camera's currently reported tilt and zoom.
**`--axes all`:** Commands planned pan, tilt, and zoom in the same single AbsoluteMove.
**`--no-wait`:** Requires `--move`. Returns after sending that one move without polling or final verification.
**`--at OFFSET_ISO`:** Uses an explicit timezone-aware planning instant.
**`--allow-historical-time`:** Required when combining `--move` with an explicit `--at`.
**`--json`:** Emits the full comparison, requested target, movement, and verification diagnostics.
**Exit status:** A waited move returns 1 when movement occurred but final verification is outside tolerance. Input, configuration, state, PTZ, and timestamp errors return 2. Otherwise the command returns 0.
~~~bash
# CAMERA READ only
astro-ptz schedule apply-current

# MOVES CAMERA: one planned pan move
astro-ptz schedule apply-current --move

# MOVES CAMERA: one planned pan/tilt/zoom move
astro-ptz schedule apply-current --move --axes all
~~~

## PTZ commands

### `astro-ptz ptz info`

Reports camera and selected-profile information.
~~~bash
astro-ptz ptz info [--json]
~~~
**Side effects:** CAMERA READ.
**Behavior:** Contacts the camera for ONVIF/PTZ information; it does not move the camera or write application state.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught PTZ, configuration, or state errors.

### `astro-ptz ptz profiles`

Lists camera media profiles and identifies the selected profile.
~~~bash
astro-ptz ptz profiles [--json]
~~~
**Side effects:** CAMERA READ.
**Behavior:** Contacts the camera but does not move it or write application state.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught errors.

### `astro-ptz ptz position`

Reports the current ONVIF PTZ position.
~~~bash
astro-ptz ptz position [--json]
~~~
**Side effects:** CAMERA READ.
**Behavior:** Contacts the camera to read its position; it never requests movement.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught errors.

### `astro-ptz ptz capabilities`

Reports ONVIF PTZ capabilities and supported coordinate ranges.
~~~bash
astro-ptz ptz capabilities [--json]
~~~
**Side effects:** CAMERA READ.
**Behavior:** Contacts the camera to inspect supported PTZ spaces and ranges; it does not move the camera.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught errors.

### `astro-ptz ptz move-absolute`

Sends one explicit absolute ONVIF PTZ movement command.
~~~bash
astro-ptz ptz move-absolute \
    --pan PAN \
    --tilt TILT \
    [--zoom ZOOM] \
    [--json]
~~~
**Side effects:** MOVES CAMERA.
**Behavior:** `--pan` and `--tilt` are required numeric values; `--zoom` is optional. This command sends coordinates supplied by the user. It does not apply schedule, calibration, or target-preference logic. Inspect camera capabilities before using it.
**Options:** `--pan PAN`; `--tilt TILT`; optional `--zoom ZOOM`; `--json`.
**Exit status:** 0 on success; 2 for parsing, configuration, or PTZ errors.
~~~bash
# MOVES CAMERA
astro-ptz ptz move-absolute --pan PAN --tilt TILT --zoom ZOOM
~~~

### `astro-ptz ptz calibration-add`

Records an observed real-world azimuth against the camera's current reported position.
~~~bash
astro-ptz ptz calibration-add \
    --azimuth DEGREES \
    [--note TEXT] \
    [--json]
~~~
**Side effects:** CAMERA READ; WRITES STATE.
**Behavior:** Contacts the camera to read its current position, then stores that observation in calibration state. It does not move the camera itself.
**Options:** required `--azimuth DEGREES`; optional `--note TEXT`; `--json`.
**Exit status:** 0 on success; 2 for caught configuration, PTZ, or state errors.
~~~bash
astro-ptz ptz calibration-add --azimuth 123.4 --note "known landmark"
~~~

### `astro-ptz ptz calibration-remove`

Removes one stored calibration observation by its point ID.
~~~bash
astro-ptz ptz calibration-remove POINT_ID [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Changes only calibration state and does not contact the camera.
**Options:** positional `POINT_ID`; `--json`.
**Exit status:** 0 if the point was removed; 1 if it was not found; 2 for caught errors.

### `astro-ptz ptz calibration-show`

Shows stored calibration observations and fit state.
~~~bash
astro-ptz ptz calibration-show [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Reads calibration state without contacting the camera. Default text includes the point count and points; `--json` returns the full stored calibration state.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught errors.

### `astro-ptz ptz calibration-fit`

Fits the saved calibration observations to the camera's reported absolute pan range.
~~~bash
astro-ptz ptz calibration-fit [--json]
~~~
**Side effects:** CAMERA READ; WRITES STATE.
**Behavior:** Contacts the camera to obtain its pan capability range, fits saved observations, and stores an accepted model. It does not move the camera. A rejected fit does not replace a previous valid model.
**Options:** `--json`.
**Exit status:** 0 for an accepted fit; 1 for a rejected/non-accepted fit; 2 for caught capability, configuration, fit, or state errors.

### `astro-ptz ptz resolve-azimuth`

Resolves a physical azimuth through the saved calibration model.
~~~bash
astro-ptz ptz resolve-azimuth AZIMUTH [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Uses saved calibration to report raw and wrapped pan plus calibration diagnostics. It makes no ONVIF connection and never moves the camera.
**Options:** positional `AZIMUTH`; `--json`.
**Exit status:** 0 on success; 2 for caught calibration or configuration errors.
~~~bash
astro-ptz ptz resolve-azimuth 123.4 --json
~~~

## Executor commands

### `astro-ptz executor run`

Runs one short-lived autonomous executor cycle; systemd normally invokes this command through its one-minute timer heartbeat.
~~~bash
astro-ptz executor run [--json]
~~~
**Side effects:** ASTRONOMY API when refresh is due; MOVES CAMERA when movement is due; WRITES STATE.
**Behavior:** Acquires a non-blocking executor lock. On overlap it reports `already_running` and performs no camera, provider, or schedule work. Otherwise it can issue at most one all-axis AbsoluteMove, before astronomy refresh and schedule maintenance. A not-due movement cycle does not contact the camera. Due maintenance can refresh astronomy and rebuild schedule. Pause blocks autonomous movement but does not block maintenance. There is no autonomous correction loop.

When post-move verification fails, the default output includes `final_tilt`, `final_zoom`, `pan_error_degrees`, `tilt_error`, `zoom_error`, and `verification_timed_out`. Missing readings and their errors are shown as `unavailable`. `verification_last_read_error` appears when polling encounters a read error. This output is enabled by default.

**Options:** `--json`.
**Exit status:** 0 for a completed executor invocation, including a reported `already_running` or recorded operational failure; 2 for caught command-level errors.
~~~bash
# May move the camera when due.
astro-ptz executor run
~~~

### `astro-ptz executor pause`

Creates the persistent pause marker used by the autonomous executor.
~~~bash
astro-ptz executor pause [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Blocks autonomous movement only. Manual commands and astronomy maintenance remain available. The operation is idempotent.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught state or configuration errors.

### `astro-ptz executor resume`

Removes the persistent autonomous-executor pause marker.
~~~bash
astro-ptz executor resume [--json]
~~~
**Side effects:** SAFE / OFFLINE; WRITES STATE.
**Behavior:** Allows the next due autonomous movement cycle to run. The operation is idempotent.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught state or configuration errors.

### `astro-ptz executor status`

Shows executor heartbeat, pause, stale, cadence, and last-result information.
~~~bash
astro-ptz executor status [--json]
~~~
**Side effects:** SAFE / OFFLINE.
**Behavior:** Reads executor and astronomy state without contacting the camera or provider. Default output is concise; `--json` includes full structured status.
**Options:** `--json`.
**Exit status:** 0 on success; 2 for caught state or configuration errors.

## Time values for `--at`

`schedule current` and `schedule apply-current` accept `--at OFFSET_ISO` only with a timezone-aware ISO-8601 value. An explicit UTC offset is required. `Z` is accepted and normalized as UTC; naive local timestamps are rejected.
Valid public-safe examples:
~~~text
2026-08-15T19:30:00-07:00
2026-08-16T02:30:00Z
~~~
When combined with `schedule apply-current --move`, an explicit `--at` also requires `--allow-historical-time`.

## JSON output

`--json` emits fuller structured diagnostics, useful for scripting and troubleshooting. Its fields intentionally expose more information than the default concise text output. Treat exact JSON field names as implementation and persisted-state-model details rather than a promise to duplicate every default text field.

## Exit status

The CLI explicitly uses these outcomes:

- **0** — successful command handling. Executor runs can still report recorded operational conditions in their output, including `already_running` or a failed move/refresh.
- **1** — explicit operational or validation failure: astronomy refresh failure, schedule build failure, invalid schedule resolution, calibration-fit rejection, calibration-remove with no matching point, or waited `apply-current --move` verification outside tolerance.
- **2** — parser/input or caught configuration, state, PTZ, calibration, schedule-resolution, current-schedule, apply-current, OS, or value errors.
Read the command output, especially with `--json`, in addition to relying on the process status.

## Production examples

Translate a short example such as:
~~~bash
astro-ptz executor status
~~~
into the production service-account form:
~~~bash
sudo -u astro-ptz /opt/astro-ptz/.venv/bin/astro-ptz \
    --config /opt/astro-ptz/config/astro_ptz.py \
    executor status
~~~
Local development commands that inspect files may not require `sudo`. In production, mutable state is normally owned by the `astro-ptz` service account, so running operational commands as that account is the simplest consistent model.
