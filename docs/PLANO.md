# Plano de desenvolvimento — Terminal/Analisador de Comunicação (inspirado no Docklight)

Nome provisório: **CommBench**

---

## 0. Decisões tomadas

| # | Decisão | Data |
|---|---|---|
| D1 | Linguagem: **Python** (desktop, PySide6) | 2026-12-14 |
| D2 | IHM nas cores **azul-marinho e laranja** (ver seção 10) | 2026-12-14 |
| D3 | **Instalador que deixa o programa pronto para uso**, sem instalar Python (ver seção 11) | 2026-12-14 |
| D4 | Plataforma alvo: **somente Windows 10/11 x64** | 2026-12-14 |
| D5 | Cores do mockup aprovadas | 2026-12-14 |

**Status:** Fase 1 implementada em `/home/user/commbench` (38 testes passando; instalador
Windows configurado, falta compilar numa máquina Windows ou no GitHub Actions).

Mockup da tela: `mockup_ihm.html` / `mockup_ihm.png`.

---

## 1. Decisão de tecnologia: Python ou HTML?

| Requisito | HTML puro (Web Serial / WebHID) | Python (desktop) |
|---|---|---|
| COM: baud, paridade, stop, fluxo | Sim (Web Serial) | Sim (pyserial) |
| Baud fora do padrão | Depende do driver/navegador | Sim (Windows e Linux) |
| RTS/DTR, CTS/DSR/DCD/RI, Break | Parcial (setSignals/getSignals) | Sim |
| Sniffer com 2 COM simultâneas | Possível, mas frágil | Sim |
| TCP **servidor** | **Não** (navegador não abre socket de escuta) | Sim |
| UDP | **Não** | Sim |
| USB HID genérico | Sim (WebHID, só Chrome/Edge) | Sim (hidapi) |
| Linha de comando / bancada | **Não** | Sim |
| Scripts, arquivos, relatórios | Limitado | Sim |
| Só Chrome/Edge, exige HTTPS/localhost | Sim | Não se aplica |

**Recomendação: Python 3.11+ com PySide6 (Qt)** como aplicação desktop.
TCP servidor, UDP e execução por linha de comando eliminam o HTML puro.

Alternativa híbrida (se quiser interface web): backend Python (asyncio + FastAPI/WebSocket)
e frontend HTML. Mais peças para manter; só vale se houver acesso remoto à bancada.

### Pilha proposta
- **GUI:** PySide6 (Qt 6) — tabelas, docks, atalhos, impressão (QPrinter) prontos.
- **Serial:** pyserial (+ pyserial `list_ports`).
- **TCP/UDP:** `socket`/`asyncio` da biblioteca padrão.
- **HID:** `hidapi` (pacote `hid` ou `hidapi`).
- **CRC:** implementação própria, por tabela e parametrizada (modelo Rocksoft: width, poly, init, refin, refout, xorout) — sem dependência externa e testável contra vetores conhecidos.
- **Projeto:** JSON (extensão própria, ex. `.cbp`); importador opcional de `.ptp` numa fase posterior.
- **Scripts:** Python (substitui o VBScript), com API própria exposta ao script.
- **Empacotamento:** PyInstaller (exe único no Windows).
- **Testes:** pytest + portas virtuais (com0com no Windows, `socat` no Linux) + loopback TCP/UDP.

> Observação: a cota do Context7 acabou nesta sessão, então os detalhes de API de
> pyserial/hidapi/PySide6 citados aqui vêm do meu conhecimento e não foram
> conferidos na documentação atual. Validar no início da Fase 1 (spike).

---

## 2. Arquitetura

