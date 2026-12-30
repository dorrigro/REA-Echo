# Protocolos e Auditoria de Licenças

Este documento consolida os protocolos suportados/simulados pelo **EchoOS Dot 3** e a auditoria formal de licenças feita diretamente sobre os arquivos `LICENSE` e `NOTICE` reais em `../references/`.

---

## 1. Protocolos de integração e transporte

| Protocolo | Porta / Transporte | Papel | Evidência de referência (`echo-dot-assist` / `cloudfront-ota`) | Status no `echo_dot_3_os` |
|---|---|---|---|---|
| **ESPHome Native API** | `TCP 26053` | Integração principal com Home Assistant (descoberta, estado, controle, voz, mídia). Versão alvo: **`1.19` / `2026.11.2`** (inclui `SendspinPairingTokenRequest`). | `src/hassmic/proto_esphome.c:3054` (`26053`), `src/hassmic/esphome_api.h:11-32` (`1.19`, `2026.11.2`). | Simulação / contrato lógico (socket TCP nativo completo previsto em **F3**). |
| **Wyoming** | `TCP 16700` | Conexão com serviços locais de voz (Whisper STT, Piper TTS, openWakeWord) — inclusive mantendo código GPL-3.0 fora do daemon. | `src/hassmic/proto_wyoming.c:133` (`16700`). | Simulação / contrato lógico (socket TCP completo em **F3**). |
| **Sendspin** | `TCP 28928` | Reprodução de áudio multiroom sincronizado (Music Assistant, `player@v1`, 48 kHz estéreo, FLAC/Opus/PCM; latência `60 ms` no `donut`). | `src/hassmic/main.c:12,272` (`28928`), `src/hassmic/sendspin.c:10`, `devices/donut/board.c:51` (`60 ms`). | Simulação de telemetria/estado (stream real com sync Kalman em **F3**). |
| **Arbitragem LAN** | `UDP 28930` | Coordenação entre múltiplos Echos na mesma rede (ex.: qual unidade responde ao wake word; mensagens autenticadas com cabeçalho `HMA1`). | `src/hassmic/arb.c:95-103` (`UDP 28930`, `HMA1`), `src/hassmic/plugin_store.h:74-76`. | Simulação / contrato de arbitragem (socket UDP multicast/broadcast real em **F3**). |
| **Painel Web Local** | `HTTP 127.0.0.1:28931` | Interface de controle local, simulador de anel/botões/sensores e SSE em tempo real. (No `echo-dot-assist`, a página de settings também usa `:28931`.) | `src/hassmic/proto_esphome.c:761` (`:28931`). | **Implementado** no backend Python stdlib (loopback apenas por padrão). |
| **OTA Dinâmico** | `GET /ota/package` (HTTP) | Entrega dinâmica de manifesto (`metadataOnly`) ou pacote `.tar.gz` (`fullpayload`), validação de `cpuArch`, **`ETag` / `If-None-Match` → `304 Not Modified`**, integridade HMAC-SHA256 (Ed25519 em F4). | `references/amazon-cloudfront-dynamic-ota/runtime/app.py:55-206`. | **Implementado em simulação** (whitelist sem PartiQL, zero escrita em partições). |

> **Nota de segurança sobre portas no `echo-dot-assist`:** conforme `src/hassmic/plugin_store.h:74-76`, as portas `TCP 28928-28931` e `UDP 28930/28932` são reservadas ao próprio daemon (`28940-28999` a plugins) e não devem ser abertas para a internet.

### Fluxo detalhado do OTA Dinâmico (corrigido)

- **Entrada:** `GET /ota/package?cpuArch=<arch>&payloadType=<metadataOnly|fullpayload>` + cabeçalho opcional `If-None-Match: "<etag-md5>"`.
- **Diferença crítica em relação ao repo de referência:** `amazon-cloudfront-dynamic-ota/runtime/app.py:113-126` concatenava `cpu_arch`, `os_env`, `k` e `v` diretamente em strings PartiQL (`.format(...)`), criando risco de **injeção PartiQL**, além de rodar Flask em `host='0.0.0.0'` (linha 271). No EchoOS Dot 3:
  - Todos os filtros usam **dicionário em memória com allowlist estrita**.
  - Servidor escuta em **`127.0.0.1:28931`**.
  - Respostas `200` retornam `ETag` (MD5) e assinatura/digest verificável (`HMAC-SHA256` em dev); respostas coincidentes retornam **`304 Not Modified`**.

---

## 2. Auditoria de licenças (verificada nos arquivos reais)

Cada licença abaixo foi confirmada lendo diretamente os arquivos `LICENSE` e `NOTICE` em `../references/`.

### 2.1 Repositórios de referência principais

