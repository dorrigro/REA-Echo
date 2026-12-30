"""Configuration, profile loader/validator, and path-traversal guards.

Loads hardware/simulator profiles from echo_dot_3_os/profiles/ and enforces
safe defaults (bind 127.0.0.1:28931, flash_allowed=False, unlock_allowed=False).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 28931
DEFAULT_PROFILE_ID = "sim_desktop"

VALID_PROFILE_ID_RE = re.compile(r"^[a-z0-9_]{2,48}$")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = PROJECT_ROOT.parent
PROFILES_DIR = PROJECT_ROOT / "profiles"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATA_DIR = PROJECT_ROOT / "data"
REFERENCES_DIR = WORKSPACE_ROOT / "references"


class ConfigError(ValueError):
    """Raised on invalid configuration, profile schema, or unsafe path."""


def safe_resolve_under(base_dir: Path, user_path: str | Path) -> Path:
    """Resolve user_path and guarantee it stays strictly inside base_dir.

    Blocks '..', absolute path escapes, null bytes, and symlink escapes.
    """
    raw = str(user_path)
    if "\x00" in raw:
        raise ConfigError("Path contains null byte")
    # Normalize backslashes so Windows/POSIX traversal attempts are caught uniformly.
    normalized = raw.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[a-zA-Z]:", normalized):
        raise ConfigError("Absolute paths are not allowed")

    base = base_dir.resolve()
    target = (base / normalized).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ConfigError(f"Path traversal blocked: {user_path!r}") from exc
    return target


def validate_profile_id(profile_id: str) -> str:
    pid = (profile_id or "").strip().lower()
    if not VALID_PROFILE_ID_RE.match(pid):
        raise ConfigError(f"Invalid profile_id: {profile_id!r}")
    return pid


def _validate_profile_dict(data: dict[str, Any], expected_id: str) -> dict[str, Any]:
    required_keys = (
        "profile_id",
        "display_name",
        "model_number",
        "codename",
        "verification_status",
        "led_ring",
        "audio",
        "sensors",
        "capabilities",
    )
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ConfigError(f"Profile {expected_id!r} missing required keys: {missing}")

    if data["profile_id"] != expected_id:
        raise ConfigError(
            f"Profile ID mismatch: file={expected_id!r}, payload={data['profile_id']!r}"
        )

    caps = dict(data.get("capabilities") or {})
    # Hard safety policy: never permit automated flash or unlock regardless of JSON content.
    caps["flash_allowed"] = False
    caps["unlock_allowed"] = False
    data = dict(data)
    data["capabilities"] = caps

    status = data.get("verification_status")
    if status not in ("verified", "reference_only", "unsupported"):
        raise ConfigError(f"Invalid verification_status: {status!r}")
    return data


def list_profiles(profiles_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    directory = (profiles_dir or PROFILES_DIR).resolve()
    profiles: dict[str, dict[str, Any]] = {}
    if not directory.is_dir():
        return profiles

    for path in sorted(directory.glob("*.json")):
        pid = validate_profile_id(path.stem)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"Failed to read profile {path.name}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError(f"Profile {path.name} must be a JSON object")
        profiles[pid] = _validate_profile_dict(raw, pid)
    return profiles


def load_profile(profile_id: str, profiles_dir: Path | None = None) -> dict[str, Any]:
    pid = validate_profile_id(profile_id)
    directory = (profiles_dir or PROFILES_DIR).resolve()
    path = safe_resolve_under(directory, f"{pid}.json")
    if not path.is_file():
        raise ConfigError(f"Unknown profile: {pid!r}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to load profile {pid!r}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Profile {pid!r} must be a JSON object")
    return _validate_profile_dict(raw, pid)


@dataclass
class AppConfig:
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    profile_id: str = DEFAULT_PROFILE_ID
    project_root: Path = PROJECT_ROOT
    profiles_dir: Path = PROFILES_DIR
    frontend_dir: Path = FRONTEND_DIR
    data_dir: Path = DATA_DIR
    references_dir: Path = REFERENCES_DIR
    home_city: str = "Sao Paulo"
    enable_external_weather: bool = False
    ota_hmac_secret: str = field(
        default_factory=lambda: os.environ.get(
            "ECHOOS_OTA_HMAC_SECRET", "echoos-dot3-local-dev-hmac-key-v1"
        )
    )
    allowed_origins: tuple[str, ...] = field(default_factory=tuple)

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @property
    def is_loopback(self) -> bool:
        return self.host in ("127.0.0.1", "localhost", "::1")

    def allowed_host_values(self) -> set[str]:
        hosts = {
            f"{self.host}:{self.port}",
            f"127.0.0.1:{self.port}",
            f"localhost:{self.port}",
            f"[::1]:{self.port}",
            self.host,
            "127.0.0.1",
            "localhost",
            "[::1]",
        }
        return {h.lower() for h in hosts}
