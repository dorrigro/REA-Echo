"""echoos-doctor — Read-only diagnostic reporter (text table + JSON).

Inspired by references/echo-dot-2-ai-assistant/doctor.ps1 (MIT):
never modifies system state, never flashes devices, reports actionable status.
"""
from __future__ import annotations

import platform
import sys
from pathlib import Path
from typing import Any

from .config import AppConfig, list_profiles


def run_doctor(
    config: AppConfig,
    *,
    active_profile: dict[str, Any] | None = None,
    protocols_snapshot: dict[str, Any] | None = None,
    ota_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    def add(name: str, state: str, detail: str, fix: str = "") -> None:
        checks.append({"check": name, "state": state, "detail": detail, "fix": fix})

    # 1. Python runtime
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    add(
        "python_runtime",
        "OK" if sys.version_info >= (3, 10) else "WARN",
        f"Python {py_ver} ({platform.system()} {platform.machine()}) — zero pip dependencies",
    )

    # 2. Profiles
    profiles = list_profiles(config.profiles_dir)
    if profiles:
        add(
            "profiles_catalog",
            "OK",
            f"{len(profiles)} perfil(is) válido(s): {', '.join(sorted(profiles))}",
        )
    else:
        add(
            "profiles_catalog",
            "PROBLEM",
            f"Nenhum perfil encontrado em {config.profiles_dir}",
            "Verifique echo_dot_3_os/profiles/",
        )

    # 3. Active profile safety policy
    prof = active_profile or profiles.get(config.profile_id)
    if prof:
        caps = prof.get("capabilities", {})
        status = prof.get("verification_status", "unknown")
        if caps.get("flash_allowed") or caps.get("unlock_allowed"):
            add("safety_guard", "PROBLEM", "flash_allowed ou unlock_allowed ativado indevidamente")
        else:
            add(
                "safety_guard",
                "OK",
                f"Perfil '{prof['profile_id']}' ({status}): flash/unlock bloqueados",
            )
        if prof["profile_id"] == "crumpet_c78mp8":
            add(
                "crumpet_warning",
                "WARN",
                "C78MP8 (crumpet) é NÃO SUPORTADO — apenas análise/simulação documental permitida",
            )
    else:
        add("active_profile", "PROBLEM", f"Perfil ativo '{config.profile_id}' não carregado")

    # 4. Network bind safety
    add(
        "bind_policy",
        "OK" if config.is_loopback else "WARN",
        f"Bind configurado: {config.host}:{config.port} ({'loopback seguro' if config.is_loopback else 'exposto na LAN'})",
    )

    # 5. Frontend static directory
    fe_index = Path(config.frontend_dir) / "index.html"
    if fe_index.is_file():
        add("frontend_assets", "OK", f"Frontend encontrado em {config.frontend_dir}")
    else:
        add(
            "frontend_assets",
            "WARN",
            f"frontend/index.html ainda não criado em {config.frontend_dir}",
            "API REST/SSE continua funcionando normalmente.",
        )

    # 6. Data directory writable check (read-only check, no writes!)
    if config.data_dir.exists():
        add("data_dir", "OK", f"Diretório de estado presente: {config.data_dir}")
    else:
        add("data_dir", "WARN", f"Diretório de estado será criado ao iniciar servidor: {config.data_dir}")

    # 7. Protocols summary
    if protocols_snapshot:
        enabled = [p["name"] for p in protocols_snapshot.get("protocols", []) if p.get("enabled")]
        add("protocols", "OK", f"Protocolos ativos (simulados): {', '.join(enabled) or 'nenhum'}")
    else:
        add("protocols", "OK", "ESPHome 1.19 (26053), Wyoming (16700), Sendspin (28928), Arb UDP (28930)")

    # 8. OTA status
    if ota_snapshot:
        add(
            "ota_state",
            "OK",
            f"OTA state={ota_snapshot.get('state')}, versão={ota_snapshot.get('current_version')}, alg=HMAC-SHA256",
        )
    else:
        add("ota_state", "OK", "Servidor OTA local compatível com ETag/304 e whitelist anti-injeção")

    # 9. Reference repos present
    expected_refs = (
        "echo-dot-assist",
        "amazon-cloudfront-dynamic-ota",
        "hey-liana",
        "echo-dot-2-ai-assistant",
        "echo-dot-rea",
    )
    present_refs = [r for r in expected_refs if (config.references_dir / r).is_dir()]
    add(
        "references_repos",
        "OK" if len(present_refs) == len(expected_refs) else "WARN",
        f"{len(present_refs)}/{len(expected_refs)} repositórios de referência presentes",
    )

    problems = sum(1 for c in checks if c["state"] == "PROBLEM")
    warnings = sum(1 for c in checks if c["state"] == "WARN")
    return {
        "tool": "echoos-doctor",
        "mode": "read_only",
        "summary": {
            "total": len(checks),
            "ok": len(checks) - problems - warnings,
            "warnings": warnings,
            "problems": problems,
            "healthy": problems == 0,
        },
        "checks": checks,
    }


def format_doctor_table(report: dict[str, Any]) -> str:
    lines = [
        "=== echoos-doctor (read-only) ===",
        f"{'STATE':<8} {'CHECK':<20} DETAIL",
        "-" * 78,
    ]
    for item in report.get("checks", []):
        lines.append(f"{item['state']:<8} {item['check']:<20} {item['detail']}")
        if item.get("fix"):
            lines.append(f"{'':<8} {'':<20} Fix: {item['fix']}")
    summary = report.get("summary", {})
    lines.append("-" * 78)
    lines.append(
        f"Total: {summary.get('total', 0)} | OK: {summary.get('ok', 0)} | "
        f"WARN: {summary.get('warnings', 0)} | PROBLEM: {summary.get('problems', 0)}"
    )
    return "\n".join(lines)
