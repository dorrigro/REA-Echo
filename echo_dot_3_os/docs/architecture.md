# Arquitetura do EchoOS Dot 3

Este documento define a arquitetura alvo do **EchoOS Dot 3** (separando claramente o que já está **emulado no desktop** do que é **desenho de referência para MT8516 / `donut`** e **ainda não validado em hardware** neste repositório).

---

## 1. Visão geral e camadas

```mermaid
flowchart TD
    UI["Frontend Web Local (127.0.0.1:28931)<br/>Anel 12 LEDs, Botões, Painel, SSE"]
    API["echoos-d (Daemon / Backend Python stdlib)<br/>Usuário alvo em hardware: puffin"]
    PROT["Adaptadores de Protocolo<br/>ESPHome 26053 · Wyoming 16700 · Sendspin 28928 · Arb UDP 28930"]
    CORE["Núcleo de Controle<br/>Máquina de estados · Wake exclusividade · Compositor LED<br/>ActionGuard · Circuit Breaker · Rotinas/Timers"]
    IPC["IPC Local (estilo AlexaMessaging / ShmQ)<br/>Controle assíncrono + filas de áudio"]
    ROOT["echoos-root (Privileged Helper — alvo hardware)<br/>Escrita controlada /sys, firewall, ota_healthy() rollback"]
    HAL["HAL C99 Portável (hal/board.h)<br/>backend_sim.c (desktop) | backend_donut.c (referência)"]

    UI <-->|REST + SSE| API
    PROT <--> CORE
    API <--> CORE
    CORE <--> IPC
    IPC <--> HAL
    CORE -.->|Canal mínimo e auditado| ROOT
    ROOT -.->|I2C/sysfs/rollback| HAL
```

---

## 2. Separação de privilégios (`echoos-root` vs `echoos-d`)

**Origem (observado em `references/echo-dot-assist/devices/donut/device.conf`):** no Fire OS `NS65741` do `donut` (`D9N29T`), o daemon de áudio `mixer` / AIPC **recusa conexões de `uid 0`**. Por isso, o processo principal deve rodar sem privilégio de root.

| Componente | Privilégio / Usuário (alvo `donut`) | Responsabilidades | O que NÃO pode fazer |
|---|---|---|---|
| `echoos-d` | Usuário `puffin` (`DAEMON_GROUPS`: `aipc,audio,system,inet,shell,dbus,ace_group,ace_kvstore,input,net_bt_stack,drmrpc,keystore`) | Pipeline de voz, wake word, protocolos LAN, compositor de LEDs, painel web, persistência de estado, lógica de timers/rotinas | Alterar partições, modificar SELinux, desativar firewall ou escrever arbitrariamente em `/sys` |
| `echoos-root` | Processo mínimo privilegiado (apenas em implantação futura F1+) | Permissões mínimas em `/sys/bus/i2c/devices/0-003f/frame`, regras de egress local, ciclo de vida de serviços stock, confirmação `ota_healthy()` e rollback A/B | Processar tráfego de rede externo, parsear comandos de voz/LLM ou executar plugins arbitrários |

**Detalhe crítico observado em `device.conf`:** o grupo `aipc` **precisa ser o primeiro da lista** porque o `mixer` do `donut` só aceita gravação quando o grupo efetivo é `aipc`. Os grupos `drmrpc` e `keystore` dão acesso a `/dev/trustzone` (`0660 system:drmrpc`) e `/persist/dha_certificate.pem` (`0660 keystore:keystore`).

*(No simulador desktop deste repositório, não há split real de UID Unix nem serviço root — ambos os papéis são representados logicamente em um único processo loopback sem privilégios.)*

---

## 3. IPC local estilo `AlexaMessaging` / `ShmQ` e supervisor `GTFO`

### 3.1 Barramento de mensagens (derivado de `echo-dot-rea`)

Em `references/echo-dot-rea/docs/messaging-lipc.md`, o firmware stock do Dot 2 (`AEOBC`/`biscuit`) separa:
1. **Canal de controle:** mensagens estruturadas com confirmação (`ack`) sobre LIPC (no EchoOS Dot 3: `EventBus` interno / SSE no desktop; Unix Domain Socket ou FIFO autenticado no alvo Linux/Android).
2. **Canal de dados volumosos (áudio):** filas em memória compartilhada `ShmQ` (`ShmQCreate`, `ShmQOpen`, `ShmQRead`, `ShmQHangUp`, `ShmQGetHangUpType`, `ShmQClose`, `ShmQDelete`) com leitor/escritor (`AlexaMessageAttachment{Reader,Writer}ShmQueue`).