```
┌──────────────────────────── GUI (PySide6) ────────────────────────────┐
│ Config. canal │ Monitor (ASCII/HEX/DEC/BIN) │ Send Seq │ Receive Seq │ Sinais │
└───────────────┬──────────────────────────────────────────────┬────────┘
                │ sinais Qt (thread-safe)                       │
┌───────────────▼──────────────── CORE (sem Qt) ───────────────▼────────┐
│ SessionManager ── modo: Terminal | Sniffer | Simulador                │
│   ├─ Channel A / Channel B  (interface abstrata Transport)            │
│   ├─ FrameBuilder (montagem de pacotes, timeout entre bytes)          │
│   ├─ SendEngine  (sequências, parâmetros, periódico, checksum)        │
│   ├─ MatchEngine (receive seq., coringas, verificação CRC, ações)     │
│   ├─ EventBus    (dados, comentários, alertas, snapshots)             │
│   └─ Loggers     (TXT ASCII/HEX, HTML)                                │
└───────────────┬───────────────────────────────────────────────────────┘
┌───────────────▼──── TRANSPORTS (uma thread de leitura cada) ──────────┐
│ SerialTransport │ TcpClient │ TcpServer │ UdpTransport │ HidTransport │
└───────────────────────────────────────────────────────────────────────┘
        Script API (Python)  ◄──  CLI (commbench run projeto.cbp script.py)
```

Princípios:
- **Core independente de Qt** → o mesmo motor roda na GUI e na linha de comando (modo headless).
- Cada transporte implementa: `open() close() write(bytes) on_data(cb) set_signals() get_signals() send_break()`.
  Métodos que não se aplicam (ex. sinais no TCP) levantam `NotSupported` e a GUI desabilita os controles.
- Timestamp capturado **na thread de leitura** com `time.perf_counter_ns()` ancorado a `time.time()` na abertura → precisão de ms real.
- Dados guardados num **ring buffer** de registros `(ts, canal, direção, bytes)`; a visualização é só uma vista desse buffer (permite trocar formato sem perder nada, e o snapshot é uma fatia dele).

---

## 3. Modelo de dados (projeto)

```json
{
  "version": 1,
  "mode": "terminal",            // terminal | sniffer | simulator
  "channels": {
    "A": {"type": "serial", "port": "COM3", "baud": 115200, "bits": 8,
          "parity": "N", "stop": 1, "flow": "none"},
    "B": null
  },
  "framing": {"inter_byte_timeout_ms": 20, "max_len": 1024},
  "send_sequences": [
    {"name": "Ler registro", "hotkey": "F2",
     "data": "01 03 ?{addr:u16be} 00 01 ${crc16_modbus}",
     "repeat": {"mode": "periodic", "interval_ms": 500, "count": 0}}
  ],
  "receive_sequences": [
    {"name": "Resposta OK", "pattern": "01 03 02 ?? ?? ${crc16_modbus}",
     "verify_crc": true,
     "actions": [{"type": "send", "seq": "Ack"}, {"type": "comment", "text": "OK"}]}
  ],
  "checksums": {"meu_crc": {"width": 16, "poly": "0x1021", "init": "0xFFFF",
                            "refin": false, "refout": false, "xorout": "0x0000"}},
  "log": {"enabled": true, "format": ["txt_hex", "html"], "path": "logs/"}
}
```

### Sintaxe das sequências (mistura de formatos)
| Exemplo | Significado |
|---|---|
| `"AT+RST"` | texto ASCII (com escapes `\r \n \x1B`) |
| `0x1A FF 01` | HEX |
| `#255 #10` | decimal (`d` colidiria com bytes HEX como `D2`) |
| `%10100101` | binário (`b` colidiria com bytes HEX como `B1`) |
| `?{nome:u16be}` | parâmetro digitado na hora do envio (tipos u8/u16/u32, le/be, str) |
| `${crc16_modbus}` / `${crc16_modbus:2..-1}` | checksum calculado sobre a faixa indicada |
| `??` (só recepção) | coringa de 1 byte; `*` = 0..N bytes |

Um parser único (tokenizador → lista de segmentos) atende envio e recepção.

---

## 4. Funcionalidades × módulos

