# EchoOS Dot 3

Plano de controle local, simulador desktop e documentação de arquitetura para pesquisa e desenvolvimento de software substituto para o **Amazon Echo Dot 3ª geração** — construído com **Python 3 (apenas stdlib, zero `pip install`)**, interface web local, camada HAL C99 portável e rigor epistêmico entre o que é **observado**, **derivado**, **inferido** e **não validado em hardware**.

> **Aviso de segurança e risco:** Este projeto **não** inclui exploits, procedimentos de desbloqueio, gravação automática de firmware (`flash_allowed: false`, `unlock_allowed: false`), bypass de bootrom/SELinux nem redistribuição de blobs proprietários da Amazon. Por padrão, o servidor vincula-se exclusivamente em **`127.0.0.1:28931`** (loopback local).

---

## Status de compatibilidade

Resumo rápido baseado no inventário público do projeto de referência `Gamer92000/echo-dot-assist` ([`devices/MODELS.md`](../references/echo-dot-assist/devices/MODELS.md)):

| Dispositivo | Modelo / Codename | Status no `echo-dot-assist` | Status neste repositório (`echo_dot_3_os`) |
|---|---|---|---|
| **Simulador Desktop** | `SIM-D9N29T` / `sim_desktop` | N/A (emulado) | **Validado em software** (`verified`) — perfil padrão seguro |
| **Echo Dot 3 (2018)** | `D9N29T` / `donut` (`donut_puffin`, MT8516) | Suportado (Fire OS 6574.1 / `NS65741`) | **Apenas referência estrutural** (`reference_only`) — não executado em hardware físico aqui |
| **Echo Dot 3 refresh (2019–2020)** | `C78MP8` / `crumpet` | **Não suportado** (sem exploit público conhecido) | **Bloqueado / não suportado** (`unsupported`) — nunca reutilizar configuração de `donut` |
| **Echo Dot 3 com relógio (2019)** | `36EBT3` / `doebrite` | **Não suportado** (sem exploit público conhecido) | **Bloqueado / não suportado** (`unsupported`) |
| **Echo Dot 2 (2016)** | `RS03QR` / `AEOBC` / `biscuit` (MT8163) | Suportado (`RS03QR`, `NS65741`) | Apenas referência comparativa (documentação e REA) |

Consulte a análise completa em [`docs/hardware_matrix.md`](docs/hardware_matrix.md).

---

## Mapa dos 5 repositórios de referência

Todos os repositórios analisados permanecem isolados em `../references/` (não são executados diretamente pelo app; o código de `echo_dot_3_os/` é uma reconstrução limpa inspirada neles):

| Repositório | Licença real verificada | Papel no EchoOS Dot 3 |
|---|---|---|
| [`echo-dot-assist`](../references/echo-dot-assist) (`Gamer92000/echo-dot-assist`) | **MIT** (`Copyright (c) 2026 Julian Imhof`) | Arquitetura `hassmic`, split de privilégios (`puffin`), ESPHome API 1.19 / `2026.11.2` (`26053`), Wyoming (`16700`), Sendspin (`28928`), arbitragem LAN (`UDP 28930`), anel de 12 LEDs, botões/latch de privacidade, `ota_healthy()`, `STALL_READS=3` e inventário `donut` vs `crumpet`. |
| [`echo-dot-rea`](../references/echo-dot-rea) (`kilworks/echo-dot-rea`) | **Sem arquivo `LICENSE`** (somente estudo/documentação derivada) | Engenharia reversa estática do Dot 2 (`AEOBC`/`biscuit`, Fire OS 5.5.0.3): barramento `LIPC`/`ShmQ`, supervisor `GTFO` (`connectionLoopGTFO`/`connectBackoff`), `obfuscateASRId` e achado `ro.amzn_dha.hmac` em texto claro. |
| [`hey-liana`](../references/hey-liana) (`iulian880/hey-liana`) | **MIT** (`Copyright (c) 2026 Iulian Petcu`) | Fluxo de assistente local no Dot 2 (`RS03QR`), timers/rotinas persistentes, fallback de clima, integração opcional com Piper (isolada via rede devido à **GPL-3.0** de `OHF-Voice/piper1-gpl`) e guarda programática fora do LLM. |
| [`echo-dot-2-ai-assistant`](../references/echo-dot-2-ai-assistant) (`webneco/echo-dot-2-ai-assistant`) | **MIT** (`Copyright (c) 2026 Aditya Vikram Singh`) | Conceito de diagnóstico somente leitura (`doctor.ps1`), mock local de Home Assistant e roteamento local-first para assistentes de IA. |
| [`amazon-cloudfront-dynamic-ota`](../references/amazon-cloudfront-dynamic-ota) (`amazon-archives/amazon-cloudfront-dynamic-ota`) | **MIT-0** (Amazon, sem exigência de atribuição) | Contrato HTTP dinâmico `GET /ota/package` com `ETag`/MD5 → `304 Not Modified`, `metadataOnly` vs `fullpayload` `.tar.gz`. **Correção aplicada:** eliminação da concatenação PartiQL vulnerável encontrada em `runtime/app.py`. |

