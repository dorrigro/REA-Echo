# Third-Party Notices

O **EchoOS Dot 3** é uma reconstrução limpa em Python stdlib / HTML / CSS / JS / C99 (contratos HAL) inspirada em projetos públicos estudados em `../references/`. Nenhum firmware, biblioteca proprietária da Amazon, arquivo decompilado ou código GPL-3.0 é incluído ou redistribuído neste diretório.

Todas as licenças abaixo foram verificadas diretamente nos arquivos `LICENSE` e `NOTICE` presentes em `../references/` em **2026-12-30**.

---

## 1. `Gamer92000/echo-dot-assist`

- **Repositório:** <https://github.com/Gamer92000/echo-dot-assist>
- **Arquivo verificado:** `references/echo-dot-assist/LICENSE`
- **Licença:** MIT License

```text
MIT License

Copyright (c) 2026 Julian Imhof

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

> **Nota sobre o `NOTICE` de `echo-dot-assist`:** o projeto de referência também agrega componentes de terceiros que **não** estão embutidos neste diretório (`echo_dot_3_os/`), listados apenas para conformidade futura caso algum código C seja reutilizado:
> - **Mbed TLS 3.6** — Apache-2.0 (`Apache-2.0 OR GPL-2.0-or-later`)
> - **RNNoise** — BSD-3-Clause
> - **Monocypher** (`Copyright (c) 2017-2019, Loup Vaillant`) — BSD-2-Clause OR CC0-1.0
> - **libfreeaptx 0.2.2** — LGPL-2.1-or-later
> - **dr_flac** — Public Domain / MIT-0; **minimp3** — CC0-1.0
> - **Módulos de kernel (`src/kmod/*.ko`)** — GPL-2.0
> - **Wake word aligners (`*.wa`, `*.was`)** — CC BY 4.0 (Montreal Forced Aligner)
> - **Fronteiras (`geo/borders.bin`)** — Public Domain (Natural Earth)

---

## 2. `iulian880/hey-liana`

- **Repositório:** <https://github.com/iulian880/hey-liana>
- **Arquivo verificado:** `references/hey-liana/LICENSE`
- **Licença:** MIT License

```text
MIT License

Copyright (c) 2026 Iulian Petcu

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

> **Dependência externa NÃO incluída:** `hey-liana` integra opcionalmente `OHF-Voice/piper1-gpl` (**GPL-3.0**) e o modelo `eduardem/piper-liana-romanian` (**CC BY-NC 4.0**, apenas uso não comercial). Nenhum arquivo do Piper ou de modelos de voz é distribuído em `echo_dot_3_os/`.

---

## 3. `webneco/echo-dot-2-ai-assistant`

- **Repositório:** <https://github.com/webneco/echo-dot-2-ai-assistant>
- **Arquivo verificado:** `references/echo-dot-2-ai-assistant/LICENSE`
- **Licença:** MIT License

```text
MIT License

Copyright (c) 2026 Aditya Vikram Singh

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 4. `amazon-archives/amazon-cloudfront-dynamic-ota`

- **Repositório:** <https://github.com/amazon-archives/amazon-cloudfront-dynamic-ota>
- **Arquivo verificado:** `references/amazon-cloudfront-dynamic-ota/LICENSE`
- **Licença:** MIT-0 (MIT No Attribution — não exige preservação de aviso; mantida abaixo para rastreabilidade e transparência)

```text
Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

---

## 5. `kilworks/echo-dot-rea`

- **Repositório:** <https://github.com/kilworks/echo-dot-rea>
- **Arquivo de licença:** **nenhum arquivo `LICENSE` encontrado** na raiz do repositório consultado.
- **Uso neste projeto:** somente referência conceitual e documental (ex.: padrão `ShmQ`, supervisor `GTFO`, prática `obfuscateASRId` e alerta de segurança `ro.amzn_dha.hmac`). **Nenhum** trecho de código, script ou pseudocódigo decompilado (`decomp/`) foi copiado para `echo_dot_3_os/`.

---

## 6. Exclusão de propriedade da Amazon

Imagens de firmware (`update-kindle-*.bin`), bibliotecas (`libpryon.so`, `libmixerAPI.so`, `libasp.so`, `libAmazonKWD.so`, `libopus.so` stock), executáveis (`mixer`, `PuffinApp`), modelos de wake word proprietários e credenciais de dispositivo pertencem à **Amazon.com, Inc.** e **não** estão presentes nem são redistribuídos neste projeto.
