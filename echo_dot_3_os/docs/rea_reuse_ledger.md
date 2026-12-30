# Livro-Razão de Reuso e Rastreabilidade (REA Reuse Ledger)

Este documento rastreia cada conceito, contrato, constante e proteção **reconstruídos ou adaptados** no **EchoOS Dot 3** a partir dos 5 repositórios em `../references/`, incluindo **defeitos de segurança/licença encontrados nos originais e as correções aplicadas**.

> **Importante:** nenhum código proprietário da Amazon nem arquivos decompilados (`echo-dot-rea/decomp/`) foram copiados para `echo_dot_3_os/`.

---

## 1. `Gamer92000/echo-dot-assist` (MIT)

| Arquivo/Símbolo de origem (`references/echo-dot-assist/`) | Conceito / Constante reutilizado(a) | Destino no `echo_dot_3_os` | Melhoria / Correção aplicada |
|---|---|---|---|
| `devices/MODELS.md` | Inventário `D9N29T` (`donut` ✅), `C78MP8` (`crumpet` ❌), `36EBT3` (`doebrite` ❌), `RS03QR` (`biscuit` ✅) | `profiles/*.json`, `docs/hardware_matrix.md` | Bloqueio explícito de capacidades de hardware em `crumpet_c78mp8.json` e `config.py`. |
| `devices/donut/device.conf` | `DAEMON_USER=puffin`, `DAEMON_GROUPS` com `aipc` primeiro (`drmrpc`, `keystore`, etc.), `PROBE_FILES`, `LED_FRAME`, `FIRMWARE_SHA256` | `profiles/donut_d9n29t.json`, `docs/architecture.md` | Documentado como `reference_only`; **nenhum** comando de root/unlock/flash portado. |
| `devices/donut/board.c` | `IS31FL3236` (`0-003f`), `TAS2770` (`2-0044`, `stock=16`, `+2 dB`), 2× `TLV320AIC3101` (`0-0018`, `0-001a`), `TSL2572` (`0-0039`), `event3`/`event1`/`gpio-privacy`, `mtktscpu`, `music_latency_ms=60`, `call_echo_cap_db=-30`, `bt_sco_cmd` `0xfc72` | `hal/board.h`, `hal/backend_donut.c`, `profiles/donut_d9n29t.json` | Interface C99 limpa e portável com `flash_allowed=0` e `unlock_allowed=0` fixos no contrato. |
| `src/hassmic/esphome_api.h:11-32` e `proto_esphome.c:761,3054` | ESPHome API `1.19` / `2026.11.2`, porta `TCP 26053`, web UI `:28931` | `backend/`, `docs/protocols_and_licenses.md` | Bind restrito a `127.0.0.1:28931` por padrão no modo desktop. |
| `src/hassmic/proto_wyoming.c:133` | Porta `TCP 16700` (Wyoming) | `backend/`, `docs/protocols_and_licenses.md` | Fronteira de rede para isolar `OHF-Voice/piper1-gpl` (GPL-3.0). |
| `src/hassmic/main.c:12,272` e `sendspin.c:10` | Porta `TCP 28928` (Sendspin `player@v1`, 48 kHz estéreo, FLAC/Opus/PCM) | `backend/`, `docs/protocols_and_licenses.md` | Simulação segura sem exigir `libopus.so` proprietário no desktop. |
| `src/hassmic/arb.c:95-103,148` | Arbitragem LAN `UDP 28930`, formato de envelope `HMA1`, criptografia via `Monocypher` | `backend/`, `docs/architecture.md`, `docs/future_roadmap.md` | Documentado como contrato simulado; `libsodium` listado como alternativa limpa em F5. |
| `src/hassmic/audio_mixer.c:29-40` e `audio_android.c:342` | Falha **`reason=EmptyQueueHungUp`** e recuperação via **`STALL_READS = 3`** leituras vazias consecutivas | `docs/architecture.md`, `backend/` (design de recuperação) | Transformado em constante/regra explícita e testável no simulador/roadmap F2. |
| `src/hassmic/ota.c:39,122,507` | Confirmação **`ota_healthy()`** e rollback A/B; assinatura com `Monocypher` (Ed25519) | `docs/architecture.md`, `docs/future_roadmap.md` | Separação clara: dev usa HMAC-SHA256 simulado; Ed25519 planejado para F4; zero escrita em partição. |
| `src/hassmic/plugin.c:85-96` | Piso de 512 MB RAM (~470 MB visível após reservas de boot) | `docs/architecture.md` (`echoos-d ≤ 40 MB`, wake `≤ 35 MB`) | Orçamento formalizado nos perfis JSON (`ram_budget_daemon_mb`, `ram_budget_wake_mb`). |
| `src/hassmic/plugin_store.c:5`, `plugin_store.h:74-76` | Ed25519 (RFC 8032) com prefixo de propósito e faixa de portas reservadas `28928-28999` | `docs/protocols_and_licenses.md`, `docs/future_roadmap.md` | Registrado como requisito criptográfico e de firewall para F3/F4. |
| `src/hassmic/ring.h`, `ringlive.c` | Anel de 12 LEDs RGB com gamma `2.2` | `frontend/ring_renderer.js`, `hal/board.h` | Compositor determinístico de 6 níveis de prioridade (privacidade sempre vence). |
| `src/hassmic/dropin.c`, `call.c`, `wifimotion.c` | Intercom Opus 16 kHz FEC e módulo kernel `hassmic_rcpi4m.ko` | `docs/future_roadmap.md` (F5) | **Não incluídos** no MVP; `GPL-2.0` do `.ko` explicitamente isolado e documentado. |
| `src/third_party/*` e `NOTICE` | Auditoria de dependências vendorizadas (`Mbed TLS`, `RNNoise`, `Monocypher`, `libfreeaptx` LGPL-2.1, `dr_flac`, `minimp3`) | `THIRD_PARTY_NOTICES.md`, `docs/protocols_and_licenses.md` | Nenhuma biblioteca C vendorizada copiada para `echo_dot_3_os/` no estágio Python stdlib. |

