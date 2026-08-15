"""Loading of the locally administered Python configuration file."""
from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
from types import ModuleType


class ConfigurationError(ValueError):
    """Raised when local configuration is missing or invalid."""


@dataclass(frozen=True)
class Config:
    astronomy_api_base_url: str
    latitude: float
    longitude: float
    moonrise_before_minutes: int
    moonrise_after_minutes: int
    state_directory: Path
    http_timeout_seconds: float = 20.0
    lock_timeout_seconds: float = 10.0
    camera_host: str | None = None
    camera_port: int = 80
    camera_username: str | None = None
    camera_password: str | None = None
    camera_ptz_profile_token: str | None = None
    calibration_azimuth_uncertainty_degrees: float = 2.0
    calibration_outlier_warning_degrees: float = 4.0
    calibration_max_rms_error_degrees: float = 8.0
    ptz_move_tolerance_degrees: float = 3.0
    ptz_move_wait_timeout_seconds: float = 15.0
    ptz_move_poll_interval_seconds: float = 0.25
    ptz_tilt_move_tolerance: float = 0.02
    ptz_zoom_move_tolerance: float = 0.02
    ptz_move_interval_minutes: float = 1.0
    astronomy_refresh_interval_minutes: float = 360.0
    astro_target_azimuth_min_degrees: float = 0.0
    astro_target_azimuth_max_degrees: float = 215.0
    ptz_framing: dict[str, dict[str, float]] = field(default_factory=lambda: {"sunrise": {"tilt": 0.0, "zoom": 0.0}, "sunset": {"tilt": 0.0, "zoom": 0.0}, "moonrise": {"tilt": 0.0, "zoom": 0.0}})

    @property
    def astronomy_state_path(self) -> Path:
        return self.state_directory / "astronomy.json"

    @property
    def schedule_state_path(self) -> Path:
        return self.state_directory / "camera_schedule.json"
    @property
    def calibration_state_path(self) -> Path:
        return self.state_directory / "ptz_calibration.json"
    @property
    def executor_state_path(self) -> Path: return self.state_directory / "executor.json"
    @property
    def executor_pause_path(self) -> Path: return self.state_directory / "paused"


def _value(module: ModuleType, name: str) -> object:
    value = getattr(module, name, None)
    if value is None:
        raise ConfigurationError(f"Configuration requires {name}")
    return value


