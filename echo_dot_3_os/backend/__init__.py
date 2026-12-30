"""EchoOS Dot 3 Backend — Python 3 stdlib only (zero pip install).

Modular local control plane and desktop simulator for Echo Dot 3 replacement
software research and development.

Attributions / inspirations (see project documentation for full notices):
- echo-dot-assist (MIT): hassmic architecture, ESPHome API 1.19 / 2026.11.2,
  Wyoming 16700, Sendspin 28928 Kalman sync, LAN arbitration UDP 28930,
  12-LED ring compositor, buttons/privacy latch, donut vs crumpet inventory.
- amazon-cloudfront-dynamic-ota (MIT-0): dynamic OTA manifest query contract,
  MD5 ETag / 304 Not Modified, metadataOnly vs fullpayload tar.gz.
  (Security fix: replaces string-interpolated PartiQL with whitelisted dict.)
- hey-liana (MIT): persistent JSON timers, alarms, weather Open-Meteo fallback,
  programmatic ActionGuard outside LLM.
- echo-dot-2-ai-assistant (MIT): local-first AI routing, read-only doctor.
- echo-dot-rea: Doppler/alexad structural analysis (Dot 2 biscuit evidence
  explicitly distinguished from Dot 3 donut/crumpet), obfuscateASRId, GTFO
  reconnect backoff+jitter state machine.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