---

## 2. `kilworks/echo-dot-rea` (Sem arquivo `LICENSE` — apenas análise estática derivada)

| Arquivo/Achado (`references/echo-dot-rea/`) | Conceito reutilizado | Destino no `echo_dot_3_os` | Melhoria / Rigor epistêmico aplicado |
|---|---|---|---|
| `README.md` | Identificação `AEOBC`/`biscuit` (Dot 2, Fire OS `5.5.0.3`, MT8163) | `docs/hardware_matrix.md` | Marcado explicitamente como evidência de **Dot 2**, distinta de `RS03QR`/`NS65741` e **não** aplicável ao Dot 3 `crumpet`. |
| `docs/messaging-lipc.md:66-74` | Barramento controle (LIPC com ack) + filas de áudio `ShmQ` (`ShmQCreate`, `ShmQOpen`, `ShmQRead`, `ShmQHangUp`, `ShmQGetHangUpType`, `ShmQClose`, `ShmQDelete`) | `backend/event_bus.py`, `docs/architecture.md` | Implementação limpa em Python (`EventBus` + SSE); `ShmQ` nativo reservado para F2. |
| `docs/messaging-lipc.md:102-106` | **`obfuscateASRId`** — ofuscação do identificador ASR antes de gravar em log | `backend/`, `docs/architecture.md` | Adotado como política obrigatória de privacidade em logs e auditoria. |
| `docs/avs-protocol.md:125-135` | Supervisor **`GTFO`** (`AlexaGTFO`, `connectionLoopGTFO` / `connectBackoff`) | `backend/state_machine.py`, `docs/architecture.md` | Implementação limpa com backoff exponencial + jitter e encerramento gracioso. |
| `docs/attestation.md:40-52` | **Achado de segurança `ro.amzn_dha.hmac`:** `amzn_dha_hmac` grava o HMAC de atestação em **texto claro** em propriedade do sistema (`property_set("ro.amzn_dha.hmac", <hex>)`) | `docs/architecture.md`, `docs/future_roadmap.md` | **Correção preventiva:** EchoOS Dot 3 nunca publica segredos/HMACs em propriedades globais, URLs ou logs. |

