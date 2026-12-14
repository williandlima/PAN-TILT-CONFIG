"""PAN-TILT CONFIG — configuração e comando do FLIR PTU-D300E por comandos ASCII.

Layout no estilo Docklight:
  esquerda  sequências de envio (clique/duplo clique/F1..F12) + comando de posição
  centro    janela de comunicação (tudo que passa no barramento, TX/RX em ASCII)
  direita   configuração (arquivo .ptcfg): ler do PTU, editar, enviar, gravar com DS
"""

import html
import json
import sys
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QIntValidator, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QSplitter, QStyle, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from commbench.core.clock import format_ts, now
from commbench.core.records import Direction
from commbench.core.session import Session
from commbench.gui import theme
from commbench.gui.send_bar import HistoryLineEdit
from commbench.gui.widgets import Panel, section_title
from commbench.ptu.dpcl import LineAssembler, ResponseTracker, to_text
from commbench.ptu.jobs import CommandJob, Step
from commbench.ptu.params import PARAMS, WRITABLE, Param, describe, parse_reply
from commbench.ptu.profile import EXT, Profile
from commbench.transports.serial_t import SerialConfig, SerialTransport, list_serial_ports

APP_NAME = "PAN-TILT CONFIG"
APP_VERSION = "0.2.0"
TERMINATORS = {"Espaço (padrão PTU)": " ", "CR": "\r", "LF": "\n", "CR+LF": "\r\n"}
BAUDS = ["9600", "19200", "38400", "57600", "115200", "4800", "2400"]
ASSETS = Path(__file__).resolve().parent.parent / "assets"
FILE_FILTER = f"Configuração PAN-TILT CONFIG (*{EXT});;Todos os arquivos (*)"


