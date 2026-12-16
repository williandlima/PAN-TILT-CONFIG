# CommBench

Terminal e analisador de comunicação para ensaios de firmware e equipamentos
(serial RS232/RS422/RS485, e nas próximas fases TCP, UDP e USB HID).

Interface em azul-marinho e laranja. Plataforma: **Windows 10/11 x64**.

![CommBench](docs/screenshot_fase1.png)

Plano completo: [docs/PLANO.md](docs/PLANO.md)

## Estado: Fase 1 — terminal serial

- Porta COM com baud livre (inclusive fora do padrão), bits, paridade, stop bits,
  fluxo (nenhum, RTS/CTS, Xon/Xoff, DTR/DSR)
- Sinais: RTS e DTR acionáveis; CTS, DSR, DCD e RI lidos a cada 50 ms; envio de Break
- Monitor com ASCII, HEX, DEC e BIN ao mesmo tempo, timestamp em ms, TX laranja / RX azul
- Pacotes separados pelo silêncio na linha ("Fim de pacote", em ms)
- Envio em ASCII, HEX ou misto, com parâmetros digitados na hora e CRC automático
  (veja `examples/LEIA-ME_sequencias.txt`)
- Comentários, pausa, limpar, salvar em texto, histórico, preferências lembradas
- Instalador Windows que deixa o programa pronto para uso

## Gerar o instalador (Windows)

