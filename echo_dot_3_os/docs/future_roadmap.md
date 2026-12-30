# Roadmap Futuro (F1–F6)

Este roadmap organiza a evolução do **EchoOS Dot 3** a partir do simulador desktop atual (**F0 — concluída em software**) até funcionalidades nativas em hardware real **`D9N29T`/`donut`**, mantendo o bloqueio explícito de **`C78MP8`/`crumpet`** e **`36EBT3`/`doebrite`**.

```mermaid
flowchart LR
    F0["F0 (Atual)<br/>Simulador Desktop<br/>REST/SSE/OTA/HAL sim"] --> F1["F1<br/>Bring-up donut<br/>(D9N29T físico)"]
    F1 --> F2["F2<br/>Áudio & Wake real<br/>(STALL_READS=3)"]
    F2 --> F3["F3<br/>Protocolos em socket real<br/>(26053 / 16700 / 28928 / UDP 28930)"]
    F3 --> F4["F4<br/>Ed25519 + seccomp<br/>& Hardening OTA"]
    F4 --> F5["F5<br/>Intercom, BT HFP/SCO<br/>& Wi-Fi Motion"]
    F6["F6 (Bloqueada)<br/>C78MP8 / crumpet<br/>& 36EBT3 / doebrite"]
```

---

## F1 — Bring-up em `D9N29T` / `donut` físico

**Objetivo:** validar o contrato `hal/board.h` e `hal/backend_donut.c` em uma unidade física `D9N29T` com Fire OS `6574.1` (`NS65741`) previamente preparada pelo proprietário (este projeto **não** automatiza unlock nem flash).

- [ ] Conferir revisão da placa (**EVT..HVT** com `TI TAS2770` em `2-0044` vs **Proto** com `TLV320AIC32x4`).
- [ ] Validar identidade e checksums locais (`PROBE_FILES` de `devices/donut/device.conf`, sem redistribuir blobs).
- [ ] Validar execução do daemon sob usuário não-root `puffin` com **`aipc` como primeiro grupo efetivo** (mais `audio`, `input`, `net_bt_stack`, `drmrpc`, `keystore`, etc.).
- [ ] Validar escrita real em `/sys/bus/i2c/devices/0-003f/frame` (`IS31FL3236`, 12 LEDs, gamma `2.2`).
- [ ] Validar leitura de botões (`/dev/input/event3`), latch `gpio-privacy` (`/sys/devices/platform/gpio-privacy/state` + `/dev/input/event1`), `TSL2572` (`0-0039`) e `mtktscpu`.
- [ ] Medir consumo real de RAM vs orçamento (`echoos-d ≤ 40 MB`, wake `≤ 35 MB`).

**Critério de saída:** telemetria, anel, botões, modo noturno e latch de privacidade validados fisicamente em `D9N29T` com zero OOM e zero acesso root em `echoos-d`.

---

## F2 — Áudio e Wake Word reais

**Objetivo:** substituir buffers simulados por captura/saída real 16 kHz / 48 kHz com recuperação automática.

- [ ] Integrar captura `micAsr` (16 kHz pós-AEC) e saída de áudio (`TAS2770`, `DAC Playback Volume`, teto **`+2 dB`** acima de `stock = 16`).
- [ ] Implementar watchdog **`STALL_READS = 3`** para recuperação automática contra `reason=EmptyQueueHungUp` (padrão observado em `echo-dot-assist/src/hassmic/audio_mixer.c:29-40`).
- [ ] Integrar IPC de áudio em memória compartilhada (semântica `ShmQ` / ring buffer lock-free ou `memfd`).
- [ ] Validar exclusividade mútua de wake engine (`none` | `microwakeword` | `pryon` local do dispositivo | `openwakeword` remoto).
- [ ] Garantir bloqueio imediato da captura quando `gpio-privacy` estiver acionado.
- [ ] Garantir que `OHF-Voice/piper1-gpl` (GPL-3.0) permaneça **fora do Echo**, acessado apenas via rede (Wyoming).

**Critério de saída:** pipeline contínuo de voz por 24 h sem vazamento de memória e com recuperação comprovada após falha forçada de stream.

---

## F3 — Protocolos de rede em sockets reais

**Objetivo:** promover os adaptadores lógicos/simulados para transportes reais em LAN.

- [ ] **ESPHome Native API (`TCP 26053`)** versão `1.19` / `2026.11.2` com handshake/criptografia Noise (Home Assistant descobrindo o dispositivo nativamente e `SendspinPairingTokenRequest`).
- [ ] **Wyoming (`TCP 16700`)** para STT (Whisper), TTS (Piper externo) e openWakeWord opcionais.
- [ ] **Sendspin (`TCP 28928`)** `player@v1` 48 kHz estéreo (FLAC / Opus / PCM) com compensação de latência calibrada (`60 ms` no `donut` segundo `board.c:51`) e sincronização de relógio (filtro de Kalman).
- [ ] **Arbitragem LAN (`UDP 28930`)** com envelopes autenticados `HMA1` para eleição de qual unidade responde ao wake word.
- [ ] Validar supervisor `GTFO` (backoff exponencial + jitter) sob quedas de Wi-Fi e reinício do Home Assistant.