| # | Funcionalidade | Módulo | Fase |
|---|---|---|---|
| 1 | COM (RS232/422/485 via conversor, USB-serial, virtual) | `SerialTransport` | 1 |
| 1 | Baud não padrão, bits, paridade, stop, RTS/CTS, Xon/Xoff | `SerialTransport` | 1 |
| 1 | Sinais RTS/DTR (acionar), CTS/DSR/DCD/RI (ler por polling ~50 ms), Break | `SerialTransport` + painel Sinais | 1 |
| 1 | TCP cliente/servidor | `TcpClient`, `TcpServer` | 2 |
| 1 | UDP | `UdpTransport` | 2 |
| 1 | USB HID genérico (VID/PID, report ID, tamanho do report) | `HidTransport` | 4 |
| 2 | Terminal | `SessionManager` | 1 |
| 2 | Sniffer 2 portas (lado A/B separados por cor/coluna) | `SessionManager` modo sniffer | 3 |
| 2 | Simulador (responde via receive seq.) | `MatchEngine` + ação `send` | 3 |
| 3 | Send sequences: clique, atalho, formatos mistos, parâmetros | `SendEngine`, parser | 1–2 |
| 3 | Envio periódico/repetido | `SendEngine` (QTimer / thread) | 2 |
| 3 | CRC-16 Modbus, CRC-CCITT, CRC-32, soma, XOR, personalizado | `checksum.py` | 2 |
| 4 | Receive sequences com coringas | `MatchEngine` | 3 |
| 4 | Ações: resposta, comentário, beep, parar, snapshot | `MatchEngine` + `EventBus` | 3 |
| 4 | Verificação de CRC na recepção | `MatchEngine` | 3 |
| 5 | ASCII/HEX/DEC/BIN simultâneos | `MonitorView` (modelo Qt virtual) | 1 |
| 5 | Timestamp ms, cores TX/RX, comentários | `MonitorView` | 1 |
| 5 | Snapshot (N bytes/ms antes e depois do evento) | `RingBuffer` | 3 |
| 6 | Log TXT (ASCII/HEX) e HTML | `Loggers` | 2 |
| 6 | Projeto salvo/aberto | `project.py` (JSON) | 2 |
| 6 | Impressão e exportação (PDF/HTML/CSV) | `QPrinter` / exportadores | 4 |
| 7 | Scripts Python | `scripting/api.py` | 5 |
| 7 | Enviar e esperar com timeout → PASSOU/FALHOU | `api.send_and_wait()` | 5 |
| 7 | Laços, condições, ensaio longo | (o próprio Python) | 5 |
| 7 | Arquivos e relatórios automáticos (HTML/CSV) | `scripting/report.py` | 5 |
| 7 | Diálogos ao operador | `api.ask() / api.message()` | 5 |
| 7 | Linha de comando | `commbench` CLI (headless) | 5 |

---

## 5. Fases (roadmap)

### Fase 0 — Spike (2–3 dias)
- Validar pyserial: baud não padrão no Windows e no Linux, leitura de CTS/DSR/RI/DCD, Break.
- Validar hidapi com um dispositivo real (ex. STM32 com USB HID custom).
- Medir latência/jitter do timestamp com loopback (com0com/socat).
- Protótipo do MonitorView com 1 milhão de linhas (modelo virtual, sem travar).

### Fase 1 — Terminal serial (MVP) (2 semanas)
- Estrutura do repositório, core sem Qt, `Transport` abstrato, `SerialTransport`.
- Janela principal: config da porta, painel de sinais, monitor multi-formato com timestamp e cores.
- Envio manual ASCII/HEX; parser de sequências básico.
- **Entrega:** substitui um terminal serial simples no dia a dia.

### Fase 2 — Sequências, rede e persistência (2 semanas)
- Lista de send sequences (clique, atalhos F1–F12/Ctrl+n), parâmetros, envio periódico.
- Biblioteca de checksums + testes com vetores de referência (`"123456789"` → CRC-16/MODBUS = 0x4B37, CRC-16/CCITT-FALSE = 0x29B1, CRC-32 = 0xCBF43926).
- TCP cliente/servidor e UDP.
- Projeto JSON, log TXT/HTML com rotação de arquivo.