class SequenceDialog(QDialog):
    def __init__(self, name: str = "", command: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sequência de envio")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.command = QLineEdit(command)
        self.command.setFont(theme.mono_font(11))
        self.command.setPlaceholderText("Ex.: PP1000 TP-500   (comandos ASCII separados por espaço)")
        form.addRow("Nome", self.name)
        form.addRow("Comando ASCII", self.command)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _accept(self) -> None:
        cmd = self.command.text().strip()
        if not cmd:
            QMessageBox.warning(self, APP_NAME, "Digite o comando.")
            return
        try:
            cmd.encode("ascii")
        except UnicodeEncodeError:
            QMessageBox.warning(self, APP_NAME, "O comando só pode ter caracteres ASCII.")
            return
        self.accept()

    def values(self) -> dict[str, str]:
        return {"name": self.name.text().strip() or self.command.text().strip(),
                "command": self.command.text().strip()}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.resize(1440, 860)
        self.session = Session()
        self.tracker = ResponseTracker()
        self.rx_lines = LineAssembler()
        self.settings = QSettings("PanTiltConfig", "PanTiltConfig")
        self.profile = Profile()
        self.path: Path | None = None
        self.dirty = False
        self.job: CommandJob | None = None
        self.read_values: dict[str, tuple[object, str]] = {}   # key -> (valor, resposta crua)
        self.ptu_pending_ds = False
        self._loading = False
        self._needs_link: list[QWidget] = []

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._topbar())
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._left())
        split.addWidget(self._center())
        split.addWidget(self._right())
        split.setStretchFactor(1, 1)
        split.setSizes([330, 560, 550])
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 8, 8, 8)
        wl.addWidget(split)
        root.addWidget(wrap, 1)
        self.setCentralWidget(central)
        self.st_conn = QLabel()
        self.st_job = QLabel()
        self.st_count = QLabel()
        self.statusBar().addWidget(self.st_conn)
        self.statusBar().addWidget(self.st_job)
        self.statusBar().addPermanentWidget(self.st_count)

        self._shortcuts()
        self.timer = QTimer(self, interval=40, timeout=self._tick)
        self.timer.start()
        self.poll_timer = QTimer(self, interval=1000, timeout=self._poll_position)
        self._load_settings()
        self._load_profile_into_ui()
        self._update_state()
        self._info(f"{APP_NAME} {APP_VERSION} pronto. Escolha a porta (9600 baud de fábrica) e clique em Conectar.")

    # ================================================================ construção
    def _topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 6, 12, 6)
        icon = QLabel()
        icon.setPixmap(QPixmap(str(ASSETS / "pantiltconfig.png")).scaled(
            34, 34, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        lay.addWidget(icon)
        logo = QLabel(f'PAN-TILT <span style="color:{theme.ORANGE}">CONFIG</span>')
        logo.setObjectName("Logo")
        lay.addWidget(logo)
        for text, tip, fn in (("Nova", "Nova configuração (Ctrl+N)", self.new_profile),
                              ("Abrir…", "Abrir configuração (Ctrl+O)", self.open_profile),
                              ("Salvar", "Salvar configuração (Ctrl+S)", self.save_profile),
                              ("Salvar como…", "Salvar com outro nome", self.save_profile_as)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            lay.addWidget(b)
        lay.addSpacing(14)
        lay.addWidget(QLabel("Porta"))
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumWidth(140)
        self.port.setToolTip("COM do conversor RS-232/RS-485. Para Ethernet: socket://IP:porta")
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
        lay.addWidget(self.baud)
        self.connect_btn = QPushButton("●  Conectar")
        self.connect_btn.setObjectName("Primary")
        self.connect_btn.setMinimumWidth(130)
        self.connect_btn.clicked.connect(self.toggle_connection)
        lay.addWidget(self.connect_btn)
        lay.addStretch(1)
        self.halt_btn = QPushButton("■  PARAR (Esc)")
        self.halt_btn.setObjectName("Danger")
        self.halt_btn.setMinimumWidth(140)
        self.halt_btn.setToolTip("Envia H: para os dois eixos. Cancela leitura/envio em andamento.")
        self.halt_btn.clicked.connect(self.halt)
        lay.addWidget(self.halt_btn)
        self._refresh_ports()
        return bar

    def _left(self) -> QWidget:
        panel = Panel()
        panel.setMinimumWidth(300)
        panel.body.addWidget(section_title("Sequências de envio"))
        self.seq_table = QTableWidget(0, 3)
        self.seq_table.setHorizontalHeaderLabels(["Tecla", "Nome", "Comando"])
        self.seq_table.verticalHeader().setVisible(False)
        self.seq_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.seq_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.seq_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        h = self.seq_table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.seq_table.setToolTip("Duplo clique envia. F1..F12 enviam as 12 primeiras.")
        self.seq_table.cellDoubleClicked.connect(lambda r, _c: self.send_sequence(r))
        panel.body.addWidget(self.seq_table, 1)
        row = QHBoxLayout()
        send = QPushButton("Enviar")
        send.setObjectName("Primary")
        send.clicked.connect(lambda: self.send_sequence(self.seq_table.currentRow()))
        self._needs_link.append(send)
        add = QPushButton("+ Nova")
        add.clicked.connect(self.add_sequence)
        edit = QPushButton("Editar")
        edit.clicked.connect(self.edit_sequence)
        rem = QPushButton("Remover")
        rem.clicked.connect(self.remove_sequence)
        for w in (send, add, edit, rem):
            row.addWidget(w)
        panel.body.addLayout(row)

        panel.body.addSpacing(6)
        panel.body.addWidget(section_title("Comando e posição"))
        grid = QGridLayout()
        self.pan_lbl = QLabel("—")
        self.tilt_lbl = QLabel("—")
        for lbl in (self.pan_lbl, self.tilt_lbl):
            lbl.setFont(theme.mono_font(12))
        grid.addWidget(QLabel("Pan"), 0, 0)
        grid.addWidget(self.pan_lbl, 0, 1)
        grid.addWidget(QLabel("Tilt"), 1, 0)
        grid.addWidget(self.tilt_lbl, 1, 1)
        panel.body.addLayout(grid)
        row = QHBoxLayout()
        read_pos = QPushButton("Ler posição")
        read_pos.setToolTip("Envia PP TP")
        read_pos.clicked.connect(lambda: self.send("PP TP"))
        self._needs_link.append(read_pos)
        self.poll = QCheckBox("a cada 1 s")
        self.poll.toggled.connect(lambda on: self.poll_timer.start() if on else self.poll_timer.stop())
        self._needs_link.append(self.poll)
        row.addWidget(read_pos)
        row.addWidget(self.poll)
        panel.body.addLayout(row)
        form = QFormLayout()
        self.unit = QComboBox()
        self.unit.addItems(["graus", "contagens"])
        self.unit.currentTextChanged.connect(self._unit_changed)
        self.pan_in = QDoubleSpinBox()
        self.tilt_in = QDoubleSpinBox()
        for sp in (self.pan_in, self.tilt_in):
            sp.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            sp.setRange(-10_000_000, 10_000_000)
            sp.setDecimals(3)
        form.addRow("Unidade", self.unit)
        form.addRow("Pan", self.pan_in)
        form.addRow("Tilt", self.tilt_in)
        panel.body.addLayout(form)
        go = QPushButton("Mover (PP / TP)")
        go.setObjectName("Primary")
        go.clicked.connect(self.move_to)
        self._needs_link.append(go)
        panel.body.addWidget(go)
        return panel

    def _center(self) -> QWidget:
        panel = Panel()
        panel.body.addWidget(section_title("Comunicação — tudo que passa no barramento"))
        self.term = QPlainTextEdit()
        self.term.setObjectName("Monitor")
        self.term.setReadOnly(True)
        self.term.setMaximumBlockCount(50_000)
        self.term.setFont(theme.mono_font(10))
        panel.body.addWidget(self.term, 1)
        row = QHBoxLayout()
        self.input = HistoryLineEdit()
        self.input.setFont(theme.mono_font(11))
        self.input.setPlaceholderText("Comando ASCII (Enter envia), ex.: PP1000 TP-500")
        self.input.returnPressed.connect(self._send_input)
        self.term_combo = QComboBox()
        self.term_combo.addItems(list(TERMINATORS))
        self.term_combo.setToolTip("Final de cada envio. O PTU aceita espaço, CR ou LF.")
        self.send_btn = QPushButton("Enviar")
        self.send_btn.setObjectName("Primary")
        self.send_btn.clicked.connect(self._send_input)
        self._needs_link.append(self.send_btn)
        row.addWidget(self.input, 1)
        row.addWidget(self.term_combo)
        row.addWidget(self.send_btn)
        panel.body.addLayout(row)
        row = QHBoxLayout()
        self.show_time = QCheckBox("Hora")
        self.show_time.setChecked(True)
        clear = QPushButton("Limpar")
        clear.clicked.connect(self.term.clear)
        save_log = QPushButton("Salvar log…")
        save_log.clicked.connect(self.save_log)
        row.addWidget(self.show_time)
        row.addStretch(1)
        row.addWidget(clear)
        row.addWidget(save_log)
        panel.body.addLayout(row)
        return panel

    def _right(self) -> QWidget:
        panel = Panel()
        panel.setMinimumWidth(500)
        panel.body.addWidget(section_title("Configuração"))
        form = QFormLayout()
        self.cfg_name = QLineEdit()
        self.cfg_name.textEdited.connect(self._meta_edited)
        self.cfg_desc = QLineEdit()
        self.cfg_desc.setPlaceholderText("Ex.: antena helicoidal, bancada 2, limites de segurança")
        self.cfg_desc.textEdited.connect(self._meta_edited)
        self.cfg_file = QLabel()
        self.cfg_file.setObjectName("Muted")
        form.addRow("Nome", self.cfg_name)
        form.addRow("Descrição", self.cfg_desc)
        form.addRow("Arquivo", self.cfg_file)
        panel.body.addLayout(form)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Parâmetro (incluir)", "Valor", "≈ ângulo", "Lido do PTU"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 140)
        self.table.setColumnWidth(3, 120)
        self._build_param_rows()
        panel.body.addWidget(self.table, 1)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        panel.body.addWidget(self.banner)
        row = QHBoxLayout()
        self.read_btn = QPushButton("Ler do PTU")
        self.read_btn.setToolTip("Consulta todos os parâmetros, um a um, e mostra na coluna 'Lido do PTU'")
        self.read_btn.clicked.connect(self.read_from_ptu)
        self.use_btn = QPushButton("Usar valores lidos")
        self.use_btn.setToolTip("Copia o que foi lido do PTU para a configuração (para salvar ou editar)")
        self.use_btn.clicked.connect(self.use_read_values)
        self.write_btn = QPushButton("Enviar ao PTU")
        self.write_btn.setToolTip("Envia os parâmetros marcados, na ordem segura, e confere lendo de volta.\n"
                                  "NÃO grava na memória do PTU: para isso use 'Gravar no PTU (DS)'.")
        self.write_btn.clicked.connect(self.send_to_ptu)
        self.ds_btn = QPushButton("Gravar no PTU (DS)")
        self.ds_btn.setObjectName("Primary")
        self.ds_btn.setToolTip("Envia DS: grava a configuração ATUAL do PTU na memória permanente,\n"
                               "para valer depois de desligar e ligar.")
        self.ds_btn.clicked.connect(self.save_on_ptu)
        for b in (self.read_btn, self.use_btn, self.write_btn, self.ds_btn):
            row.addWidget(b)
        self._needs_link += [self.read_btn, self.write_btn, self.ds_btn]
        panel.body.addLayout(row)
        return panel

    def _build_param_rows(self) -> None:
        self._rows: dict[str, int] = {}
        self._editors: dict[str, QWidget] = {}
        self._checks: dict[str, QCheckBox] = {}
        group = None
        for p in PARAMS:
            if p.group != group:
                group = p.group
                r = self.table.rowCount()
                self.table.insertRow(r)
                it = QTableWidgetItem(group.upper())
                it.setForeground(QColor(theme.ORANGE))
                f = it.font()
                f.setBold(True)
                it.setFont(f)
                self.table.setItem(r, 0, it)
                self.table.setSpan(r, 0, 1, 4)
            r = self.table.rowCount()
            self.table.insertRow(r)
            self._rows[p.key] = r
            tip = (f"Comando: {p.key}  {p.mark} "
                   f"{'confirmado' if p.confirmed else 'não confirmado byte a byte no manual'}"
                   + (f"\n{p.tip}" if p.tip else ""))
            if p.kind == "readonly":
                it = QTableWidgetItem(f"     {p.label}  [{p.key}]")
                it.setForeground(QColor(theme.MUTED))
                it.setToolTip(tip + "\nSomente leitura.")
                self.table.setItem(r, 0, it)
                dash = QTableWidgetItem("somente leitura")
                dash.setForeground(QColor(theme.MUTED))
                self.table.setItem(r, 1, dash)
            else:
                chk = QCheckBox(f"{p.label}  [{p.key}]")
                chk.setToolTip(tip)
                chk.toggled.connect(partial(self._include_toggled, p))
                self._checks[p.key] = chk
                self.table.setCellWidget(r, 0, chk)
                if p.kind == "int":
                    ed = QSpinBox()
                    ed.setRange(-10_000_000, 10_000_000)
                    ed.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
                    ed.setSuffix(f" {p.unit}" if p.unit else "")
                    ed.valueChanged.connect(partial(self._value_edited, p))
                else:
                    ed = QComboBox()
                    for letter, text in p.choices.items():
                        ed.addItem(text, letter)
                    ed.currentIndexChanged.connect(partial(self._value_edited, p))
                ed.setToolTip(tip)
                self._editors[p.key] = ed
                self.table.setCellWidget(r, 1, ed)
            self.table.setItem(r, 2, QTableWidgetItem(""))
            self.table.setItem(r, 3, QTableWidgetItem(""))

    def _shortcuts(self) -> None:
        def act(key, fn):
            a = QAction(self)
            a.setShortcut(QKeySequence(key))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.triggered.connect(fn)
            self.addAction(a)
        act("Esc", self.halt)
        act("Ctrl+N", self.new_profile)
        act("Ctrl+O", self.open_profile)
        act("Ctrl+S", self.save_profile)
        for i in range(12):
            act(f"F{i + 1}", partial(self.send_sequence, i))

    # ================================================================ comunicação
    def toggle_connection(self) -> None:
        if self.session.is_open:
            self._cancel_job("conexão fechada")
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

    def send(self, text: str, quiet: bool = False) -> bool:
        if not self.session.is_open:
            if not quiet:
                self._info("Conecte a porta antes de enviar.", error=True)
            return False
        try:
            payload = (text + TERMINATORS[self.term_combo.currentText()]).encode("ascii")
        except UnicodeEncodeError:
            self._info("Só caracteres ASCII podem ser enviados.", error=True)
            return False
        try:
            self.session.send(payload)
        except Exception as exc:  # noqa: BLE001
            self._info(f"Falha no envio: {exc}", error=True)
            return False
        self.tracker.sent(text)
        return True

    def _send_input(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.push(text)
            self.input.clear()
            self.send(text)

    def halt(self) -> None:
        self._cancel_job("cancelado por PARAR")
        self.send("H")

    def _poll_position(self) -> None:
        if self.job is None:          # não intercala com leitura/envio de configuração
            self.send("PP TP", quiet=True)

    def move_to(self) -> None:
        st = self.tracker.state
        try:
            if self.unit.currentText() == "graus":
                p = st.deg_to_counts("P", self.pan_in.value())
                t = st.deg_to_counts("T", self.tilt_in.value())
            else:
                p, t = int(self.pan_in.value()), int(self.tilt_in.value())
        except ValueError:
            self._info("Para mover em graus o programa precisa da resolução do PTU. "
                       "Lendo PR/TR agora; depois clique em Mover de novo.", error=True)
            self.send("PR TR")
            return
        self.send(f"PP{p} TP{t}")

    def _unit_changed(self, unit: str) -> None:
        for sp in (self.pan_in, self.tilt_in):
            sp.setDecimals(3 if unit == "graus" else 0)

    # ================================================================ sequências
    def _fill_sequences(self) -> None:
        self.seq_table.setRowCount(0)
        for i, s in enumerate(self.profile.sequences):
            self.seq_table.insertRow(i)
            key = QTableWidgetItem(f"F{i + 1}" if i < 12 else "")
            key.setForeground(QColor(theme.ORANGE_HI))
            self.seq_table.setItem(i, 0, key)
            self.seq_table.setItem(i, 1, QTableWidgetItem(s["name"]))
            cmd = QTableWidgetItem(s["command"])
            cmd.setFont(theme.mono_font(10))
            cmd.setForeground(QColor(theme.ORANGE))
            self.seq_table.setItem(i, 2, cmd)

    def send_sequence(self, row: int) -> None:
        if 0 <= row < len(self.profile.sequences):
            self.send(self.profile.sequences[row]["command"])

    def add_sequence(self) -> None:
        dlg = SequenceDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.profile.sequences.append(dlg.values())
            self._fill_sequences()
            self._mark_dirty()

    def edit_sequence(self) -> None:
        r = self.seq_table.currentRow()
        if not 0 <= r < len(self.profile.sequences):
            return
        s = self.profile.sequences[r]
        dlg = SequenceDialog(s["name"], s["command"], self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.profile.sequences[r] = dlg.values()
            self._fill_sequences()
            self.seq_table.selectRow(r)
            self._mark_dirty()

    def remove_sequence(self) -> None:
        r = self.seq_table.currentRow()
        if 0 <= r < len(self.profile.sequences):
            name = self.profile.sequences[r]["name"]
            if QMessageBox.question(self, APP_NAME, f"Remover a sequência '{name}'?") == \
                    QMessageBox.StandardButton.Yes:
                del self.profile.sequences[r]
                self._fill_sequences()
                self._mark_dirty()

    # ================================================================ configuração: tabela
    def _load_profile_into_ui(self) -> None:
        self._loading = True
        self.cfg_name.setText(self.profile.name)
        self.cfg_desc.setText(self.profile.description)
        for p in WRITABLE:
            included = p.key in self.profile.values
            self._checks[p.key].setChecked(included)
            ed = self._editors[p.key]
            if included:
                val = self.profile.values[p.key]
                if isinstance(ed, QSpinBox):
                    ed.setValue(int(val))
                else:
                    ed.setCurrentIndex(max(0, ed.findData(val)))
            ed.setEnabled(included)
        self._fill_sequences()
        self._loading = False
        self._refresh_angles()
        self._refresh_title()

    def _include_toggled(self, p: Param, on: bool) -> None:
        self._editors[p.key].setEnabled(on)
        if self._loading:
            return
        if on:
            self.profile.values[p.key] = self._editor_value(p)
        else:
            self.profile.values.pop(p.key, None)
        self._refresh_angles()
        self._mark_dirty()

    def _value_edited(self, p: Param, *_):
        if self._loading or not self._checks[p.key].isChecked():
            return
        self.profile.values[p.key] = self._editor_value(p)
        self._refresh_angles()
        self._mark_dirty()

    def _editor_value(self, p: Param):
        ed = self._editors[p.key]
        return ed.value() if isinstance(ed, QSpinBox) else ed.currentData()

    def _meta_edited(self, *_):
        self.profile.name = self.cfg_name.text()
        self.profile.description = self.cfg_desc.text()
        self._mark_dirty()

    def _resolution(self, axis: str) -> float | None:
        st = self.tracker.state
        live = st.pan_res_arcsec if axis == "P" else st.tilt_res_arcsec
        if live:
            return live
        if self.profile.resolution:
            return self.profile.resolution.get("pan" if axis == "P" else "tilt")
        return None

    def _refresh_angles(self) -> None:
        for p in PARAMS:
            if not (p.angle or p.rate):
                continue
            res = self._resolution(p.key[0])
            val = self.profile.values.get(p.key)
            if val is None and p.kind == "readonly" and p.key in self.read_values:
                val = self.read_values[p.key][0]
            text = ""
            if res and isinstance(val, int):
                deg = val * res / 3600.0
                text = f"{deg:.3f}°" if p.angle else f"{deg:.3f}°/s" + ("²" if "acel" in p.label else "")
            self.table.item(self._rows[p.key], 2).setText(text)

    def _show_read(self, p: Param, value, raw: str | None) -> None:
        item = self.table.item(self._rows[p.key], 3)
        if raw is None:
            item.setText("sem resposta")
            item.setForeground(QColor(theme.ERROR))
            item.setToolTip("O PTU não respondeu dentro do tempo")
            return
        if raw.lstrip().startswith("!"):
            item.setText("erro")
            item.setForeground(QColor(theme.ERROR))
        elif value is None:
            item.setText(raw.strip()[:40])
            item.setForeground(QColor(theme.COMMENT))
        else:
            item.setText(describe(p, value))
            mine = self.profile.values.get(p.key)
            differs = mine is not None and str(mine) != str(value)
            item.setForeground(QColor(theme.ERROR if differs else theme.RX))
        item.setToolTip(f"Resposta do PTU: {raw.strip()}")

    # ================================================================ configuração: PTU
    def read_from_ptu(self, after: str = "") -> None:
        if not self._start_job_allowed():
            return
        self.read_values.clear()
        steps = [Step(p.key, partial(self._on_read, p)) for p in PARAMS]
        self._info(f"Lendo {len(steps)} parâmetros do PTU…")
        self._run_job(steps, partial(self._read_done, after))

    def _on_read(self, p: Param, raw: str | None) -> None:
        value = parse_reply(p, raw) if raw and not raw.lstrip().startswith("!") else None
        if raw is not None:
            self.read_values[p.key] = (value, raw.strip())
        self._show_read(p, value, raw)

    def _read_done(self, after: str, job: CommandJob) -> None:
        self._refresh_angles()
        self._refresh_position()
        ok = len(job.steps) - job.timeouts - len(job.errors)
        msg = f"Leitura concluída: {ok} de {len(job.steps)} parâmetros responderam"
        if job.timeouts:
            msg += f", {job.timeouts} sem resposta"
        if job.errors:
            msg += f", {len(job.errors)} com erro"
        self._info(msg + ".", error=bool(job.timeouts or job.errors) and not job.cancelled)
        if after == "verify":
            diffs = [p.key for p in WRITABLE if p.key in self.profile.values and p.key in self.read_values
                     and str(self.read_values[p.key][0]) != str(self.profile.values[p.key])]
            if diffs:
                self._info("Conferência: o PTU está diferente da configuração em " + ", ".join(diffs)
                           + " (veja a coluna 'Lido do PTU' em vermelho).", error=True)
            else:
                self._info("Conferência: tudo que foi enviado está no PTU.")
            self._update_banner()

    def use_read_values(self) -> None:
        if not self.read_values:
            QMessageBox.information(self, APP_NAME, "Primeiro clique em 'Ler do PTU'.")
            return
        n = 0
        for p in WRITABLE:
            if p.key in self.read_values and self.read_values[p.key][0] is not None:
                self.profile.values[p.key] = self.read_values[p.key][0]
                n += 1
        st = self.tracker.state
        if st.pan_res_arcsec and st.tilt_res_arcsec:
            self.profile.resolution = {"pan": st.pan_res_arcsec, "tilt": st.tilt_res_arcsec}
        self._load_profile_into_ui()
        self._mark_dirty()
        self._info(f"{n} valores lidos do PTU copiados para a configuração. Salve para guardar no arquivo.")

    def send_to_ptu(self) -> None:
        if not self._start_job_allowed():
            return
        cmds = self.profile.commands()
        if not cmds:
            QMessageBox.information(self, APP_NAME, "Nenhum parâmetro marcado para enviar.")
            return
        st = self.tracker.state
        res = self.profile.resolution
        if res and st.pan_res_arcsec and (abs(res.get("pan", 0) - st.pan_res_arcsec) > 1e-6
                                          or abs(res.get("tilt", 0) - (st.tilt_res_arcsec or 0)) > 1e-6):
            if QMessageBox.warning(
                    self, APP_NAME,
                    f"A configuração foi salva com resolução pan {res.get('pan')}\" / tilt {res.get('tilt')}\" "
                    f"por contagem, mas o PTU está com pan {st.pan_res_arcsec}\" / tilt {st.tilt_res_arcsec}\".\n\n"
                    "As mesmas contagens viram OUTROS ÂNGULOS (limites e velocidades).\nEnviar mesmo assim?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        if QMessageBox.question(
                self, APP_NAME,
                f"Enviar {len(cmds)} comandos ao PTU?\n\n{' '.join(cmds)}\n\n"
                "Os valores passam a valer agora, mas só ficam gravados depois de "
                "'Gravar no PTU (DS)'.") != QMessageBox.StandardButton.Yes:
            return
        self._info(f"Enviando configuração '{self.profile.name}' ({len(cmds)} comandos)…")
        steps = [Step(c) for c in cmds]
        self._run_job(steps, self._send_done)

    def _send_done(self, job: CommandJob) -> None:
        if job.cancelled:
            self._info("Envio interrompido.", error=True)
            return
        if job.errors or job.timeouts:
            self._info(f"Envio terminou com {len(job.errors)} erro(s) e {job.timeouts} sem resposta:", error=True)
            for e in job.errors:
                self._info("   " + e, error=True)
        else:
            self._info("Todos os comandos foram aceitos pelo PTU.")
        self.ptu_pending_ds = True
        self._update_banner()
        QTimer.singleShot(100, lambda: self.read_from_ptu(after="verify"))

    def save_on_ptu(self) -> None:
        if not self._start_job_allowed():
            return
        if QMessageBox.question(
                self, APP_NAME,
                "Gravar a configuração ATUAL do PTU na memória permanente (comando DS)?\n\n"
                "Ela passará a valer toda vez que o pan-tilt for ligado.") != QMessageBox.StandardButton.Yes:
            return
        self._run_job([Step("DS", self._ds_reply)], lambda _j: None)

    def _ds_reply(self, raw: str | None) -> None:
        if raw is not None and raw.lstrip().startswith("*"):
            self.ptu_pending_ds = False
            self._info(f"Configuração gravada no PTU (DS) às {format_ts(now())}.")
            self.banner.setText(f'<span style="color:{theme.OK}">Gravado no PTU (DS) às '
                                f'{format_ts(now())[:8]}.</span>')
        else:
            self._info(f"O PTU não confirmou o DS ({raw.strip() if raw else 'sem resposta'}).", error=True)

    def _update_banner(self) -> None:
        if self.ptu_pending_ds:
            self.banner.setText(f'<span style="color:{theme.ORANGE}"><b>Atenção:</b> a configuração foi '
                                'enviada ao PTU mas ainda <b>não foi gravada</b>. Se ele for desligado, '
                                'volta à configuração anterior. Clique em <b>Gravar no PTU (DS)</b>.</span>')
        else:
            self.banner.setText("")

    def _start_job_allowed(self) -> bool:
        if not self.session.is_open:
            self._info("Conecte a porta primeiro.", error=True)
            return False
        if self.job is not None:
            self._info("Aguarde a operação em andamento terminar (ou PARAR).", error=True)
            return False
        return True

    def _run_job(self, steps: list[Step], on_done) -> None:
        def finished(job: CommandJob) -> None:
            self.job = None
            self._update_state()
            on_done(job)
        self.job = CommandJob(steps, send=lambda c: self.send(c, quiet=True), on_done=finished)
        self._update_state()

    def _cancel_job(self, why: str) -> None:
        if self.job is not None:
            job, self.job = self.job, None
            job.cancelled = True
            self._info(f"Operação interrompida ({why}).", error=True)
            self._update_state()

    # ================================================================ arquivos
    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        ans = QMessageBox.question(
            self, APP_NAME, f"A configuração '{self.profile.name}' tem alterações não salvas. Salvar?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel)
        if ans == QMessageBox.StandardButton.Save:
            return self.save_profile()
        return ans == QMessageBox.StandardButton.Discard

    def new_profile(self) -> None:
        if not self._confirm_discard():
            return
        self.profile = Profile()
        self.path = None
        self.dirty = False
        self._load_profile_into_ui()
        self._info("Nova configuração. Marque os parâmetros e preencha os valores, "
                   "ou use 'Ler do PTU' + 'Usar valores lidos'.")

    def _docs_dir(self) -> Path:
        d = Path(str(self.settings.value("last_dir", Path.home() / "Documents" / "PAN-TILT CONFIG")))
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            d = Path.home()
        return d

    def open_profile(self, path: str | None = None) -> None:
        if not path:
            if not self._confirm_discard():
                return
            path, _ = QFileDialog.getOpenFileName(self, "Abrir configuração", str(self._docs_dir()), FILE_FILTER)
            if not path:
                return
        try:
            prof = Profile.load(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, APP_NAME, f"Não foi possível abrir:\n{path}\n\n{exc}")
            return
        self.profile, self.path, self.dirty = prof, Path(path), False
        self.settings.setValue("last_dir", str(self.path.parent))
        self.settings.setValue("last_file", str(self.path))
        self._load_profile_into_ui()
        self._info(f"Configuração aberta: {self.path.name} ({len(prof.values)} parâmetros).")

    def save_profile(self) -> bool:
        if self.path is None:
            return self.save_profile_as()
        return self._write(self.path)

    def save_profile_as(self) -> bool:
        name = (self.profile.name or "configuracao").strip().replace("/", "-").replace("\\", "-")
        path, _ = QFileDialog.getSaveFileName(self, "Salvar configuração",
                                              str(self._docs_dir() / f"{name}{EXT}"), FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(EXT):
            path += EXT
        return self._write(Path(path))

    def _write(self, path: Path) -> bool:
        st = self.tracker.state
        if st.pan_res_arcsec and st.tilt_res_arcsec:
            self.profile.resolution = {"pan": st.pan_res_arcsec, "tilt": st.tilt_res_arcsec}
        try:
            self.profile.save(path)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Não foi possível salvar:\n{path}\n\n{exc}")
            return False
        self.path, self.dirty = path, False
        self.settings.setValue("last_dir", str(path.parent))
        self.settings.setValue("last_file", str(path))
        self._refresh_title()
        self._info(f"Configuração salva em {path}")
        return True

    def _mark_dirty(self) -> None:
        if not self._loading:
            self.dirty = True
            self._refresh_title()

    def _refresh_title(self) -> None:
        name = self.path.name if self.path else "(não salva)"
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {name}{' *' if self.dirty else ''}")
        self.cfg_file.setText(str(self.path) if self.path else "ainda não salva")

    def save_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Salvar log", str(self._docs_dir() / "comunicacao.txt"),
                                              "Texto (*.txt)")
        if path:
            Path(path).write_text(self.term.toPlainText().replace(" ", " ") + "\n", encoding="utf-8")
            self._info(f"Log salvo em {path}")

    # ================================================================ recepção / tela
    def _tick(self) -> None:
        for r in self.session.drain():
            if r.direction == Direction.RX:
                for ts, line in self.rx_lines.feed(r.data, r.ts):
                    self._show_rx(ts, line)
            elif r.direction == Direction.TX:
                self._append(r.ts, "TX", theme.ORANGE,
                             to_text(r.data).replace("<0D>", "\\r").replace("<0A>", "\\n"))
            elif r.direction == Direction.ERROR:
                self._append(r.ts, "!!", theme.ERROR, r.text)
                if r.text.startswith("Erro de leitura") and self.session.transport is not None:
                    self._cancel_job("porta perdida")
                    self.session.close()
                    self._update_state()
            else:
                self._append(r.ts, "--", theme.MUTED, r.text)
        for ts, line in self.rx_lines.flush_idle():
            self._show_rx(ts, line)
        if self.job is not None:
            self.job.poll()
            if self.job is not None:
                self.st_job.setText(f'<span style="color:{theme.ORANGE}">● {self.job.index}/'
                                    f'{len(self.job.steps)}</span>')
        self.st_count.setText(f'<span style="color:{theme.ORANGE}">TX</span> {self.session.tx_bytes} B   '
                              f'<span style="color:{theme.RX}">RX</span> {self.session.rx_bytes} B')

    def _show_rx(self, ts: float, raw: bytes) -> None:
        text = to_text(raw)
        self._append(ts, "RX", theme.ERROR if text.lstrip().startswith("!") else theme.RX, text)
        cmd = self.tracker.received(text)
        if cmd:
            if self.job is not None:
                self.job.reply(cmd, text)
            self._refresh_position()

    def _refresh_position(self) -> None:
        st = self.tracker.state

        def fmt(counts, deg):
            if counts is None:
                return "—"
            return f"{deg:+.3f}°  ({counts} cont.)" if deg is not None else f"{counts} cont."
        self.pan_lbl.setText(fmt(st.pan_counts, st.pan_deg()))
        self.tilt_lbl.setText(fmt(st.tilt_counts, st.tilt_deg()))

    def _append(self, ts: float, tag: str, color: str, text: str) -> None:
        sb = self.term.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        t = f'<span style="color:{theme.MUTED}">{format_ts(ts)}</span>&nbsp;&nbsp;' if self.show_time.isChecked() else ""
        body = html.escape(text).replace(" ", "&nbsp;") or f'<span style="color:{theme.MUTED}">(linha vazia)</span>'
        self.term.appendHtml(f'{t}<b style="color:{color}">{tag}</b>&nbsp;&nbsp;<span style="color:{color}">{body}</span>')
        if at_bottom:
            sb.setValue(sb.maximum())

    def _info(self, text: str, error: bool = False) -> None:
        self._append(now(), "!!" if error else "--", theme.ERROR if error else theme.MUTED, text)

    # ================================================================ estado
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
        busy = self.job is not None
        self.connect_btn.setText("■  Desconectar" if on else "●  Conectar")
        self.connect_btn.setObjectName("Danger" if on else "Primary")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)
        self.port.setEnabled(not on)
        self.baud.setEnabled(not on)
        for w in self._needs_link:
            w.setEnabled(on)
        for b in (self.read_btn, self.write_btn, self.ds_btn):
            b.setEnabled(on and not busy)
        self.halt_btn.setEnabled(on)
        desc = self.session.transport.describe() if on else "Desconectado"  # type: ignore[union-attr]
        self.st_conn.setText(f'<span style="color:{theme.OK if on else theme.MUTED}">●</span> {desc}')
        if not busy:
            self.st_job.setText("")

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
        if not self._confirm_discard():
            ev.ignore()
            return
        if self.ptu_pending_ds and self.session.is_open:
            ans = QMessageBox.question(
                self, APP_NAME, "A configuração enviada ao PTU ainda NÃO foi gravada (DS).\n"
                "Fechar mesmo assim?")
            if ans != QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
        self._save_settings()
        self.session.close()
        super().closeEvent(ev)


def run(selftest: bool = False, path: str | None = None) -> int:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"PanTiltConfig.{APP_VERSION}")
        except (AttributeError, OSError):
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(ASSETS / "pantiltconfig.png")))
    theme.apply(app)
    win = MainWindow()
    win.show()
    if path:
        win.open_profile(path)
    if selftest:
        QTimer.singleShot(300, lambda: _selftest(win, app))
    return app.exec()


def _selftest(win: MainWindow, app) -> None:
    """Eco em loop://: o que sai tem de voltar e aparecer na comunicação."""
    import tempfile
    log = Path(tempfile.gettempdir()) / "pantiltconfig_selftest.log"
    win._save_settings = lambda: None  # type: ignore[method-assign]
    win.dirty = False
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
        win.dirty = False
        win.ptu_pending_ds = False
        app.exit(0 if ok else 1)
    QTimer.singleShot(600, check)
