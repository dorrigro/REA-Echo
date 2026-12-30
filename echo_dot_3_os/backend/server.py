"""EchoOS Dot 3 HTTP REST/SSE Server (Python stdlib ThreadingHTTPServer).

Security properties:
- Default bind: 127.0.0.1:28931 (loopback only).
- Host/Origin header validation against DNS rebinding attacks.
- Strict path-traversal protection on static frontend serving.
- Security response headers: X-Content-Type-Options: nosniff,
  X-Frame-Options: DENY, Referrer-Policy: no-referrer.
- Clean JSON errors without stack traces.
"""
from __future__ import annotations

import json
import mimetypes
import queue
import secrets
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__
from .config import AppConfig, ConfigError, list_profiles, load_profile, safe_resolve_under
from .doctor import format_doctor_table, run_doctor
from .event_bus import EventBus
from .hal_sim import HalSimulator, PRIORITY_ALERT_OTA, PRIORITY_VOICE_STATE
from .ota_server import OTAServer
from .protocols import ProtocolRegistry
from .rea_inspector import audit_amazon_domains, get_rea_matrix, probe_files_readonly
from .routines import RoutinesStore
from .state_machine import GTFOStateMachine, MetricsUPL
from .voice_router import ClockStore, VoiceRouter

MAX_BODY_BYTES = 256 * 1024  # 256 KiB cap on incoming JSON bodies


