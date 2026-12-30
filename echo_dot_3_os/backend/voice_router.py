"""Voice Router, Clock Store (Timers/Alarms), ActionGuard, and CircuitBreaker.

Attributions / inspirations:
- hey-liana (MIT): brain/clock.py (JSON-persisted timers & alarms),
  brain/weather.py (Open-Meteo schema with offline fallback),
  programmatic ActionGuard outside the LLM for critical actions.
- echo-dot-2-ai-assistant (MIT): local-first routing with configurable AI
  providers (Gemini/Claude/Ollama) and resilient offline fallback.
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .hal_sim import HalSimulator, PRIORITY_ALERT_OTA, PRIORITY_VOICE_STATE

WEEKDAYS_PT = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
MONTHS_PT = (
    "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)
VALID_ALARM_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# WMO sky codes from Open-Meteo (hey-liana/brain/weather.py)
WMO_SKY_PT = {
    0: "céu limpo", 1: "predominantemente limpo", 2: "parcialmente nublado", 3: "nublado",
    45: "neblina", 51: "garoa leve", 53: "garoa", 61: "chuva leve", 63: "chuva",
    65: "chuva forte", 80: "pancadas leves", 95: "tempestade",
}


def _fold(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").lower().strip()


class CircuitBreaker:
    """Thread-safe Circuit Breaker (CLOSED / OPEN / HALF_OPEN) for external AI providers."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 30.0) -> None:
        self._lock = threading.Lock()
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout_s = max(1.0, float(recovery_timeout_s))
        self.state = "CLOSED"
        self.failures = 0
        self.opened_at: float | None = None
        self.last_error: str | None = None

    def allow_request(self) -> bool:
        with self._lock:
            if self.state == "CLOSED":
                return True
            if self.state == "OPEN":
                if self.opened_at and (time.time() - self.opened_at) >= self.recovery_timeout_s:
                    self.state = "HALF_OPEN"
                    return True
                return False
            return True  # HALF_OPEN allows one probe

    def record_success(self) -> None:
        with self._lock:
            self.failures = 0
            self.state = "CLOSED"
            self.opened_at = None
            self.last_error = None

    def record_failure(self, err: str) -> None:
        with self._lock:
            self.failures += 1
            self.last_error = str(err)[:160]
            if self.failures >= self.failure_threshold or self.state == "HALF_OPEN":
                self.state = "OPEN"
                self.opened_at = time.time()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self.state,
                "failures": self.failures,
                "failure_threshold": self.failure_threshold,
                "recovery_timeout_s": self.recovery_timeout_s,
                "last_error": self.last_error,
            }