Pré-requisitos, uma vez só: Python 3.12 x64 e Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1
```

O script cria um ambiente isolado, roda os testes, gera o executável, faz um
autoteste do executável (envio e recepção em loopback) e produz
`dist\installer\CommBench-Setup-<versão>.exe`.

Com o projeto no GitHub, o workflow `.github/workflows/build-windows.yml` faz o
mesmo a cada push; uma tag `v0.1.0` publica o instalador como release.

## PAN-TILT CONFIG — configuração e comando do FLIR PTU-D300E

![PAN-TILT CONFIG](src/commbench/assets/pantiltconfig_logo.png)

![Tela](docs/screenshot_pantiltconfig_v03.png)

Software de **configuração e comando** do pan-tilt por comandos ASCII (DPCL da FLIR).
Opera como o Docklight no procedimento de referência (configuração da velocidade de
reset RPS/RTS):

- **Dois modos** (ENGENHARIA / PRODUÇÃO, no alto da janela). O programa sempre abre
  na produção.
  - *Engenharia* (**pede senha**; a senha inicial é passada pela engenharia, fora dos
    documentos de produção, e no primeiro acesso o programa obriga a trocá-la; depois,
    Modo → Alterar senha da engenharia: senha atual, nova senha, confirmação,
    mínimo 6 caracteres): ao iniciar a comunicação lê a versão do firmware e a configuração
    atual; depois teclado e sequências livres (F1… = configuração de produção à mão).
    **Folha de engenharia**: configuração início × final, cada comando com resposta e
    tempo, erros, DS pendente.
  - *Produção* (procedimento de configuração e teste; **teclado, F1… e o botão DS
    desabilitados**): **Iniciar procedimento** executa tudo sozinho — lê firmware e
    configuração → DF → DS → RPS500 → RTS500 → DS → R → move o pan a +20° e −20° e depois
    o tilt a +20° e −20°, conferindo cada posição → novo reset (R) → confere resolução 42,631579"/contagem, PN −14186,
    PX 14186, TN −7599, TX 2533 e RPS/RTS 500 — e abre a **folha de resultados**
    com APROVADO/REPROVADO; as verificações principais vêm primeiro.
  - **Dados do pan-tilt** (modelo/PN, nº de série) e **Responsável (opcional)**
    (operador, IF) ficam à esquerda; data e hora entram sozinhas na folha.
  - As duas folhas podem ser só visualizadas ou salvas em **PDF**.
- **Porta**: COM do conversor RS-485, 9600 baud, 8-N-1, sem controle de fluxo
  (padrão de fábrica). **Iniciar / Parar comunicação.**
- **Comunicação**: tudo que passa no barramento, no formato do Docklight
  (`dd/mm/aaaa hh:mm:ss.mmm [TX] - RPS<CR><LF>`), em abas ASCII / HEX / Decimal / Binário.
- **Teclado**: digite o comando e tecle Enter — vai com `<CR><LF>`.
- **Sequências de envio**: F1–F5 = procedimento PTC (RTS500, RPS500, RTS, RPS, DS); ▶ ou F1..F12 envia; `?` na sequência = valor digitado na hora; Limpar todas / Restaurar padrão
- **Ajuda > Comandos ASCII do PTU-D300E** (Ctrl+H): só os comandos com fonte confirmada, cada um com exemplo e fonte
  (`RPS?`, `PNU? PXU?`). Nova, editar, excluir, reordenar.
- **GRAVAR NO PTU (DS)** e **PARAR (H / Esc)** sempre à vista. DS, DF e R pedem confirmação.
- **Log em arquivo** `PTU-D300E_<série>_<data>.txt`, no mesmo formato da tela.
- **Projeto `.ptcfg`** (JSON): porta + sequências. Novo, Abrir, Salvar, Salvar como.
  Arquivos da 0.2 abrem com a tabela antiga convertida numa sequência.

```bash
python -m commbench.ptu [projeto.ptcfg]
python build/make_portable.py --ptu        # zip portátil PAN-TILT-CONFIG
python build/make_logo_ptconfig.py         # regenera a logo
python build/installer_ptu/make_installer.py   # instalador .exe + partes < 4 MB
```

### Baixar o PAN-TILT CONFIG

- Instalador Windows 10/11 64 bits: [`releases/0.7.1/PAN-TILT-CONFIG-Setup-0.7.1.exe`](releases/0.7.1/PAN-TILT-CONFIG-Setup-0.7.1.exe)
  (SHA-256 em `releases/0.7.1/SHA256.txt`).
- Procedimento de configuração e teste (PTC rev. 06, ABNT, modo produção):
  [PDF](docs/procedimento/PTC_CONFIGURACAO-TESTE_PTU-D300E_PAN-TILT-CONFIG.pdf) ·
  [Word](docs/procedimento/PTC_CONFIGURACAO-TESTE_PTU-D300E_PAN-TILT-CONFIG.docx).
- Procedimento de instalação pelo instalador .exe (PI rev. 00, ABNT):
  [PDF](docs/procedimento/PI_INSTALACAO_PAN-TILT-CONFIG.pdf) ·
  [Word](docs/procedimento/PI_INSTALACAO_PAN-TILT-CONFIG.docx)
  (gerado por `build/procedimento/make_doc_instalacao.js <saida.docx> <versão> <sha256> <nº de partes>`).

### Instalador do PAN-TILT CONFIG

`build/installer_ptu/make_installer.py` gera, no Linux, `dist/PAN-TILT-CONFIG-Setup-<versão>.exe`
(NSIS, Modern UI 2, em português) a partir da pasta da versão portátil e do procedimento
PDF. Precisa de `makensis` (pacote `nsis`) e `x86_64-w64-mingw32-gcc` (pacote
`gcc-mingw-w64-x86-64`).

- Assistente com boas-vindas, termos de uso, componentes (programa, procedimento PDF,
  atalho na Área de Trabalho, associação `.ptcfg`), pasta e conclusão (abrir o programa,
  abrir o procedimento).
- Instala em `C:\Program Files\PAN-TILT CONFIG` para todos os usuários, com atalhos no
  menu Iniciar (programa, procedimento, "Verificar instalação", desinstalar) e registro
  em Configurações › Aplicativos (versão, tamanho, ícone, desinstalação silenciosa `/S`).
- Uma versão anterior é desinstalada antes; a senha da engenharia e as preferências
  (HKCU) ficam.
- O programa abre por `runtime\PAN-TILT CONFIG.exe`, um lançador nativo (ícone, versão)
  que carrega o Python embutido: na barra de tarefas aparece "PAN-TILT CONFIG", não
  "pythonw".
- `dist/instalador-partes/`: o mesmo `.exe` em zips menores que 4 MB, com
  `JUNTAR-E-INSTALAR.bat`, que junta, confere o SHA-256 e abre o instalador.
- O instalador não tem assinatura digital: o Windows SmartScreen pede "Mais informações ›
  Executar assim mesmo".

Testado de ponta a ponta contra o PAN-TILT-SIMULATOR (`tests/test_ptu_vs_simulator.py`,
roda se o simulador estiver em `../pan-tilt-simulator`).

## Versão portátil (sem instalar)

```bash
python build/make_portable.py
```

Gera `dist/CommBench-<versão>-portatil-win64.zip` (roda em qualquer SO; junta o
Python oficial para Windows e as bibliotecas). No Windows: descompactar e clicar
em `CommBench.bat`. `Autoteste.bat` verifica se tudo funciona.

## Desenvolvimento

```bash
pip install -e ".[dev]"
python -m commbench          # abre a interface
pytest                       # testes
```

Para testar sem hardware, use a porta `loop://` (eco) ou um par de portas
virtuais com0com.

## Estrutura

```
src/commbench/core/        sessão, buffer, relógio de alta resolução (sem Qt)
src/commbench/transports/  meios de comunicação (serial; TCP/UDP/HID nas próximas fases)
src/commbench/protocol/    sintaxe de sequências, checksums/CRCs, formatação
src/commbench/gui/         interface PySide6 e tema azul-marinho/laranja
build/                     PyInstaller, Inno Setup, ícones, script de build
```
