"""Monitor de comunicação: ASCII/HEX/DEC/BIN simultâneos, timestamp e cores."""

import html

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from commbench.core.clock import format_ts
from commbench.core.records import Direction, Record
from commbench.gui import theme
from commbench.protocol.formatting import Fmt, render

_DIR_COLOR = {Direction.TX: theme.ORANGE, Direction.RX: theme.RX,
              Direction.COMMENT: theme.COMMENT, Direction.EVENT: theme.MUTED,
              Direction.ERROR: theme.ERROR}


class MonitorView(QPlainTextEdit):
    MAX_LINES = 100_000

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Monitor")
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setMaximumBlockCount(self.MAX_LINES)
        self.setFont(theme.mono_font(10))
        self.formats: list[Fmt] = [Fmt.HEX, Fmt.ASCII]
        self.show_time = True
        self.paused = False

    # ---- API -----------------------------------------------------------
    def set_formats(self, formats: list[Fmt]) -> None:
        order = [Fmt.ASCII, Fmt.HEX, Fmt.DEC, Fmt.BIN]
        self.formats = [f for f in order if f in formats] or [Fmt.HEX]

    def append_records(self, records: list[Record]) -> None:
        if self.paused or not records:
            return
        sb = self.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        lines: list[str] = []
        for r in records:
            lines.extend(self._lines(r))
        cur = QTextCursor(self.document())
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.beginEditBlock()
        for i, line in enumerate(lines):
            if not self.document().isEmpty() or i:
                cur.insertBlock()
            cur.insertHtml(line)
        cur.endEditBlock()
        if at_bottom:
            sb.setValue(sb.maximum())

    def rebuild(self, records: list[Record]) -> None:
        """Redesenha a partir do buffer (ao trocar formatos/timestamp)."""
        self.clear()
        paused, self.paused = self.paused, False
        self.append_records(records[-20_000:])
        self.paused = paused

    # ---- formatação ----------------------------------------------------
    def _prefix(self, r: Record, first: bool) -> str:
        if not first:
            pad = (12 + 2 if self.show_time else 0) + 4
            return "&nbsp;" * pad
        ts = f'<span style="color:{theme.MUTED}">{format_ts(r.ts)}</span>&nbsp;&nbsp;' if self.show_time else ""
        label = {Direction.COMMENT: "#&nbsp;", Direction.EVENT: "--", Direction.ERROR: "!!"}.get(
            r.direction, r.direction.value)
        return f'{ts}<b style="color:{_DIR_COLOR[r.direction]}">{label}</b>&nbsp;&nbsp;'

    def _lines(self, r: Record) -> list[str]:
        color = _DIR_COLOR[r.direction]
        if r.direction in (Direction.TX, Direction.RX):
            out = []
            for i, fmt in enumerate(self.formats):
                text = html.escape(render(r.data, fmt))
                tag = "" if len(self.formats) == 1 else \
                    f'<span style="color:{theme.MUTED}">{fmt.value[:3]:<3}&nbsp;</span>'
                out.append(f'{self._prefix(r, i == 0)}{tag}<span style="color:{color}">{text}</span>')
            return out
        style = f"color:{color};"
        if r.direction == Direction.COMMENT:
            style += "font-style:italic;"
        return [f'{self._prefix(r, True)}<span style="{style}">{html.escape(r.text)}</span>']
