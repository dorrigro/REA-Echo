"""REA Structural Catalog, Read-Only PROBE_FILES Verifier, and Domain Auditor.

Clearly separates static evidence from Echo Dot 2 (biscuit / RS03QR / AEOBC)
vs Echo Dot 3 (donut / D9N29T) vs unsupported Dot 3 refresh (crumpet / C78MP8)
and Dot 3 with clock (doebrite / 36EBT3).

Sources:
- references/echo-dot-assist/devices/MODELS.md & devices/donut/device.conf (MIT)
- references/echo-dot-rea/docs/findings.md, avs-protocol.md, messaging-lipc.md, attestation.md
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .config import ConfigError, safe_resolve_under

DEVICE_MATRIX: list[dict[str, Any]] = [
    {
        "model": "RS03QR / AEOBC",
        "codename": "biscuit",
        "generation": "Echo Dot 2ª gen (2016)",
        "soc": "MediaTek MT8163",
        "os_reference": "Fire OS 5.5.0.3 (564196920)",
        "evidence_source": "echo-dot-rea (decompilado) + echo-dot-assist",
        "support_status": "supported_in_upstream",
        "unlock_documented": True,
        "led_ring_driver": "IS31FL3236 (via ledcontroller)",
        "audio_stack": "alexad / libalexaservice / LIPC / ShmQ",
        "notes": "Único modelo coberto pelos achados decompilados de echo-dot-rea (alexad, SPDY, GTFO, DHA). Não assumir equivalência direta com Dot 3.",
    },
    {
        "model": "D9N29T",
        "codename": "donut",
        "generation": "Echo Dot 3ª gen (2018)",
        "soc": "MediaTek MT8516 (Cortex-A35 quad-core)",
        "os_reference": "Fire OS 6574.1 (NS65741)",
        "evidence_source": "echo-dot-assist (devices/donut/)",
        "support_status": "reference_only_in_echoos",
        "unlock_documented": True,
        "led_ring_driver": "ISSI IS31FL3236 (/sys/bus/i2c/devices/0-003f/frame)",
        "audio_stack": "TI TAS2770 (2-0044, +2 dB cap) + 2x TLV320AIC3101",
        "notes": "Suportado no projeto upstream echo-dot-assist. Neste repositório, apenas perfil JSON e adaptador C99 de referência — sem flash/execução física.",
    },
    {
        "model": "C78MP8",
        "codename": "crumpet",
        "generation": "Echo Dot 3ª gen refresh (2019–2020)",
        "soc": "MediaTek MT8516 (revisão/placa distinta, não validado)",
        "os_reference": "NÃO VALIDADO",
        "evidence_source": "echo-dot-assist (devices/MODELS.md)",
        "support_status": "unsupported_blocked",
        "unlock_documented": False,
        "led_ring_driver": "UNVERIFIED",
        "audio_stack": "UNVERIFIED",
        "notes": "BLOQUEADO explicitamente: sem exploit público conhecido e sem pasta devices/crumpet. NUNCA reutilizar arquivos/OTA de donut.",
    },
    {
        "model": "36EBT3",
        "codename": "doebrite",
        "generation": "Echo Dot 3ª gen with clock (2019)",
        "soc": "MT8516 (presumido hardware crumpet)",
        "os_reference": "NÃO VALIDADO",
        "evidence_source": "echo-dot-assist (devices/MODELS.md)",
        "support_status": "unsupported_blocked",
        "unlock_documented": False,
        "led_ring_driver": "UNVERIFIED (+ LED clock display)",
        "audio_stack": "UNVERIFIED",
        "notes": "Sem suporte público conhecido; compartilha família/boot chain suspeita de crumpet.",
    },
]

# Stock Donut PROBE_FILES referenced by echo-dot-assist/devices/donut/device.conf
DONUT_PROBE_FILES: tuple[str, ...] = (
    "lib/libmixerAPI.so",
    "lib/libpryon.so",
    "lib/libasp.so",
    "bin/mixer",
    "bin/PuffinApp",
)

AMAZON_EGRESS_DOMAINS: tuple[str, ...] = (
    "avs-alexa-14-na.amazon.com",
    "alexa.amazon.com",
    "api.amazonalexa.com",
    "device-metrics-us.amazon.com",
    "device-messaging-na.amazon.com",
    "todo-ta-g7g.amazon.com",
    "unagi-na.amazon.com",
    "softwareupdates.amazon.com",
    "d3p8zr0ffa9t17.cloudfront.net",
)


def get_rea_matrix() -> dict[str, Any]:
    return {
        "matrix": DEVICE_MATRIX,
        "donut_probe_files": list(DONUT_PROBE_FILES),
        "evidence_note": (
            "Evidência decompilada de alexad/LIPC/SPDY/GTFO/DHA em echo-dot-rea pertence "
            "ao Echo Dot 2 (biscuit / RS03QR), NÃO ao Dot 3 (donut / crumpet)."
        ),
        "amazon_domains_catalog": list(AMAZON_EGRESS_DOMAINS),
    }


def probe_files_readonly(base_dir: Path, requested_path: str | None = None) -> dict[str, Any]:
    """Read-only SHA-256 probe for PROBE_FILES inside a safe sandbox root."""
    if not base_dir.exists():
        return {
            "base_dir": str(base_dir.name),
            "exists": False,
            "mode": "read_only_dry_run",
            "results": [
                {"file": rel, "present": False, "sha256": None}
                for rel in DONUT_PROBE_FILES
            ],
            "note": "Diretório de firmware não presente (modo simulador seguro).",
        }

    targets = [requested_path] if requested_path else list(DONUT_PROBE_FILES)
    results: list[dict[str, Any]] = []
    for rel in targets:
        try:
            resolved = safe_resolve_under(base_dir, rel)
        except ConfigError as exc:
            return {
                "error": str(exc),
                "blocked": True,
                "mode": "read_only_guarded",
                "results": [],
            }
        if resolved.is_file():
            digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
            results.append(
                {
                    "file": rel,
                    "present": True,
                    "size_bytes": resolved.stat().st_size,
                    "sha256": digest,
                }
            )
        else:
            results.append({"file": rel, "present": False, "sha256": None})

    return {
        "base_dir": str(base_dir.name),
        "exists": True,
        "mode": "read_only_guarded",
        "results": results,
    }


def audit_amazon_domains(
    domains: list[str] | None = None,
    blocked_domains: list[str] | None = None,
) -> dict[str, Any]:
    """Audit whether known Amazon telemetry/AVS/OTA egress domains are blocked."""
    target_list = [str(d).strip().lower() for d in (domains or list(AMAZON_EGRESS_DOMAINS)) if str(d).strip()]
    # Default simulator assumes full local-only isolation unless caller passes explicit list.
    if blocked_domains is None:
        blocked_set = set(AMAZON_EGRESS_DOMAINS)
    else:
        blocked_set = {str(d).strip().lower() for d in blocked_domains if str(d).strip()}

    entries: list[dict[str, Any]] = []
    blocked_count = 0
    for dom in target_list:
        is_blocked = dom in blocked_set or any(
            dom == b or dom.endswith("." + b.lstrip("*.")) for b in blocked_set
        )
        if is_blocked:
            blocked_count += 1
        entries.append({"domain": dom, "blocked": is_blocked, "category": _classify_domain(dom)})

    total = len(entries)
    return {
        "total": total,
        "blocked_count": blocked_count,
        "exposed_count": total - blocked_count,
        "privacy_compliant": (total > 0 and blocked_count == total),
        "entries": entries,
    }


def _classify_domain(domain: str) -> str:
    if "softwareupdates" in domain or "cloudfront" in domain:
        return "ota_update"
    if "metrics" in domain or "unagi" in domain:
        return "telemetry"
    if "avs" in domain or "alexa" in domain:
        return "avs_voice"
    return "amazon_cloud"
