# Matriz de Compatibilidade de Hardware (Rigor Epistêmico)

Este documento aplica **classificação epistêmica explícita** a cada afirmação técnica sobre modelos Echo Dot. **Nunca** trate evidência de `biscuit` (Dot 2) ou `donut` (Dot 3 2018) como validação de `crumpet` (`C78MP8`) ou `doebrite` (`36EBT3`).

## Legenda epistêmica

| Tag | Significado |
|---|---|
| **[Observado]** | Verificado diretamente em código-fonte, arquivos de configuração ou documentação técnica nos repositórios em `references/`. |
| **[Derivado]** | Calculado ou sintetizado diretamente a partir de fatos observados (ex.: orçamento de RAM, política de bloqueio, esquema de perfil). |
| **[Inferido]** | Hipótese técnica plausível com base na família de hardware/SO, mas sem evidência direta nos arquivos consultados. |
| **[Não validado em hardware]** | Nunca executado ou medido em uma unidade física por este projeto (`echo_dot_3_os`). |

---

## Comparativo entre gerações e revisões

| Atributo | Echo Dot 2 (2016) | Echo Dot 3 (2018) | Echo Dot 3 refresh (2019–2020) | Echo Dot 3 com relógio (2019) |
|---|---|---|---|---|
| **Modelo** | `RS03QR` (`echo-dot-assist`, `hey-liana`) / `AEOBC` (`echo-dot-rea`) **[Observado]** | `D9N29T` **[Observado]** | `C78MP8` **[Observado]** | `36EBT3` **[Observado]** |
| **Codename** | `biscuit` (`biscuit_puffin`) **[Observado]** | `donut` (`donut_puffin`) **[Observado]** | `crumpet` **[Observado]** | `doebrite` **[Observado]** |
| **Data de lançamento** | `2016-10-20` **[Observado: `MODELS.md`]** | `2018-10-11` **[Observado: `MODELS.md`]** | `2019-10-16` **[Observado: `MODELS.md`]** | `2019-10-16` **[Observado: `MODELS.md`]** |
| **SoC / CPU** | MediaTek **MT8163**, quad Cortex-A53 @ 1.5 GHz (kernel ARM64, userland 32-bit `armeabi-v7a`) **[Observado: `biscuit/README.md`, `echo-dot-rea/README.md`]** | MediaTek **MT8516**, quad Cortex-A35 (`armv7l`) **[Observado: `donut/README.md`, `donut_d9n29t.json`]** | Família MT8516 declarada em pesquisa/perfil local, porém revisão/placa **não validada** **[Inferido / Não validado em hardware]** | Acredita-se compartilhar hardware com `crumpet` **[Observado como hipótese em `MODELS.md`: *"thought to be crumpet hardware"*]** |
| **RAM** | 512 MB (leitura real ~470 MB após reservas de boot) **[Observado: `biscuit/README.md`, `plugin.c:94`]** | 512 MB **[Observado/Derivado: `donut_d9n29t.json`]** | 512 MB assumido apenas para perfil descritivo **[Inferido / Não validado em hardware]** | Desconhecido neste repositório **[Inferido]** |
| **OS / Firmware de referência** | `echo-dot-rea`: Fire OS **5.5.0.3** (Android 5.1.1, build `272.5.6.4_user_564196920`). `echo-dot-assist` / `hey-liana`: Fire OS **6574.1 (`NS65741`)**, Android 7.1.2 **[Observado]** | Fire OS **6574.1 (`NS65741`)**, `update-kindle-donut_puffin-NS65741_user_8138_0013222529668.bin`, SHA-256 `ac22b78c...a0245` **[Observado: `donut/device.conf`]** | **Desconhecido / não verificado** (`UNVERIFIED`) **[Observado: `crumpet_c78mp8.json`]** | **Desconhecido / não verificado** |
| **Layout / Boot chain** | Estilo `donut` (preloader em `boot0`, **sem** layout `brhgptpl`/NAND de `crumpet`), A/B `other-system`/`other-boot` **[Observado: `biscuit/README.md`, `echo-dot-rea`]** | A/B `twrp-ab`, pads USB ocultos na placa (`TM3` GND, `TM4` D−, `TM5` D+) **[Observado: `donut/README.md`]** | Layout/boot chain **distinto** (citado em `biscuit/README.md` como `brhgptpl`/NAND; também compartilhado por `pascal` e `croissant` em `MODELS.md`) **[Observado em notas cruzadas; Não validado em hardware]** | Provável boot chain de `crumpet` **[Inferido]** |
| **Status de suporte (referência externa)** | ✅ Suportado em `echo-dot-assist` (`RS03QR`), `hey-liana` (`RS03QR`) e `echo-dot-2-ai-assistant` **[Observado]** | ✅ Suportado em `echo-dot-assist` (`D9N29T`, `NS65741`) **[Observado]** | ❌ **Não suportado** — *no known exploit yet*, sem pasta `devices/crumpet/` **[Observado: `MODELS.md`]** | ❌ **Não suportado** — *no known exploit yet*, sem pasta `devices/doebrite/` **[Observado: `MODELS.md`]** |
| **Status neste projeto (`echo_dot_3_os`)** | Somente referência documental/comparativa **[Não validado em hardware]** | `reference_only` (`hal/backend_donut.c`, `profiles/donut_d9n29t.json`) **[Não validado em hardware aqui]** | **`unsupported` / BLOQUEADO** (`profiles/crumpet_c78mp8.json`) **[Derivado]** | **BLOQUEADO** (sem perfil dedicado) **[Derivado]** |
| **Driver de LEDs (anel 12 LEDs)** | Diferente de `donut` (`ledcontroller` específico) **[Observado: `biscuit/README.md`]** | **ISSI IS31FL3236** em I2C `0-003f` (`/sys/bus/i2c/devices/0-003f/frame`, 12 × `RRGGBB`, gamma `2.2`) **[Observado: `donut/board.c`, `device.conf`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` (+ display LED de relógio não mapeado) |
| **Amplificador / Áudio de saída** | DAC **TI TLV320AIC32x4** em I2C `2-0018` (`HP Driver Gain Volume`, stock `6` = 0 dB) **[Observado: `biscuit/README.md`]** | **TI TAS2770** em I2C `2-0044` (EVT..HVT; Proto usava TLV320AIC32x4). Controle `DAC Playback Volume` (stock `16`, até **`+2 dB`** extra) **[Observado: `donut/README.md`, `donut/board.c`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Microfones (ADCs)** | 4 × **TI TLV320AIC3101** em I2C `0-0018..0-001b` **[Observado: `biscuit/README.md`]** | 2 × **TI TLV320AIC3101** em I2C `0-0018` e `0-001a` **[Observado: `donut/README.md`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Botões e Latch de privacidade** | `event1` (`mtk-kpd`), `event2` (`keys`), `event0` (`ACCDET`); latch `/sys/devices/soc/10010000.keypad/amz_privacy/state` *(alerta: ler `power_button_state` derruba o kernel!)* **[Observado: `biscuit/README.md`]** | Keypad `/dev/input/event3` (`KEY_HELP`, volume); latch `gpio-privacy`: `/sys/devices/platform/gpio-privacy/state` e `/dev/input/event1` (software seta, **não limpa**) **[Observado: `donut/board.c`, `donut/README.md`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Sensor de luz ambiente** | Não especificado para `donut` no mesmo caminho | **TSL2572** (IIO): `/sys/bus/i2c/devices/0-0039/iio:device0/calibrated_lux` (histerese noturna `< 15 lux` entra, `> 30 lux` sai, `5 s`) **[Observado caminho; Derivado limiares em `donut_d9n29t.json`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Sensor térmico** | `mtktscpu` (zona 1) + `mtktswmt`, `mtktspmic`, `tmp103` etc. **[Observado: `biscuit/README.md`]** | `mtktscpu` **[Observado: `donut/board.c`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Bluetooth** | `/dev/stpbt` (MediaTek WMT, H4; recusa LE 4.2 bits → fallback 4.0, pairing legado) **[Observado: `biscuit/README.md`]** | **MediaTek MT7668** combo em `/dev/stpbt` (`btmanagerd` stock); SCO PCM requer cmd vendor `0xfc72` (`72 fc 04 03 10 00 4a`) e suporta mSBC 16 kHz **[Observado: `donut/board.c`]** | `UNVERIFIED` **[Não validado em hardware]** | `UNVERIFIED` |
| **Blobs proprietários necessários em hw stock** | `libmixerAPI.so`, `libpryon.so`, `libAmazonKWD.so`, `libopus.so` (byte-idênticos aos de `donut` em `NS65741`) **[Observado: `biscuit/README.md`]** | `libmixerAPI.so`, `libpryon.so`, `libasp.so`, `bin/mixer`, `bin/PuffinApp` (`PROBE_FILES`) **[Observado: `donut/device.conf`]** | Não auditado | Não auditado |
| **USB externo** | Micro-USB **com dados** **[Observado]** | Sem porta USB externa — apenas pads internos `TM3`/`TM4`/`TM5` **[Observado]** | Sem porta USB externa **[Inferido]** | Sem porta USB externa **[Inferido]** |
| **Latência Sendspin medida** | Não citada neste quadro | **60 ms** (medido com INMP441 em `donut/board.c:51`) **[Observado em referência]** | `0` / `UNVERIFIED` | `UNVERIFIED` |

---

## Regras derivadas e armadilhas conhecidas

1. **Discrepância de código de modelo no Dot 2 (`RS03QR` vs `AEOBC`):**
   - `echo-dot-rea` analisa `AEOBC` / Fire OS `5.5.0.3` (Android 5.1.1).
   - `echo-dot-assist` e `hey-liana` operam em `RS03QR` / Fire OS `6574.1` (`NS65741`, Android 7.1.2).
   - **Regra:** não misturar offsets de binários, caminhos `/sys` ou estruturas internas de Fire OS 5.5 com Fire OS 6574.1.

2. **Não reutilizar `donut` em `crumpet` (`C78MP8`):**
   - Além da ausência de exploit público conhecido (`echo-dot-assist/devices/MODELS.md`), há evidência cruzada de que `crumpet` difere na cadeia de boot/layout (`brhgptpl`/NAND citado em `biscuit/README.md` e compartilhado por `pascal`/`croissant` em `MODELS.md`).
   - O perfil `profiles/crumpet_c78mp8.json` mantém `ring_live: false`, `privacy_latch: false`, `speaker_gain_boost: false`, `ota_simulation: false`, `flash_allowed: false` e `unlock_allowed: false`.

3. **Unidades Proto vs EVT..HVT do `donut`:**
   - **[Observado em `donut/README.md`]** Placas Proto antigas possuem DTB com `TLV320AIC32x4` em vez de `TAS2770`. Antes de qualquer uso futuro de `backend_donut.c`, é obrigatório conferir o hardware real.

4. **Simulador desktop (`sim_desktop`):**
   - Todos os testes interativos executados neste workspace usam `profiles/sim_desktop.json` (`verified` **apenas para simulação em software**).
   - Nenhum resultado obtido no simulador autoriza declarar compatibilidade física com `D9N29T` ou `C78MP8`.

---

## Critérios mínimos para futura declaração de suporte a `C78MP8`

Alinhados a [`../COMPATIBILIDADE-C78MP8.md`](../../COMPATIBILIDADE-C78MP8.md):
1. Identificação inequívoca do modelo como `C78MP8`/`crumpet` e existência de método público legítimo de acesso.
2. Mapeamento completo de hardware (DTB, endereços I2C, amplificador, ADCs, LEDs, botões, latch de privacidade, sensor de luz e Wi-Fi/BT) — sem assumir `donut`.
3. Perfil dedicado e validado em hardware físico real (captura de microfone, áudio, wake word, anel, botões e estabilidade térmica).
4. Auditoria de licenças de qualquer dependência ou modelo adicional.
