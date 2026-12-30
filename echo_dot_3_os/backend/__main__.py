"""CLI entrypoint for EchoOS Dot 3 backend.

Subcommands:
  python -m backend serve [--host 127.0.0.1] [--port 28931] [--profile sim_desktop]
  python -m backend doctor [--format text|json]
  python -m backend ota-check [--profile sim_desktop]
  python -m backend rea-matrix
  python -m backend smoke
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import AppConfig, DEFAULT_HOST, DEFAULT_PORT, DEFAULT_PROFILE_ID
from .doctor import format_doctor_table, run_doctor
from .ota_server import OTAServer
from .protocols import arbitrate_lan_peers, SendspinKalmanFilter
from .rea_inspector import audit_amazon_domains, get_rea_matrix, probe_files_readonly
from .server import create_server, EchoOSApp


def _cmd_serve(args: argparse.Namespace) -> int:
    cfg = AppConfig(host=args.host, port=args.port, profile_id=args.profile)
    httpd, app = create_server(cfg)
    print(f"EchoOS Dot 3 backend listening on http://{cfg.host}:{cfg.port} (profile={cfg.profile_id})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down EchoOS Dot 3 backend...")
    finally:
        app.stop()
        httpd.server_close()
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    cfg = AppConfig(profile_id=args.profile)
    report = run_doctor(cfg)
    if args.format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_doctor_table(report))
    return 0 if report["summary"]["healthy"] else 1


def _cmd_ota_check(args: argparse.Namespace) -> int:
    cfg = AppConfig(profile_id=args.profile)
    ota = OTAServer(cfg.ota_hmac_secret)
    result = ota.check(args.profile)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_rea_matrix(_args: argparse.Namespace) -> int:
    print(json.dumps(get_rea_matrix(), indent=2, ensure_ascii=False))
    return 0


def _cmd_smoke(_args: argparse.Namespace) -> int:
    """Quick in-process smoke test covering all core subsystems."""
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        cfg = AppConfig(profile_id="sim_desktop", data_dir=Path(tmp))
        app = EchoOSApp(cfg)
        try:
            # HAL LED compositor + sensors hysteresis
            app.hal.set_sensors(lux=10.0)
            assert app.hal.night_mode is True, "Expected night_mode=True at 10 lux"
            app.hal.set_sensors(lux=25.0)
            assert app.hal.night_mode is True, "Expected hysteresis hold at 25 lux"
            app.hal.set_sensors(lux=35.0)
            assert app.hal.night_mode is False, "Expected night_mode=False at 35 lux"
            app.hal.set_audio(speaker_gain_db=99)
            assert app.hal.speaker_gain_extra_db <= 2, "TAS2770 cap violated"

            # Mute priority override
            app.hal.set_muted(True)
            assert app.hal.snapshot()["ring"]["pattern"] == "mute"
            app.hal.set_muted(False)

            # Voice Layer 0 + ActionGuard
            r0 = app.voice.route("que horas são")
            assert r0["intent"] == "clock.time"
            rg = app.voice.route("executar ota")
            assert rg["requires_confirmation"] is True
            rc = app.voice.confirm(rg["confirmation"]["confirm_id"], approved=False)
            assert rc["approved"] is False

            # OTA ETag -> 304, fullpayload tar.gz, crumpet blocked, tamper rollback
            p1 = app.ota.build_package_response({"profile": "sim_desktop", "payloadType": "metadataOnly"})
            assert p1["status_code"] == 200
            etag = p1["headers"]["ETag"]
            p2 = app.ota.build_package_response(
                {"profile": "sim_desktop", "payloadType": "metadataOnly"},
                {"If-None-Match": etag},
            )
            assert p2["status_code"] == 304
            p_tar = app.ota.build_package_response({"profile": "sim_desktop", "payloadType": "fullpayload"})
            assert p_tar["status_code"] == 200 and p_tar["body"][:2] == b"\x1f\x8b"
            p_cr = app.ota.build_package_response({"profile": "crumpet_c78mp8"})
            assert p_cr["status_code"] == 404
            st_bad = app.ota.simulate("stage", active_profile="sim_desktop", tamper_sig=True)
            assert st_bad["state"] == "ROLLBACK"

            # Protocols: Kalman & LAN arbitration BLAKE2b tie-breaker
            kf = SendspinKalmanFilter()
            kf.tf_update(2.0, 4.0, 1_000_000)
            s2 = kf.tf_update(2.1, 4.0, 1_500_000)
            assert s2["synced"] is True
            arb = arbitrate_lan_peers(
                [{"node_id": "dot-a", "score": 12.0}, {"node_id": "dot-b", "score": 12.0}]
            )
            assert arb["winner"] is not None

            # REA traversal guard + domain audit
            probe_bad = probe_files_readonly(Path(tmp), "../../etc/passwd")
            assert probe_bad.get("blocked") is True
            dom = audit_amazon_domains()
            assert dom["privacy_compliant"] is True

            # Doctor
            doc = run_doctor(cfg)
            assert doc["summary"]["healthy"] is True

            print(json.dumps({"smoke": "PASS", "checks": 8, "profile": "sim_desktop"}, indent=2))
            return 0
        finally:
            app.stop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="echoos-backend", description="EchoOS Dot 3 Backend CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Run REST/SSE server")
    p_serve.add_argument("--host", default=DEFAULT_HOST)
    p_serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_serve.add_argument("--profile", default=DEFAULT_PROFILE_ID)
    p_serve.set_defaults(func=_cmd_serve)

    p_doc = sub.add_parser("doctor", help="Run read-only diagnostics")
    p_doc.add_argument("--format", choices=("text", "json"), default="text")
    p_doc.add_argument("--profile", default=DEFAULT_PROFILE_ID)
    p_doc.set_defaults(func=_cmd_doctor)

    p_ota = sub.add_parser("ota-check", help="Check local dynamic OTA catalog")
    p_ota.add_argument("--profile", default=DEFAULT_PROFILE_ID)
    p_ota.set_defaults(func=_cmd_ota_check)

    p_rea = sub.add_parser("rea-matrix", help="Print Dot 2 vs Dot 3 REA matrix")
    p_rea.set_defaults(func=_cmd_rea_matrix)

    p_smoke = sub.add_parser("smoke", help="Run in-process smoke verification")
    p_smoke.set_defaults(func=_cmd_smoke)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
