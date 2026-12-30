"""Echo Dot 3 Hardware Simulator: 12-LED RGB Priority Compositor, Buttons, Audio, Sensors.

Attributions / references:
- echo-dot-assist (MIT):
  - devices/donut/board.c: ISSI IS31FL3236 (12 RGB LEDs, gamma 2.2), TSL2572 lux,
    mtktscpu thermal, TI TAS2770 speaker_gain_stock=16 max_extra=+2 dB,
    volume_steps=30, music_latency_ms=60, talker_led_zero=10.5.
  - src/hassmic/ring.h & ringlive.c: live ring compositor & effects.
  - src/hassmic/buttons.c: action/volume_up/volume_down/mute, multi-press
    (double/triple), hold stages (5 s warn / 10 s reset), privacy latch.
"""
from __future__ import annotations

import math
import random
import threading
import time
from typing import Any

LED_COUNT = 12
TALKER_LED_ZERO = 10.5
VOLUME_STEPS = 30
TAS2770_STOCK = 16
TAS2770_MAX_EXTRA_DB = 2
NIGHT_ENTER_LUX = 15.0
NIGHT_EXIT_LUX = 30.0

SUPPORTED_PATTERNS = (
    "idle",
    "listen",
    "think",
    "talk",
    "error",
    "timer",
    "volume",
    "mute",
    "dnd",
    "bt_pairing",
    "identify",
    "setup",
    "offline",
    "rainbow",
    "breathe",
    "comet",
    "fire",
    "sparkle",
    "aurora",
    "custom",
)

# Priority stack: highest integer wins on the compositor.
PRIORITY_IDLE = 10
PRIORITY_AMBIENT = 20
PRIORITY_VOLUME = 30
PRIORITY_VOICE_STATE = 40
PRIORITY_ALERT_OTA = 50
PRIORITY_PRIVACY_MUTE = 60

