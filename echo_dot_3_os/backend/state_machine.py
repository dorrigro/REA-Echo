"""Connection GTFO state machine, ASR ID redaction, and UPL metrics.

Attribution / concepts from echo-dot-rea (Dot 2 biscuit static analysis):
- docs/avs-protocol.md: AlexaGTFO reconnect supervisor honoring gracePeriod,
  dialogSessionIdleTime, reconnectWindow, reconnectJitter.
- docs/messaging-lipc.md: IdentifiersMetadata::obfuscateASRId privacy helper
  and TimingInformationMetadata user-perceived-latency (UPL) metrics.
"""
from __future__ import annotations

import hashlib
import random
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any


def redact_asr_id(raw_id: str | None) -> str:
    """Redact an ASR stream/utterance identifier for privacy-safe logging.

    Mirrors the intent of `obfuscateASRId` documented in echo-dot-rea.
    """
    if not raw_id:
        return "asr:none"
    text = str(raw_id).strip()
    if not text:
        return "asr:none"
    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=6).hexdigest()
    prefix = text[:4] if len(text) >= 4 else text
    return f"asr:{prefix}***{digest}"


class GTFOState:
    IDLE = "IDLE"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    GRACE_WAIT = "GRACE_WAIT"
    BACKOFF = "BACKOFF"
    SHUTDOWN = "SHUTDOWN"


@dataclass
class GTFOParams:
    grace_period_s: float = 5.0
    dialog_idle_time_s: float = 3.0
    reconnect_window_s: float = 30.0
    reconnect_jitter_s: float = 2.0
    base_backoff_s: float = 1.0
    max_backoff_s: float = 60.0

    def to_dict(self) -> dict[str, float]:
        return {
            "grace_period_s": self.grace_period_s,
            "dialog_session_idle_time_s": self.dialog_idle_time_s,
            "reconnect_window_s": self.reconnect_window_s,
            "reconnect_jitter_s": self.reconnect_jitter_s,
            "base_backoff_s": self.base_backoff_s,
            "max_backoff_s": self.max_backoff_s,
        }


class GTFOStateMachine:
    """Graceful reconnect supervisor with exponential backoff + jitter."""

    _ALLOWED = {
        GTFOState.IDLE: {GTFOState.CONNECTING, GTFOState.SHUTDOWN},
        GTFOState.CONNECTING: {GTFOState.CONNECTED, GTFOState.BACKOFF, GTFOState.SHUTDOWN},
        GTFOState.CONNECTED: {GTFOState.GRACE_WAIT, GTFOState.BACKOFF, GTFOState.SHUTDOWN},
        GTFOState.GRACE_WAIT: {GTFOState.BACKOFF, GTFOState.CONNECTED, GTFOState.SHUTDOWN},
        GTFOState.BACKOFF: {GTFOState.CONNECTING, GTFOState.IDLE, GTFOState.SHUTDOWN},
        GTFOState.SHUTDOWN: {GTFOState.IDLE},
    }

    def __init__(self, params: GTFOParams | None = None, *, rng: random.Random | None = None) -> None:
        self._lock = threading.Lock()
        self.params = params or GTFOParams()
        self._rng = rng or random.Random()
        self._state = GTFOState.CONNECTED  # local simulator starts ready/connected
        self._attempts = 0
        self._last_reason = "boot_local_ready"
        self._last_transition_ts = time.time()
        self._next_retry_at = 0.0
        self._dialog_active = False

    def transition(self, new_state: str, reason: str = "") -> dict[str, Any]:
        with self._lock:
            allowed = self._ALLOWED.get(self._state, set())
            if new_state != self._state and new_state not in allowed:
                raise ValueError(f"Invalid GTFO transition: {self._state} -> {new_state}")
            prev = self._state
            self._state = new_state
            self._last_reason = reason or prev
            self._last_transition_ts = time.time()
            if new_state == GTFOState.CONNECTED:
                self._attempts = 0
                self._next_retry_at = 0.0
            elif new_state == GTFOState.BACKOFF:
                self._attempts += 1
                exp = min(
                    self.params.max_backoff_s,
                    self.params.base_backoff_s * (2 ** min(self._attempts - 1, 6)),
                )
                jitter = self._rng.uniform(0.0, self.params.reconnect_jitter_s)
                delay = min(self.params.reconnect_window_s + self.params.reconnect_jitter_s, exp + jitter)
                self._next_retry_at = self._last_transition_ts + delay
            return self._snapshot_unlocked()

    def trigger_gtfo(
        self,
        *,
        dialog_active: bool = False,
        grace_period_s: float | None = None,
        reconnect_jitter_s: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if grace_period_s is not None:
                self.params.grace_period_s = max(0.0, float(grace_period_s))
            if reconnect_jitter_s is not None:
                self.params.reconnect_jitter_s = max(0.0, float(reconnect_jitter_s))
            self._dialog_active = dialog_active
        if dialog_active:
            return self.transition(GTFOState.GRACE_WAIT, "gtfo_waiting_dialog_idle")
        return self.transition(GTFOState.BACKOFF, "gtfo_immediate_backoff")

    def compute_next_backoff_s(self, attempt: int | None = None) -> float:
        with self._lock:
            n = self._attempts if attempt is None else max(1, int(attempt))
            exp = min(
                self.params.max_backoff_s,
                self.params.base_backoff_s * (2 ** min(n - 1, 6)),
            )
            return round(exp + self._rng.uniform(0.0, self.params.reconnect_jitter_s), 3)

    def _snapshot_unlocked(self) -> dict[str, Any]:
        now = time.time()
        return {
            "state": self._state,
            "attempts": self._attempts,
            "last_reason": self._last_reason,
            "dialog_active": self._dialog_active,
            "last_transition_ts": round(self._last_transition_ts, 3),
            "retry_in_s": round(max(0.0, self._next_retry_at - now), 3) if self._next_retry_at else 0.0,
            "params": self.params.to_dict(),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_unlocked()


class MetricsUPL:
    """Tracks user-perceived latency (UPL) metrics per voice utterance."""

    def __init__(self, max_samples: int = 100) -> None:
        self._lock = threading.Lock()
        self._samples: deque[dict[str, Any]] = deque(maxlen=max_samples)

    def record(
        self,
        *,
        asr_id: str,
        operation: str,
        total_ms: float,
        layer: str,
        end_of_speech_offset_ms: float = 0.0,
    ) -> dict[str, Any]:
        entry = {
            "ts": round(time.time(), 3),
            "asr_id_redacted": redact_asr_id(asr_id),
            "operation": operation,
            "layer": layer,
            "total_ms": round(max(0.0, float(total_ms)), 2),
            "end_of_speech_offset_ms": round(max(0.0, float(end_of_speech_offset_ms)), 2),
        }
        with self._lock:
            self._samples.append(entry)
        return entry

    def summary(self) -> dict[str, Any]:
        with self._lock:
            items = list(self._samples)
        if not items:
            return {
                "count": 0,
                "avg_ms": 0.0,
                "p50_ms": 0.0,
                "p95_ms": 0.0,
                "last": None,
            }
        latencies = sorted(item["total_ms"] for item in items)
        n = len(latencies)
        p50 = latencies[n // 2]
        p95 = latencies[min(n - 1, int(n * 0.95))]
        return {
            "count": n,
            "avg_ms": round(sum(latencies) / n, 2),
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
            "last": items[-1],
        }