class EchoOSApp:
    """Core runtime container uniting all EchoOS Dot 3 backend subsystems."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or AppConfig()
        self.config.ensure_dirs()

        self.profiles = list_profiles(self.config.profiles_dir)
        self.active_profile = load_profile(self.config.profile_id, self.config.profiles_dir)
        self.started_at = time.time()

        self.bus = EventBus()
        self.gtfo = GTFOStateMachine()
        self.upl = MetricsUPL()
        self.hal = HalSimulator(self.active_profile)
        self.clock = ClockStore(
            self.config.data_dir / "timers.json",
            self.config.data_dir / "alarms.json",
        )
        self.voice = VoiceRouter(
            self.hal,
            self.clock,
            home_city=self.config.home_city,
            enable_external_weather=self.config.enable_external_weather,
        )
        self.protocols = ProtocolRegistry(
            music_latency_ms=float(self.active_profile.get("audio", {}).get("music_latency_ms", 60))
        )
        self.ota = OTAServer(self.config.ota_hmac_secret)
        self.routines = RoutinesStore(self.config.data_dir / "routines.json")
        self.pairing_token = secrets.token_hex(16)
        self.paired_at: float | None = None

        self._stop_event = threading.Event()
        self._watcher_thread = threading.Thread(target=self._timer_watcher, name="echoos-timer-watch", daemon=True)
        self._watcher_thread.start()

        self.bus.publish(
            "system.boot",
            {
                "version": __version__,
                "profile_id": self.active_profile["profile_id"],
                "host": self.config.host,
                "port": self.config.port,
            },
            source="core",
        )

    def stop(self) -> None:
        self._stop_event.set()

    def _timer_watcher(self) -> None:
        while not self._stop_event.wait(1.0):
            done = self.clock.pop_finished_timers()
            for t in done:
                self.hal.set_layer(PRIORITY_ALERT_OTA, pattern="timer", color="#38BDF8", fill=100, duration_s=8.0)
                self.bus.publish(
                    "timer.finished",
                    {"id": t["id"], "name": t["name"], "total_seconds": t["total_seconds"]},
                    level="warn",
                    source="clock",
                )

    def switch_profile(self, profile_id: str) -> dict[str, Any]:
        prof = load_profile(profile_id, self.config.profiles_dir)
        self.active_profile = prof
        self.config.profile_id = prof["profile_id"]
        self.hal.apply_profile(prof)
        self.bus.publish(
            "profile.switched",
            {
                "profile_id": prof["profile_id"],
                "codename": prof["codename"],
                "verification_status": prof["verification_status"],
            },
            source="core",
        )
        return prof

    def execute_routine_action(self, action: dict[str, Any]) -> dict[str, Any]:
        atype = action.get("type")
        if atype == "ring":
            self.hal.set_ring_user(
                pattern=action.get("pattern"),
                color=action.get("color"),
                brightness=action.get("brightness"),
            )
            return {"type": "ring", "ok": True}
        if atype == "volume":
            self.hal.set_audio(volume=int(action.get("value", 15)))
            return {"type": "volume", "value": self.hal.volume, "ok": True}
        if atype == "dnd":
            self.hal.set_audio(dnd=bool(action.get("value", True)))
            return {"type": "dnd", "value": self.hal.dnd, "ok": True}
        if atype == "mute":
            self.hal.set_muted(bool(action.get("value", True)))
            return {"type": "mute", "value": self.hal.muted, "ok": True}
        if atype == "timer":
            t = self.clock.add_timer(str(action.get("name", "Rotina")), int(action.get("seconds", 60)))
            return {"type": "timer", "timer_id": t["id"], "ok": True}
        if atype == "say":
            msg = str(action.get("text", ""))
            self.hal.set_layer(PRIORITY_VOICE_STATE, pattern="talk", duration_s=2.5)
            self.bus.publish("voice.tts", {"text": msg}, source="routines")
            return {"type": "say", "text": msg, "ok": True}
        return {"type": str(atype), "ok": False, "error": "unsupported_action"}

    def full_state(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "uptime_s": round(time.time() - self.started_at, 1),
            "profile": self.active_profile,
            "available_profiles": [
                {
                    "profile_id": p["profile_id"],
                    "display_name": p["display_name"],
                    "model_number": p["model_number"],
                    "codename": p["codename"],
                    "verification_status": p["verification_status"],
                }
                for p in self.profiles.values()
            ],
            "hal": self.hal.snapshot(),
            "voice": self.voice.snapshot(),
            "timers": self.clock.list_timers(),
            "alarms": self.clock.list_alarms(),
            "protocols": self.protocols.snapshot(),
            "ota": self.ota.snapshot(),
            "routines": self.routines.list(),
            "gtfo": self.gtfo.snapshot(),
            "metrics_upl": self.upl.summary(),
            "paired": self.paired_at is not None,
            "sse_clients": self.bus.subscriber_count(),
        }


def make_handler(app: EchoOSApp):
    class EchoOSRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Suppress noisy default stderr access logging; events live in EventBus.
            pass

        def _add_security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")

        def _validate_host_origin(self) -> bool:
            host = (self.headers.get("Host") or "").strip().lower()
            allowed_hosts = app.config.allowed_host_values()
            if host and app.config.is_loopback and host not in allowed_hosts:
                # Allow any loopback port match (e.g., ephemeral ports in tests)
                host_only = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
                if host_only not in ("127.0.0.1", "localhost", "[::1]"):
                    self._send_json({"error": "Invalid Host header (DNS rebinding guard)"}, 403)
                    return False

            origin = (self.headers.get("Origin") or "").strip()
            if origin:
                parsed = urlparse(origin)
                o_host = (parsed.hostname or "").lower()
                if app.config.is_loopback and o_host not in ("127.0.0.1", "localhost", "::1"):
                    if origin not in app.config.allowed_origins:
                        self._send_json({"error": "Cross-origin request blocked"}, 403)
                        return False
            return True

        def _send_json(self, data: Any, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._add_security_headers()
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, body: bytes, status: int, headers: dict[str, str]) -> None:
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            if status != 304:
                self.send_header("Content-Length", str(len(body)))
            self._add_security_headers()
            self.end_headers()
            if status != 304 and body:
                self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length")
            if not raw_len:
                return {}
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length") from exc
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError("Request body exceeds size limit")
            if length == 0:
                return {}
            data = self.rfile.read(length)
            parsed = json.loads(data.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object")
            return parsed

        def _handle_sse(self) -> None:
            sub_id, q = app.bus.subscribe()
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self._add_security_headers()
                self.end_headers()

                # Initial state snapshot event
                init_payload = json.dumps(app.full_state(), ensure_ascii=False)
                self.wfile.write(f"event: snapshot\ndata: {init_payload}\n\n".encode("utf-8"))
                self.wfile.flush()

                while not app._stop_event.is_set():
                    try:
                        ev = q.get(timeout=15.0)
                        self.wfile.write(ev.to_sse().encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        # Keep-alive heartbeat comment
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                app.bus.unsubscribe(sub_id)

        def _serve_static(self, path: str) -> None:
            fe_dir = app.config.frontend_dir
            if not fe_dir.is_dir():
                self._send_json({"error": "Frontend directory not available", "api": "/api/health"}, 404)
                return
            rel = path.lstrip("/") or "index.html"
            try:
                target = safe_resolve_under(fe_dir, rel)
            except ConfigError:
                self._send_json({"error": "Forbidden path"}, 403)
                return
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                # SPA fallback to index.html if path has no extension
                if "." not in rel.rsplit("/", 1)[-1] and (fe_dir / "index.html").is_file():
                    target = fe_dir / "index.html"
                else:
                    self._send_json({"error": "Not found"}, 404)
                    return
            content_type, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self._send_bytes(
                data,
                200,
                {
                    "Content-Type": content_type or "application/octet-stream",
                    "Cache-Control": "no-cache",
                },
            )

        # --- GET ---
        def do_GET(self) -> None:
            if not self._validate_host_origin():
                return
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}

            try:
                if path == "/api/health":
                    return self._send_json(
                        {
                            "ok": True,
                            "service": "echoos-dot3-backend",
                            "version": __version__,
                            "profile_id": app.active_profile["profile_id"],
                            "uptime_s": round(time.time() - app.started_at, 1),
                        }
                    )
                if path == "/api/state":
                    return self._send_json(app.full_state())
                if path == "/api/events":
                    return self._handle_sse()
                if path == "/api/timers":
                    return self._send_json({"timers": app.clock.list_timers()})
                if path == "/api/alarms":
                    return self._send_json({"alarms": app.clock.list_alarms()})
                if path == "/api/protocols":
                    return self._send_json(app.protocols.snapshot())
                if path == "/ota/package":
                    req_headers = {k: v for k, v in self.headers.items()}
                    resp = app.ota.build_package_response(qs, req_headers)
                    return self._send_bytes(resp["body"], resp["status_code"], resp["headers"])
                if path == "/api/ota/status":
                    return self._send_json(app.ota.snapshot())
                if path == "/api/rea/matrix":
                    return self._send_json(get_rea_matrix())
                if path == "/api/doctor":
                    report = run_doctor(
                        app.config,
                        active_profile=app.active_profile,
                        protocols_snapshot=app.protocols.snapshot(),
                        ota_snapshot=app.ota.snapshot(),
                    )
                    if qs.get("format", "json").lower() == "text":
                        txt = format_doctor_table(report).encode("utf-8")
                        return self._send_bytes(txt, 200, {"Content-Type": "text/plain; charset=utf-8"})
                    return self._send_json(report)
                if path == "/api/routines":
                    return self._send_json({"routines": app.routines.list()})
                if path == "/api/logs":
                    limit = int(qs.get("limit", "100"))
                    prefix = qs.get("topic")
                    since_id = int(qs.get("since_id", "0"))
                    return self._send_json(
                        {"logs": app.bus.history(limit=max(1, min(300, limit)), topic_prefix=prefix, since_id=since_id)}
                    )

                if path.startswith("/api/"):
                    return self._send_json({"error": f"Unknown endpoint: {path}"}, 404)
                return self._serve_static(path)
            except (ValueError, KeyError, ConfigError) as exc:
                return self._send_json({"error": str(exc)}, 400)
            except Exception as exc:  # pragma: no cover - defensive boundary
                return self._send_json({"error": f"Internal error: {type(exc).__name__}"}, 500)

        # --- POST ---
        def do_POST(self) -> None:
            if not self._validate_host_origin():
                return
            parsed = urlparse(self.path)
            path = unquote(parsed.path)

            try:
                body = self._read_json_body()

                if path == "/api/pair/physical":
                    app.paired_at = time.time()
                    app.bus.publish("pair.completed", {"paired_at": app.paired_at}, source="security")
                    return self._send_json(
                        {
                            "paired": True,
                            "pairing_token": app.pairing_token,
                            "note": "Pareamento físico simulado concluído (somente sessão local).",
                        }
                    )

                if path == "/api/hal/button":
                    ev = app.hal.press_button(str(body.get("button", "")), str(body.get("action", "press")))
                    app.bus.publish("hal.button", ev, source="hal")
                    return self._send_json({"event": ev, "hal": app.hal.snapshot()})

                if path == "/api/hal/sensors":
                    snap = app.hal.set_sensors(
                        lux=body.get("lux"),
                        cpu_temp_c=body.get("cpu_temp_c"),
                        ducking_active=body.get("ducking_active"),
                    )
                    app.bus.publish("hal.sensors", snap["sensors"], source="hal")
                    return self._send_json({"hal": snap})

                if path == "/api/hal/ring":
                    frame = app.hal.set_ring_user(
                        pattern=body.get("pattern"),
                        color=body.get("color"),
                        brightness=body.get("brightness"),
                        beam_index=body.get("beam_index"),
                        fill=body.get("fill"),
                        custom_leds=body.get("custom_leds"),
                    )
                    app.bus.publish("hal.ring", {"pattern": frame["pattern"], "priority": frame["active_priority_name"]}, source="hal")
                    return self._send_json({"ring": frame})

                if path == "/api/hal/audio":
                    snap = app.hal.set_audio(
                        volume=body.get("volume"),
                        dnd=body.get("dnd"),
                        wake_word=body.get("wake_word"),
                        wake_engine=body.get("wake_engine"),
                        speaker_gain_db=body.get("speaker_gain_db"),
                        eq_clarity=body.get("eq_clarity"),
                    )
                    app.bus.publish("hal.audio", snap["audio"], source="hal")
                    return self._send_json({"hal": snap})

                if path == "/api/voice/utterance":
                    res = app.voice.route(
                        str(body.get("text", "")),
                        simulated_wake=bool(body.get("simulated_wake", False)),
                        provider=body.get("provider"),
                    )
                    upl_entry = app.upl.record(
                        asr_id=f"utt-{int(time.time() * 1000)}",
                        operation=res["intent"],
                        total_ms=res["latency_ms"],
                        layer=res["layer"],
                    )
                    res["upl"] = upl_entry
                    app.bus.publish(
                        "voice.utterance",
                        {"intent": res["intent"], "layer": res["layer"], "reply": res["reply"], "asr_id": upl_entry["asr_id_redacted"]},
                        source="voice",
                    )
                    return self._send_json({**res, "hal": app.hal.snapshot()})

                if path == "/api/voice/confirm":
                    res = app.voice.confirm(str(body.get("confirm_id", "")), bool(body.get("approved", False)))
                    app.bus.publish("voice.confirm", res, source="guard")
                    return self._send_json({**res, "hal": app.hal.snapshot(), "timers": app.clock.list_timers()})

                if path == "/api/voice/wake":
                    ww = str(body.get("wake_word") or app.hal.wake_word)
                    beam = body.get("beam_index")
                    frame = app.hal.set_layer(
                        PRIORITY_VOICE_STATE,
                        pattern="listen",
                        color="#00E5FF",
                        beam_index=float(beam) if beam is not None else None,
                        duration_s=3.5,
                    )
                    app.bus.publish("voice.wake", {"wake_word": ww, "beam_index": frame["beam_index"]}, source="voice")
                    return self._send_json({"wake_word": ww, "ring": frame})

                if path == "/api/timers":
                    timer = app.clock.add_timer(str(body.get("name", "Timer")), int(body.get("seconds", 60)))
                    app.bus.publish("timer.created", timer, source="clock")
                    return self._send_json({"timer": timer, "timers": app.clock.list_timers()}, 201)

                if path == "/api/alarms":
                    alarm = app.clock.add_alarm(
                        str(body.get("time", "")),
                        days=body.get("days"),
                        name=str(body.get("name", "Alarme")),
                    )
                    app.bus.publish("alarm.created", alarm, source="clock")
                    return self._send_json({"alarm": alarm, "alarms": app.clock.list_alarms()}, 201)

                if path == "/api/protocols/toggle":
                    proto = app.protocols.toggle(str(body.get("name", "")), bool(body.get("enabled", True)))
                    app.bus.publish("protocol.toggled", proto, source="protocols")
                    return self._send_json({"protocol": proto, "protocols": app.protocols.snapshot()})

                if path == "/api/protocols/arbitrate":
                    peers = body.get("peers")
                    if not isinstance(peers, list):
                        raise ValueError("'peers' must be a list")
                    res = app.protocols.arbitrate(peers, wake_word=str(body.get("wake_word") or app.hal.wake_word))
                    app.bus.publish("protocol.arbitrate", {"winner": res["winner"]}, source="protocols")
                    return self._send_json(res)

                if path == "/api/protocols/sendspin/sync":
                    sync_res = app.protocols.sync_sendspin(
                        offset_ms=float(body.get("offset_ms", 0.0)),
                        rtt_ms=float(body.get("rtt_ms", 5.0)),
                    )
                    app.bus.publish("protocol.sendspin_sync", {"offset_ms": sync_res["offset_ms"], "drift_ppm": sync_res["drift_ppm"]}, source="protocols")
                    return self._send_json({"sendspin_sync": sync_res})

                if path == "/api/ota/check":
                    res = app.ota.check(app.active_profile["profile_id"])
                    app.bus.publish("ota.checked", {"update_available": res.get("update_available")}, source="ota")
                    return self._send_json(res)

                if path == "/api/ota/simulate":
                    snap = app.ota.simulate(
                        str(body.get("action", "stage")),
                        active_profile=app.active_profile["profile_id"],
                        target_profile=body.get("target_profile"),
                        tamper_sig=bool(body.get("tamper_sig", False)),
                        requested_version=body.get("version"),
                    )
                    app.bus.publish("ota.state", {"state": snap["state"], "error": snap["last_error"]}, source="ota")
                    return self._send_json(snap)

                if path == "/api/rea/probe":
                    firmware_sandbox = app.config.data_dir / "firmware_probe"
                    res = probe_files_readonly(firmware_sandbox, body.get("path"))
                    return self._send_json(res, 400 if res.get("blocked") else 200)

                if path == "/api/rea/audit_domains":
                    res = audit_amazon_domains(
                        domains=body.get("domains"),
                        blocked_domains=body.get("blocked_domains"),
                    )
                    return self._send_json(res)

                if path == "/api/routines":
                    item = app.routines.create(body)
                    app.bus.publish("routine.created", {"id": item["id"], "name": item["name"]}, source="routines")
                    return self._send_json({"routine": item, "routines": app.routines.list()}, 201)

                if path.startswith("/api/routines/") and path.endswith("/run"):
                    rid = path[len("/api/routines/") : -len("/run")].strip("/")
                    res = app.routines.run(rid, app.execute_routine_action)
                    app.bus.publish("routine.executed", {"id": rid}, source="routines")
                    return self._send_json({**res, "hal": app.hal.snapshot()})

                if path == "/api/profile/switch":
                    prof = app.switch_profile(str(body.get("profile_id", "")))
                    return self._send_json({"profile": prof, "hal": app.hal.snapshot()})

                return self._send_json({"error": f"Unknown POST endpoint: {path}"}, 404)
            except KeyError as exc:
                return self._send_json({"error": str(exc)}, 404)
            except (ValueError, ConfigError, json.JSONDecodeError) as exc:
                return self._send_json({"error": str(exc)}, 400)
            except Exception as exc:  # pragma: no cover
                return self._send_json({"error": f"Internal error: {type(exc).__name__}"}, 500)

        # --- PATCH ---
        def do_PATCH(self) -> None:
            if not self._validate_host_origin():
                return
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            try:
                body = self._read_json_body()
                if path.startswith("/api/alarms/"):
                    aid = path[len("/api/alarms/") :].strip("/")
                    alarm = app.clock.patch_alarm(aid, bool(body.get("enabled", True)))
                    app.bus.publish("alarm.updated", alarm, source="clock")
                    return self._send_json({"alarm": alarm, "alarms": app.clock.list_alarms()})
                return self._send_json({"error": f"Unknown PATCH endpoint: {path}"}, 404)
            except KeyError as exc:
                return self._send_json({"error": str(exc)}, 404)
            except (ValueError, json.JSONDecodeError) as exc:
                return self._send_json({"error": str(exc)}, 400)

        # --- DELETE ---
        def do_DELETE(self) -> None:
            if not self._validate_host_origin():
                return
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            try:
                if path.startswith("/api/timers/"):
                    tid = path[len("/api/timers/") :].strip("/")
                    if not app.clock.delete_timer(tid):
                        return self._send_json({"error": f"Timer not found: {tid}"}, 404)
                    app.bus.publish("timer.deleted", {"id": tid}, source="clock")
                    return self._send_json({"deleted": tid, "timers": app.clock.list_timers()})
                if path.startswith("/api/alarms/"):
                    aid = path[len("/api/alarms/") :].strip("/")
                    if not app.clock.delete_alarm(aid):
                        return self._send_json({"error": f"Alarm not found: {aid}"}, 404)
                    app.bus.publish("alarm.deleted", {"id": aid}, source="clock")
                    return self._send_json({"deleted": aid, "alarms": app.clock.list_alarms()})
                if path.startswith("/api/routines/"):
                    rid = path[len("/api/routines/") :].strip("/")
                    if not app.routines.delete(rid):
                        return self._send_json({"error": f"Routine not found: {rid}"}, 404)
                    app.bus.publish("routine.deleted", {"id": rid}, source="routines")
                    return self._send_json({"deleted": rid, "routines": app.routines.list()})
                return self._send_json({"error": f"Unknown DELETE endpoint: {path}"}, 404)
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, 400)

    return EchoOSRequestHandler


def create_server(config: AppConfig | None = None) -> tuple[ThreadingHTTPServer, EchoOSApp]:
    cfg = config or AppConfig()
    app = EchoOSApp(cfg)
    httpd = ThreadingHTTPServer((cfg.host, cfg.port), make_handler(app))
    httpd.daemon_threads = True
    return httpd, app