def load_config(path: Path | str | None = None) -> Config:
    config_path = Path(path) if path else Path(__file__).resolve().parents[2] / "config" / "astro_ptz.py"
    config_path = config_path.expanduser().resolve()
    if not config_path.is_file():
        raise ConfigurationError(f"Configuration file not found: {config_path}")
    spec = importlib.util.spec_from_file_location("astro_ptz_local_config", config_path)
    if spec is None or spec.loader is None:
        raise ConfigurationError(f"Cannot load configuration: {config_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "PTZ_FRAMING"):
        raise ConfigurationError("Configuration requires PTZ_FRAMING; copy the PTZ_FRAMING block from config/astro_ptz.example.py and choose local framing values")
    try:
        state_directory = Path(str(_value(module, "STATE_DIRECTORY"))).expanduser()
        if not state_directory.is_absolute():
            state_directory = config_path.parent / state_directory
        config = Config(
            astronomy_api_base_url=str(_value(module, "ASTRONOMY_API_BASE_URL")).rstrip("?"),
            latitude=float(_value(module, "LATITUDE")), longitude=float(_value(module, "LONGITUDE")),
            moonrise_before_minutes=int(getattr(module, "MOONRISE_BEFORE_MINUTES", 5)),
            moonrise_after_minutes=int(getattr(module, "MOONRISE_AFTER_MINUTES", 20)),
            state_directory=state_directory.resolve(),
            http_timeout_seconds=float(getattr(module, "HTTP_TIMEOUT_SECONDS", 20)),
            lock_timeout_seconds=float(getattr(module, "LOCK_TIMEOUT_SECONDS", 10)),
            camera_host=getattr(module, "CAMERA_HOST", None), camera_port=int(getattr(module, "CAMERA_PORT", 80)),
            camera_username=getattr(module, "CAMERA_USERNAME", None), camera_password=getattr(module, "CAMERA_PASSWORD", None),
            camera_ptz_profile_token=getattr(module, "CAMERA_PTZ_PROFILE_TOKEN", None),
            calibration_azimuth_uncertainty_degrees=float(getattr(module, "CALIBRATION_AZIMUTH_UNCERTAINTY_DEGREES", 2.0)),
            calibration_outlier_warning_degrees=float(getattr(module, "CALIBRATION_OUTLIER_WARNING_DEGREES", 4.0)),
            calibration_max_rms_error_degrees=float(getattr(module, "CALIBRATION_MAX_RMS_ERROR_DEGREES", 8.0)),
            ptz_move_tolerance_degrees=float(getattr(module, "PTZ_MOVE_TOLERANCE_DEGREES", 3.0)),
            ptz_move_wait_timeout_seconds=float(getattr(module, "PTZ_MOVE_WAIT_TIMEOUT_SECONDS", 15.0)),
            ptz_move_poll_interval_seconds=float(getattr(module, "PTZ_MOVE_POLL_INTERVAL_SECONDS", 0.25)),
            ptz_tilt_move_tolerance=float(getattr(module, "PTZ_TILT_MOVE_TOLERANCE", .02)), ptz_zoom_move_tolerance=float(getattr(module, "PTZ_ZOOM_MOVE_TOLERANCE", .02)),
            ptz_move_interval_minutes=float(getattr(module, "PTZ_MOVE_INTERVAL_MINUTES", 1)), astronomy_refresh_interval_minutes=float(getattr(module, "ASTRONOMY_REFRESH_INTERVAL_MINUTES", 360)),
            astro_target_azimuth_min_degrees=float(getattr(module, "ASTRO_TARGET_AZIMUTH_MIN_DEGREES", 0)), astro_target_azimuth_max_degrees=float(getattr(module, "ASTRO_TARGET_AZIMUTH_MAX_DEGREES", 215)),
            ptz_framing=getattr(module, "PTZ_FRAMING"),
        )
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"Invalid configuration: {exc}") from exc
    if not config.astronomy_api_base_url.startswith(("http://", "https://")):
        raise ConfigurationError("ASTRONOMY_API_BASE_URL must be http(s)")
    if not -90 <= config.latitude <= 90 or not -180 <= config.longitude <= 180:
        raise ConfigurationError("Latitude/longitude are out of range")
    if config.moonrise_before_minutes < 0 or config.moonrise_after_minutes <= 0:
        raise ConfigurationError("Moonrise durations must be non-negative/positive")
    camera_values = (config.camera_host, config.camera_username, config.camera_password)
    if any(value is not None for value in camera_values) and not all(isinstance(value, str) and value for value in camera_values):
        raise ConfigurationError("CAMERA_HOST, CAMERA_USERNAME, and CAMERA_PASSWORD must be configured together")
    if not 1 <= config.camera_port <= 65535: raise ConfigurationError("CAMERA_PORT is out of range")
    if min(config.calibration_azimuth_uncertainty_degrees, config.calibration_outlier_warning_degrees, config.calibration_max_rms_error_degrees, config.ptz_move_tolerance_degrees) <= 0:
        raise ConfigurationError("Calibration fit thresholds must be positive")
    if config.ptz_move_wait_timeout_seconds <= 0 or config.ptz_move_poll_interval_seconds <= 0:
        raise ConfigurationError("PTZ move wait timeout and poll interval must be positive")
    if config.ptz_tilt_move_tolerance <= 0 or config.ptz_zoom_move_tolerance <= 0: raise ConfigurationError("PTZ tilt and zoom move tolerances must be positive")
    from .ptz.astro_targeting import AstroTargetAzimuthPreference
    try: AstroTargetAzimuthPreference(config.astro_target_azimuth_min_degrees, config.astro_target_azimuth_max_degrees)
    except ValueError as exc: raise ConfigurationError(str(exc)) from exc
    from .ptz.framing import FramingError, FramingPolicy
    try: FramingPolicy(config.ptz_framing)
    except FramingError as exc: raise ConfigurationError(str(exc)) from exc
    return config