No EchoOS Dot 3, o `event_bus.py` implementa o plano de controle com tópicos tipados e *ring buffer* para clientes SSE; o plano de áudio PCM em `ShmQ` (ou `memfd`/Unix socket `SCM_RIGHTS`) é reservado para a fase de bring-up nativo (F2).

### 3.2 Recuperação de travamento de captura (`STALL_READS = 3`)

**Observado em `references/echo-dot-assist/src/hassmic/audio_mixer.c:29-40` e `audio_android.c:342`:** o subsistema `mixer` pode entrar em estado `reason=EmptyQueueHungUp`, retornando leituras `NULL` continuamente enquanto botões seguem funcionando. A mitigação validada no repositório de referência é reabrir o stream após **`STALL_READS = 3`** leituras vazias consecutivas (cada uma podendo esperar até ~1,5 s).

### 3.3 Supervisor de reconexão `GTFO`

**Derivado de `references/echo-dot-rea/docs/avs-protocol.md:125-135`:** o `libalexad.so` usa o par `connectionLoopGTFO` / `connectBackoff` (`AlexaGTFO`) para desconexão graciosa e reconexão com espera progressiva. No EchoOS Dot 3, o supervisor adota:
- **Estados:** `DISCONNECTED` → `CONNECTING` → `CONNECTED` → `BACKOFF` → `GTFO_SHUTDOWN`.
- **Backoff exponencial com jitter** para evitar *thundering herd* em múltiplos dispositivos na mesma LAN.
- **Saída limpa** em eventos de encerramento, sem travar threads de captura ou UI.

---

## 4. Orçamento de memória RAM (MT8516 — 512 MB)

O `donut` (`D9N29T`) possui **512 MB de RAM física** (conforme `profiles/donut_d9n29t.json` e observação sobre o piso de 512 MB em `references/echo-dot-assist/src/hassmic/plugin.c:85-96`, onde memória reservada de boot reduz o visível para ~470 MB).

| Componente | Orçamento alvo (MB) | Status epistêmico |
|---|---|---|
| Kernel Linux + buffers DMA/I2S/Wi-Fi + serviços base (`mixer`, `wpa_supplicant`, etc.) | ~250–300 MB (variável por build) | Inferido / típico Android 7.1 MT8516 |
| `echoos-d` (daemon principal, buffers, protocolos, web UI) | **≤ 40 MB** | Derivado (`ram_budget_daemon_mb: 40`) |
| Motor de wake word ativo (único) | **≤ 35 MB** | Derivado (`ram_budget_wake_mb: 35`) |
| Overhead de rede/TTS (Piper **fora do dispositivo**, na LAN) | **0 MB no Echo** (isolado via rede) | Decisão arquitetural + licença GPL-3.0 |
| Margem livre de segurança (evitar OOM killer) | ≥ 135 MB | Derivado |

---

## 5. Exclusividade mútua de wake engine

Por restrição de CPU/RAM no MT8516 e para evitar disparos duplicados, **apenas um motor de wake word** pode estar ativo em um dado instante:
- `none` (desligado ou latch de privacidade ativo — captura bloqueada).
- `microwakeword` / motor leve local (alvo aberto).
- `pryon` (apenas em dispositivo físico do próprio usuário com biblioteca stock **localmente presente** — **nunca** redistribuída neste repositório).
- `openwakeword` remoto (via Wyoming, fora do Echo).

A troca de motor é atômica: encerra/libera o motor anterior antes de alocar o próximo, respeitando o teto de 35 MB. Se o **latch físico de privacidade (`gpio-privacy`)** estiver acionado, a transição para escuta é recusada.

---

## 6. Compositor de prioridade do anel de 12 LEDs

No `donut` (`D9N29T`), o anel é acionado por **ISSI IS31FL3236** em `/sys/bus/i2c/devices/0-003f/frame` (12 × `RRGGBB`, gamma `2.2`, LED zero em `10.5`, até 30 FPS ativo / 10–12 FPS ocioso).

Para evitar que animações concorrentes se sobrescrevam de forma caótica, o compositor arbitra camadas por **prioridade determinística** (da maior para a menor):