class ClockStore:
    """JSON-persisted timers & alarms (adapted from hey-liana/brain/clock.py)."""

    def __init__(self, timers_path: Path, alarms_path: Path) -> None:
        self._timers_path = timers_path
        self._alarms_path = alarms_path
        self._lock = threading.Lock()
        self._timers: dict[str, dict[str, Any]] = {}
        self._alarms: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self._timers_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for t in raw:
                    if isinstance(t, dict) and t.get("id"):
                        self._timers[str(t["id"])] = t
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            pass

        try:
            raw = json.loads(self._alarms_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for a in raw:
                    if isinstance(a, dict) and a.get("id"):
                        self._alarms[str(a["id"])] = a
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            pass

    def _save_timers(self) -> None:
        self._timers_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._timers_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(self._timers.values()), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._timers_path)

    def _save_alarms(self) -> None:
        self._alarms_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._alarms_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(self._alarms.values()), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._alarms_path)

    # --- Timers ---
    def list_timers(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._lock:
            out: list[dict[str, Any]] = []
            for t in self._timers.values():
                left = max(0, int(round(float(t["ends_at"]) - now)))
                out.append(
                    {
                        "id": t["id"],
                        "name": t["name"],
                        "total_seconds": int(t["total_seconds"]),
                        "remaining_seconds": left,
                        "ends_at": t["ends_at"],
                        "status": "ringing" if left == 0 else "running",
                    }
                )
            out.sort(key=lambda x: x["ends_at"])
            return out

    def add_timer(self, name: str, seconds: int) -> dict[str, Any]:
        secs = int(seconds)
        if secs < 1 or secs > 24 * 3600:
            raise ValueError("Timer seconds must be between 1 and 86400")
        tid = f"tmr_{uuid.uuid4().hex[:8]}"
        now = time.time()
        record = {
            "id": tid,
            "name": (name or "Timer").strip()[:60],
            "total_seconds": secs,
            "created_at": round(now, 3),
            "ends_at": round(now + secs, 3),
        }
        with self._lock:
            self._timers[tid] = record
            self._save_timers()
        return {**record, "remaining_seconds": secs, "status": "running"}

    def delete_timer(self, timer_id: str) -> bool:
        with self._lock:
            removed = self._timers.pop(timer_id, None) is not None
            if removed:
                self._save_timers()
            return removed

    def clear_all_timers(self) -> int:
        with self._lock:
            count = len(self._timers)
            self._timers.clear()
            self._save_timers()
            return count

    def pop_finished_timers(self) -> list[dict[str, Any]]:
        now = time.time()
        finished: list[dict[str, Any]] = []
        with self._lock:
            done_ids = [tid for tid, t in self._timers.items() if float(t["ends_at"]) <= now]
            for tid in done_ids:
                finished.append(self._timers.pop(tid))
            if done_ids:
                self._save_timers()
        return finished

    # --- Alarms ---
    def list_alarms(self) -> list[dict[str, Any]]:
        with self._lock:
            return sorted((dict(a) for a in self._alarms.values()), key=lambda a: a["time"])

    def add_alarm(self, alarm_time: str, days: list[str] | str | None = None, name: str = "") -> dict[str, Any]:
        t_str = (alarm_time or "").strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t_str):
            raise ValueError("Alarm time must be HH:MM (00:00..23:59)")
        if isinstance(days, str):
            day_list = [d.strip().lower() for d in days.split(",") if d.strip()]
        elif isinstance(days, list):
            day_list = [str(d).strip().lower() for d in days if str(d).strip()]
        else:
            day_list = []
        invalid = [d for d in day_list if d not in VALID_ALARM_DAYS]
        if invalid:
            raise ValueError(f"Invalid alarm days: {invalid}; valid={VALID_ALARM_DAYS}")

        aid = f"alm_{uuid.uuid4().hex[:8]}"
        record = {
            "id": aid,
            "time": t_str,
            "days": day_list,
            "name": (name or "Alarme").strip()[:60],
            "enabled": True,
            "created_at": round(time.time(), 3),
        }
        with self._lock:
            self._alarms[aid] = record
            self._save_alarms()
        return dict(record)

    def patch_alarm(self, alarm_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            item = self._alarms.get(alarm_id)
            if not item:
                raise KeyError(f"Alarm not found: {alarm_id}")
            item["enabled"] = bool(enabled)
            self._save_alarms()
            return dict(item)

    def delete_alarm(self, alarm_id: str) -> bool:
        with self._lock:
            removed = self._alarms.pop(alarm_id, None) is not None
            if removed:
                self._save_alarms()
            return removed


class ActionGuard:
    """Programmatic confirmation gate OUTSIDE the LLM for sensitive actions."""

    def __init__(self, ttl_s: float = 120.0) -> None:
        self._lock = threading.Lock()
        self._ttl_s = ttl_s
        self._pending: dict[str, dict[str, Any]] = {}

    def request_confirmation(self, action_key: str, description: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        cid = f"cfg_{uuid.uuid4().hex[:8]}"
        now = time.time()
        item = {
            "confirm_id": cid,
            "action_key": action_key,
            "description": description,
            "params": dict(params or {}),
            "created_at": round(now, 3),
            "expires_at": round(now + self._ttl_s, 3),
        }
        with self._lock:
            self._prune_unlocked(now)
            self._pending[cid] = item
        return dict(item)

    def consume(self, confirm_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._prune_unlocked(time.time())
            return self._pending.pop(confirm_id, None)

    def list_pending(self) -> list[dict[str, Any]]:
        with self._lock:
            self._prune_unlocked(time.time())
            return [dict(v) for v in self._pending.values()]

    def _prune_unlocked(self, now: float) -> None:
        expired = [cid for cid, item in self._pending.items() if now >= item["expires_at"]]
        for cid in expired:
            self._pending.pop(cid, None)


def get_weather_with_fallback(city: str, enable_network: bool = False) -> dict[str, Any]:
    """Optional Open-Meteo lookup with deterministic offline fallback."""
    wanted = (city or "São Paulo").strip()
    if enable_network:
        try:
            geo_url = f"https://geocoding-api.open-meteo.com/v1/search?{urllib.parse.urlencode({'name': wanted, 'count': 1, 'language': 'pt', 'format': 'json'})}"
            with urllib.request.urlopen(geo_url, timeout=3.0) as resp:
                geo = json.loads(resp.read().decode("utf-8"))
            results = geo.get("results") or []
            if results:
                place = results[0]
                fc_url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(
                    {
                        "latitude": place["latitude"],
                        "longitude": place["longitude"],
                        "timezone": "auto",
                        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
                    }
                )
                with urllib.request.urlopen(fc_url, timeout=3.0) as resp:
                    fc = json.loads(resp.read().decode("utf-8"))
                cur = fc["current"]
                return {
                    "source": "open-meteo",
                    "city": place["name"],
                    "temperature_c": cur["temperature_2m"],
                    "feels_like_c": cur["apparent_temperature"],
                    "sky": WMO_SKY_PT.get(int(cur["weather_code"]), "variável"),
                    "wind_kmh": cur["wind_speed_10m"],
                }
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, json.JSONDecodeError):
            pass

    return {
        "source": "offline_fallback",
        "city": wanted,
        "temperature_c": 23.0,
        "feels_like_c": 23.5,
        "sky": "parcialmente nublado",
        "wind_kmh": 11.0,
        "note": "Dados offline simulados (modo privacidade local-first ativo).",
    }


class VoiceRouter:
    """Three-layer local-first voice command router.

    - Layer 0: Deterministic offline PT-BR/EN intents (instant, zero cloud).
    - Layer 1: Local STT/TTS/Intent stubs (Whisper, Piper [GPL-3.0 isolated process], HassIL).
    - Layer 2: External LLM provider stubs (Gemini, Claude, Ollama) guarded by CircuitBreaker.
    """

    def __init__(
        self,
        hal: HalSimulator,
        clock: ClockStore,
        *,
        home_city: str = "São Paulo",
        enable_external_weather: bool = False,
    ) -> None:
        self.hal = hal
        self.clock = clock
        self.home_city = home_city
        self.enable_external_weather = enable_external_weather
        self.guard = ActionGuard()
        self.breakers: dict[str, CircuitBreaker] = {
            "gemini": CircuitBreaker(),
            "claude": CircuitBreaker(),
            "ollama": CircuitBreaker(),
        }
        self._last_transcript: str = ""
        self._last_reply: str = ""
        self._last_layer: str = "layer0_offline"

    def route(
        self,
        text: str,
        *,
        simulated_wake: bool = False,
        provider: str | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        raw_text = (text or "").strip()
        if not raw_text:
            raise ValueError("Utterance 'text' cannot be empty")
        folded = _fold(raw_text)
        self._last_transcript = raw_text

        if simulated_wake:
            self.hal.set_layer(PRIORITY_VOICE_STATE, pattern="listen", color="#00E5FF", duration_s=3.0)

        # --- Sensitive action checks (ActionGuard outside LLM) ---
        sensitive = self._match_sensitive_action(folded)
        if sensitive:
            action_key, desc = sensitive
            pending = self.guard.request_confirmation(action_key, desc, {"utterance": raw_text})
            reply = f"Confirmação necessária antes de executar: {desc}"
            self.hal.set_layer(PRIORITY_ALERT_OTA, pattern="identify", color="#F59E0B", duration_s=4.0)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            self._last_reply = reply
            self._last_layer = "action_guard"
            return {
                "text": raw_text,
                "reply": reply,
                "intent": f"guard:{action_key}",
                "layer": "action_guard",
                "requires_confirmation": True,
                "confirmation": pending,
                "latency_ms": round(elapsed_ms, 2),
            }

        # --- Layer 0 offline intents (PT-BR & EN) ---
        result = self._handle_layer0(raw_text, folded)
        if result is not None:
            reply, intent = result
            self.hal.set_layer(PRIORITY_VOICE_STATE, pattern="talk", color="#38BDF8", duration_s=2.5)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            self._last_reply = reply
            self._last_layer = "layer0_offline"
            return {
                "text": raw_text,
                "reply": reply,
                "intent": intent,
                "layer": "layer0_offline",
                "requires_confirmation": False,
                "latency_ms": round(elapsed_ms, 2),
            }

        # --- Layer 1 & Layer 2 fallback (stubs guarded by CircuitBreaker) ---
        chosen_provider = (provider or "ollama").strip().lower()
        if chosen_provider not in self.breakers:
            chosen_provider = "ollama"
        breaker = self.breakers[chosen_provider]

        if not breaker.allow_request():
            reply = (
                f"Provedor '{chosen_provider}' temporariamente em CircuitBreaker OPEN. "
                "Operando em modo offline local seguro."
            )
            layer = "layer0_fallback"
        else:
            # Explicit stub: no external API keys required and no outbound calls made.
            reply = (
                f"[Fallback Local / Stub {chosen_provider}] Entendi: \"{raw_text}\". "
                "Configure um backend local (Whisper/HassIL/Ollama) ou chave de API para respostas de IA."
            )
            layer = f"layer2_stub:{chosen_provider}"
            breaker.record_success()

        self.hal.set_layer(PRIORITY_VOICE_STATE, pattern="think", color="#0EA5E9", duration_s=1.8)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self._last_reply = reply
        self._last_layer = layer
        return {
            "text": raw_text,
            "reply": reply,
            "intent": "fallback_general",
            "layer": layer,
            "provider": chosen_provider,
            "circuit_breaker": breaker.snapshot(),
            "requires_confirmation": False,
            "latency_ms": round(elapsed_ms, 2),
        }

    def confirm(self, confirm_id: str, approved: bool) -> dict[str, Any]:
        pending = self.guard.consume(confirm_id)
        if not pending:
            raise KeyError(f"Confirmation ID not found or expired: {confirm_id}")
        if not approved:
            reply = f"Ação cancelada pelo usuário: {pending['description']}"
            self.hal.clear_layer(PRIORITY_ALERT_OTA)
            return {
                "confirm_id": confirm_id,
                "approved": False,
                "action_key": pending["action_key"],
                "reply": reply,
            }

        key = pending["action_key"]
        if key == "clear_all_timers":
            removed = self.clock.clear_all_timers()
            reply = f"Todos os timers foram apagados ({removed} removido(s))."
        elif key == "disable_privacy":
            self.hal.set_muted(False)
            reply = "Privacidade desativada (microfones virtuais reativados após confirmação)."
        elif key == "run_ota":
            reply = "Confirmação registrada para simulação OTA (use o painel OTA para acompanhar)."
        elif key == "unlock_door":
            reply = "Simulação: comando 'destrancar porta' aprovado no ActionGuard (nenhum atuador físico conectado)."
        elif key == "factory_reset":
            reply = "Simulação: reset de fábrica aprovado apenas em dry-run (nenhum dado físico apagado)."
        else:
            reply = f"Ação confirmada: {key}"

        self.hal.clear_layer(PRIORITY_ALERT_OTA)
        return {
            "confirm_id": confirm_id,
            "approved": True,
            "action_key": key,
            "reply": reply,
        }

    def _match_sensitive_action(self, folded: str) -> tuple[str, str] | None:
        if any(p in folded for p in ("executar ota", "atualizar firmware", "run ota", "install ota", "instalar ota")):
            return ("run_ota", "Executar atualização OTA (simulada)")
        if any(p in folded for p in ("destrancar porta", "abrir fechadura", "unlock door")):
            return ("unlock_door", "Destrancar porta inteligente")
        if any(p in folded for p in ("desligar privacidade", "desativar privacidade", "disable privacy", "unmute mic")):
            return ("disable_privacy", "Desligar modo privacidade / reativar microfones")
        if any(p in folded for p in ("apagar todos os timers", "cancelar todos os timers", "delete all timers", "clear all timers")):
            return ("clear_all_timers", "Apagar todos os timers ativos")
        if any(p in folded for p in ("resetar dispositivo", "reset de fabrica", "factory reset", "apagar tudo")):
            return ("factory_reset", "Resetar dispositivo (apenas simulação segura)")
        return None

    def _handle_layer0(self, raw_text: str, folded: str) -> tuple[str, str] | None:
        now = datetime.now()

        # Time
        if any(k in folded for k in ("que horas", "horas sao", "hora atual", "what time", "current time")):
            return (f"Agora são {now:%H:%M}.", "clock.time")

        # Date
        if any(k in folded for k in ("que dia", "qual a data", "data de hoje", "what date", "what day")):
            wd = WEEKDAYS_PT[now.weekday()]
            mo = MONTHS_PT[now.month]
            return (f"Hoje é {wd}, {now.day} de {mo} de {now.year}.", "clock.date")

        # Timer creation
        if "timer" in folded or "temporizador" in folded or "cronometro" in folded:
            if any(k in folded for k in ("listar", "quais", "meus timers", "list timer")):
                timers = self.clock.list_timers()
                if not timers:
                    return ("Não há timers em execução.", "timer.list")
                desc = ", ".join(f"{t['name']} ({t['remaining_seconds']}s)" for t in timers)
                return (f"Timers ativos: {desc}.", "timer.list")

            m = re.search(r"(\d+)\s*(segundos?|seg|s|minutos?|min|m|horas?|h)\b", folded)
            if m:
                amount = int(m.group(1))
                unit = m.group(2)
                if unit.startswith("h"):
                    secs = amount * 3600
                elif unit.startswith("m"):
                    secs = amount * 60
                else:
                    secs = amount
                t = self.clock.add_timer(name=f"Timer {amount}{unit[0]}", seconds=secs)
                self.hal.set_layer(PRIORITY_VOICE_STATE, pattern="timer", fill=100, duration_s=3.0)
                return (f"Timer iniciado: {t['name']} ({secs} segundos).", "timer.create")

        # Alarm creation / listing
        if "alarme" in folded or "alarm" in folded or "acordar" in folded or "despertar" in folded:
            m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", folded)
            if m:
                hhmm = f"{int(m.group(1)):02d}:{m.group(2)}"
                alarm = self.clock.add_alarm(hhmm, name=f"Alarme {hhmm}")
                return (f"Alarme criado para {alarm['time']}.", "alarm.create")
            alarms = self.clock.list_alarms()
            if not alarms:
                return ("Nenhum alarme configurado.", "alarm.list")
            desc = ", ".join(f"{a['time']} ({'ativo' if a['enabled'] else 'inativo'})" for a in alarms)
            return (f"Alarmes: {desc}.", "alarm.list")

        # Volume
        if "volume" in folded:
            m = re.search(r"\b(\d{1,3})\b", folded)
            if m:
                val = int(m.group(1))
                if val > 30 and val <= 100:
                    val = int(round((val / 100.0) * 30))
                self.hal.set_audio(volume=val)
                return (f"Volume ajustado para {self.hal.volume}/30.", "audio.volume_set")
            if any(k in folded for k in ("aumenta", "sobe", "mais", "up")):
                self.hal.set_audio(volume=self.hal.volume + 3)
                return (f"Volume aumentado para {self.hal.volume}/30.", "audio.volume_up")
            if any(k in folded for k in ("diminui", "abaixa", "menos", "down")):
                self.hal.set_audio(volume=self.hal.volume - 3)
                return (f"Volume reduzido para {self.hal.volume}/30.", "audio.volume_down")
            return (f"Volume atual: {self.hal.volume}/30.", "audio.volume_get")

        # Brightness
        if any(k in folded for k in ("brilho", "brightness")):
            m = re.search(r"\b(\d{1,3})\b", folded)
            if m:
                pct = max(0, min(100, int(m.group(1))))
                self.hal.set_ring_user(brightness=pct / 100.0)
                return (f"Brilho do anel LED ajustado para {pct}%.", "ring.brightness")

        # Mute / privacy on (turning privacy OFF is guarded by ActionGuard above)
        if any(k in folded for k in ("ativar mudo", "mutar", "ativar privacidade", "mute mic", "silenciar microfone")):
            self.hal.set_muted(True)
            return ("Microfones virtuais silenciados (latch de privacidade ativo).", "privacy.mute_on")

        # Night mode / DND
        if any(k in folded for k in ("modo noite", "nao perturbe", "night mode", "dnd")):
            if any(k in folded for k in ("deslig", "desativ", "sair", "off")):
                self.hal.set_audio(dnd=False)
                return ("Modo Não Perturbe desativado.", "audio.dnd_off")
            self.hal.set_audio(dnd=True)
            return ("Modo noite / Não Perturbe ativado.", "audio.dnd_on")

        # Music play/stop
        if any(k in folded for k in ("tocar musica", "play music", "toca uma musica", "iniciar musica")):
            self.hal.music_playing = True
            self.hal.set_ring_user(pattern="aurora", brightness=0.8)
            return ("Reprodução Sendspin simulada iniciada.", "media.play")
        if any(k in folded for k in ("parar musica", "stop music", "pausar", "stop", "parar", "cancelar")):
            self.hal.music_playing = False
            self.hal.clear_layer(PRIORITY_VOICE_STATE)
            self.hal.clear_layer(PRIORITY_ALERT_OTA)
            return ("Reprodução e alertas atuais interrompidos.", "media.stop")

        # Weather
        if any(k in folded for k in ("clima", "tempo", "previsao", "weather", "temperatura")):
            w = get_weather_with_fallback(self.home_city, enable_network=self.enable_external_weather)
            return (
                f"Clima em {w['city']}: {w['temperature_c']}°C, {w['sky']}, vento {w['wind_kmh']} km/h "
                f"(fonte: {w['source']}).",
                "weather.get",
            )

        # Status
        if any(k in folded for k in ("status", "diagnostico", "como voce esta", "health")):
            snap = self.hal.snapshot()
            return (
                f"EchoOS online (local-first). Perfil: {snap['profile_id']}, "
                f"volume {snap['audio']['volume']}/30, temp {snap['sensors']['cpu_temp_c']}°C, "
                f"mudo={'sim' if snap['audio']['muted'] else 'não'}.",
                "system.status",
            )

        # Help
        if any(k in folded for k in ("ajuda", "help", "comandos", "o que voce faz")):
            return (
                "Comandos offline disponíveis: horas, data, criar/listar timer, criar/listar alarme, "
                "volume, brilho, modo noite, mutar microfone, clima, tocar/parar música, status, "
                "e ações protegidas por ActionGuard (executar ota, destrancar porta, desligar privacidade, "
                "apagar todos os timers, resetar dispositivo).",
                "system.help",
            )

        return None

    def snapshot(self) -> dict[str, Any]:
        return {
            "last_transcript": self._last_transcript,
            "last_reply": self._last_reply,
            "last_layer": self._last_layer,
            "pending_confirmations": self.guard.list_pending(),
            "layer1_stubs": {
                "whisper": {"status": "stub_local", "license_boundary": "MIT"},
                "piper": {"status": "stub_isolated_process", "license_boundary": "GPL-3.0 (subproc boundary)"},
                "hassil": {"status": "stub_local", "license_boundary": "Apache-2.0"},
            },
            "circuit_breakers": {name: cb.snapshot() for name, cb in self.breakers.items()},
        }
