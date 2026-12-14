"""CommBench PTU — janela única: terminal ASCII + painel de comandos do PTU-D300E."""

import html
import json
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QIntValidator, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
                               QStyle, QVBoxLayout, QWidget)

from commbench import __version__
from commbench.core.clock import format_ts, now
from commbench.core.records import Direction
from commbench.core.session import Session
from commbench.gui import theme
from commbench.gui.send_bar import HistoryLineEdit
from commbench.gui.widgets import Panel, section_title
from commbench.ptu.dpcl import LineAssembler, ResponseTracker, to_text
from commbench.transports.serial_t import SerialConfig, SerialTransport, list_serial_ports

APP_TITLE = "CommBench PTU"
TERMINATORS = {"Espaço (padrão PTU)": " ", "CR": "\r", "LF": "\n", "CR+LF": "\r\n"}
BAUDS = ["9600", "19200", "38400", "57600", "115200", "4800", "2400"]
ASSETS = Path(__file__).resolve().parent.parent / "assets"


class PtuWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE} {__version__} — FLIR PTU-D300E")
        self.resize(1200, 760)
        self.session = Session()
        self.tracker = ResponseTracker()
        self.rx_lines = LineAssembler()
        self.settings = QSettings("CommBench", "PTU")

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._topbar())
        body = QHBoxLayout()
        body.setContentsMargins(8, 8, 8, 8)
        body.setSpacing(8)
        body.addWidget(self._terminal(), 1)
        body.addWidget(self._controls())
        root.addLayout(body, 1)
        self.setCentralWidget(central)
        self.status = QLabel()
        self.statusBar().addWidget(self.status)
        self.counters = QLabel()
        self.statusBar().addPermanentWidget(self.counters)

        for key, fn in (("F5", self.toggle_connection), ("Esc", lambda: self.send("H")),
                        ("Ctrl+L", self.clear), ("Ctrl+S", self.save_log)):
            a = QAction(self)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(fn)
            self.addAction(a)

        self.timer = QTimer(self, interval=40, timeout=self._tick)
        self.timer.start()
        self.poll_timer = QTimer(self, interval=1000, timeout=lambda: self.send("PP TP", quiet=True))
        self._load_settings()
        self._update_state()
        self._log_info(f"{APP_TITLE} {__version__} pronto. Escolha a porta, 9600 baud, e clique em Conectar.")

    # ------------------------------------------------------------ construção
    def _topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 8, 12, 8)
        logo = QLabel(f'Comm<span style="color:{theme.ORANGE}">Bench</span> PTU')
        logo.setObjectName("Logo")
        lay.addWidget(logo)
        lay.addWidget(QLabel("Porta"))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumWidth(150)
        self.port.setToolTip("Porta COM do conversor RS-232/RS-485.\n"
                             "Também aceita socket://IP:porta para Ethernet/TCP.")
        lay.addWidget(self.port)
        refresh = QPushButton()
        refresh.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        refresh.setToolTip("Atualizar lista de portas")
        refresh.clicked.connect(self._refresh_ports)
        lay.addWidget(refresh)
        lay.addWidget(QLabel("Baud"))
        self.baud = QComboBox()
        self.baud.setEditable(True)
        self.baud.addItems(BAUDS)
        self.baud.setValidator(QIntValidator(300, 1_000_000, self))
        self.baud.setToolTip("Padrão de fábrica do PTU: 9600 8N1")
        lay.addWidget(self.baud)
        self.connect_btn = QPushButton("●  Conectar")
        self.connect_btn.setObjectName("Primary")
        self.connect_btn.setMinimumWidth(130)
        self.connect_btn.clicked.connect(self.toggle_connection)
        lay.addWidget(self.connect_btn)
        lay.addStretch(1)
        self.show_time = QCheckBox("Hora")
        self.show_time.setChecked(True)
        lay.addWidget(self.show_time)
        clear = QPushButton("Limpar")
        clear.clicked.connect(self.clear)
        save = QPushButton("Salvar log…")
        save.clicked.connect(self.save_log)
        lay.addWidget(clear)
        lay.addWidget(save)
        self._refresh_ports()
        return bar

    def _terminal(self) -> QWidget:
        panel = Panel()
        panel.body.addWidget(section_title("Barramento (tudo que passa na linha)"))
        self.term = QPlainTextEdit()
        self.term.setObjectName("Monitor")
        self.term.setReadOnly(True)
        self.term.setMaximumBlockCount(50_000)
        self.term.setFont(theme.mono_font(11))
        panel.body.addWidget(self.term, 1)
        row = QHBoxLayout()
        self.input = HistoryLineEdit()
        self.input.setFont(theme.mono_font(11))
        self.input.setPlaceholderText("Comando ASCII, ex.: PP1000 TP-500   (Enter envia, ↑↓ histórico)")
        self.input.returnPressed.connect(self._send_input)
        self.term_combo = QComboBox()
        self.term_combo.addItems(list(TERMINATORS))
        self.term_combo.setToolTip("Final acrescentado a cada envio. O PTU aceita espaço, CR ou LF.")
        self.send_btn = QPushButton("Enviar")
        self.send_btn.setObjectName("Primary")
        self.send_btn.clicked.connect(self._send_input)
        row.addWidget(self.input, 1)
        row.addWidget(self.term_combo)
        row.addWidget(self.send_btn)
        panel.body.addLayout(row)
        return panel

    def _cmd_btn(self, label: str, cmd: str, tip: str, confirm: str = "", obj: str = "") -> QPushButton:
        b = QPushButton(label)
        b.setToolTip(f"{tip}\nEnvia: {cmd}")
        if obj:
            b.setObjectName(obj)

        def go() -> None:
            if confirm and QMessageBox.question(self, APP_TITLE, confirm) != QMessageBox.StandardButton.Yes:
                return
            self.send(cmd)
        b.clicked.connect(go)
        self._needs_link.append(b)
        return b

    def _controls(self) -> QWidget:
        self._needs_link: list[QWidget] = []
        panel = Panel()

        # --- posição atual
        panel.body.addWidget(section_title("Posição"))
        grid = QGridLayout()
        self.pan_lbl = QLabel("—")
        self.tilt_lbl = QLabel("—")
        self.res_lbl = QLabel("Resolução: clique em Ler resolução")
        self.res_lbl.setObjectName("Muted")
        self.res_lbl.setWordWrap(True)
        for lbl in (self.pan_lbl, self.tilt_lbl):
            lbl.setFont(theme.mono_font(12))
        grid.addWidget(QLabel("Pan"), 0, 0)
        grid.addWidget(self.pan_lbl, 0, 1)
        grid.addWidget(QLabel("Tilt"), 1, 0)
        grid.addWidget(self.tilt_lbl, 1, 1)
        grid.addWidget(self.res_lbl, 2, 0, 1, 2)
        panel.body.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(self._cmd_btn("Ler posição", "PP TP", "Consulta a posição atual dos dois eixos"))
        row.addWidget(self._cmd_btn("Ler resolução", "PR TR", "Segundos de arco por contagem — habilita graus"))
        panel.body.addLayout(row)
        self.poll = QCheckBox("Ler posição a cada 1 s")
        self.poll.setToolTip("Envia PP TP periodicamente (aparece no barramento)")
        self.poll.toggled.connect(lambda on: self.poll_timer.start() if on else self.poll_timer.stop())
        panel.body.addWidget(self.poll)
        self._needs_link.append(self.poll)

        # --- mover
        panel.body.addWidget(section_title("Mover"))
        form = QFormLayout()
        self.unit = QComboBox()
        self.unit.addItems(["contagens", "graus"])
        self.unit.currentTextChanged.connect(self._unit_changed)
        self.pan_in = QDoubleSpinBox()
        self.tilt_in = QDoubleSpinBox()
        for sp in (self.pan_in, self.tilt_in):
            sp.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            sp.setRange(-1_000_000, 1_000_000)
            sp.setDecimals(0)
        form.addRow("Unidade", self.unit)
        form.addRow("Pan", self.pan_in)
        form.addRow("Tilt", self.tilt_in)
        panel.body.addLayout(form)
        row = QHBoxLayout()
        go = QPushButton("Ir (PP/TP)")
        go.setObjectName("Primary")
        go.setToolTip("Move os dois eixos para a posição absoluta")
        go.clicked.connect(self._go)
        self._needs_link.append(go)
        row.addWidget(go)
        row.addWidget(self._cmd_btn("Ir para 0, 0", "PP0 TP0", "Posição zero nos dois eixos"))
        panel.body.addLayout(row)
        halt = self._cmd_btn("■  PARAR (H)", "H", "Para os dois eixos imediatamente (tecla Esc)", obj="Danger")
        halt.setMinimumHeight(36)
        panel.body.addWidget(halt)

        # --- velocidade
        panel.body.addWidget(section_title("Velocidade e aceleração (contagens/s)"))
        g = QGridLayout()
        self.ps = QSpinBox()
        self.ts = QSpinBox()
        self.pa = QSpinBox()
        self.ta = QSpinBox()
        for sp in (self.ps, self.ts, self.pa, self.ta):
            sp.setRange(0, 1_000_000)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        g.addWidget(QLabel("PS"), 0, 0)
        g.addWidget(self.ps, 0, 1)
        g.addWidget(QLabel("TS"), 0, 2)
        g.addWidget(self.ts, 0, 3)
        g.addWidget(QLabel("PA"), 1, 0)
        g.addWidget(self.pa, 1, 1)
        g.addWidget(QLabel("TA"), 1, 2)
        g.addWidget(self.ta, 1, 3)
        panel.body.addLayout(g)
        row = QHBoxLayout()
        apply_btn = QPushButton("Aplicar")
        apply_btn.clicked.connect(lambda: self.send(
            f"PS{self.ps.value()} TS{self.ts.value()} PA{self.pa.value()} TA{self.ta.value()}"))
        apply_btn.setToolTip("Envia PS, TS, PA e TA")
        self._needs_link.append(apply_btn)
        row.addWidget(apply_btn)
        row.addWidget(self._cmd_btn("Ler", "PS TS PA TA", "Consulta velocidade e aceleração"))
        panel.body.addLayout(row)

        # --- configuração
        panel.body.addWidget(section_title("Configuração"))
        g = QGridLayout()
        buttons = [
            ("Feedback terso", "FT", "Respostas curtas: * <valor>", ""),
            ("Feedback verboso", "FV", "Respostas com frase (padrão de fábrica)", ""),
            ("Eco liga", "EE", "PTU repete cada comando recebido", ""),
            ("Eco desliga", "ED", "PTU não repete os comandos", ""),
            ("Limites fábrica", "LE", "Usa os limites de curso de fábrica", ""),
            ("Limites usuário", "LU", "Usa os limites de usuário (PNU/PXU/TNU/TXU)", ""),
            ("Sem limites", "LD", "DESLIGA os limites de curso", "Desligar os limites de curso?\n"
             "O pan-tilt poderá ir até o batente mecânico."),
            ("Ler limites", "PN PX TN TX", "Consulta os limites de curso vigentes", ""),
            ("Modo posição", "CI", "Controle por posição (padrão)", ""),
            ("Modo velocidade", "CV", "Gira continuamente na velocidade PS/TS", ""),
            ("Versão", "V", "Versão do firmware", ""),
            ("Aguardar (A)", "A", "Responde só quando o movimento terminar", ""),
            ("Reset (R)", "R", "Recalibra os eixos — O PAN-TILT VAI SE MOVER",
             "Executar o reset? O pan-tilt vai se mover até os batentes para recalibrar."),
            ("Salvar padrões", "DS", "Grava a configuração atual na memória do PTU",
             "Gravar a configuração atual como padrão de inicialização do PTU?"),
            ("Restaurar salvos", "DR", "Volta para a configuração salva", ""),
            ("Padrão de fábrica", "DF", "Volta TODA a configuração para a de fábrica",
             "Restaurar TODA a configuração de fábrica do PTU?"),
        ]
        for i, (label, cmd, tip, confirm) in enumerate(buttons):
            g.addWidget(self._cmd_btn(label, cmd, tip, confirm), i // 2, i % 2)
        panel.body.addLayout(g)

        # --- RS-485
        panel.body.addWidget(section_title("Rede RS-485 (vários PTUs)"))
        row = QHBoxLayout()
        self.unit_id = QSpinBox()
        self.unit_id.setRange(0, 127)
        self.unit_id.setPrefix("_")
        self.unit_id.setToolTip("Endereço da unidade (0 = todas)")
        sel = QPushButton("Selecionar unidade")
        sel.setToolTip("Envia _<n>: as próximas mensagens vão para essa unidade")
        sel.clicked.connect(lambda: self.send(f"_{self.unit_id.value()}"))
        self._needs_link.append(sel)
        row.addWidget(self.unit_id)
        row.addWidget(sel, 1)
        panel.body.addLayout(row)
        panel.body.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(400)
        return scroll

    # ------------------------------------------------------------ ações
    def toggle_connection(self) -> None:
        if self.session.is_open:
            self.poll.setChecked(False)
            self.session.close()
        else:
            port = self.port.currentText().strip()
            cfg = SerialConfig(port=port, baud=int(self.baud.currentText() or 9600), gap_ms=5)
            try:
                self.session.open(SerialTransport(cfg))
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Não foi possível conectar", f"{port or '(sem porta)'}:\n\n{exc}")
                return
            self._save_settings()
        self._update_state()

    def send(self, text: str, quiet: bool = False) -> None:
        if not self.session.is_open:
            if not quiet:
                self._log_info("Conecte a porta antes de enviar.", error=True)
            return
        term = TERMINATORS[self.term_combo.currentText()]
        payload = text + term
        try:
            self.session.send(payload.encode("ascii"))
        except UnicodeEncodeError:
            self._log_info("Só caracteres ASCII podem ser enviados.", error=True)
            return
        except Exception as exc:  # noqa: BLE001
            self._log_info(f"Falha no envio: {exc}", error=True)
            return
        self.tracker.sent(text)

    def _send_input(self) -> None:
        text = self.input.text()
        if not text.strip():
            return
        self.input.push(text)
        self.input.clear()
        self.send(text)

    def _go(self) -> None:
        try:
            if self.unit.currentText() == "graus":
                p = self.tracker.state.deg_to_counts("P", self.pan_in.value())
                t = self.tracker.state.deg_to_counts("T", self.tilt_in.value())
            else:
                p, t = int(self.pan_in.value()), int(self.tilt_in.value())
        except ValueError as exc:
            self._log_info(str(exc), error=True)
            self.send("PR TR")
            return
        self.send(f"PP{p} TP{t}")

    def _unit_changed(self, unit: str) -> None:
        dec = 3 if unit == "graus" else 0
        for sp in (self.pan_in, self.tilt_in):
            sp.setDecimals(dec)
        if unit == "graus" and not self.tracker.state.pan_res_arcsec:
            self._log_info("Para usar graus, o programa precisa da resolução: clique em 'Ler resolução'.")

    def clear(self) -> None:
        self.term.clear()
        self.session.clear()
        self._update_counters()

    def save_log(self) -> None:
        default = str(Path.home() / "Documents" / "ptu_log.txt")
        path, _ = QFileDialog.getSaveFileName(self, "Salvar log", default, "Texto (*.txt)")
        if not path:
            return
        Path(path).write_text(self.term.toPlainText() + "\n", encoding="utf-8")
        self._log_info(f"Log salvo em {path}")

    # ------------------------------------------------------------ recepção/tela
    def _tick(self) -> None:
        for r in self.session.drain():
            if r.direction == Direction.RX:
                for ts, line in self.rx_lines.feed(r.data, r.ts):
                    self._show_rx(ts, line)
            elif r.direction == Direction.TX:
                self._append(r.ts, "TX", theme.ORANGE, to_text(r.data).replace("<0D>", "\\r")
                             .replace("<0A>", "\\n"))
            elif r.direction == Direction.ERROR:
                self._append(r.ts, "!!", theme.ERROR, r.text)
                if r.text.startswith("Erro de leitura") and self.session.transport is not None:
                    self.session.close()
                    self._update_state()
            else:
                self._append(r.ts, "--", theme.MUTED, r.text)
        for ts, line in self.rx_lines.flush_idle():
            self._show_rx(ts, line)
        self._update_counters()

    def _show_rx(self, ts: float, raw: bytes) -> None:
        text = to_text(raw)
        color = theme.ERROR if text.lstrip().startswith("!") else theme.RX
        self._append(ts, "RX", color, text)
        if self.tracker.received(text):
            self._refresh_readouts()

    def _append(self, ts: float, tag: str, color: str, text: str) -> None:
        sb = self.term.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        t = f'<span style="color:{theme.MUTED}">{format_ts(ts)}</span>&nbsp;&nbsp;' \
            if self.show_time.isChecked() else ""
        body = html.escape(text).replace(" ", "&nbsp;") or f'<span style="color:{theme.MUTED}">(linha vazia)</span>'
        self.term.appendHtml(f'{t}<b style="color:{color}">{tag}</b>&nbsp;&nbsp;'
                             f'<span style="color:{color}">{body}</span>')
        if at_bottom:
            sb.setValue(sb.maximum())

    def _log_info(self, text: str, error: bool = False) -> None:
        self._append(now(), "!!" if error else "--", theme.ERROR if error else theme.MUTED, text)

    def _refresh_readouts(self) -> None:
        st = self.tracker.state

        def fmt(counts, deg):
            if counts is None:
                return "—"
            if deg is None:
                return f"{counts} cont."
            return f"{deg:+.3f}°  ({counts} cont.)"
        self.pan_lbl.setText(fmt(st.pan_counts, st.pan_deg()))
        self.tilt_lbl.setText(fmt(st.tilt_counts, st.tilt_deg()))
        if st.pan_res_arcsec and st.tilt_res_arcsec:
            self.res_lbl.setText(f'Resolução lida do PTU: pan {st.pan_res_arcsec:g}", '
                                 f'tilt {st.tilt_res_arcsec:g}" por contagem')
        for key, sp in (("PS", self.ps), ("TS", self.ts), ("PA", self.pa), ("TA", self.ta)):
            if key in st.values:
                try:
                    sp.setValue(int(float(st.values[key].split()[-1])))
                except (ValueError, IndexError):
                    pass

    # ------------------------------------------------------------ estado
    def _refresh_ports(self) -> None:
        cur = self.port.currentText()
        self.port.clear()
        for dev, desc in list_serial_ports():
            self.port.addItem(dev)
            self.port.setItemData(self.port.count() - 1, desc, Qt.ItemDataRole.ToolTipRole)
        if cur:
            self.port.setEditText(cur)

    def _update_state(self) -> None:
        on = self.session.is_open
        self.connect_btn.setText("■  Desconectar" if on else "●  Conectar")
        self.connect_btn.setObjectName("Danger" if on else "Primary")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)
        self.port.setEnabled(not on)
        self.baud.setEnabled(not on)
        for w in self._needs_link + [self.send_btn]:
            w.setEnabled(on)
        desc = self.session.transport.describe() if on else "Desconectado"  # type: ignore[union-attr]
        dot = theme.OK if on else theme.MUTED
        self.status.setText(f'<span style="color:{dot}">●</span> {desc}')
        self._update_counters()

    def _update_counters(self) -> None:
        self.counters.setText(f'<span style="color:{theme.ORANGE}">TX</span> {self.session.tx_bytes} B   '
                              f'<span style="color:{theme.RX}">RX</span> {self.session.rx_bytes} B')

    def _load_settings(self) -> None:
        geo = self.settings.value("geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
        self.port.setEditText(str(self.settings.value("port", self.port.currentText())))
        self.baud.setEditText(str(self.settings.value("baud", "9600")))
        self.term_combo.setCurrentText(str(self.settings.value("term", "Espaço (padrão PTU)")))
        self.input.history = list(json.loads(str(self.settings.value("history", "[]"))))
        self.input.push("")

    def _save_settings(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("port", self.port.currentText())
        self.settings.setValue("baud", self.baud.currentText())
        self.settings.setValue("term", self.term_combo.currentText())
        self.settings.setValue("history", json.dumps(self.input.history[-50:]))

    def closeEvent(self, ev) -> None:  # noqa: N802
        self._save_settings()
        self.session.close()
        super().closeEvent(ev)


def run(selftest: bool = False) -> int:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"CommBench.PTU.{__version__}")
        except (AttributeError, OSError):
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    icon = ASSETS / "commbench.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    theme.apply(app)
    win = PtuWindow()
    win.show()
    if selftest:
        QTimer.singleShot(300, lambda: _selftest(win, app))
    return app.exec()


def _selftest(win: PtuWindow, app) -> None:
    """Eco em loop://: o que sai tem de voltar e aparecer no barramento."""
    import tempfile
    log = Path(tempfile.gettempdir()) / "commbench_ptu_selftest.log"
    win._save_settings = lambda: None  # type: ignore[method-assign]
    win.port.setEditText("loop://")
    win.toggle_connection()
    if not win.session.is_open:
        log.write_text("FALHOU: loop:// não abriu\n", encoding="utf-8")
        app.exit(1)
        return
    win.term_combo.setCurrentText("CR")
    win.send("PP1000")

    def check() -> None:
        ok = "RX  PP1000" in win.term.toPlainText().replace(" ", " ")
        log.write_text("OK\n" if ok else "FALHOU: eco não apareceu\n", encoding="utf-8")
        win.session.close()
        app.exit(0 if ok else 1)
    QTimer.singleShot(600, check)