---

## 3. `iulian880/hey-liana` (MIT)

| Arquivo/Conceito (`references/hey-liana/`) | Conceito reutilizado | Destino no `echo_dot_3_os` | Melhoria / Correção aplicada |
|---|---|---|---|
| `README.md`, `bridge/esphome_bridge.py` | Fluxo local de assistente, timers/rotinas persistentes, fallback de clima | `backend/routines.py`, `docs/architecture.md` | Persistência JSON local sem depender obrigatoriamente de nuvem/API paga. |
| `README.md:188` (`OHF-Voice/piper1-gpl`) | Referência ao TTS Piper (**GPL-3.0**) | `docs/protocols_and_licenses.md` | **Isolamento de licença:** Piper **não** é importado nem linkado; integração somente via rede (Wyoming `16700`). |
| `bridge/get_model.py:40` (`eduardem/piper-liana-romanian`) | Alerta sobre licença **CC BY-NC 4.0** de vozes | `docs/protocols_and_licenses.md`, `THIRD_PARTY_NOTICES.md` | Vozes externas marcadas para auditoria individual antes de qualquer uso. |
| Conceito de validação fora do LLM | Guarda programática determinística | `ActionGuard` + `Circuit Breaker` em `backend/` | Limites físicos rígidos (volume `0..30`, TAS2770 `+2 dB`, bloqueio de `flash`/`unlock`/`crumpet`). |

---

## 4. `webneco/echo-dot-2-ai-assistant` (MIT)

| Arquivo/Conceito (`references/echo-dot-2-ai-assistant/`) | Conceito reutilizado | Destino no `echo_dot_3_os` | Melhoria / Correção aplicada |
|---|---|---|---|
| `doctor.ps1`, `lib/Doctor.ps1` | Diagnóstico estritamente **somente leitura** (`echoos-doctor`) | `backend/` (doctor), `README.md` | Portado para Python stdlib multiplataforma (Windows + Linux), sem alterar sistema/rede. |
| `tests/MockHomeAssistant.ps1` | Ideia de mock local para testar integração sem depender de HA físico | `tests/`, `README.md` | Suíte de testes automatizados isolados no localhost. |
| `README.md` / `lib/Assist.ps1` | Roteamento local-first para assistente de voz/IA | `docs/architecture.md` | Desacoplamento de provedores externos com fallback seguro via `Circuit Breaker`. |

---

## 5. `amazon-archives/amazon-cloudfront-dynamic-ota` (MIT-0)

| Arquivo/Linhas (`references/amazon-cloudfront-dynamic-ota/`) | Conceito reutilizado | Destino no `echo_dot_3_os` | Melhoria / Correção de segurança aplicada |
|---|---|---|---|
| `runtime/app.py:55-206` | Contrato `GET /package` (`cpuArch`, `payloadType=metadataOnly|fullpayload`, `If-None-Match` MD5 ETag → `304 Not Modified`, `.tar.gz` dinâmico) | `backend/` (`GET /ota/package`), `docs/protocols_and_licenses.md` | Sem dependências AWS (`boto3`/`flask`/S3/DynamoDB); implementado em Python stdlib puro e estritamente em modo simulação. |
| `runtime/app.py:113-126` | *(Vulnerabilidade encontrada no original)* | **ELIMINADA** | O código original fazia **concatenação direta de strings PartiQL** via `.format(...)` com `cpu_arch`, `os_env`, `k` e `v` vindos da query string (**PartiQL injection**). No EchoOS Dot 3 foi substituído por **lookup em dicionário com whitelist estrita** de parâmetros. |
| `runtime/app.py:271` | *(Insegurança encontrada no original)* | **CORRIGIDA** | `flapp.run(host='0.0.0.0')` expunha o serviço em todas as interfaces. EchoOS Dot 3 faz bind padrão em **`127.0.0.1:28931`**. |
| `LICENSE` | Verificação formal de licença | `THIRD_PARTY_NOTICES.md`, `docs/protocols_and_licenses.md` | Confirmado como **MIT-0** (sem exigência de atribuição — **não** Apache-2.0). |