### Fase 3 — Recepção, sniffer e simulador (2 semanas)
- MatchEngine (máquina de estados sobre o fluxo, com coringas e CRC).
- Ações (send, comment, beep, stop, snapshot).
- Modo sniffer (2 canais, visão lado a lado ou intercalada por tempo).
- Modo simulador (receive seq. → resposta automática), com exemplo Modbus RTU escravo.

### Fase 4 — HID, impressão, acabamento (1–2 semanas)
- HidTransport (enumeração, report ID, input/output/feature reports).
- Impressão, exportação PDF/CSV, temas, preferências.
- Instalador (PyInstaller + Inno Setup).

### Fase 5 — Scripting e automação (2–3 semanas)
- API de script, editor com destaque de sintaxe, botão Executar/Parar, console.
- `send_and_wait`, relatórios, diálogos, modo headless pela CLI com código de saída (0 = passou, 1 = falhou).

**Total estimado:** ~10–12 semanas para um desenvolvedor.

---

## 6. API de script (rascunho)

```python
# teste_producao.py
from commbench import session, ask, report

dev = session.channel("A")
r = report.new("Teste de produção", serial=ask("Nº de série do equipamento:"))

dev.send_seq("Reset")
ok = dev.wait_for("READY\r\n", timeout=2.0)
r.check("Boot", ok)

for addr in range(0x10, 0x20):
    resp = dev.send_and_wait(f"01 03 {addr:04X} 0001 ${{crc16_modbus}}",
                             expect="01 03 02 ?? ?? ${crc16_modbus}",
                             timeout=0.5)
    r.check(f"Registro 0x{addr:04X}", resp is not None, detail=resp)

r.save("relatorios/")          # HTML + CSV
raise SystemExit(0 if r.passed else 1)
```

CLI:
```bash
commbench run bancada.cbp teste_producao.py --port A=COM7 --report out/ --headless
```

---

## 7. Estrutura do repositório

```
commbench/
├─ pyproject.toml
├─ src/commbench/
│  ├─ core/        session.py ringbuffer.py framing.py events.py
│  ├─ transports/  base.py serial_t.py tcp_t.py udp_t.py hid_t.py
│  ├─ protocol/    parser.py checksum.py matcher.py
│  ├─ io/          project.py log_txt.py log_html.py export.py
│  ├─ scripting/   api.py report.py runner.py
│  ├─ gui/         main_window.py monitor_view.py send_panel.py
│  │               receive_panel.py signals_panel.py dialogs/
│  └─ cli.py
├─ tests/          test_checksum.py test_parser.py test_matcher.py test_transports_loopback.py
└─ examples/       modbus_rtu_slave.cbp at_commands.cbp scripts/
```

---

## 8. Riscos e cuidados

| Risco | Mitigação |
|---|---|
| Sniffer com 2 portas: bytes de A e B fora de ordem temporal | Timestamp na thread de leitura; buffer de leitura pequeno; avisar que a precisão depende do driver (FTDI: ajustar latency timer para 1 ms) |
| RS485 half-duplex: controle de direção por RTS | Opção "RTS ativo durante TX" com atraso configurável (alguns conversores fazem sozinhos) |
| GUI travando com fluxo alto (ex. 921600 bps contínuo) | Atualização da tela em lotes a cada 50 ms; modelo virtual; limite do ring buffer |
| Baud não padrão não suportado pelo driver | Detectar erro na abertura e informar claramente |
| HID: Windows bloqueia teclado/mouse | Documentar que só HID genérico (vendor-defined) é suportado |
| Escopo grande | Fases com entrega utilizável ao fim de cada uma |
| Compatibilidade com `.ptp` | Formato próprio; importador `.ptp` só se houver arquivos reais para engenharia reversa do formato |

---

