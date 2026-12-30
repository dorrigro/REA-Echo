# REA Echo

Coleção de documentação e experimentos sobre análise reversa, compatibilidade de hardware e operação local do Echo Dot.

**Data de consolidação:** 2026-12-30

## Componentes

| Pasta | Conteúdo | Estado |
|---|---|---|
| [`echo_dot_3_os/`](echo_dot_3_os/README.md) | Aplicação local de demonstração/simulação, frontend, backend Python, HAL C99 e perfis de hardware | Demonstração segura em desktop |
| [`rea/`](rea/README.md) | Ferramenta REA para engenharia reversa, MCP, análise de binários e documentação técnica | Projeto completo |
| [`references/`](references/) | Cópias locais de projetos de referência usados para estudo e rastreabilidade | Somente referência |

Há também uma [análise de compatibilidade do Echo Dot 3 C78MP8](COMPATIBILIDADE-C78MP8.md).

## Resumo do projeto Echo Dot

O projeto contém um simulador desktop para o Echo Dot 3:

- servidor HTTP/SSE em `127.0.0.1`;
- frontend local para painel e animação do anel;
- backend Python usando apenas a biblioteca padrão;
- camada HAL C99 com implementação de simulação;
- perfis JSON separados por dispositivo;
- documentação de arquitetura, protocolos, matriz de hardware e licenças.

O perfil principal seguro é `profiles/sim_desktop.json`. Os perfis `donut_d9n29t.json` e `crumpet_c78mp8.json` não devem ser tratados como equivalentes.

## Status do C78MP8

O modelo Amazon Echo Dot 3 identificado como **C78MP8 / `crumpet`** está marcado como **não suportado e bloqueado** neste conjunto.

- Não foram obtidas nem modificadas imagens de firmware.
- Nenhum dispositivo foi acessado ou desbloqueado.
- Nenhum procedimento de flash está habilitado.
- O perfil preserva capacidades de hardware como não verificadas.
- O modelo D9N29T / `donut` não deve ser usado como substituto do C78MP8.

Esta conclusão é documental. Ela não demonstra que suporte físico futuro seja impossível.

## Estrutura esperada

```text
REA ECHO/
├── README.md
├── COMPATIBILIDADE-C78MP8.md
├── echo_dot_3_os/
├── rea/
└── references/
```

## Executar a demonstração Echo Dot

Requisitos:

- Python 3.10 ou superior;
- navegador web;
- nenhuma instalação `pip` necessária para o componente EchoOS.

No Windows:

```powershell
cd echo_dot_3_os
.\start.ps1
```

No Linux ou macOS:

```bash
cd echo_dot_3_os
chmod +x start.sh
./start.sh
```

O painel local deve abrir em `http://127.0.0.1:28931`.

Para diagnóstico somente leitura:

```powershell
cd echo_dot_3_os
python -m backend doctor
```

## Executar testes da demonstração

Os testes do EchoOS usam `unittest` da biblioteca padrão:

```powershell
cd echo_dot_3_os
python -m unittest discover -s tests -v
```

## Usar o projeto REA

O diretório `rea/` contém o projeto REA 7.1.0 e suas dependências documentais. Consulte:

- [`rea/README.md`](rea/README.md) para instalação e uso;
- [`rea/docs/getting-started/`](rea/docs/getting-started/) para configuração;
- [`rea/docs/reference/supported-targets.md`](rea/docs/reference/supported-targets.md) para tipos de artefatos suportados;
- [`rea/CONTRIBUTING.md`](rea/CONTRIBUTING.md) para contribuir com o projeto.

O conteúdo principal de implementação fica em `rea/src/`, com testes em `rea/tests/`.

## Referências

Os repositórios utilizados ficam em `references/` e incluem o projeto Echo Dot Assist, análise do Echo Dot 2, Hey Liana, Echo Dot 2 AI Assistant e o exemplo Amazon CloudFront OTA.

Consulte [`COMPATIBILIDADE-C78MP8.md`](COMPATIBILIDADE-C78MP8.md) para a conclusão, fontes públicas, mapa de módulos e requisitos para uma futura declaração de suporte.

Consulte [`echo_dot_3_os/THIRD_PARTY_NOTICES.md`](echo_dot_3_os/THIRD_PARTY_NOTICES.md) e [`echo_dot_3_os/docs/rea_reuse_ledger.md`](echo_dot_3_os/docs/rea_reuse_ledger.md) para a rastreabilidade de licenças e reutilização.

## Limites

Este conjunto não autoriza desbloqueio, flash, gravação de firmware proprietário, bypass de bootloader ou coleta de credenciais. Uso em hardware físico exige artefatos próprios, autorização, validação específica do modelo e revisão independente de segurança e licenças.
