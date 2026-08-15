"""Copy to astro_ptz.py and edit local values.  This file is safe to commit."""

ASTRONOMY_API_BASE_URL = "https://example.org/sun-moon-api/v2"
LATITUDE = 35.00000
LONGITUDE = -120.00000
MOONRISE_BEFORE_MINUTES = 5
MOONRISE_AFTER_MINUTES = 20
# Relative paths are resolved relative to this configuration file.
STATE_DIRECTORY = "../state"
HTTP_TIMEOUT_SECONDS = 20
LOCK_TIMEOUT_SECONDS = 10

# ONVIF/PTZ inspection and explicit manual testing only.
CAMERA_HOST = "192.0.2.10"
CAMERA_PORT = 80
CAMERA_USERNAME = "example-user"
CAMERA_PASSWORD = "example-password"
# Optional: select a particular ONVIF media profile token.
CAMERA_PTZ_PROFILE_TOKEN = None

# Calibration observations are visually estimated landmarks, not exact ground truth.
CALIBRATION_AZIMUTH_UNCERTAINTY_DEGREES = 2.0
CALIBRATION_OUTLIER_WARNING_DEGREES = 4.0
CALIBRATION_MAX_RMS_ERROR_DEGREES = 8.0

# Post-move verification tolerance for explicit one-shot alignment.
PTZ_MOVE_TOLERANCE_DEGREES = 3.0
# One-shot move verification polls after the one AbsoluteMove command.
PTZ_MOVE_WAIT_TIMEOUT_SECONDS = 15.0
PTZ_MOVE_POLL_INTERVAL_SECONDS = 0.25
PTZ_TILT_MOVE_TOLERANCE = 0.02
PTZ_ZOOM_MOVE_TOLERANCE = 0.02
PTZ_MOVE_INTERVAL_MINUTES = 1
ASTRONOMY_REFRESH_INTERVAL_MINUTES = 360
# Automatic astronomy targeting preference, not a physical camera limit.
ASTRO_TARGET_AZIMUTH_MIN_DEGREES = 0.0
ASTRO_TARGET_AZIMUTH_MAX_DEGREES = 215.0

# Per-target framing policy; choose values visually for your camera and site.
PTZ_FRAMING = {
    "sunrise": {"tilt": -0.50, "zoom": 0.20},
    "sunset": {"tilt": -0.50, "zoom": 0.20},
    "moonrise": {"tilt": -0.40, "zoom": 0.60},
}