| Repositório | Arquivo verificado | Licença real | Titular / Observações |
|---|---|---|---|
| `Gamer92000/echo-dot-assist` | `references/echo-dot-assist/LICENSE` e `NOTICE` | **MIT** (código próprio); dependências vendorizadas com licenças próprias | `Copyright (c) 2026 Julian Imhof`. **Atenção:** o `NOTICE` lista bibliotecas vendorizadas de terceiros (ver seção 2.2) que **não** são MIT. |
| `iulian880/hey-liana` | `references/hey-liana/LICENSE` | **MIT** | `Copyright (c) 2026 Iulian Petcu`. O README referencia `OHF-Voice/piper1-gpl` e o modelo de voz `eduardem/piper-liana-romanian` (CC BY-NC 4.0 — uso não comercial). |
| `webneco/echo-dot-2-ai-assistant` | `references/echo-dot-2-ai-assistant/LICENSE` | **MIT** | `Copyright (c) 2026 Aditya Vikram Singh`. |
| `amazon-archives/amazon-cloudfront-dynamic-ota` | `references/amazon-cloudfront-dynamic-ota/LICENSE` | **MIT-0** *(MIT No Attribution — **NÃO** é Apache-2.0!)* | `Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.` Texto integral corresponde ao template MIT-0: permite uso/modificação/redistribuição sem exigir preservação da nota de atribuição (mantemos referência por boa prática e rastreabilidade). |
| `kilworks/echo-dot-rea` | *(Sem arquivo `LICENSE` na raiz)* | **Sem licença explícita declarada** | `README.md` declara finalidade de pesquisa estática pessoal sem redistribuir firmware Amazon. **Regra:** não copiar código nem pseudocódigo decompilado (`decomp/`); utilizar apenas conhecimento arquitetural/conceitos públicos derivados. |

### 2.2 Dependências de terceiros citadas no `NOTICE` do `echo-dot-assist`

Caso módulos C/firmware do `echo-dot-assist` venham a ser incorporados no futuro (F1–F5), respeitar as licenças específicas abaixo:
- **Mbed TLS 3.6:** Apache-2.0 (opção selecionada dentre Apache-2.0 OR GPL-2.0-or-later)
- **RNNoise:** BSD-3-Clause
- **Monocypher:** BSD-2-Clause OR CC0-1.0
- **libfreeaptx 0.2.2:** LGPL-2.1-or-later *(exige cuidado de relinkagem / disponibilidade de código-fonte se distribuído em binário)*
- **dr_flac:** Public Domain / MIT-0
- **minimp3:** CC0-1.0
- **Módulos de kernel (`src/kmod/*.ko`, ex.: `hassmic_rcpi4m.ko`):** GPL-2.0 *(copyleft estrito no espaço de kernel)*
- **Wake word aligners (`*.wa`, `*.was`):** CC BY 4.0 (derivados do Montreal Forced Aligner)
- **Fronteiras geográficas (`geo/borders.bin`):** Natural Earth (Public Domain)
- **Plugins/extras não usados no Dot 3:** `qrcodegen` (MIT, telas Echo Show), `OpenThread`/`ot-br-posix` (BSD-3-Clause, Echo 4), `libQorvoGP712_ftd.a` (Qorvo EULA, somente silício Qorvo — Echo 4).

### 2.3 Isolamento de `OHF-Voice/piper1-gpl` (**GPL-3.0**)

O motor TTS **Piper** (`OHF-Voice/piper1-gpl`, referenciado em `hey-liana/README.md:188`) é licenciado sob **GPL-3.0** (copyleft forte). Para evitar contaminação de licença no núcleo MIT do **EchoOS Dot 3** (e também poupar RAM/CPU do MT8516):
- **Nenhuma biblioteca ou código-fonte do Piper é importado, linkado ou vendorizado** dentro de `echo_dot_3_os/`.
- A integração de TTS é feita **exclusivamente via fronteira de rede** (protocolo **Wyoming** em `TCP 16700` ou serviço externo HTTP/Home Assistant).
- Vozes de terceiros devem ter sua licença verificada individualmente (ex.: `eduardem/piper-liana-romanian` consta em `hey-liana/bridge/get_model.py:40` como **CC BY-NC 4.0**, restrita a uso não comercial).

### 2.4 Exclusão estrita de blobs proprietários da Amazon

Os seguintes binários e ativos são **propriedade exclusiva da Amazon** e estão **terminantemente excluídos** deste repositório, de builds distribuídos e de pacotes OTA:
- `libpryon.so` (motor wake word Pryon)
- `libmixerAPI.so` e binário `mixer`
- `libasp.so`, `libAmazonKWD.so`, `libopus.so` (da imagem stock), `bin/PuffinApp`
- Imagens completas de firmware (`update-kindle-*.bin`, `payload.bin`, `system.img`)
- Modelos de wake word proprietários (`/system/local/models/keyword/...`) e artefatos obtidos via DAVS
- Credenciais/chaves de dispositivo (`/data/ace/kvstorage/map.db`, `/persist/dha_certificate.pem`, `secrets/update.key`)

Em hardware físico legalmente possuído pelo usuário (`D9N29T` / `donut`), qualquer uso eventual dessas bibliotecas em F1/F2 deve ocorrer **somente por linkagem dinâmica/local a partir do próprio dispositivo**, sem jamais redistribuí-las.
