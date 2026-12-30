# Analise de compatibilidade: Echo Dot 3 C78MP8

Data da pesquisa: 2026-12-30

## Escopo

Pesquisa documental de fontes publicas. Nenhum dispositivo foi acessado, nenhum firmware foi obtido ou modificado, e nenhum arquivo de instalacao foi executado.

Esta analise nao inclui automacao de desbloqueio, gravacao de firmware, alteracao do processo de inicializacao ou atualizacao OTA.

## Conclusao

O Echo Dot 3 identificado como C78MP8 aparece no inventario do projeto `Gamer92000/echo-dot-assist` como modelo `crumpet` e com status **nao suportado**. O modelo Dot 3 marcado como suportado e o D9N29T (`donut`, 2018), que e um modelo diferente. O inventario do repositorio nao contem uma pasta `devices/crumpet`.

Portanto, nao ha base documental para afirmar que o C78MP8 execute o `hassmic`. A configuracao de `donut` nao deve ser tratada como substituta para `crumpet`. "Nao suportado" significa que os materiais consultados nao declaram suporte validado; nao prova que suporte futuro seja impossivel.

## Escopo dos repositorios consultados

| Projeto | Alvo/funcao documentada | Aplicabilidade ao C78MP8 |
|---|---|---|
| [echo-dot-assist](https://github.com/Gamer92000/echo-dot-assist) | Assistente/satelite para modelos Echo com integracao Home Assistant | O inventario inclui `D9N29T` (`donut`) como suportado e `C78MP8` (`crumpet`) como nao suportado. Principal referencia de arquitetura, nao uma implementacao validada para este modelo. |
| [echo-dot-rea](https://github.com/kilworks/echo-dot-rea) | Analise estatica de firmware do Echo Dot 2, modelo `AEOBC`/`biscuit` | Evidencia sobre Dot 2; nao demonstra compatibilidade com o C78MP8. |
| [hey-liana](https://github.com/iulian880/hey-liana) | Assistente para Echo Dot 2 `RS03QR`; inclui Claude e funcoes adicionais | Nao demonstra suporte ao C78MP8. Seus modulos de clima/musica dependem de servicos externos. |
| [echo-dot-2-ai-assistant](https://github.com/webneco/echo-dot-2-ai-assistant) | Integracao de Echo Dot 2 com Home Assistant e provedores de IA | Nao demonstra suporte ao C78MP8; README descreve versao beta e dependencias externas de voz/IA. |
| [amazon-cloudfront-dynamic-ota](https://github.com/amazon-archives/amazon-cloudfront-dynamic-ota) | Exemplo arquivado de distribuicao dinamica de pacotes OTA | Nao e uma implementacao para Echo nem evidencia de compatibilidade. Excluido do projeto. |

## Mapa de modulos do `echo-dot-assist`

O mapa abaixo classifica candidatos por finalidade. **Candidato** nao significa auditado, validado no C78MP8 ou pronto para instalacao.

### Candidatos genericos para estudo/reuso

- Transporte com Home Assistant: [`src/hassmic/proto_esphome.c`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/proto_esphome.c), [`src/hassmic/proto_wyoming.c`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/proto_wyoming.c) e [`src/hassmic/esphome_api.h`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/esphome_api.h).
- Audio multiroom: [`src/hassmic/sendspin.c`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/sendspin.c).
- Testes simulados de integracao: [`tests/fake_ha.py`](https://github.com/Gamer92000/echo-dot-assist/blob/main/tests/fake_ha.py), [`tests/fake_ha_esphome.py`](https://github.com/Gamer92000/echo-dot-assist/blob/main/tests/fake_ha_esphome.py) e [`tests/fake_ma_sendspin.py`](https://github.com/Gamer92000/echo-dot-assist/blob/main/tests/fake_ma_sendspin.py).

Esses componentes podem orientar ou testar a parte de protocolo. Eles nao implementam, por si, a interface de audio ou microfone do C78MP8.

### Dependentes de suporte especifico do aparelho: nao validar no C78MP8 ainda

- Entrada/saida de audio: [`src/hassmic/audio_android.c`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/audio_android.c), `mic*`, `resample.c` e `a2dp.c`.
- Deteccao de wake word: `wake*` e `mww*` em [`src/hassmic/`](https://github.com/Gamer92000/echo-dot-assist/tree/main/src/hassmic).
- Botoes e anel luminoso: [`src/hassmic/buttons.c`](https://github.com/Gamer92000/echo-dot-assist/blob/main/src/hassmic/buttons.c), `ring.c` e `ledshim.c`.
- Configuracao de placa/modelo: nao existe configuracao `crumpet` na arvore `devices/` consultada.

### Fora do escopo de reutilizacao

- Atualizacao e ferramentas OTA: `src/hassmic/ota.c`, `src/hassmic/update.c`, `src/tools/otatool.c` e testes/scripts de OTA.
- Carregamento dinamico de plugins: `plugin*` em `src/hassmic/`, ate revisao independente e necessidade demonstrada.
- Componentes de baixo nivel que nao sao necessarios para o MVP do assistente: `src/kmod/`, `src/gprcp/` e `src/zigbee/`.
- `src/ui/` e interface para dispositivos Echo com tela; nao e um frontend para o Dot.
- `src/tools/` contem ferramentas de diagnostico e nao deve ser incluido automaticamente no aplicativo.

## Requisitos para uma futura declaracao de suporte

1. Registrar evidencia de identificacao do modelo como C78MP8/`crumpet`, sem assumir equivalencia com D9N29T/`donut`.
2. Ter configuracao especifica do modelo e documentacao da compatibilidade das interfaces de microfone, audio, wake word, botoes e indicador luminoso.
3. Validar o transporte com Home Assistant separadamente do hardware, usando testes simulados ja existentes quando aplicavel.
4. Definir o pipeline de voz. A documentacao oficial do Home Assistant descreve STT, processamento de intencoes e TTS locais; isso depende de componentes locais configurados e nao valida o hardware Echo.
5. Testar cada funcao no modelo exato antes de declarar suporte; resultados de simulacao nao substituem validacao do dispositivo.
6. Revisar avisos e licencas de dependencias. A licenca MIT do repositorio principal nao substitui os avisos/licencas de codigo vendorizado e modelos de terceiros.

## Referencias externas ao GitHub dos projetos

- [Home Assistant: pipeline de voz totalmente local](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/): descreve STT local (incluindo Speech-to-Phrase e Whisper), processamento pelo Home Assistant e TTS local com Piper; desempenho e cobertura variam por hardware e idioma.
- [Home Assistant: integracao ESPHome](https://www.home-assistant.io/integrations/esphome/): documenta a API nativa ESPHome e suas funcoes no Home Assistant. Isso descreve o lado de integracao, nao o suporte do C78MP8.
- [Home Assistant: integracao Wyoming](https://www.home-assistant.io/integrations/wyoming/): documenta a conexao com servicos locais de voz, incluindo Whisper, Piper e openWakeWord.

## Resultado

Com as fontes consultadas, o C78MP8 continua **nao suportado/nao validado** pelo projeto principal. Os protocolos de Home Assistant sao candidatos de software; os modulos ligados a hardware nao podem ser declarados compativeis. Nenhuma alteracao foi feita no dispositivo.
