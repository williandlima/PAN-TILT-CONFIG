"""PAN-TILT CONFIG — configuração e comando do FLIR PTU-D300E por comandos ASCII.

Opera como o Docklight no procedimento de referência (PTC RPS/RTS, rev 01):

  esquerda   Sequências de envio: ▶ envia, duplo clique edita, F1..F12
  centro     janela de comunicação [TX]/[RX] em ASCII, HEX, decimal ou binário
  embaixo    teclado: Enter envia o texto + <CR><LF>
  barra      porta 9600 8-N-1 sem fluxo, Iniciar/Parar, Log em arquivo,
             GRAVAR (DS) e PARAR (H)
"""

import html
import json
import sys
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStyle,
                               QTabBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from commbench.core.clock import now
from commbench.core.records import Direction
from commbench.core.session import Session
from commbench.gui import theme
from commbench.gui.send_bar import HistoryLineEdit
from commbench.gui.widgets import Panel, section_title
from commbench.ptu.docklight import (CRLF, MODES, RxChunker, changes_setting, count_params,
                                     fill_params, is_reset_progress, line, needs_confirmation,
                                     valid_value)
from commbench.ptu.dpcl import ResponseTracker
from commbench.ptu.commands import COMANDOS, FONTES, first_token
from commbench.ptu.project import DEFAULT_SEQUENCES, EXT, Project
from commbench.transports.serial_t import SerialConfig, SerialTransport, list_serial_ports

APP_NAME = "PAN-TILT CONFIG"
APP_VERSION = "0.4.2"
BAUDS = ["9600", "19200", "38400", "57600", "115200"]
ASSETS = Path(__file__).resolve().parent.parent / "assets"
FILE_FILTER = f"Projeto PAN-TILT CONFIG (*{EXT});;Todos os arquivos (*)"
LOGO_HEIGHT = 58         # logo com o nome: grande o bastante para ler de longe na bancada
MAX_LINES = 20000          # histórico guardado para trocar ASCII/HEX/... sem perder nada


# O zip portátil não leva as traduções do Qt: sem isto os botões saem em
# inglês ("Yes/No", "Cancel"). Os textos ficam em português aqui mesmo.
_PT = {QMessageBox.StandardButton.Yes: "Sim", QMessageBox.StandardButton.No: "Não",
       QMessageBox.StandardButton.Save: "Salvar", QMessageBox.StandardButton.Discard: "Descartar",
       QMessageBox.StandardButton.Cancel: "Cancelar", QMessageBox.StandardButton.Ok: "OK"}
_YES_NO = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No


def question_box(parent, title: str, text: str, buttons=_YES_NO) -> QMessageBox:
    box = QMessageBox(QMessageBox.Icon.Question, title, text, buttons, parent)
    for code, label in _PT.items():
        if box.button(code) is not None:
            box.button(code).setText(label)
    return box


def ask(parent, title: str, text: str, buttons=_YES_NO) -> QMessageBox.StandardButton:
    """Pergunta com botões em português. Devolve o botão escolhido."""
    return QMessageBox.StandardButton(question_box(parent, title, text, buttons).exec())


def ask_text(parent, title: str, label: str) -> tuple[str, bool]:
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setOkButtonText("OK")
    dlg.setCancelButtonText("Cancelar")
    ok = dlg.exec() == QDialog.DialogCode.Accepted
    return dlg.textValue(), ok


