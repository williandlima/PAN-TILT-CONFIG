"""Janela principal — Fase 1: terminal serial."""

import json
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QSplitter, QVBoxLayout,
                               QWidget)

from commbench import APP_NAME, __version__
from commbench.core.clock import format_ts
from commbench.core.records import Direction
from commbench.core.session import Session
from commbench.gui import theme
from commbench.gui.monitor import MonitorView
from commbench.gui.panels import SidePanel
from commbench.gui.send_bar import SendBar
from commbench.gui.widgets import Panel
from commbench.protocol.formatting import Fmt, to_ascii, to_hex
from commbench.transports.serial_t import SerialConfig, SerialTransport

UI_REFRESH_MS = 50       # atualização da tela em lotes (não trava com fluxo alto)
SIGNAL_POLL_MS = 50


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1280, 780)
        self.session = Session()
        self.settings = QSettings()

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_topbar())

        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        body.setContentsMargins(8, 8, 8, 8)
        self.side = SidePanel()
        body.addWidget(self.side)

        center = Panel()
        self.monitor = MonitorView()
        self.send_bar = SendBar()
        center.body.addWidget(self.monitor, 1)
        center.body.addWidget(self.send_bar)
        body.addWidget(center)
        body.setStretchFactor(1, 1)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 8, 8, 8)
        wl.addWidget(body)
        root.addWidget(wrap, 1)
        self.setCentralWidget(central)
        self._build_statusbar()
        self._build_shortcuts()

        # ligações
        self.send_bar.send_bytes.connect(self.send)
        self.send_bar.error.connect(lambda m: self._flash(f"Erro na sequência: {m}", error=True))
        self.side.signals.rts_changed.connect(self._set_rts)
        self.side.signals.dtr_changed.connect(self._set_dtr)
        self.side.signals.break_requested.connect(self._send_break)

        self.ui_timer = QTimer(self, interval=UI_REFRESH_MS, timeout=self._tick)
        self.ui_timer.start()
        self.sig_timer = QTimer(self, interval=SIGNAL_POLL_MS, timeout=self._poll_signals)

        self._load_settings()
        self._update_state()
        self.session.event(f"{APP_NAME} {__version__} pronto. Escolha a porta e clique em Conectar.")

    # ---- construção ----------------------------------------------------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)
        logo = QLabel(f'Comm<span style="color:{theme.ORANGE}">Bench</span>')
        logo.setObjectName("Logo")
        lay.addWidget(logo)

        self.connect_btn = QPushButton("●  Conectar")
        self.connect_btn.setObjectName("Primary")
        self.connect_btn.setMinimumWidth(130)
        self.connect_btn.setToolTip("Abrir/fechar a porta (F5)")
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.pause_btn = QPushButton("Pausar")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setToolTip("Congela a tela; os dados continuam sendo recebidos e guardados")
        self.pause_btn.toggled.connect(self._toggle_pause)
        clear_btn = QPushButton("Limpar")
        clear_btn.setToolTip("Limpa a tela e os contadores (Ctrl+L)")
        clear_btn.clicked.connect(self.clear)
        comment_btn = QPushButton("Comentário")
        comment_btn.setToolTip("Insere um comentário no registro (Ctrl+K)")
        comment_btn.clicked.connect(self.add_comment)
        save_btn = QPushButton("Salvar…")
        save_btn.setToolTip("Salva a comunicação em texto (Ctrl+S)")
        save_btn.clicked.connect(self.save_text)
        for w in (self.connect_btn, self.pause_btn, clear_btn, comment_btn, save_btn):
            lay.addWidget(w)
        lay.addStretch(1)

        self.time_chk = QCheckBox("Hora")
        self.time_chk.setChecked(True)
        self.time_chk.setToolTip("Mostrar timestamp (ms)")
        self.time_chk.toggled.connect(self._formats_changed)
        lay.addWidget(self.time_chk)
        self.fmt_btns: dict[Fmt, QPushButton] = {}
        for fmt in Fmt:
            b = QPushButton(fmt.value)
            b.setCheckable(True)
            b.setChecked(fmt in (Fmt.HEX, Fmt.ASCII))
            b.setToolTip(f"Mostrar dados em {fmt.value}")
            b.toggled.connect(self._formats_changed)
            self.fmt_btns[fmt] = b
            lay.addWidget(b)
        return bar

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.st_conn = QLabel()
        self.st_tx = QLabel()
        self.st_rx = QLabel()
        self.st_msg = QLabel()
        for w in (self.st_conn, self.st_tx, self.st_rx):
            sb.addWidget(w)
        sb.addPermanentWidget(self.st_msg)

    def _build_shortcuts(self) -> None:
        def act(key, fn):
            a = QAction(self)
            a.setShortcut(QKeySequence(key))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.triggered.connect(fn)
            self.addAction(a)
        act("F5", self.toggle_connection)
        act("Ctrl+L", self.clear)
        act("Ctrl+K", self.add_comment)
        act("Ctrl+S", self.save_text)
        act("Ctrl+B", self._send_break)

    # ---- ações ---------------------------------------------------------
    def toggle_connection(self) -> None:
        if self.session.is_open:
            self.sig_timer.stop()
            self.session.close()
        else:
            cfg = self.side.port.config()
            try:
                self.session.open(SerialTransport(cfg))
            except Exception as exc:  # noqa: BLE001 — mostrar qualquer falha ao usuário
                QMessageBox.warning(self, "Não foi possível conectar",
                                    f"Porta {cfg.port or '(nenhuma)'}:\n\n{exc}")
                return
            self._save_settings()
            self.sig_timer.start()
        self._update_state()

    def send(self, data: bytes) -> None:
        if not self.session.is_open:
            self._flash("Conecte uma porta antes de enviar", error=True)
            return
        try:
            self.session.send(data)
        except Exception as exc:  # noqa: BLE001
            self.session._on_error(f"Falha no envio: {exc}")

    def clear(self) -> None:
        self.session.clear()
        self.session.drain()
        self.monitor.clear()
        self._update_counters()

    def add_comment(self) -> None:
        text, ok = QInputDialog.getText(self, "Comentário", "Texto a inserir no registro:")
        if ok and text.strip():
            self.session.comment(text.strip())

    def save_text(self) -> None:
        default = str(Path.home() / "Documents" / "CommBench" / "comunicacao.txt")
        path, _ = QFileDialog.getSaveFileName(self, "Salvar comunicação", default, "Texto (*.txt)")
        if not path:
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for r in self.session.buffer:
                ts = format_ts(r.ts)
                if r.direction in (Direction.TX, Direction.RX):
                    f.write(f"{ts} {r.direction.value} {to_hex(r.data)}    {to_ascii(r.data)}\n")
                else:
                    f.write(f"{ts} {r.direction.value} {r.text}\n")
        self._flash(f"Salvo em {path}")

    def _set_rts(self, on: bool) -> None:
        if self.session.transport and self.session.transport.supports_signals:
            self.session.transport.set_rts(on)
            self.session.event(f"RTS = {'1' if on else '0'}")

    def _set_dtr(self, on: bool) -> None:
        if self.session.transport and self.session.transport.supports_signals:
            self.session.transport.set_dtr(on)
            self.session.event(f"DTR = {'1' if on else '0'}")

    def _send_break(self) -> None:
        t = self.session.transport
        if not (t and t.supports_signals):
            return
        self.side.signals.brk.set_on(True)
        self.session.event("Break enviado (250 ms)")
        try:
            t.send_break(0.25)
        except Exception as exc:  # noqa: BLE001
            self.session._on_error(f"Break não suportado: {exc}")
        self.side.signals.brk.set_on(False)

    # ---- laços de atualização -----------------------------------------
    def _tick(self) -> None:
        recs = self.session.drain()
        if recs:
            self.monitor.append_records(recs)
            self._update_counters()
            # erro de leitura com a porta aberta = cabo USB removido, etc.
            if any(r.direction == Direction.ERROR and r.text.startswith("Erro de leitura")
                   for r in recs) and self.session.transport is not None:
                self.sig_timer.stop()
                self.session.close()
                self._update_state()

    def _poll_signals(self) -> None:
        t = self.session.transport
        if t and t.supports_signals:
            self.side.signals.show_signals(t.get_signals())

    def _formats_changed(self, *_):
        fmts = [f for f, b in self.fmt_btns.items() if b.isChecked()]
        if not fmts:  # sempre ao menos um formato
            btn = self.sender()
            if isinstance(btn, QPushButton):
                btn.blockSignals(True)
                btn.setChecked(True)
                btn.blockSignals(False)
            return
        self.monitor.set_formats(fmts)
        self.monitor.show_time = self.time_chk.isChecked()
        self.monitor.rebuild(self.session.buffer.snapshot())

    def _toggle_pause(self, on: bool) -> None:
        self.monitor.paused = on
        self.pause_btn.setText("Continuar" if on else "Pausar")
        if not on:
            self.monitor.rebuild(self.session.buffer.snapshot())

    # ---- estado da IHM -------------------------------------------------
    def _update_state(self) -> None:
        connected = self.session.is_open
        self.connect_btn.setText("■  Desconectar" if connected else "●  Conectar")
        self.connect_btn.setObjectName("Danger" if connected else "Primary")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)
        self.side.port.set_locked(connected)
        self.side.signals.set_connected(connected)
        self.send_bar.set_enabled(connected)
        if connected:
            desc = self.session.transport.describe()  # type: ignore[union-attr]
            self.st_conn.setText(f'<span style="color:{theme.OK}">●</span> {desc}')
            self._poll_signals()
        else:
            self.st_conn.setText(f'<span style="color:{theme.MUTED}">●</span> Desconectado')
        self._update_counters()

    def _update_counters(self) -> None:
        self.st_tx.setText(f'<span style="color:{theme.ORANGE}">TX</span> {self.session.tx_bytes:,} B'
                           .replace(",", "."))
        self.st_rx.setText(f'<span style="color:{theme.RX}">RX</span> {self.session.rx_bytes:,} B'
                           .replace(",", "."))

    def _flash(self, text: str, error: bool = False) -> None:
        color = theme.ERROR if error else theme.ORANGE
        self.st_msg.setText(f'<span style="color:{color}">{text}</span>')
        QTimer.singleShot(5000, lambda: self.st_msg.setText(""))

    # ---- preferências --------------------------------------------------
    def _load_settings(self) -> None:
        geo = self.settings.value("window/geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
        raw = self.settings.value("serial/config")
        if raw:
            try:
                data = json.loads(str(raw))
                self.side.port.set_config(SerialConfig(**{k: v for k, v in data.items()
                                                          if k in SerialConfig.__dataclass_fields__}))
            except (ValueError, TypeError):
                pass
        fmts = self.settings.value("view/formats")
        if fmts:
            chosen = str(fmts).split(",")
            for f, b in self.fmt_btns.items():
                b.blockSignals(True)
                b.setChecked(f.value in chosen)
                b.blockSignals(False)
        self.send_bar.edit.history = list(json.loads(str(self.settings.value("send/history", "[]"))))
        self.send_bar.edit.push("")
        self.send_bar.mode.setCurrentText(str(self.settings.value("send/mode", "MISTO")))
        self.send_bar.term.setCurrentText(str(self.settings.value("send/term", "Sem final")))
        self._formats_changed()

    def _save_settings(self) -> None:
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("serial/config", json.dumps(self.side.port.config().to_dict()))
        self.settings.setValue("view/formats",
                               ",".join(f.value for f, b in self.fmt_btns.items() if b.isChecked()))
        self.settings.setValue("send/history", json.dumps(self.send_bar.edit.history[-50:]))
        self.settings.setValue("send/mode", self.send_bar.mode.currentText())
        self.settings.setValue("send/term", self.send_bar.term.currentText())

    def closeEvent(self, ev) -> None:  # noqa: N802
        self._save_settings()
        self.sig_timer.stop()
        self.session.close()
        super().closeEvent(ev)
