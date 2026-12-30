"""Protocol Registry: ESPHome 1.19, Wyoming, Sendspin Kalman Sync, LAN Arbitration.

Attributions from echo-dot-assist (MIT):
- src/hassmic/esphome_api.h: ESPHOME_API_MINOR=19, ESPHOME_VERSION="2026.11.2".
- src/hassmic/proto_wyoming.c: Wyoming satellite protocol (port 16700).
- src/hassmic/sendspin.c: Sendspin multiroom audio (port 28928), 2-state Kalman
  clock filter (`tf_update` / `tf_client_time`), `music_latency_ms=60`.
- src/hassmic/arb.c: Wake word LAN arbitration (UDP 28930), deterministic
  tie-breaking using BLAKE2b digest.
"""
from __future__ import annotations

import hashlib
import math
import threading
import time
from typing import Any

ESPHOME_API_VERSION = "1.19"
ESPHOME_VERSION = "2026.11.2"
ESPHOME_PORT = 26053
WYOMING_PORT = 16700
SENDSPIN_PORT = 28928
ARBITRATION_UDP_PORT = 28930
DEFAULT_MUSIC_LATENCY_MS = 60.0
TF_INIT_DRIFT_SD = 0.01


class SendspinKalmanFilter:
    """Two-state Kalman filter (offset, drift) ported from sendspin.c / aiosendspin."""

    def __init__(self, music_latency_ms: float = DEFAULT_MUSIC_LATENCY_MS) -> None:
        self._lock = threading.Lock()
        self.music_latency_ms = float(music_latency_ms)
        self.last_us: int = 0
        self.count: int = 0
        self.offset_us: float = 0.0
        self.drift: float = 0.0
        self.poo: float = math.inf
        self.pod: float = 0.0
        self.pdd: float = 0.0
        self.base_us: float = 0.0
        self.use_drift: bool = False
        self.history: list[dict[str, float]] = []

    def reset(self) -> None:
        with self._lock:
            self.last_us = 0
            self.count = 0
            self.offset_us = 0.0
            self.drift = 0.0
            self.poo = math.inf
            self.pod = 0.0
            self.pdd = 0.0
            self.base_us = 0.0
            self.use_drift = False
            self.history.clear()

    def tf_update(self, offset_ms: float, rtt_ms: float, t_us: int | None = None) -> dict[str, Any]:
        """Update clock offset/drift estimate from a single RTT exchange."""
        z = float(offset_ms) * 1000.0
        max_error = max(50.0, float(rtt_ms) * 1000.0 * 0.5)
        with self._lock:
            now_us = int(t_us if t_us is not None else time.monotonic_ns() // 1000)
            if now_us <= self.last_us:
                now_us = self.last_us + 200_000  # keep strictly monotonic in rapid simulations

            dt = float(now_us - self.last_us)
            r = (max_error * 0.5) ** 2
            self.last_us = now_us

            if self.count == 0:
                self.count = 1
                self.offset_us = z
                self.poo = r
                self.drift = 0.0
                self.base_us = float(now_us)
            elif self.count == 1:
                b = max(1.0, float(now_us) - self.base_us)
                if self.poo + r > (TF_INIT_DRIFT_SD ** 2) * (b ** 2):
                    w = self.poo / (self.poo + r)
                    self.offset_us += w * (z - self.offset_us)
                    self.base_us += w * (float(now_us) - self.base_us)
                    self.poo = self.poo * r / (self.poo + r)
                else:
                    self.count = 2
                    self.drift = (z - self.offset_us) / b
                    self.offset_us = z
                    self.pdd = (self.poo + r) / (b * b)
                    self.poo = r
            else:
                pred = self.offset_us + self.drift * dt
                npdd = self.pdd + dt * 1e-22
                npod = self.pod + self.pdd * dt
                npoo = self.poo + 2.0 * self.pod * dt + self.pdd * dt * dt
                resid = z - pred
                if self.count < 100:
                    self.count += 1
                elif abs(resid) > 3.0 * max_error:
                    npdd *= 4.0
                    npod *= 4.0
                    npoo *= 4.0
                u = 1.0 / max(npoo + r, 1e-9)
                ko = npoo * u
                kd = npod * u
                self.offset_us = pred + ko * resid
                self.drift += kd * resid
                self.pdd = npdd - kd * npod
                self.pod = npod - kd * npoo
                self.poo = npoo - ko * npoo
                self.use_drift = (self.drift * self.drift) > (4.0 * max(0.0, self.pdd))

            sample = {
                "offset_in_ms": round(float(offset_ms), 3),
                "rtt_ms": round(float(rtt_ms), 3),
                "est_offset_ms": round(self.offset_us / 1000.0, 3),
                "drift_ppm": round(self.drift * 1e6, 3),
                "error_ms": round(math.sqrt(max(0.0, self.poo)) / 1000.0, 3),
            }
            self.history.append(sample)
            if len(self.history) > 32:
                self.history = self.history[-32:]
            return self._snapshot_unlocked()

    def tf_client_time(self, server_time_us: int) -> int:
        with self._lock:
            return int(round(server_time_us - self.offset_us))

    def _snapshot_unlocked(self) -> dict[str, Any]:
        err_ms = math.sqrt(max(0.0, self.poo)) / 1000.0 if math.isfinite(self.poo) else 999.0
        return {
            "synced": self.count >= 2 and math.isfinite(self.poo),
            "samples": self.count,
            "offset_ms": round(self.offset_us / 1000.0, 3),
            "drift_ppm": round(self.drift * 1e6, 3),
            "use_drift": self.use_drift,
            "error_ms": round(err_ms, 3),
            "music_latency_ms": self.music_latency_ms,
            "recent": list(self.history[-8:]),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_unlocked()


def arbitrate_lan_peers(
    peers: list[dict[str, Any]],
    *,
    local_node_id: str = "echoos-dot3-sim",
    wake_word: str = "echo",
) -> dict[str, Any]:
    """Deterministic LAN wake-word election (echo-dot-assist arb.c concept).

    Ranking order:
      1. priority (conversation/ringing active) descending
      2. SNR / confidence score descending
      3. BLAKE2b(keyword || node_id) tie-breaker ascending (deterministic)
    """
    if not peers:
        return {
            "wake_word": wake_word,
            "port": ARBITRATION_UDP_PORT,
            "winner": None,
            "ranking": [],
            "reason": "no_peers",
        }

    kw_norm = (wake_word or "echo").strip().lower().encode("utf-8")
    candidates: list[dict[str, Any]] = []
    for idx, peer in enumerate(peers):
        if not isinstance(peer, dict):
            continue
        node_id = str(peer.get("node_id") or peer.get("id") or f"peer-{idx}")
        score = float(peer.get("score", peer.get("snr_db", 0.0)))
        priority = bool(peer.get("priority", False))
        tie_hash = hashlib.blake2b(kw_norm + b":" + node_id.encode("utf-8"), digest_size=8).hexdigest()
        candidates.append(
            {
                "node_id": node_id,
                "score": round(score, 2),
                "priority": priority,
                "tie_breaker_blake2b": tie_hash,
                "is_local": node_id == local_node_id,
            }
        )

    candidates.sort(key=lambda c: (not c["priority"], -c["score"], c["tie_breaker_blake2b"]))
    winner = candidates[0] if candidates else None
    return {
        "wake_word": wake_word.strip().lower(),
        "port": ARBITRATION_UDP_PORT,
        "local_node_id": local_node_id,
        "winner": winner,
        "local_wins": bool(winner and winner["is_local"]),
        "ranking": candidates,
        "tie_breaker": "blake2b_64bit_asc",
    }


class ProtocolRegistry:
    """Manages simulated protocol adapters & runtime toggles."""

    def __init__(self, music_latency_ms: float = DEFAULT_MUSIC_LATENCY_MS) -> None:
        self._lock = threading.Lock()
        self.kalman = SendspinKalmanFilter(music_latency_ms=music_latency_ms)
        # Seed two quick sync samples so the UI sees live Kalman state immediately
        self.kalman.tf_update(offset_ms=1.4, rtt_ms=4.2, t_us=1_000_000)
        self.kalman.tf_update(offset_ms=1.6, rtt_ms=3.8, t_us=1_400_000)

        self._protocols: dict[str, dict[str, Any]] = {
            "esphome": {
                "name": "esphome",
                "display_name": "ESPHome Native API",
                "transport": "TCP",
                "port": ESPHOME_PORT,
                "ha_standard_port": 6053,
                "api_version": ESPHOME_API_VERSION,
                "esphome_version": ESPHOME_VERSION,
                "enabled": True,
                "status": "listening_simulated",
                "notes": "Compatível com DeviceCapabilitiesRequest e SendspinPairingTokenRequest (1.19).",
            },
            "wyoming": {
                "name": "wyoming",
                "display_name": "Wyoming Satellite",
                "transport": "TCP",
                "port": WYOMING_PORT,
                "enabled": True,
                "status": "listening_simulated",
                "notes": "Suporta run-pipeline, audio-chunk, detection, transcript, audio-start/stop.",
            },
            "sendspin": {
                "name": "sendspin",
                "display_name": "Sendspin Multiroom Audio",
                "transport": "WS/Noise",
                "port": SENDSPIN_PORT,
                "enabled": True,
                "status": "synced_simulated",
                "notes": "Filtro de Kalman 2 estados (offset + drift) com music_latency_ms=60.",
            },
            "arbitration": {
                "name": "arbitration",
                "display_name": "LAN Wake Arbitration (ESP)",
                "transport": "UDP Broadcast",
                "port": ARBITRATION_UDP_PORT,
                "enabled": True,
                "status": "ready_simulated",
                "notes": "Eleição determinística por prioridade, SNR e tie-breaker BLAKE2b.",
            },
        }
        self._last_election: dict[str, Any] | None = None

    def toggle(self, name: str, enabled: bool) -> dict[str, Any]:
        key = (name or "").strip().lower()
        with self._lock:
            if key not in self._protocols:
                raise KeyError(f"Unknown protocol: {name!r}")
            proto = self._protocols[key]
            proto["enabled"] = bool(enabled)
            if not proto["enabled"]:
                proto["status"] = "disabled"
            elif key == "sendspin":
                proto["status"] = "synced_simulated"
            elif key == "arbitration":
                proto["status"] = "ready_simulated"
            else:
                proto["status"] = "listening_simulated"
            return dict(proto)

    def sync_sendspin(self, offset_ms: float, rtt_ms: float) -> dict[str, Any]:
        return self.kalman.tf_update(offset_ms=offset_ms, rtt_ms=rtt_ms)

    def arbitrate(self, peers: list[dict[str, Any]], *, wake_word: str = "echo") -> dict[str, Any]:
        result = arbitrate_lan_peers(peers, wake_word=wake_word)
        with self._lock:
            self._last_election = result
        return result

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            protos = [dict(v) for v in self._protocols.values()]
            last_arb = dict(self._last_election) if self._last_election else None
        return {
            "protocols": protos,
            "sendspin_sync": self.kalman.snapshot(),
            "last_arbitration": last_arb,
        }