class CommandsDialog(QDialog):
    """Ajuda > Comandos: só os comandos com fonte confirmada, cada um com a fonte.
    Duplo clique (ou "Usar no Teclado") põe o exemplo no campo Teclado, sem enviar."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Comandos ASCII do PTU-D300E")
        self.resize(1120, 680)
        self.chosen = ""
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Filtrar"))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("ex.: reset, PS, limite")
        self.filter.textChanged.connect(self._fill)
        top.addWidget(self.filter, 1)
        lay.addLayout(top)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Comando", "O que faz", "Exemplo", "Fonte", "Grupo"])
        hh = self.table.horizontalHeader()
        for c in (0, 2, 3, 4):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        # a altura das linhas depende da largura da coluna: refaz quando ela muda
        hh.sectionResized.connect(lambda *_: self.table.resizeRowsToContents())
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda r, _c: self._use(r))
        lay.addWidget(self.table, 1)
        notes = ["<b>P</b> = pan, <b>T</b> = tilt. Sem valor, o comando é uma consulta. "
                 "Resposta com <b>*</b> = aceito, com <b>!</b> = erro. "
                 "Nada fica gravado no PTU sem o <b>DS</b>."]
        notes.append("Só comandos com fonte confirmada:")
        notes += [f"• <b>{k}</b>: {v}" for k, v in FONTES.items()]
        notes.append("O manual oficial da FLIR prevalece sobre esta lista.")
        legend = QLabel("<br>".join(notes))
        legend.setWordWrap(True)
        legend.setStyleSheet(f"color:{theme.MUTED}")
        lay.addWidget(legend)
        bb = QDialogButtonBox()
        use = bb.addButton("Usar no Teclado", QDialogButtonBox.ButtonRole.AcceptRole)
        use.clicked.connect(lambda: self._use(self.table.currentRow()))
        bb.addButton("Fechar", QDialogButtonBox.ButtonRole.RejectRole).clicked.connect(self.reject)
        lay.addWidget(bb)
        self.rows: list = []
        self._fill()

    def _fill(self) -> None:
        f = self.filter.text().strip().lower()
        self.rows = [c for c in COMANDOS
                     if not f or f in f"{c.comando} {c.descricao} {c.grupo} {c.exemplo}".lower()]
        t = self.table
        t.setRowCount(0)
        for i, c in enumerate(self.rows):
            t.insertRow(i)
            for col, text in enumerate((c.comando, c.descricao, c.exemplo, c.fonte, c.grupo)):
                it = QTableWidgetItem(text)
                if col in (0, 2):
                    it.setFont(theme.mono_font())
                t.setItem(i, col, it)
        t.resizeRowsToContents()

    def _use(self, row: int) -> None:
        if 0 <= row < len(self.rows):
            self.chosen = first_token(self.rows[row])
            self.accept()


class SequenceDialog(QDialog):
    def __init__(self, name: str = "", sequence: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sequência de envio")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.seq = QLineEdit(sequence)
        self.seq.setFont(theme.mono_font())
        self.seq.setPlaceholderText("ex.: RPS500   ou   PS?")
        form.addRow("Nome", self.name)
        form.addRow("Sequência", self.seq)
        hint = QLabel("Comandos ASCII separados por espaço. Vai com &lt;CR&gt;&lt;LF&gt; no fim.<br>"
                      "Use <b>?</b> onde o valor deve ser digitado na hora do envio.")
        hint.setStyleSheet(f"color:{theme.MUTED}")
        form.addRow(hint)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _accept(self) -> None:
        text = self.seq.text().strip()
        if not text:
            QMessageBox.warning(self, "Sequência", "A sequência está vazia.")
            return
        try:
            text.encode("ascii")
        except UnicodeEncodeError:
            QMessageBox.warning(self, "Sequência", "Use só caracteres ASCII (sem acento).")
            return
        self.accept()

    def values(self) -> dict[str, str]:
        return {"name": self.name.text().strip() or self.seq.text().strip(),
                "sequence": self.seq.text().strip()}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.resize(1280, 800)
        self.session = Session()
        self.tracker = ResponseTracker()
        self.rx = RxChunker()
        self.settings = QSettings("PanTiltConfig", "PanTiltConfig")
        self.project = Project()
        self.path: Path | None = None
        self.dirty = False
        self.lines: list[tuple[float, str, bytes | str]] = []   # (ts, "TX"/"RX"/"ERRO", dados)
        self.mode = "ASCII"
        self.log_file = None
        self.log_path: Path | None = None
        # Algum parâmetro mudou no PTU ('*' a um comando de configuração) e o DS
        # ainda não foi aceito: sem DS, o valor se perde ao desligar o PTU.
        self.pending_ds = False

        self._menu()
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._topbar())
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._sequences_panel())
        split.addWidget(self._comm_panel())
        split.setStretchFactor(1, 1)
        split.setSizes([400, 880])
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 8, 8, 8)
        wl.addWidget(split)
        root.addWidget(wrap, 1)
        self.setCentralWidget(central)

        self.st_conn = QLabel()
        self.st_pos = QLabel()
        self.st_log = QLabel()
        self.st_ds = QLabel()
        self.st_count = QLabel()
        for w in (self.st_conn, self.st_pos, self.st_log, self.st_ds):
            self.statusBar().addWidget(w)
        self.statusBar().addPermanentWidget(self.st_count)

        self._action("Esc", lambda: self.send_text("H", quiet=True))
        for i in range(12):
            self._action(f"F{i + 1}", partial(self.send_sequence, i))
        self.timer = QTimer(self, interval=30, timeout=self._tick)
        self.timer.start()
        self._load_settings()
        self._fill_sequences()
        self._update_state()
        self._refresh_title()

    def _action(self, key: str, fn) -> None:
        act = QAction(self)
        act.setShortcut(QKeySequence(key))
        act.triggered.connect(fn)
        self.addAction(act)

    # ================================================================ construção
    def _menu(self) -> None:
        m = self.menuBar().addMenu("&Arquivo")
        for text, key, fn in (("Novo projeto", "Ctrl+N", self.new_project),
                              ("Abrir projeto…", "Ctrl+O", self.open_project),
                              ("Salvar projeto", "Ctrl+S", self.save_project),
                              ("Salvar projeto como…", "Ctrl+Shift+S", self.save_project_as)):
            a = m.addAction(text)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(lambda _=False, f=fn: f())
        m.addSeparator()
        m.addAction("Sair").triggered.connect(self.close)
        sq = self.menuBar().addMenu("&Sequências")
        sq.addAction("Nova sequência…").triggered.connect(lambda: self.add_sequence())
        sq.addAction("Limpar todas as sequências…").triggered.connect(lambda: self.clear_sequences())
        sq.addAction("Restaurar lista padrão (procedimento PTC)…").triggered.connect(
            lambda: self.restore_default_sequences())
        h = self.menuBar().addMenu("A&juda")
        a = h.addAction("Comandos ASCII do PTU-D300E…")
        a.setShortcut(QKeySequence("Ctrl+H"))
        a.triggered.connect(lambda: self.show_commands())
        h.addSeparator()
        h.addAction("Sobre").triggered.connect(lambda: QMessageBox.about(
            self, APP_NAME, f"<b>{APP_NAME} {APP_VERSION}</b><br>Configuração e comando do "
            "FLIR PTU-D300E por comandos ASCII.<br><br>Porta de fábrica: 9600 baud, 8-N-1, "
            "sem controle de fluxo.<br>Enter envia o comando + &lt;CR&gt;&lt;LF&gt;.<br>"
            "Os valores só ficam no PTU depois do <b>DS</b>."))

    def _topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)
        logo = QLabel()
        logo.setObjectName("Logo")
        pm = QPixmap(str(ASSETS / "pantiltconfig_logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToHeight(LOGO_HEIGHT, Qt.TransformationMode.SmoothTransformation))
        else:
            logo.setText(f"<b style='color:{theme.ORANGE};font-size:22pt'>{APP_NAME}</b>")
        lay.addWidget(logo)
        lay.addSpacing(16)
        lay.addWidget(QLabel("Porta"))
        self.port = QComboBox(editable=True)
        self.port.setMinimumWidth(150)
        self.port.setToolTip("COM do conversor RS-485 (ex.: COM10).\n"
                             "Também aceita socket://IP:porta e loop://")
        lay.addWidget(self.port)
        refresh = QPushButton()
        refresh.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        refresh.setToolTip("Atualizar lista de portas")
        refresh.clicked.connect(self._refresh_ports)
        lay.addWidget(refresh)
        self.baud = QComboBox(editable=True)
        self.baud.addItems(BAUDS)
        self.baud.setToolTip("9600 é o de fábrica. Se só chegar lixo, tente 19200, 38400, 57600, 115200.")
        lay.addWidget(self.baud)
        fixed = QLabel("8-N-1 · sem fluxo")
        fixed.setStyleSheet(f"color:{theme.MUTED}")
        lay.addWidget(fixed)
        self.connect_btn = QPushButton()
        self.connect_btn.setMinimumWidth(190)
        self.connect_btn.clicked.connect(self.toggle_connection)
        lay.addWidget(self.connect_btn)
        lay.addSpacing(12)
        self.log_btn = QPushButton("●  Log em arquivo")
        self.log_btn.setCheckable(True)
        self.log_btn.setToolTip("Grava toda a comunicação num arquivo texto (PTU-D300E_<série>_<data>.txt)")
        self.log_btn.clicked.connect(self.toggle_log)
        lay.addWidget(self.log_btn)
        lay.addStretch(1)
        self.ds_btn = QPushButton("GRAVAR NO PTU (DS)")
        self.ds_btn.setObjectName("Primary")
        self.ds_btn.setToolTip("Envia DS: grava no PTU todos os parâmetros em vigor.\n"
                               "Sem DS, tudo volta ao valor antigo quando o PTU é desligado.")
        self.ds_btn.clicked.connect(lambda: self.send_text("DS"))
        lay.addWidget(self.ds_btn)
        self.halt_btn = QPushButton("■  PARAR (Esc)")
        self.halt_btn.setObjectName("Danger")
        self.halt_btn.setToolTip("Envia H: para os dois eixos")
        self.halt_btn.clicked.connect(lambda: self.send_text("H"))
        lay.addWidget(self.halt_btn)
        self._refresh_ports()
        return bar

    def _sequences_panel(self) -> QWidget:
        panel = Panel()
        lay = panel.body
        lay.addWidget(section_title("Sequências de envio"))
        self.seq_table = QTableWidget(0, 3)
        self.seq_table.setHorizontalHeaderLabels(["Enviar", "Nome", "Sequência"])
        hh = self.seq_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.seq_table.verticalHeader().setVisible(False)
        self.seq_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.seq_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.seq_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.seq_table.cellDoubleClicked.connect(lambda r, _c: self.edit_sequence(r))
        lay.addWidget(self.seq_table, 1)
        for buttons in ((("+ Nova sequência", self.add_sequence), ("Editar", self.edit_sequence),
                         ("Excluir", self.remove_sequence), ("▲", partial(self.move_sequence, -1)),
                         ("▼", partial(self.move_sequence, 1))),
                        (("Limpar todas", self.clear_sequences),
                         ("Restaurar padrão", self.restore_default_sequences))):
            row = QHBoxLayout()
            for text, fn in buttons:
                b = QPushButton(text)
                b.clicked.connect(lambda _=False, f=fn: f())
                row.addWidget(b)
            if len(buttons) == 2:
                row.addStretch(1)
            lay.addLayout(row)
        tip = QLabel("▶ ou F1…F12 envia · duplo clique edita · <b>?</b> = valor digitado no envio")
        tip.setStyleSheet(f"color:{theme.MUTED}")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        return panel

    def _comm_panel(self) -> QWidget:
        panel = Panel()
        lay = panel.body
        head = QHBoxLayout()
        head.addWidget(section_title("Comunicação"))
        self.tabs = QTabBar()
        for m in MODES:
            self.tabs.addTab(m)
        self.tabs.currentChanged.connect(lambda i: self.set_mode(MODES[i]))
        head.addWidget(self.tabs)
        head.addStretch(1)
        clear = QPushButton("Limpar")
        clear.clicked.connect(self.clear_comm)
        head.addWidget(clear)
        lay.addLayout(head)
        self.term = QPlainTextEdit(readOnly=True)
        self.term.setFont(theme.mono_font())
        self.term.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.term.setMaximumBlockCount(MAX_LINES)
        lay.addWidget(self.term, 1)
        kb = QHBoxLayout()
        kb.addWidget(QLabel("Teclado"))
        self.input = HistoryLineEdit()
        self.input.setFont(theme.mono_font())
        self.input.setPlaceholderText("Digite o comando (ex.: RPS) e tecle Enter — vai com <CR><LF>")
        self.input.returnPressed.connect(self._send_input)
        kb.addWidget(self.input, 1)
        send = QPushButton("Enviar")
        send.setObjectName("Primary")
        send.clicked.connect(self._send_input)
        kb.addWidget(send)
        lay.addLayout(kb)
        return panel

    # ================================================================ comunicação
    def _confirm_pending_ds(self, action: str) -> bool:
        """Pergunta antes de `action` se há valor enviado ao PTU e não gravado com DS."""
        if not self.pending_ds:
            return True
        return ask(self, "DS não enviado",
                   "Há parâmetros alterados no PTU que ainda NÃO foram gravados com DS.\n"
                   "Sem o DS, eles voltam ao valor antigo quando o PTU for desligado.\n\n"
                   f"{action} mesmo assim?") == QMessageBox.StandardButton.Yes

    def toggle_connection(self) -> None:
        if self.session.is_open:
            if not self._confirm_pending_ds("Parar a comunicação"):
                return
            self._flush_rx(force=True)
            self.session.close()
        else:
            port = self.port.currentText().strip()
            try:
                baud = int(self.baud.currentText())
            except ValueError:
                QMessageBox.warning(self, APP_NAME, "Baud rate inválido.")
                return
            # 8-N-1 sem controle de fluxo: a configuração de fábrica do PTU
            # (procedimento de referência, Tabela 1). São os padrões de SerialConfig.
            cfg = SerialConfig(port=port, baud=baud, gap_ms=5)
            try:
                self.session.open(SerialTransport(cfg))
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Não foi possível iniciar", f"{port or '(sem porta)'}:\n\n{exc}")
                return
            self._save_settings()
        self._update_state()

    def send_text(self, text: str, quiet: bool = False) -> bool:
        """Envia `text` + <CR><LF>. Comandos duradouros (DS, DF, R) pedem confirmação."""
        text = text.strip()
        if not text:
            return False
        if not self.session.is_open:
            if not quiet:
                QMessageBox.information(self, APP_NAME, "Clique em Iniciar comunicação primeiro.")
            return False
        try:
            payload = (text + CRLF).encode("ascii")
        except UnicodeEncodeError:
            QMessageBox.warning(self, APP_NAME, "Só caracteres ASCII podem ser enviados.")
            return False
        warn = needs_confirmation(text)
        if warn and ask(self, f"Enviar {text}?", warn) != QMessageBox.StandardButton.Yes:
            return False
        try:
            self.session.send(payload)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Falha no envio:\n\n{exc}")
            return False
        self.tracker.sent(text)
        return True

    def _send_input(self) -> None:
        text = self.input.text().strip()
        if text and self.send_text(text):
            self.input.push(text)
            self.input.clear()

    # ================================================================ sequências
    def _fill_sequences(self) -> None:
        t = self.seq_table
        t.setRowCount(0)
        for i, s in enumerate(self.project.sequences):
            t.insertRow(i)
            b = QPushButton(f"▶ F{i + 1}" if i < 12 else "▶")
            b.setToolTip(f"Enviar: {s['sequence']}")
            b.clicked.connect(partial(self.send_sequence, i))
            t.setCellWidget(i, 0, b)
            t.setItem(i, 1, QTableWidgetItem(s["name"]))
            seq = QTableWidgetItem(s["sequence"])
            seq.setFont(theme.mono_font())
            t.setItem(i, 2, seq)

    def send_sequence(self, row: int) -> bool:
        if not 0 <= row < len(self.project.sequences):
            return False
        seq = self.project.sequences[row]
        text = seq["sequence"]
        n = count_params(text)
        values: list[str] = []
        for k in range(n):
            which = f"{k + 1}º '?' de {n}" if n > 1 else "'?'"
            while True:
                val, ok = ask_text(self, "Valor", f"{seq['name']}\n\n{text}\n\nValor do {which}:")
                if not ok:
                    return False
                if valid_value(val.strip()):
                    values.append(val.strip())
                    break
                QMessageBox.warning(self, "Valor", "Digite um valor ASCII, sem espaço.")
        return self.send_text(fill_params(text, values) if n else text)

    def _selected_row(self) -> int:
        rows = self.seq_table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def add_sequence(self) -> None:
        dlg = SequenceDialog(parent=self)
        if dlg.exec():
            self.project.sequences.append(dlg.values())
            self._changed(len(self.project.sequences) - 1)

    def edit_sequence(self, row: int | None = None) -> None:
        row = self._selected_row() if row is None else row
        if not 0 <= row < len(self.project.sequences):
            return
        s = self.project.sequences[row]
        dlg = SequenceDialog(s["name"], s["sequence"], self)
        if dlg.exec():
            self.project.sequences[row] = dlg.values()
            self._changed(row)

    def remove_sequence(self) -> None:
        row = self._selected_row()
        if row < 0:
            return
        name = self.project.sequences[row]["name"]
        if ask(self, APP_NAME, f"Excluir a sequência '{name}'?") == QMessageBox.StandardButton.Yes:
            del self.project.sequences[row]
            self._changed(min(row, len(self.project.sequences) - 1))

    def clear_sequences(self) -> None:
        if not self.project.sequences:
            return
        if ask(self, APP_NAME, f"Apagar as {len(self.project.sequences)} sequências da lista?\n\n"
               "Para desfazer, use Restaurar padrão ou abra o projeto salvo sem salvar este."
               ) == QMessageBox.StandardButton.Yes:
            self.project.sequences = []
            self._changed()

    def restore_default_sequences(self) -> None:
        if ask(self, APP_NAME, "Trocar a lista atual pela lista padrão "
               "(procedimento PTC em F1–F5 e comandos do dia a dia)?") == QMessageBox.StandardButton.Yes:
            self.project.sequences = [dict(s) for s in DEFAULT_SEQUENCES]
            self._changed(0)

    def show_commands(self) -> None:
        dlg = CommandsDialog(self)
        if dlg.exec() and dlg.chosen:
            self.input.setText(dlg.chosen)
            self.input.setFocus()

    def move_sequence(self, delta: int) -> None:
        row = self._selected_row()
        new = row + delta
        if row < 0 or not 0 <= new < len(self.project.sequences):
            return
        seqs = self.project.sequences
        seqs[row], seqs[new] = seqs[new], seqs[row]
        self._changed(new)

    def _changed(self, select: int = -1) -> None:
        self._fill_sequences()
        if select >= 0:
            self.seq_table.selectRow(select)
        self.dirty = True
        self._refresh_title()

    # ================================================================ projeto
    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        ans = ask(
            self, APP_NAME, "O projeto tem alterações não salvas. Salvar agora?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel)
        if ans == QMessageBox.StandardButton.Save:
            return self.save_project()
        return ans == QMessageBox.StandardButton.Discard

    def _docs_dir(self) -> Path:
        d = Path.home() / "Documents" / APP_NAME
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            d = Path.home()
        return d

    def new_project(self) -> None:
        if self._confirm_discard():
            self.project = Project()
            self.path = None
            self.dirty = False
            self._fill_sequences()
            self._refresh_title()

    def open_project(self, path: str | None = None) -> None:
        if not self._confirm_discard():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Abrir projeto", str(self._docs_dir()), FILE_FILTER)
            if not path:
                return
        try:
            self.project = Project.load(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Abrir projeto", f"{path}\n\n{exc}")
            return
        self.path = Path(path)
        self.dirty = False
        if self.project.port and not self.session.is_open:
            self.port.setEditText(self.project.port)
            self.baud.setEditText(str(self.project.baud))
        self._fill_sequences()
        self._refresh_title()

    def save_project(self) -> bool:
        return self._write(self.path) if self.path else self.save_project_as()

    def save_project_as(self) -> bool:
        start = str(self.path or self._docs_dir() / f"PTU-D300E{EXT}")
        path, _ = QFileDialog.getSaveFileName(self, "Salvar projeto", start, FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(EXT):
            path += EXT
        return self._write(Path(path))

    def _write(self, path: Path) -> bool:
        self.project.port = self.port.currentText().strip()
        try:
            self.project.baud = int(self.baud.currentText())
        except ValueError:
            pass
        try:
            self.project.save(path)
        except OSError as exc:
            QMessageBox.warning(self, "Salvar projeto", f"{path}\n\n{exc}")
            return False
        self.path = path
        self.dirty = False
        self._refresh_title()
        return True

    def _refresh_title(self) -> None:
        name = self.path.name if self.path else "Novo projeto"
        self.setWindowTitle(f"{'*' if self.dirty else ''}{name} — {APP_NAME} {APP_VERSION}")

    # ================================================================ log
    def stop_log(self) -> None:
        if self.log_file is None:
            return
        self._flush_rx(force=True)      # a linha incompleta que já chegou vai para o arquivo
        try:
            self.log_file.close()
        except OSError:
            pass
        self.log_file = None
        self.log_btn.setChecked(False)
        self._update_state()

    def toggle_log(self) -> None:
        if self.log_file is not None:
            self.stop_log()
            return
        serial = str(self.settings.value("serial", "SN"))
        default = self._docs_dir() / f"PTU-D300E_{serial}_{datetime.now():%Y%m%d_%H%M}.txt"
        path, _ = QFileDialog.getSaveFileName(
            self, "Log em arquivo — troque SN pelo número de série do PTU", str(default),
            "Texto (*.txt);;Todos os arquivos (*)")
        self.start_log(path)

    def start_log(self, path: str) -> bool:
        if not path:
            self.log_btn.setChecked(False)
            return False
        stem = Path(path).stem.split("_")
        if len(stem) >= 2 and stem[0] == "PTU-D300E":
            self.settings.setValue("serial", stem[1])
        try:
            self.log_file = open(path, "a", encoding="utf-8", newline="\r\n")  # noqa: SIM115
        except OSError as exc:
            QMessageBox.warning(self, "Log", f"{path}\n\n{exc}")
            self.log_btn.setChecked(False)
            return False
        self.log_path = Path(path)
        self.log_btn.setChecked(True)
        self._update_state()
        return True

    # ================================================================ tela
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.term.clear()
        for ts, d, b in self.lines:
            self._paint(ts, d, b)
        self.term.verticalScrollBar().setValue(self.term.verticalScrollBar().maximum())

    def clear_comm(self) -> None:
        self.lines.clear()
        self.term.clear()

    def _paint(self, ts: float, d: str, data: bytes | str) -> None:
        color = {"TX": theme.ORANGE, "RX": theme.RX}.get(d, theme.ERROR)
        # '!' = erro do PTU; o andamento do reset (!T, !P, ...*) não é erro.
        if d == "RX" and isinstance(data, bytes) and data.lstrip().startswith(b"!") \
                and not is_reset_progress(data):
            color = theme.ERROR
        self.term.appendHtml(f'<span style="color:{color};white-space:pre">'
                             f'{html.escape(line(ts, d, data, self.mode))}</span>')

    def _add(self, ts: float, d: str, data: bytes | str) -> None:
        self.lines.append((ts, d, data))
        if len(self.lines) > MAX_LINES:
            del self.lines[: len(self.lines) - MAX_LINES]
        sb = self.term.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        self._paint(ts, d, data)
        if at_bottom:
            sb.setValue(sb.maximum())
        if self.log_file is not None:
            try:
                self.log_file.write(line(ts, d, data, "ASCII") + "\n")
                self.log_file.flush()
            except OSError as exc:
                self._log_failed(exc)
        if d == "RX" and not is_reset_progress(data):
            text = data.decode("ascii", "replace")
            cmd = self.tracker.received(text)
            if cmd and text.lstrip().startswith("*"):
                if cmd == "DS":
                    self.pending_ds = False
                elif changes_setting(cmd):
                    self.pending_ds = True
                self._refresh_ds()
            self._refresh_position()

    def _log_failed(self, exc: OSError) -> None:
        """Pen drive removido, disco cheio...: para o log em vez de falhar a cada linha."""
        path = self.log_path
        bad, self.log_file = self.log_file, None
        try:
            bad.close()
        except OSError:
            pass
        self.log_btn.setChecked(False)
        self._update_state()
        msg = f"O log foi interrompido: não foi possível gravar em\n{path}\n\n{exc}"
        self._add(now(), "ERRO", msg.replace("\n", " "))
        QTimer.singleShot(0, lambda: QMessageBox.warning(self, "Log em arquivo", msg))

    def _refresh_ds(self) -> None:
        self.st_ds.setText(f'   <b style="color:{theme.ORANGE}">⚠ Falta gravar com DS</b>'
                           if self.pending_ds else "")

    def _flush_rx(self, force: bool = False) -> None:
        for ts, chunk in self.rx.flush_idle(force):
            self._add(ts, "RX", chunk)

    def _tick(self) -> None:
        for r in self.session.drain():
            if r.direction == Direction.RX:
                for ts, chunk in self.rx.feed(r.data, r.ts):
                    self._add(ts, "RX", chunk)
            elif r.direction == Direction.TX:
                self._flush_rx(force=True)        # o que já chegou vai antes, na ordem real
                self._add(r.ts, "TX", r.data)
            elif r.direction == Direction.ERROR:
                self._add(r.ts, "ERRO", r.text)
                if r.text.startswith("Erro de leitura") and self.session.transport is not None:
                    self.session.close()
                    self._update_state()
        self._flush_rx()
        self.st_count.setText(f'<span style="color:{theme.ORANGE}">TX</span> {self.session.tx_bytes} B   '
                              f'<span style="color:{theme.RX}">RX</span> {self.session.rx_bytes} B')

    def _refresh_position(self) -> None:
        st = self.tracker.state
        if st.pan_counts is None and st.tilt_counts is None:
            return
        fmt = lambda v: "—" if v is None else str(v)  # noqa: E731
        self.st_pos.setText(f"   Pan {fmt(st.pan_counts)} · Tilt {fmt(st.tilt_counts)} (contagens)")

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
        self.connect_btn.setText("■  Parar comunicação" if on else "▶  Iniciar comunicação")
        self.connect_btn.setObjectName("Danger" if on else "Primary")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)
        self.port.setEnabled(not on)
        self.baud.setEnabled(not on)
        self.ds_btn.setEnabled(on)
        self.halt_btn.setEnabled(on)
        desc = self.session.transport.describe() if on else "Parado"  # type: ignore[union-attr]
        self.st_conn.setText(f'<span style="color:{theme.OK if on else theme.MUTED}">●</span> {desc}')
        self.st_log.setText(f"   Log: {self.log_path.name}" if self.log_file is not None and self.log_path else "")

    def _load_settings(self) -> None:
        geo = self.settings.value("geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
        self.port.setEditText(str(self.settings.value("port", self.port.currentText())))
        self.baud.setEditText(str(self.settings.value("baud", "9600")))
        try:
            self.input.history = list(json.loads(str(self.settings.value("history", "[]"))))
        except json.JSONDecodeError:
            self.input.history = []
        self.input.push("")

    def _save_settings(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("port", self.port.currentText())
        self.settings.setValue("baud", self.baud.currentText())
        self.settings.setValue("history", json.dumps(self.input.history[-50:]))

    def closeEvent(self, ev) -> None:  # noqa: N802
        if not self._confirm_discard() or not self._confirm_pending_ds("Fechar o programa"):
            ev.ignore()
            return
        self._save_settings()
        self.stop_log()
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
        win.open_project(path)
    if selftest:
        QTimer.singleShot(300, lambda: _selftest(win, app))
    return app.exec()


def _selftest(win: MainWindow, app) -> None:
    """Eco em loop://: o que sai tem de voltar como [RX] no formato do Docklight."""
    import tempfile
    log = Path(tempfile.gettempdir()) / "pantiltconfig_selftest.log"
    win._save_settings = lambda: None  # type: ignore[method-assign]
    win.port.setEditText("loop://")
    win.toggle_connection()
    if not win.session.is_open:
        log.write_text("FALHOU: loop:// não abriu\n", encoding="utf-8")
        app.exit(1)
        return
    win.send_text("PP1000")

    def check() -> None:
        text = win.term.toPlainText()
        ok = "[TX] - PP1000<CR><LF>" in text and "[RX] - PP1000<CR><LF>" in text
        log.write_text("OK\n" if ok else "FALHOU: eco não apareceu\n", encoding="utf-8")
        win.session.close()
        win.dirty = False
        app.exit(0 if ok else 1)
    QTimer.singleShot(600, check)