**Critério de saída:** adoção real no Home Assistant + Music Assistant multiroom com desvio de sincronização auditado.

---

## F4 — Segurança avançada: `Ed25519` + `seccomp` + endurecimento OTA

**Objetivo:** eliminar chaves simétricas de desenvolvimento e reduzir superfície de ataque do processo `echoos-d`.

- [ ] Migrar assinatura de pacotes OTA e mensagens de controle de **HMAC-SHA256** (dev) para **Ed25519 (RFC 8032)** — usando biblioteca auditada com licença permissiva (ex.: `Monocypher`, BSD-2-Clause/CC0-1.0, padrão de `echo-dot-assist/src/hassmic/ota.c:122` e `plugin_store.c:5`).
- [ ] Implementar separação de domínio criptográfico (cada tipo de assinatura/mensagem usa prefixo de propósito distinto).
- [ ] Fechar ciclo real de **`ota_healthy()`** com rollback automático A/B em `echoos-root` após timeout ou crash loop.
- [ ] Aplicar filtro **`seccomp-bpf`** e capacidades Linux mínimas (`NoNewPrivileges`, `PrivateTmp` onde compatível com Android/init) em `echoos-d`.
- [ ] Revisar cabeçalhos HTTP, CSRF/Host header, rate limit e ofuscação de logs (`obfuscateASRId`).
- [ ] Manter garantia negativa de **não** expor hashes/tokens em propriedades globais (lição `ro.amzn_dha.hmac` de `echo-dot-rea`).

**Critério de saída:** testes negativos de assinatura inválida, downgrade, traversal e syscall bloqueada passando integralmente.

---

## F5 — Recursos avançados: Intercom (`dropin.c`), Bluetooth HFP/SCO e Wi-Fi Motion

**Objetivo:** incorporar recursos secundários somente após estabilidade completa de F1–F4.

- [ ] **Intercom / Drop In (`dropin.c` / `call.c`):** áudio Opus 16 kHz mono, quadros de 20 ms com FEC in-band ponto a ponto sobre UDP autenticado (`HMA1`).
  - *Nota de licença/dependência:* no `echo-dot-assist`, o código usa `libopus` (do firmware stock) e `Monocypher` (`arb.c:148`, `dropin.c:19`). Em ambiente Linux/PC limpo, **`libsodium`** (ISC) + **`libopus`** (BSD-3-Clause) do sistema são alternativas permissivas recomendadas para evitar dependência de blobs proprietários.
- [ ] **Bluetooth A2DP + HFP/SCO (`MT7668` em `/dev/stpbt`):**
  - Substituir posse de `btmanagerd` de forma segura.
  - Enviar comando vendor **`0xfc72`** (`72 fc 04 03 10 00 4a`, conforme `devices/donut/board.c:42-46`) para configurar áudio PCM/I2S slave no `MT7668` (sem ele o áudio de chamada não chega ao SoC) e validar `mSBC` 16 kHz.
  - Manter teto de cancelamento de eco em chamada (`call_echo_cap_db = -30 dB`).
- [ ] **Wi-Fi Motion (`wifimotion.c` + módulo kernel `.ko`):**
  - Avaliação isolada do módulo `hassmic_rcpi4m.ko` (`GPL-2.0` — copyleft restrito ao espaço de kernel, conforme `echo-dot-assist/NOTICE`).
  - Carregamento **opcional** e desligado por padrão; exige fontes exatas do kernel do dispositivo.

**Critério de saída:** testes independentes de chamada intercom, áudio HFP/SCO e impacto térmico/CPU do módulo Wi-Fi Motion.

---

## F6 — Bloqueio de `C78MP8` (`crumpet`) e `36EBT3` (`doebrite`)

**Status atual: BLOQUEADA / NÃO INICIADA.**

Motivos objetivos verificados em `references/echo-dot-assist/devices/MODELS.md` e `devices/biscuit/README.md`:
1. **`C78MP8` (`crumpet`)** e **`36EBT3` (`doebrite`)** constam como **❌ não suportados — sem exploit público conhecido**.
2. Não existe diretório `devices/crumpet/` nem `devices/doebrite/` no repositório de referência.
3. Há evidência cruzada de layout/boot chain diferente (`brhgptpl`/NAND, compartilhado por `pascal` e `croissant`), invalidando qualquer tentativa de reaproveitar configurações de `D9N29T` (`donut`).

Esta fase só será reaberta se surgirem: (a) acesso legítimo/público documentado, (b) identificação e dump verificados do hardware específico e (c) validação física dedicada sem suposições herdadas de `donut`.
