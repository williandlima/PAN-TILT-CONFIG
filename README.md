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

## CommBench PTU — versão simples para o FLIR PTU-D300E

![CommBench PTU](docs/screenshot_ptu.png)

Terminal ASCII: mostra tudo que passa no barramento (TX laranja, RX azul,
erros `!` em vermelho, hora em ms) e tem um painel com os comandos mais usados
do PTU (posição em contagens ou graus, velocidade, aceleração, limites, modo,
reset, salvar/restaurar padrões, seleção de unidade RS-485). Graus só depois de
ler `PR`/`TR` do próprio equipamento: nenhuma resolução fica fixa no código.

```bash
python -m commbench.ptu
python build/make_portable.py --ptu     # zip portátil só com a versão PTU
```

Testada de ponta a ponta contra o PAN-TILT-SIMULATOR
(`tests/test_ptu_vs_simulator.py`, roda se o simulador estiver em `../pan-tilt-simulator`).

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