Detalhes de rastreabilidade linha a linha: [`docs/rea_reuse_ledger.md`](docs/rea_reuse_ledger.md). Avisos completos de licença: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

---

## Como executar

Requisito: **Python 3.10+** (apenas biblioteca padrão — nenhum `pip install` necessário).

### Windows

PowerShell:
```powershell
cd echo_dot_3_os
.\start.ps1
```

Prompt de Comando / duplo clique:
```bat
start.bat
```

### Linux / macOS

```bash
cd echo_dot_3_os
chmod +x start.sh
./start.sh
```

### Execução manual

A partir da pasta `echo_dot_3_os/`:
```bash
python -m backend serve
```

O painel web local ficará disponível em **`http://127.0.0.1:28931`**.

> Os scripts `start.ps1`, `start.bat` e `start.sh` verificam a presença de `python`/`python3`, garantem o diretório de trabalho `echo_dot_3_os/`, exibem o endereço local e iniciam `python -m backend serve`.

---

## Testes e diagnóstico (`echoos-doctor`)

Execute a partir de `echo_dot_3_os/`:

```bash
# Diagnóstico somente leitura (perfis, segurança, bind local, referências e integridade)
python -m backend doctor

# Alias CLI / script dedicado (se disponibilizado pelo módulo backend)
python -m backend.doctor

# Suíte de testes unitários e de integração (stdlib unittest)
python -m unittest discover -s tests -v
```

*(Nota: o nome exato do subcomando/módulo de diagnóstico segue o pacote `echo_dot_3_os/backend/`. Como a documentação foi consolidada em paralelo ao desenvolvimento do backend/frontend, verifique `python -m backend --help` caso algum subcomando seja renomeado antes do fechamento da etapa de QA.)*

---

## Estrutura da pasta

```text
echo_dot_3_os/
├── backend/                  # Servidor HTTP/SSE, máquina de estados, rotinas, OTA, protocolos
├── frontend/                 # Simulador visual do anel de 12 LEDs e painel local (HTML/CSS/JS)
├── hal/                      # Contrato C99 portável (board.h, backend_sim.c, backend_donut.c)
├── profiles/                 # Perfis JSON: sim_desktop, donut_d9n29t, crumpet_c78mp8
├── docs/
│   ├── architecture.md       # Arquitetura, IPC, RAM, Circuit Breaker, LEDs e OTA
│   ├── hardware_matrix.md    # Matriz epistêmica Dot 2 vs Dot 3 (donut/crumpet/doebrite)
│   ├── protocols_and_licenses.md # ESPHome, Wyoming, Sendspin, UDP 28930, OTA e licenças
│   ├── future_roadmap.md     # Roadmap F1–F6 e bloqueio de crumpet
│   └── rea_reuse_ledger.md   # Rastreabilidade dos 5 repos + correções de segurança
├── README.md                 # Este guia
├── THIRD_PARTY_NOTICES.md    # Atribuições verificadas a partir dos arquivos LICENSE reais
├── start.ps1                 # Inicializador Windows (PowerShell)
├── start.bat                 # Inicializador Windows (CMD / duplo clique)
└── start.sh                  # Inicializador Linux/macOS
```

---

## Políticas de segurança

1. **Bind loopback por padrão:** `127.0.0.1:28931`. Exposição em LAN não é habilitada por padrão.
2. **Sem flash/unlock:** `config.py` e `hal/board.h` forçam `flash_allowed = False` e `unlock_allowed = False`, independentemente do JSON do perfil.
3. **Prevenção de path traversal:** `safe_resolve_under()` bloqueia `..`, bytes nulos, caminhos absolutos (POSIX e drive letters Windows) e escapes via symlink.
4. **Higiene de OTA:** o contrato dinâmico OTA não usa PartiQL/SQL por concatenação de string; respostas são assinadas/verificadas via HMAC-SHA256 em desenvolvimento (Ed25519 planejado para F4) e nunca gravam partições no modo desktop.
5. **Privacidade e segredos:** nunca commitar `map.db`, `update.key`, credenciais Wi-Fi ou imagens de firmware proprietário. Identificadores ASR devem ser ofuscados em logs (padrão `obfuscateASRId`).
6. **Bloqueio explícito de `C78MP8`/`crumpet`:** qualquer tentativa de tratar `crumpet` como equivalente a `donut` é rejeitada por política.