PRIORITY_NAMES = {
    PRIORITY_PRIVACY_MUTE: "PRIVACY_MUTE",
    PRIORITY_ALERT_OTA: "ALERT_OTA",
    PRIORITY_VOICE_STATE: "VOICE_STATE",
    PRIORITY_VOLUME: "VOLUME",
    PRIORITY_AMBIENT: "AMBIENT_NIGHT",
    PRIORITY_IDLE: "IDLE",
}


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def _hex_to_rgb(hex_color: str | None, default: tuple[int, int, int] = (0, 200, 255)) -> tuple[int, int, int]:
    if not hex_color or not isinstance(hex_color, str):
        return default
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return default
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return default


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def _scale_rgb(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    f = _clamp(factor, 0.0, 1.0)
    return (int(round(rgb[0] * f)), int(round(rgb[1] * f)), int(round(rgb[2] * f)))


def _hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    sector = i % 6
    if sector == 0:
        r, g, b = v, t, p
    elif sector == 1:
        r, g, b = q, v, p
    elif sector == 2:
        r, g, b = p, v, t
    elif sector == 3:
        r, g, b = p, q, v
    elif sector == 4:
        r, g, b = t, p, v
    else:
        r, g, b = v, p, q
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def _circular_dist(a: float, b: float, n: int = LED_COUNT) -> float:
    d = abs(a - b) % n
    return min(d, n - d)


class HalSimulator:
    """Thread-safe virtual Echo Dot 3 hardware state & 12-LED priority compositor."""

    def __init__(self, profile: dict[str, Any]) -> None:
        self._lock = threading.Lock()
        self._profile = dict(profile)
        self._gamma = float(profile.get("led_ring", {}).get("gamma", 2.2))
        self._talker_zero = float(profile.get("led_ring", {}).get("talker_led_zero", TALKER_LED_ZERO))
        self._max_extra_db = int(
            profile.get("audio", {}).get("speaker_gain_max_extra_db", TAS2770_MAX_EXTRA_DB)
        )
        self._stock_gain = int(profile.get("audio", {}).get("speaker_gain_stock", TAS2770_STOCK))
        self._night_enter_lux = float(profile.get("sensors", {}).get("night_enter_lux", NIGHT_ENTER_LUX))
        self._night_exit_lux = float(profile.get("sensors", {}).get("night_exit_lux", NIGHT_EXIT_LUX))

        # Audio / Voice settings
        self.volume: int = 16
        self.muted: bool = False  # gpio-privacy hardware latch
        self.dnd: bool = False
        self.wake_word: str = "echo"
        self.wake_engine: str = "pryon_sim"
        self.speaker_gain_extra_db: int = 0
        self.eq_clarity: bool = True
        self.ducking_active: bool = False
        self.ducking_factor: float = 1.0  # smooth ramp 1.0 -> 0.25
        self.music_playing: bool = False
        self.bluetooth_connected: bool = False
        self.bluetooth_pairing: bool = False

        # Sensors
        self.lux: float = 140.0
        self.cpu_temp_c: float = 43.2
        self.night_mode: bool = False
        self.mics_active: int = 4  # virtual 4-mic array

        # Ring compositor layers: layer_priority -> layer_dict
        self._layers: dict[int, dict[str, Any]] = {
            PRIORITY_IDLE: {
                "pattern": "idle",
                "color": "#0EA5E9",
                "brightness": 0.45,
                "beam_index": self._talker_zero,
                "fill": 100,
                "custom_leds": None,
                "expires_at": None,
            }
        }
        self._last_button_event: dict[str, Any] | None = None
        self._rng = random.Random(42)

    def apply_profile(self, profile: dict[str, Any]) -> None:
        with self._lock:
            self._profile = dict(profile)
            self._gamma = float(profile.get("led_ring", {}).get("gamma", 2.2))
            self._talker_zero = float(profile.get("led_ring", {}).get("talker_led_zero", TALKER_LED_ZERO))
            self._max_extra_db = int(
                profile.get("audio", {}).get("speaker_gain_max_extra_db", TAS2770_MAX_EXTRA_DB)
            )
            self._stock_gain = int(profile.get("audio", {}).get("speaker_gain_stock", TAS2770_STOCK))
            self.speaker_gain_extra_db = min(self.speaker_gain_extra_db, max(0, self._max_extra_db))

    def set_layer(
        self,
        priority: int,
        *,
        pattern: str = "idle",
        color: str = "#00D4FF",
        brightness: float = 0.85,
        beam_index: float | None = None,
        fill: int = 100,
        custom_leds: list[str] | None = None,
        duration_s: float | None = None,
    ) -> dict[str, Any]:
        pat = (pattern or "idle").strip().lower()
        if pat not in SUPPORTED_PATTERNS:
            pat = "idle"
        with self._lock:
            self._layers[priority] = {
                "pattern": pat,
                "color": color if color else "#00D4FF",
                "brightness": _clamp(float(brightness), 0.0, 1.0),
                "beam_index": self._talker_zero if beam_index is None else float(beam_index) % LED_COUNT,
                "fill": max(0, min(100, int(fill))),
                "custom_leds": list(custom_leds[:LED_COUNT]) if custom_leds else None,
                "expires_at": (time.time() + duration_s) if duration_s else None,
            }
            return self.render_frame_unlocked(time.time())

    def clear_layer(self, priority: int) -> None:
        if priority == PRIORITY_IDLE:
            return
        with self._lock:
            self._layers.pop(priority, None)

    def set_ring_user(
        self,
        *,
        pattern: str | None = None,
        color: str | None = None,
        brightness: float | None = None,
        beam_index: float | None = None,
        fill: int | None = None,
        custom_leds: list[str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            cur = dict(self._layers.get(PRIORITY_IDLE, {}))
            if pattern is not None:
                pat = pattern.strip().lower()
                if pat not in SUPPORTED_PATTERNS:
                    raise ValueError(f"Unsupported ring pattern: {pattern!r}")
                cur["pattern"] = pat
            if color is not None:
                cur["color"] = color
            if brightness is not None:
                cur["brightness"] = _clamp(float(brightness), 0.0, 1.0)
            if beam_index is not None:
                cur["beam_index"] = float(beam_index) % LED_COUNT
            if fill is not None:
                cur["fill"] = max(0, min(100, int(fill)))
            if custom_leds is not None:
                cur["custom_leds"] = [str(c) for c in custom_leds[:LED_COUNT]]
                if pattern is None:
                    cur["pattern"] = "custom"
            cur["expires_at"] = None
            self._layers[PRIORITY_IDLE] = cur
            return self.render_frame_unlocked(time.time())

    def set_muted(self, muted: bool) -> dict[str, Any]:
        with self._lock:
            self.muted = bool(muted)
            self.mics_active = 0 if self.muted else 4
            if self.muted:
                self._layers[PRIORITY_PRIVACY_MUTE] = {
                    "pattern": "mute",
                    "color": "#EF4444",
                    "brightness": 0.9,
                    "beam_index": self._talker_zero,
                    "fill": 100,
                    "custom_leds": None,
                    "expires_at": None,
                }
            else:
                self._layers.pop(PRIORITY_PRIVACY_MUTE, None)
            return self.snapshot_unlocked(time.time())

    def press_button(self, button: str, action: str = "press") -> dict[str, Any]:
        btn = (button or "").strip().lower()
        act = (action or "press").strip().lower()
        if btn not in ("action", "volume_up", "volume_down", "mute"):
            raise ValueError(f"Unknown button: {button!r}")
        if act not in ("press", "double", "triple", "hold", "toggle"):
            raise ValueError(f"Unknown button action: {action!r}")

        effect = "none"
        if btn == "mute":
            if act in ("press", "toggle"):
                self.set_muted(not self.muted)
                effect = "privacy_latch_muted" if self.muted else "privacy_latch_unmuted"
        elif btn == "volume_up":
            step = 3 if act == "hold" else 1
            self.set_audio(volume=min(VOLUME_STEPS, self.volume + step))
            effect = f"volume_up_{self.volume}"
        elif btn == "volume_down":
            step = 3 if act == "hold" else 1
            self.set_audio(volume=max(0, self.volume - step))
            effect = f"volume_down_{self.volume}"
        elif btn == "action":
            if act == "press":
                self.set_layer(
                    PRIORITY_VOICE_STATE,
                    pattern="listen",
                    color="#00E5FF",
                    brightness=0.95,
                    beam_index=self._talker_zero,
                    duration_s=4.0,
                )
                effect = "wake_triggered"
            elif act == "double":
                self.set_layer(PRIORITY_ALERT_OTA, pattern="identify", color="#F59E0B", duration_s=3.0)
                effect = "action_double_tap"
            elif act == "triple":
                self.set_layer(PRIORITY_ALERT_OTA, pattern="rainbow", duration_s=4.0)
                effect = "action_triple_tap"
            elif act == "hold":
                # Echo Dot Assist buttons.c: 5 s warn / 10 s soft reset (no flash/wipe!)
                self.set_layer(PRIORITY_ALERT_OTA, pattern="setup", color="#F97316", duration_s=5.0)
                effect = "hold_10s_reset_warning"

        event = {
            "button": btn,
            "action": act,
            "effect": effect,
            "ts": round(time.time(), 3),
        }
        with self._lock:
            self._last_button_event = event
        return event

    def set_sensors(
        self,
        *,
        lux: float | None = None,
        cpu_temp_c: float | None = None,
        ducking_active: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if lux is not None:
                self.lux = max(0.0, min(100000.0, float(lux)))
                # TSL2572 hysteresis: enter < 15 lux, exit > 30 lux
                if not self.night_mode and self.lux < self._night_enter_lux:
                    self.night_mode = True
                    self._layers[PRIORITY_AMBIENT] = {
                        "pattern": "breathe",
                        "color": "#1D4ED8",
                        "brightness": 0.22,
                        "beam_index": self._talker_zero,
                        "fill": 100,
                        "custom_leds": None,
                        "expires_at": None,
                    }
                elif self.night_mode and self.lux > self._night_exit_lux:
                    self.night_mode = False
                    self._layers.pop(PRIORITY_AMBIENT, None)
            if cpu_temp_c is not None:
                self.cpu_temp_c = max(-20.0, min(125.0, float(cpu_temp_c)))
            if ducking_active is not None:
                self.ducking_active = bool(ducking_active)
                target = 0.25 if self.ducking_active else 1.0
                # Smooth exponential step toward target
                self.ducking_factor = round(self.ducking_factor * 0.35 + target * 0.65, 3)
            return self.snapshot_unlocked(time.time())

    def set_audio(
        self,
        *,
        volume: int | None = None,
        dnd: bool | None = None,
        wake_word: str | None = None,
        wake_engine: str | None = None,
        speaker_gain_db: float | None = None,
        eq_clarity: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if volume is not None:
                self.volume = max(0, min(VOLUME_STEPS, int(volume)))
                fill_pct = int(round((self.volume / VOLUME_STEPS) * 100))
                self._layers[PRIORITY_VOLUME] = {
                    "pattern": "volume",
                    "color": "#FFFFFF",
                    "brightness": 0.9,
                    "beam_index": self._talker_zero,
                    "fill": fill_pct,
                    "custom_leds": None,
                    "expires_at": time.time() + 2.5,
                }
            if dnd is not None:
                self.dnd = bool(dnd)
                if self.dnd:
                    self._layers[PRIORITY_AMBIENT] = {
                        "pattern": "dnd",
                        "color": "#7C3AED",
                        "brightness": 0.45,
                        "beam_index": self._talker_zero,
                        "fill": 100,
                        "custom_leds": None,
                        "expires_at": None,
                    }
                else:
                    if self._layers.get(PRIORITY_AMBIENT, {}).get("pattern") == "dnd":
                        self._layers.pop(PRIORITY_AMBIENT, None)
            if wake_word is not None:
                self.wake_word = str(wake_word).strip().lower()[:32] or "echo"
            if wake_engine is not None:
                self.wake_engine = str(wake_engine).strip()[:40] or "pryon_sim"
            if speaker_gain_db is not None:
                cap = max(0, self._max_extra_db)
                self.speaker_gain_extra_db = int(max(0, min(cap, round(float(speaker_gain_db)))))
            if eq_clarity is not None:
                self.eq_clarity = bool(eq_clarity)
            return self.snapshot_unlocked(time.time())

    def _active_layer_unlocked(self, now: float) -> tuple[int, dict[str, Any]]:
        expired = [p for p, layer in self._layers.items() if layer.get("expires_at") and now >= layer["expires_at"]]
        for p in expired:
            if p != PRIORITY_IDLE:
                self._layers.pop(p, None)
        top_priority = max(self._layers.keys())
        return top_priority, self._layers[top_priority]

    def _compute_leds(self, layer: dict[str, Any], t: float) -> list[str]:
        pattern = layer.get("pattern", "idle")
        base_rgb = _hex_to_rgb(layer.get("color"), (0, 212, 255))
        brightness = float(layer.get("brightness", 0.8))
        beam = float(layer.get("beam_index", self._talker_zero))
        fill_pct = int(layer.get("fill", 100))

        # Night mode caps brightness cleanly (except privacy mute red ring).
        if self.night_mode and pattern != "mute":
            brightness = min(brightness, 0.35)

        leds: list[tuple[int, int, int]] = [(0, 0, 0)] * LED_COUNT

        if pattern == "custom" and layer.get("custom_leds"):
            raw = layer["custom_leds"]
            for i in range(LED_COUNT):
                col = _hex_to_rgb(raw[i], (0, 0, 0)) if i < len(raw) else (0, 0, 0)
                leds[i] = _scale_rgb(col, brightness)
        elif pattern == "idle":
            pulse = 0.25 + 0.15 * math.sin(t * 1.4)
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb(base_rgb, pulse * brightness)
        elif pattern == "listen":
            # Cyan ring pointing toward talker beam_index (default talker=10.5)
            for i in range(LED_COUNT):
                d = _circular_dist(i, beam)
                if d < 1.6:
                    rgb = (224, 255, 255)
                    lvl = 1.0
                elif d < 3.0:
                    rgb = (0, 229, 255)
                    lvl = 0.78
                else:
                    rgb = (0, 102, 204)
                    lvl = 0.35 + 0.12 * math.sin(t * 5.0 + i * 0.4)
                leds[i] = _scale_rgb(rgb, lvl * brightness)
        elif pattern == "think":
            head = (t * 6.0) % LED_COUNT
            for i in range(LED_COUNT):
                wave = 0.25 + 0.75 * max(0.0, math.cos(((i - head) / LED_COUNT) * math.tau))
                col = (0, 210, 255) if i % 2 == 0 else (14, 116, 244)
                leds[i] = _scale_rgb(col, wave * brightness)
        elif pattern == "talk":
            env = 0.45 + 0.55 * abs(math.sin(t * 7.5))
            for i in range(LED_COUNT):
                w = 0.55 + 0.45 * math.cos(t * 4.0 + i * 0.8)
                leds[i] = _scale_rgb((56, 220, 255), env * w * brightness)
        elif pattern == "error":
            blink = 1.0 if int(t * 4.0) % 2 == 0 else 0.15
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((239, 68, 68), blink * brightness)
        elif pattern == "timer":
            lit = max(1, int(round((fill_pct / 100.0) * LED_COUNT)))
            pulse = 0.65 + 0.35 * math.sin(t * 4.5)
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((56, 189, 248), pulse * brightness if i < lit else 0.08 * brightness)
        elif pattern == "volume":
            lit = int(round((fill_pct / 100.0) * LED_COUNT))
            for i in range(LED_COUNT):
                idx = (i + int(round(self._talker_zero))) % LED_COUNT
                leds[idx] = _scale_rgb((248, 250, 252), brightness if i < lit else 0.04)
        elif pattern == "mute":
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((239, 68, 68), brightness)
        elif pattern == "dnd":
            pulse = 0.3 + 0.25 * (0.5 + 0.5 * math.sin(t * 1.2))
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((139, 92, 246), pulse * brightness)
        elif pattern == "bt_pairing":
            head = (t * 8.0) % LED_COUNT
            for i in range(LED_COUNT):
                d = _circular_dist(i, head)
                lvl = max(0.08, 1.0 - d / 3.0)
                leds[i] = _scale_rgb((59, 130, 246), lvl * brightness)
        elif pattern == "identify":
            on = int(t * 6.0) % 2 == 0
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((250, 204, 21), brightness if on else 0.1)
        elif pattern == "setup":
            head = (t * 5.0) % LED_COUNT
            for i in range(LED_COUNT):
                d = _circular_dist(i, head)
                lvl = max(0.08, 1.0 - d / 4.0)
                leds[i] = _scale_rgb((249, 115, 22), lvl * brightness)
        elif pattern == "offline":
            pulse = 0.2 + 0.5 * (0.5 + 0.5 * math.sin(t * 2.5))
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb((245, 158, 11), pulse * brightness)
        elif pattern == "rainbow":
            for i in range(LED_COUNT):
                rgb = _hsv_to_rgb((i / LED_COUNT) + t * 0.25, 1.0, brightness)
                leds[i] = rgb
        elif pattern == "breathe":
            b = 0.12 + 0.88 * (0.5 + 0.5 * math.sin(t * 1.8))
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb(base_rgb, b * brightness)
        elif pattern == "comet":
            head = (t * 9.0) % LED_COUNT
            for i in range(LED_COUNT):
                trail = (head - i) % LED_COUNT
                lvl = max(0.0, 1.0 - trail / 5.5) ** 1.7
                leds[i] = _scale_rgb(base_rgb, lvl * brightness)
        elif pattern == "fire":
            for i in range(LED_COUNT):
                flicker = 0.55 + 0.45 * math.sin(t * 11.0 + i * 2.3) * math.cos(t * 5.7 + i)
                r = 255
                g = int(70 + 110 * max(0.0, flicker))
                b = int(12 * max(0.0, flicker))
                leds[i] = _scale_rgb((r, g, b), max(0.25, flicker) * brightness)
        elif pattern == "sparkle":
            phase = int(t * 12.0)
            for i in range(LED_COUNT):
                hit = ((phase * 7 + i * 13) % 17) < 3
                leds[i] = _scale_rgb((255, 255, 255) if hit else base_rgb, (1.0 if hit else 0.18) * brightness)
        elif pattern == "aurora":
            for i in range(LED_COUNT):
                w = 0.5 + 0.5 * math.sin(t * 1.7 + i * 0.55)
                rgb = (
                    int(20 + 60 * (1.0 - w)),
                    int(190 + 65 * w),
                    int(150 + 100 * (1.0 - w)),
                )
                leds[i] = _scale_rgb(rgb, (0.45 + 0.55 * w) * brightness)
        else:
            for i in range(LED_COUNT):
                leds[i] = _scale_rgb(base_rgb, brightness)

        return [_rgb_to_hex(rgb) for rgb in leds]

    def render_frame_unlocked(self, now: float) -> dict[str, Any]:
        prio, layer = self._active_layer_unlocked(now)
        leds = self._compute_leds(layer, now)
        return {
            "leds": leds,
            "count": LED_COUNT,
            "pattern": layer["pattern"],
            "color": layer["color"],
            "brightness": round(float(layer["brightness"]), 3),
            "beam_index": round(float(layer["beam_index"]), 2),
            "fill": int(layer["fill"]),
            "active_priority": prio,
            "active_priority_name": PRIORITY_NAMES.get(prio, "UNKNOWN"),
            "gamma": self._gamma,
            "talker_led_zero": self._talker_zero,
            "frame_hex": "".join(h.lstrip("#") for h in leds),
        }

    def snapshot_unlocked(self, now: float) -> dict[str, Any]:
        return {
            "profile_id": self._profile.get("profile_id"),
            "ring": self.render_frame_unlocked(now),
            "audio": {
                "volume": self.volume,
                "volume_steps": VOLUME_STEPS,
                "muted": self.muted,
                "dnd": self.dnd,
                "wake_word": self.wake_word,
                "wake_engine": self.wake_engine,
                "speaker_gain_stock": self._stock_gain,
                "speaker_gain_extra_db": self.speaker_gain_extra_db,
                "speaker_gain_max_extra_db": self._max_extra_db,
                "speaker_gain_total": self._stock_gain + self.speaker_gain_extra_db,
                "eq_clarity": self.eq_clarity,
                "ducking_active": self.ducking_active,
                "ducking_factor": self.ducking_factor,
                "music_playing": self.music_playing,
                "music_latency_ms": self._profile.get("audio", {}).get("music_latency_ms", 60),
                "mics_active": self.mics_active,
                "mic_count": 4,
            },
            "bluetooth": {
                "connected": self.bluetooth_connected,
                "pairing": self.bluetooth_pairing,
            },
            "sensors": {
                "lux": round(self.lux, 1),
                "night_mode": self.night_mode,
                "night_enter_lux": self._night_enter_lux,
                "night_exit_lux": self._night_exit_lux,
                "cpu_temp_c": round(self.cpu_temp_c, 1),
                "thermal_type": self._profile.get("sensors", {}).get("thermal_type", "mtktscpu"),
                "privacy_latch": self.muted,
            },
            "last_button": self._last_button_event,
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.snapshot_unlocked(time.time())
