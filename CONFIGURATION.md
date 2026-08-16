# Configuration

astro-ptz configuration is a local Python file. In production it normally lives at:

~~~text
/opt/astro-ptz/config/astro_ptz.py
~~~

Copy `config/astro_ptz.example.py` to that private path and edit it for the site. Do not commit the private file: it can contain camera credentials and site coordinates. Runtime state does not belong in the configuration file; production mutable state normally lives in `/var/lib/astro-ptz`. Relative `STATE_DIRECTORY` values remain supported for local and development installs.

The example groups settings as required/site-specific, scheduling/behavior, network/locking, and calibration/movement verification. The loader accepts Python numeric values or values convertible with `int()` or `float()` where noted.

## Required / site-specific settings

### `ASTRONOMY_API_BASE_URL`

**Purpose:** Base URL of the external astronomy provider. astro-ptz adds its date, location, and time-format request parameters.
**Type:** string HTTP or HTTPS URL.
**Example:** `"https://api.sunrise-sunset.org/v2"`.
**Normally changed:** Yes.
**Behavior:** Required. The loader strips a trailing `?` and rejects a value that does not begin with `http://` or `https://`. Standard Sunrise-Sunset.org v2 supports solar scheduling and may provide moonrise time, but no documented moonrise azimuth; moonrise camera capture is skipped when azimuth is unavailable. The optional compatible [sun-moon-api](https://github.com/danmalone326/sun-moon-api) provider adds `lunar_position.moonrise_azimuth` for moonrise targeting.

### `LATITUDE`

**Purpose:** Observer latitude sent to the astronomy provider.
**Type:** numeric, converted to `float`.
**Example:** `35.00000` placeholder.
**Units:** decimal degrees.
**Normally changed:** Yes.
**Behavior:** Required and validated in the inclusive range -90 through 90. Use private site coordinates only in the uncommitted local file.

### `LONGITUDE`

**Purpose:** Observer longitude sent to the astronomy provider.
**Type:** numeric, converted to `float`.
**Example:** `-120.00000` placeholder.
**Units:** decimal degrees.
**Normally changed:** Yes.
**Behavior:** Required and validated in the inclusive range -180 through 180. Do not publish local coordinates unnecessarily.

### `CAMERA_HOST`

**Purpose:** ONVIF camera host name or IP address.
**Type:** non-empty string when camera connection is configured; otherwise `None`/omitted.
**Example:** `"192.0.2.10"` placeholder.
**Normally changed:** Yes for camera use.
**Behavior:** The adapter passes this value as the ONVIF host; use a host name or address rather than an assumed URL format. If any of host, username, or password is configured, all three must be non-empty strings.

### `CAMERA_PORT`

**Purpose:** ONVIF service port.
**Type:** integer, converted with `int()`.
**Example/default:** `80`.
**Units:** TCP port number.
**Normally changed:** Sometimes.
**Behavior:** Optional in the loader and validated from 1 through 65535. Use the port advertised or documented by the specific camera.

### `CAMERA_USERNAME`

**Purpose:** ONVIF authentication user name.
**Type:** non-empty string when camera connection is configured; otherwise `None`/omitted.
**Example:** `"example-user"` placeholder.
**Normally changed:** Yes for camera use.
**Behavior:** Must be configured together with `CAMERA_HOST` and `CAMERA_PASSWORD`. Keep it private and use restrictive permissions on the configuration file.

### `CAMERA_PASSWORD`

**Purpose:** ONVIF authentication password.
**Type:** non-empty string when camera connection is configured; otherwise `None`/omitted.
**Example:** `"example-password"` placeholder.
**Normally changed:** Yes for camera use.
**Behavior:** Must be configured together with `CAMERA_HOST` and `CAMERA_USERNAME`. Never commit this value.

### `CAMERA_PTZ_PROFILE_TOKEN`

**Purpose:** Selects a specific ONVIF media profile for PTZ use.
**Type:** string token or `None`.
**Example/default:** `None`.
**Normally changed:** Sometimes.
**Behavior:** Optional. When set, the adapter requires a camera profile with that token. When unset, it selects the first PTZ-enabled media profile it finds. Use `ptz profiles` to inspect available profiles.

### `STATE_DIRECTORY`

**Purpose:** Directory containing persistent mutable application state.
**Type:** path-like value, converted to a `pathlib.Path`.
**Example:** `"/var/lib/astro-ptz"`.
**Normally changed:** Yes.
**Behavior:** Required. An absolute path is used directly. A relative path is resolved relative to the directory containing the configuration file. It holds astronomy, camera-schedule, calibration, executor, and pause state, together with state lock files where applicable. The production service account must be able to create and write this directory; see [INSTALL.md](INSTALL.md).

## Scheduling and behavior

### `MOONRISE_BEFORE_MINUTES`

**Purpose:** Beginning offset for a moonrise capture candidate.
**Type:** integer, converted with `int()`.
**Example/default:** `5`.
**Units:** minutes before moonrise.
**Normally changed:** Sometimes.
**Behavior:** Optional in the loader and must be non-negative. The candidate window begins this many minutes before the provider's moonrise time.

### `MOONRISE_AFTER_MINUTES`

**Purpose:** Ending offset for a moonrise capture candidate.
**Type:** integer, converted with `int()`.
**Example/default:** `20`.
**Units:** minutes after moonrise.
**Normally changed:** Sometimes.
**Behavior:** Optional in the loader and must be positive. The full before/after window must fit within one existing transition before moonrise is inserted.

### `PTZ_MOVE_INTERVAL_MINUTES`

**Purpose:** Autonomous executor movement cadence.
**Type:** numeric, converted to `float`.
**Example/default:** `1` / `1.0`.
**Units:** minutes.
**Normally changed:** Sometimes.
**Behavior:** Optional in the loader. The systemd timer still provides a one-minute heartbeat; this setting controls when a heartbeat considers movement due. The current loader does not impose an additional finite or positive range check, so use a sensible positive value. This is not a deadband or movement threshold.

### `ASTRONOMY_REFRESH_INTERVAL_MINUTES`

**Purpose:** Autonomous executor astronomy-refresh cadence.
**Type:** numeric, converted to `float`.
**Example/default:** `360` / `360.0`.
**Units:** minutes.
**Normally changed:** Sometimes.
**Behavior:** Optional in the loader and separate from movement cadence. The one-minute timer does not replace this setting. Missing, malformed, stale, or incomplete astronomy can force refresh sooner under executor rules. The current loader does not impose an additional finite or positive range check.

### `ASTRO_TARGET_AZIMUTH_MIN_DEGREES`

**Purpose:** Lower bound of the automatic astronomical target preference.
**Type:** numeric, converted to `float`.
**Example/default:** `0.0`.
**Units:** degrees.
**Normally changed:** Sometimes.
**Behavior:** Optional. Together with the maximum, it must be finite and satisfy `0 <= minimum <= maximum < 360`. The inclusive linear preference applies after source astronomy azimuth is known and before calibration. It preserves source astronomy truth.

### `ASTRO_TARGET_AZIMUTH_MAX_DEGREES`

**Purpose:** Upper bound of the automatic astronomical target preference.
**Type:** numeric, converted to `float`.
**Example/default:** `215.0` example preference.
**Units:** degrees.
**Normally changed:** Sometimes.
**Behavior:** Optional. It shares the finite `0 <= min <= max < 360` validation with the minimum. It is not a physical camera limit, ONVIF capability range, calibration validity range, or restriction on manual PTZ movement. `215.0` is an example preference, not a universal safe camera limit.

### `PTZ_FRAMING`

**Purpose:** Static tilt/zoom framing policy for schedule target kinds.
**Type:** mapping of mappings.
**Example:** `{"sunrise": {"tilt": -0.50, "zoom": 0.20}, ...}`.
**Normally changed:** Yes.
**Behavior:** Required. It must contain `sunrise`, `sunset`, and `moonrise`. Each nested mapping must contain finite numeric `tilt` and `zoom` values in camera-native coordinate units. Framing is independent from azimuth calibration: captures hold endpoint framing and transitions interpolate tilt/zoom. A standard provider without moonrise azimuth may never use moonrise framing.

A public-safe complete shape is:

~~~python
PTZ_FRAMING = {
    "sunrise": {"tilt": -0.50, "zoom": 0.20},
    "sunset": {"tilt": -0.50, "zoom": 0.20},
    "moonrise": {"tilt": -0.40, "zoom": 0.60},
}
~~~

## Network and locking

### `HTTP_TIMEOUT_SECONDS`

**Purpose:** Timeout passed to the astronomy HTTP client and ONVIF client construction.
**Type:** numeric, converted to `float`.
**Example/default:** `20` / `20.0`.
**Units:** seconds.
**Normally changed:** Rarely.
**Behavior:** Optional in the loader. It affects external request/client timeout behavior; it does not control post-movement verification waiting. The current loader does not impose an additional finite or positive range check.

### `LOCK_TIMEOUT_SECONDS`

**Purpose:** Bounded acquisition timeout for advisory locks on persistent JSON state.
**Type:** numeric, converted to `float`.
**Example/default:** `10` / `10.0`.
**Units:** seconds.
**Normally changed:** Rarely.
**Behavior:** Optional in the loader. It applies to state-store locks, which retry until the timeout. It is separate from the executor-run lock, which is non-blocking and reports `already_running` on overlap. The current loader does not impose an additional finite or positive range check.

## Calibration and movement verification

### `CALIBRATION_AZIMUTH_UNCERTAINTY_DEGREES`

**Purpose:** Reserved observation-uncertainty setting retained in calibration configuration.
**Type:** numeric, converted to `float`.
**Example/default:** `2.0`.
**Units:** degrees.
**Normally changed:** Rarely.
**Behavior:** Optional and must be positive. The current implementation loads and validates it but does not otherwise consume it in fitting; it is not a camera movement tolerance.

### `CALIBRATION_OUTLIER_WARNING_DEGREES`

**Purpose:** Residual threshold for calibration outlier warnings.
**Type:** numeric, converted to `float`.
**Example/default:** `4.0`.
**Units:** degrees.
**Normally changed:** Rarely.
**Behavior:** Optional and must be positive. It is a warning threshold, not by itself a fit-rejection threshold.

### `CALIBRATION_MAX_RMS_ERROR_DEGREES`

**Purpose:** Maximum accepted calibration fit RMS residual.
**Type:** numeric, converted to `float`.
**Example/default:** `8.0`.
**Units:** degrees.
**Normally changed:** Rarely.
**Behavior:** Optional and must be positive. A fit above the acceptance criterion does not replace a previously valid model.

### `PTZ_MOVE_TOLERANCE_DEGREES`

**Purpose:** Circular pan verification tolerance after movement.
**Type:** numeric, converted to `float`.
**Example/default:** `3.0`.
**Units:** degrees in the implemented astronomical/circular comparison semantics.
**Normally changed:** Sometimes.
**Behavior:** Optional and must be positive. It decides whether final pan is acceptably close after a move. It is not a minimum movement threshold or deadband; astro-ptz does not suppress small moves because of this setting.

### `PTZ_MOVE_WAIT_TIMEOUT_SECONDS`

**Purpose:** Maximum bounded wait for verification after one movement command.
**Type:** numeric, converted to `float`.
**Example/default:** `15.0`.
**Units:** seconds.
**Normally changed:** Sometimes.
**Behavior:** Optional and must be positive. On timeout, the command reports failure without issuing a correction move.

### `PTZ_MOVE_POLL_INTERVAL_SECONDS`

**Purpose:** Polling interval during waited post-movement verification.
**Type:** numeric, converted to `float`.
**Example/default:** `0.25`.
**Units:** seconds.
**Normally changed:** Rarely.
**Behavior:** Optional and must be positive. It controls verification polling, not the executor movement cadence.

### `PTZ_TILT_MOVE_TOLERANCE`

**Purpose:** Linear tilt verification tolerance for all-axis movement.
**Type:** numeric, converted to `float`.
**Example/default:** `0.02`.
**Units:** camera-native tilt coordinate units.
**Normally changed:** Sometimes.
**Behavior:** Optional and must be positive. It is used only for all-axis final verification and is not a movement deadband.

### `PTZ_ZOOM_MOVE_TOLERANCE`

**Purpose:** Linear zoom verification tolerance for all-axis movement.
**Type:** numeric, converted to `float`.
**Example/default:** `0.02`.
**Units:** camera-native zoom coordinate units.
**Normally changed:** Sometimes.
**Behavior:** Optional and must be positive. It is used only for all-axis final verification and is not a movement deadband.

## Path semantics

`--config PATH` selects the Python configuration file; without it the loader looks for the repository-local `config/astro_ptz.py`. `STATE_DIRECTORY` is the only configured path whose resolution is defined by the loader: relative values are based on the configuration file’s directory, and absolute values work directly. For production, use `/var/lib/astro-ptz` and grant the `astro-ptz` service account write access.

## Values and units summary

- **Decimal degrees:** `LATITUDE`, `LONGITUDE`, target preference minimum/maximum, calibration thresholds, and pan verification tolerance.
- **Minutes:** moonrise before/after offsets, movement cadence, and astronomy-refresh cadence.
- **Seconds:** HTTP timeout, state-lock timeout, move wait timeout, and move poll interval.
- **Camera-native coordinates:** framing `tilt`/`zoom` plus tilt/zoom verification tolerances.
- **Strings/paths:** provider URL, camera connection values, profile token, and state directory.

## Security notes

The private configuration can contain credentials and site coordinates; do not commit it and restrict its filesystem permissions appropriately. Persistent state can include operational metadata and calibration, so protect it from unintended modification as well. The production service does not need to run as root; [INSTALL.md](INSTALL.md) recommends the dedicated `astro-ptz` account.

## Common configuration mistakes

- **Wrong astronomy base URL:** provide an HTTP(S) provider base URL; astro-ptz adds request parameters itself.
- **Unexpected relative state location:** relative `STATE_DIRECTORY` is based on the config file directory, not the shell’s current directory.
- **State directory not writable:** ensure the production service account owns or can write `/var/lib/astro-ptz`.
- **Camera/profile errors:** recheck host, port, credentials, and optional `CAMERA_PTZ_PROFILE_TOKEN` with the read-only PTZ commands.
- **Preference mistaken for a camera limit:** target preference only affects automatic astronomy targets before calibration.
- **Tolerance mistaken for a deadband:** movement tolerances verify final positions; they do not suppress small moves.
- **Invalid framing:** supply all three `PTZ_FRAMING` kinds and finite numeric `tilt`/`zoom` values.
- **Missing moonrise capture:** standard Sunrise-Sunset.org v2 lacks moonrise azimuth; use an enhanced compatible provider when moonrise pointing is required.