1. **Privacidade / Mute físico (crítico)** — vermelho contínuo; não pode ser ocultado por mídia ou timers.
2. **Alarme / Timer disparando** — pulso de alta visibilidade até reconhecimento.
3. **Erro crítico / Fault / Boot / OTA** — âmbar/vermelho controlado (ex.: falha de conexão ou rollback).
4. **Interação de voz ativa** — `LISTENING` → `THINKING` → `SPEAKING` (inclui indicação direcional quando aplicável).
5. **Notificação / Evento transitório** — confirmação de volume (30 passos), botão pressionado, pareamento BT.
6. **Ambiente / Mídia / Idle** — visualizador sutil de música, indicador de modo noturno (TSL2572: entrada `< 15 lux`, saída `> 30 lux`, histerese `5 s`) ou apagado.

A mesma curva gamma (`2.2`) e limite de brilho são aplicados tanto pelo driver de referência (`hal/backend_donut.c`) quanto pelo simulador (`frontend/ring_renderer.js`).

---

## 7. Resiliência e segurança de execução: `Circuit Breaker` + `ActionGuard`

Inspirado nas proteções programáticas de `hey-liana` e nas lições de segurança de `echo-dot-assist`:

### 7.1 `Circuit Breaker`
Protege serviços externos ou subsistemas instáveis (ex.: provedor de clima Open-Meteo, endpoint STT/TTS, servidor Home Assistant):
- **Closed:** chamadas permitidas normalmente.
- **Open:** após `N` falhas consecutivas, rejeita imediatamente por um período de *cooldown* e aciona fallback local seguro (sem travar voz/UI).
- **Half-Open:** permite tentativa única de sondagem; sucesso retorna a `Closed`, falha reabre.

### 7.2 `ActionGuard` (fora do LLM)
Nenhuma ação sensível ou mutável é confiada exclusivamente ao prompt de um modelo de linguagem. O `ActionGuard` é uma barreira **programática determinística** aplicada antes de executar qualquer ação:
- Valida allowlist de comandos e limites físicos (ex.: volume `0..30`, ganho TAS2770 no máximo **`+2 dB`** acima de `stock = 16`).
- Bloqueia comandos destrutivos, shell arbitrário, flash/unlock e mutações fora do escopo local.
- Rejeita ações incompatíveis com o perfil (ex.: `crumpet_c78mp8` bloqueado para capacidades de hardware).
- Registra auditoria com **redação de privacidade** (`obfuscateASRId` para identificadores de sessão/ASR).

---

## 8. OTA dinâmico (`ETag`/`304`), integridade e `ota_healthy()` rollback

*(No desktop, o OTA é **estritamente simulado** em memória/diretório de dados — nenhuma partição é tocada.)*

1. **Consulta dinâmica (`GET /ota/package`):** contrato inspirado em `amazon-cloudfront-dynamic-ota` com suporte a `cpuArch`, `payloadType=metadataOnly|fullpayload` e cabeçalho HTTP `If-None-Match`.
   - **Correção de segurança aplicada:** o original (`runtime/app.py:113-126`) construía queries PartiQL concatenando parâmetros da URL. O EchoOS Dot 3 substitui isso por **lookup em dicionário com whitelist estrita** de parâmetros.
   - Se o `ETag` (MD5 do manifesto/pacote) coincidir, o servidor responde **`304 Not Modified`** sem reenviar payload.
2. **Integridade criptográfica:**
   - **Atual (desenvolvimento/simulação):** assinatura/verificação **HMAC-SHA256** (chave configurável via `ECHOOS_OTA_HMAC_SECRET`; nunca usar chave de desenvolvimento em produção).
   - **Alvo futuro (F4):** assinatura assimétrica **Ed25519 (RFC 8032)** com chave pública embutida e verificação por propósito (seguindo o padrão de `echo-dot-assist`, que utiliza **Monocypher** em `ota.c:122` e `plugin_store.c:5`).
   - **Nota sobre `ro.amzn_dha.hmac`:** em `echo-dot-rea/docs/attestation.md:40-52`, foi observado que no Dot 2 o daemon stock gravava o HMAC de atestação em texto claro em uma propriedade do sistema (`ro.amzn_dha.hmac`). O EchoOS Dot 3 **não** expõe segredos ou tokens HMAC em propriedades globais nem em logs.
3. **Confirmação de saúde e rollback (`ota_healthy()`):**
   - Baseado em `references/echo-dot-assist/src/hassmic/ota.c:39,507`.
   - Após aplicar uma atualização em slot inativo, o novo daemon precisa executar verificações reais (boot, IPC, estabilidade inicial) e sinalizar explicitamente `ota_healthy()` ao supervisor privilegiado (`echoos-root`).
   - Se a confirmação não ocorrer dentro da janela definida (ou se houver crash repetido), o supervisor reverte automaticamente para o slot anterior conhecido como bom.