## 9. Próximos passos sugeridos
1. Confirmar SO alvo (Windows? Linux? ambos) e licença (PySide6 é LGPL — compatível com uso comercial em distribuição dinâmica, como o PyInstaller onedir).
2. Criar o repositório com a estrutura acima e o CI (pytest + ruff).
3. Executar a Fase 0 (spike) com o hardware disponível na bancada.

---

## 10. Identidade visual (D2: azul-marinho + laranja)

Tema escuro aplicado via **QSS** (folha de estilo do Qt) num arquivo único
`gui/theme/navy_orange.qss` + paleta `QPalette`, para que todos os widgets
(inclusive diálogos e menus nativos) fiquem coerentes.

| Papel | Cor | Contraste sobre o fundo |
|---|---|---|
| Fundo principal / monitor | `#0B1A30` (azul-marinho escuro) | — |
| Painéis | `#12284A` | — |
| Painel destacado / botões | `#183462` | — |
| Bordas | `#24477A` | — |
| Texto | `#E6EDF5` | 14,8 : 1 |
| **Laranja (destaque, ação principal, TX)** | `#FF8C1A` | 7,5 : 1 |
| Laranja claro (hover, atalhos) | `#FFA64D` | — |
| Azul claro (RX) | `#7CC4FF` | 9,3 : 1 |
| Texto secundário / timestamp | `#8A9BB5` | 6,2 : 1 |
| Comentários do operador | `#F5D76E` | 12,3 : 1 |
| OK / CRC válido | `#4ADE80` | 10,0 : 1 |
| Erro / CRC inválido / exceção | `#FF5C5C` | 5,8 : 1 |

Todas as cores de texto passam o mínimo WCAG AA (4,5 : 1).
Regras: **laranja = o que o PC envia e as ações principais**; **azul claro = o que chega do equipamento**.
No sniffer: lado A em laranja, lado B em azul claro. LEDs de sinais acesos em laranja.
O tema fica isolado num arquivo, então um tema claro (para impressão ou ambiente iluminado) pode ser adicionado depois sem mexer no código.

---

## 11. Instalador pronto para uso (D3)

Objetivo: o técnico executa **um único `Setup.exe`**, clica em "Avançar" e o programa já abre funcionando — sem instalar Python, bibliotecas ou configurar nada.

### Windows (principal)
1. **PyInstaller** em modo `onedir` (inicia mais rápido que `onefile` e não é tão barrado por antivírus), contendo Python, PySide6, pyserial, hidapi e o tema.
2. **Inno Setup** gera `CommBench-Setup-x.y.z.exe`, que faz:
   - instalação em `Program Files\CommBench` (ou por usuário, sem admin, se escolhido);
   - atalhos no Menu Iniciar e na Área de Trabalho;
   - associação do arquivo de projeto `.cbp` (duplo clique abre o projeto);
   - comando `commbench` no PATH (opcional) para uso na bancada pela linha de comando;
   - pasta de exemplos (Modbus RTU, comandos AT, script de teste de produção) em `Documentos\CommBench`;
   - **opcional:** instalação de drivers de portas virtuais (com0com) para testes sem hardware;
   - desinstalador que mantém os projetos e logs do usuário.
3. **Assinatura de código** (certificado Authenticode) para evitar o alerta do SmartScreen — recomendável para distribuição fora da empresa.
4. **Primeira execução:** cria um projeto padrão, detecta as portas COM disponíveis e abre direto no modo Terminal.

### Linux (se for alvo)
- Pacote `.deb` (e/ou AppImage) com regra **udev** e adição do usuário ao grupo `dialout`, para acessar `/dev/ttyUSB*` e HID sem `sudo`.

### Build automatizado
- Script `build/make_installer.py` (ou CI no GitHub Actions com runner Windows) gera o instalador a cada versão (tag `vX.Y.Z`).
- Teste de fumaça do instalador: instalar numa VM Windows limpa, abrir, conectar numa porta virtual e enviar/receber.

### Impacto no cronograma
- Fase 1 já gera um instalador básico (para testar cedo na máquina da bancada).
- Fase 4 completa associação de arquivo, exemplos, drivers opcionais e assinatura.
