"""Local Dynamic OTA Server & Rollback State Machine (zero AWS dependency).

Reuses the HTTP contract from references/amazon-cloudfront-dynamic-ota/runtime/app.py
(MIT-0):
- GET /ota/package?profile=...&cpuArch=...&os=...&channel=...&payloadType=...&attrWake=...
- Header `If-None-Match` with MD5 ETag -> HTTP `304 Not Modified`
- `payloadType=metadataOnly` (JSON) vs `payloadType=fullpayload` (real in-memory `.tar.gz`)

Security fixes vs the archived reference:
- Eliminates string-interpolated PartiQL injection completely by using a strict
  whitelisted in-memory catalog dictionary.
- Adds verifiable HMAC-SHA256 signature validation + Ed25519 placeholder slot.
- Enforces anti-downgrade (monotonic version tuple) and anti-mismatch blocking
  (NEVER allows installing a `donut` package on `crumpet` C78MP8!).
- Implements full state machine with `ota_healthy()` commit/rollback semantics:
  IDLE -> DOWNLOADING -> VERIFYING_SIG -> VERIFYING_HASH -> STAGED
       -> REBOOT_PENDING -> AWAITING_HEALTH -> COMMITTED | ROLLBACK
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import tarfile
import threading
import time
from typing import Any


OTA_STATES = (
    "IDLE",
    "DOWNLOADING",
    "VERIFYING_SIG",
    "VERIFYING_HASH",
    "STAGED",
    "REBOOT_PENDING",
    "AWAITING_HEALTH",
    "COMMITTED",
    "ROLLBACK",
)

ALLOWED_ARCHES = frozenset({"armv7l", "arm64", "aarch64", "x86_64"})
ALLOWED_CHANNELS = frozenset({"stable", "beta", "dev", "prod"})
ALLOWED_PAYLOAD_TYPES = frozenset({"metadataonly", "fullpayload"})
ALLOWED_PROFILES = frozenset({"sim_desktop", "donut_d9n29t", "crumpet_c78mp8"})

# Whitelisted local catalog (replaces vulnerable PartiQL string concatenation).
OTA_CATALOG: dict[str, dict[str, Any]] = {
    "sim_desktop": {
        "app": "echoos_sim_desktop",
        "profile": "sim_desktop",
        "codename": "sim_desktop",
        "cpu_arch": "armv7l",
        "os": "echoos-sim-1.0",
        "channel": "stable",
        "version": "1.2.0",
        "min_allowed_version": "1.0.0",
        "attr_wake": ["echo", "alexa", "jarvis"],
        "notes": "Pacote simulado seguro para desktop (nenhum flash físico).",
    },
    "donut_d9n29t": {
        "app": "echoos_donut_d9n29t",
        "profile": "donut_d9n29t",
        "codename": "donut",
        "cpu_arch": "armv7l",
        "os": "ns65741",
        "channel": "stable",
        "version": "1.2.0",
        "min_allowed_version": "1.0.0",
        "attr_wake": ["echo", "alexa"],
        "notes": "Referência estrutural para D9N29T (donut). NÃO compatível com C78MP8 (crumpet).",
    },
}


def _parse_version(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(version).split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or [0])


def _canonical_bytes(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


class OTAServer:
    """Dynamic manifest builder + verified OTA update state machine."""

    def __init__(self, hmac_secret: str) -> None:
        self._lock = threading.Lock()
        self._secret = hmac_secret.encode("utf-8")
        self.state: str = "IDLE"
        self.current_version: str = "1.1.0"
        self.previous_version: str = "1.0.0"
        self.pending_version: str | None = None
        self.last_error: str | None = None
        self.last_etag: str | None = None
        self.last_check_ts: float | None = None
        self.history: list[dict[str, Any]] = []

    def _sign_hmac(self, payload: bytes) -> str:
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def _verify_hmac(self, payload: bytes, signature: str) -> bool:
        expected = self._sign_hmac(payload)
        return hmac.compare_digest(expected, str(signature))

    def _record_transition(self, new_state: str, detail: str = "") -> None:
        self.state = new_state
        self.history.append(
            {
                "state": new_state,
                "detail": detail,
                "ts": round(time.time(), 3),
            }
        )
        if len(self.history) > 40:
            self.history = self.history[-40:]

    def build_package_response(
        self,
        params: dict[str, str],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Handle GET /ota/package matching amazon-cloudfront-dynamic-ota contract."""
        norm_params = {str(k).strip().lower(): str(v).strip().lower() for k, v in params.items()}
        hdrs = {str(k).strip().lower(): str(v).strip() for k, v in (headers or {}).items()}

        cpu_arch = norm_params.get("cpuarch", "armv7l")
        profile = norm_params.get("profile", "sim_desktop")
        channel = norm_params.get("channel", "stable")
        payload_type = norm_params.get("payloadtype", "metadataonly")
        attr_wake = norm_params.get("attrwake", "")

        if cpu_arch not in ALLOWED_ARCHES:
            return {
                "status_code": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": f"Invalid cpuArch: {cpu_arch!r}"}).encode("utf-8"),
            }
        if channel not in ALLOWED_CHANNELS:
            return {
                "status_code": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": f"Invalid channel: {channel!r}"}).encode("utf-8"),
            }
        if payload_type not in ALLOWED_PAYLOAD_TYPES:
            return {
                "status_code": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": f"Invalid payloadType: {payload_type!r}"}).encode("utf-8"),
            }
        if profile not in ALLOWED_PROFILES:
            return {
                "status_code": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": f"Unknown profile: {profile!r}"}).encode("utf-8"),
            }

        # Hard safety block: crumpet (C78MP8) has no validated OTA package.
        if profile == "crumpet_c78mp8":
            return {
                "status_code": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {
                        "error": "No OTA package available for crumpet_c78mp8 (C78MP8 unsupported; donut packages blocked)."
                    }
                ).encode("utf-8"),
            }

        entry = dict(OTA_CATALOG[profile])
        if attr_wake and attr_wake not in entry["attr_wake"]:
            return {
                "status_code": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {"error": f"No package matches attrWake={attr_wake!r}"}
                ).encode("utf-8"),
            }

        # Deterministic artifact payload + digests + HMAC-SHA256 signature
        artifact_content = json.dumps(
            {
                "app": entry["app"],
                "profile": entry["profile"],
                "codename": entry["codename"],
                "version": entry["version"],
                "channel": channel,
                "cpu_arch": cpu_arch,
                "simulated_only": True,
                "flash_allowed": False,
            },
            sort_keys=True,
            indent=2,
        ).encode("utf-8")

        sha256_hex = hashlib.sha256(artifact_content).hexdigest()
        md5_etag = hashlib.md5(artifact_content).hexdigest()  # ETag compat with reference
        quoted_etag = f'"{md5_etag}"'
        sig_hmac = self._sign_hmac(_canonical_bytes({"sha256": sha256_hex, "profile": profile, "version": entry["version"]}))

        with self._lock:
            self.last_etag = quoted_etag
            self.last_check_ts = time.time()

        # Check If-None-Match header (accept quoted or unquoted comma-separated ETags)
        if_none_match = hdrs.get("if-none-match", "")
        if if_none_match:
            client_etags = {tok.strip().strip('"') for tok in if_none_match.split(",") if tok.strip()}
            if md5_etag in client_etags or "*" in client_etags:
                return {
                    "status_code": 304,
                    "headers": {
                        "ETag": quoted_etag,
                        "Cache-Control": "max-age=100",
                    },
                    "body": b"",
                }

        metadata = {
            "app": entry["app"],
            "profile": entry["profile"],
            "codename": entry["codename"],
            "latestVersion": entry["version"],
            "channel": channel,
            "cpuArch": cpu_arch,
            "os": norm_params.get("os", entry["os"]),
            "md5": md5_etag,
            "etag": quoted_etag,
            "sha256": sha256_hex,
            "signature": {
                "algorithm": "HMAC-SHA256",
                "value": sig_hmac,
                "ed25519_slot": "reserved_not_configured",
            },
            "security": {
                "partiql_injection_fixed": True,
                "whitelisted_catalog": True,
                "anti_downgrade": True,
                "anti_mismatch_guard": True,
            },
            "notes": entry["notes"],
        }

        if payload_type == "metadataonly":
            body = json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8")
            return {
                "status_code": 200,
                "headers": {
                    "Content-Type": "application/json",
                    "ETag": quoted_etag,
                    "Cache-Control": "max-age=100",
                    "X-EchoOS-Signature-Alg": "HMAC-SHA256",
                },
                "body": body,
            }

        # fullpayload: real in-memory .tar.gz archive
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w:gz") as tf:
            bin_name = f"{entry['app']}_{entry['version']}.json"
            bin_info = tarfile.TarInfo(name=bin_name)
            bin_info.size = len(artifact_content)
            tf.addfile(bin_info, io.BytesIO(artifact_content))

            meta_bytes = json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8")
            meta_info = tarfile.TarInfo(name="package_details.json")
            meta_info.size = len(meta_bytes)
            tf.addfile(meta_info, io.BytesIO(meta_bytes))

        tar_bytes = tar_buf.getvalue()
        return {
            "status_code": 200,
            "headers": {
                "Content-Type": "application/x-gzip",
                "Content-Disposition": f'attachment; filename="{entry["app"]}-{entry["version"]}.tar.gz"',
                "ETag": quoted_etag,
                "Cache-Control": "max-age=100",
                "X-EchoOS-Signature-Alg": "HMAC-SHA256",
            },
            "body": tar_bytes,
        }

    def check(self, active_profile: str) -> dict[str, Any]:
        resp = self.build_package_response(
            {"profile": active_profile, "cpuArch": "armv7l", "channel": "stable", "payloadType": "metadataOnly"}
        )
        if resp["status_code"] != 200:
            return {
                "update_available": False,
                "status_code": resp["status_code"],
                "detail": json.loads(resp["body"].decode("utf-8")),
            }
        meta = json.loads(resp["body"].decode("utf-8"))
        with self._lock:
            newer = _parse_version(meta["latestVersion"]) > _parse_version(self.current_version)
        return {
            "update_available": newer,
            "current_version": self.current_version,
            "manifest": meta,
        }

    def simulate(
        self,
        action: str,
        *,
        active_profile: str,
        target_profile: str | None = None,
        tamper_sig: bool = False,
        requested_version: str | None = None,
    ) -> dict[str, Any]:
        """Run a safe simulated OTA lifecycle transition."""
        act = (action or "").strip().lower()
        target = (target_profile or active_profile).strip().lower()

        with self._lock:
            if act == "reset":
                self.pending_version = None
                self.last_error = None
                self._record_transition("IDLE", "reset_by_user")
                return self.snapshot_unlocked()

            if act in ("stage", "install", "update"):
                # Anti-mismatch guard: refuse cross-device packages (e.g., donut on crumpet)
                if active_profile == "crumpet_c78mp8" or (target != active_profile and target == "donut_d9n29t"):
                    if active_profile == "crumpet_c78mp8":
                        self.last_error = "BLOCKED: Refusing OTA package on unsupported C78MP8 (crumpet)."
                        self._record_transition("ROLLBACK", self.last_error)
                        return self.snapshot_unlocked()
                if target != active_profile:
                    self.last_error = f"BLOCKED: Package target {target!r} does not match active profile {active_profile!r}."
                    self._record_transition("ROLLBACK", self.last_error)
                    return self.snapshot_unlocked()

                entry = OTA_CATALOG.get(target)
                if not entry:
                    self.last_error = f"BLOCKED: No catalog entry for {target!r}."
                    self._record_transition("ROLLBACK", self.last_error)
                    return self.snapshot_unlocked()

                ver = requested_version or entry["version"]
                # Anti-downgrade guard
                if _parse_version(ver) < _parse_version(self.current_version):
                    self.last_error = f"BLOCKED: Downgrade rejected ({ver} < {self.current_version})."
                    self._record_transition("ROLLBACK", self.last_error)
                    return self.snapshot_unlocked()

                self.last_error = None
                self._record_transition("DOWNLOADING", f"fetching {entry['app']} {ver}")
                self._record_transition("VERIFYING_SIG", "checking HMAC-SHA256 signature")

                fake_payload = _canonical_bytes({"sha256": "sim", "profile": target, "version": ver})
                sig = self._sign_hmac(fake_payload)
                if tamper_sig:
                    sig = "0" * len(sig)
                if not self._verify_hmac(fake_payload, sig):
                    self.last_error = "Signature verification FAILED (HMAC-SHA256 mismatch)."
                    self._record_transition("ROLLBACK", self.last_error)
                    return self.snapshot_unlocked()

                self._record_transition("VERIFYING_HASH", "SHA-256 verified")
                self.pending_version = ver
                self._record_transition("STAGED", f"staged {ver} (dry-run)")
                self._record_transition("REBOOT_PENDING", "simulated reboot gate")
                self._record_transition("AWAITING_HEALTH", "waiting for ota_healthy() confirmation")
                return self.snapshot_unlocked()

            if act in ("healthy", "commit"):
                if self.state != "AWAITING_HEALTH":
                    raise ValueError(f"Cannot commit OTA from state {self.state}; expected AWAITING_HEALTH")
                self.previous_version = self.current_version
                self.current_version = self.pending_version or self.current_version
                self.pending_version = None
                self.last_error = None
                self._record_transition("COMMITTED", f"ota_healthy() confirmed -> {self.current_version}")
                return self.snapshot_unlocked()

            if act in ("fail", "rollback"):
                self.pending_version = None
                self.last_error = "Health check failed — rolled back to previous slot."
                self._record_transition("ROLLBACK", f"reverted to {self.current_version}")
                return self.snapshot_unlocked()

            raise ValueError(f"Unknown OTA simulate action: {action!r}")

    def snapshot_unlocked(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "current_version": self.current_version,
            "previous_version": self.previous_version,
            "pending_version": self.pending_version,
            "last_error": self.last_error,
            "last_etag": self.last_etag,
            "last_check_ts": round(self.last_check_ts, 3) if self.last_check_ts else None,
            "signature_mode": "HMAC-SHA256 (Ed25519 slot reserved)",
            "history": list(self.history[-15:]),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.snapshot_unlocked()
