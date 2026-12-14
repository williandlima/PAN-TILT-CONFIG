"""Telas do PAN-TILT CONFIG para o PTC, com um PTU EMULADO numa pty.

O emulador reproduz o comportamento registrado nas capturas do procedimento
original (firmware v3.5.0): eco de cada byte, '*' para comando aceito,
'* Tilt/Pan reset speed is N' na consulta, e a mensagem de partida.

Uso (Linux ou macOS — a porta serial virtual é uma pty):
    QT_SCALE_FACTOR=2 python build/procedimento/shots.py <pasta_de_saída>
Depois: node build/procedimento/make_doc.js <pasta_de_saída> <arquivo.docx>
(make_doc.js também precisa de f2_gerenciador.png, a Figura 2 do PTC original).
"""
import os, sys, threading, time
from pathlib import Path
if sys.platform == "win32":
    sys.exit("shots.py precisa de Linux ou macOS (usa uma pty como porta serial virtual).")
import pty, tty
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
if len(sys.argv) < 2:
    sys.exit(__doc__)
OUT = sys.argv[1]
Path(OUT).mkdir(parents=True, exist_ok=True)

master, slave = pty.openpty()
tty.setraw(slave)
SLAVE = os.ttyname(slave)
state = {"RTS": 1000, "RPS": 1000}
def ptu():
    buf = b""
    while True:
        try:
            data = os.read(master, 256)
        except OSError:
            return
        os.write(master, data)                 # eco, como o PTU (EE)
        buf += data
        while b"\n" in buf or b"\r" in buf:
            i = min(x for x in (buf.find(b"\r"), buf.find(b"\n")) if x >= 0)
            cmd, buf = buf[:i].strip().upper().decode(), buf[i+1:]
            if not cmd:
                continue
            if cmd in ("RTS", "RPS"):
                eixo = "Tilt" if cmd == "RTS" else "Pan"
                resp = f"* {eixo} reset speed is {state[cmd]}"
            elif cmd[:3] in ("RTS", "RPS") and cmd[3:].isdigit():
                state[cmd[:3]] = int(cmd[3:]); resp = "*"
            elif cmd == "DS":
                resp = "*"
            else:
                resp = "! Illegal command"
            time.sleep(0.015)
            os.write(master, (resp + "\r\n").encode())
def power_up():
    os.write(master, b"\x00\x00?\x00\x01?\x00\x00\x02\x00")
    time.sleep(0.3)
    os.write(master, b"\r\n### PAN-TILT CONTROLLER\r\n### v3.5.0, (C)2010-2017 FLIR Systems, Inc., All Rights Reserved\r\nInitializing...")
    time.sleep(0.6)
    os.write(master, b"!T!T!P!P*\r\n")
threading.Thread(target=ptu, daemon=True).start()

from PySide6.QtCore import QSettings, QRect
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, OUT + "/st")
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([])
from commbench.gui import theme
from commbench.ptu.app import MainWindow
from commbench.ptu.docklight import needs_confirmation
theme.apply(app)
import commbench.ptu.app as pa; pa.ask = lambda *a, **k: QMessageBox.StandardButton.Yes
w = MainWindow(); w._save_settings = lambda: None; w.resize(1300, 760); w.show()
def pump(t):
    e = time.time() + t
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)
def grab(name, widget=None, rect=None):
    pump(0.3)
    pm = (widget or w).grab(rect) if rect else (widget or w).grab()
    pm.save(f"{OUT}/{name}.png")
def comm(name):
    grab(name, w.term.parentWidget())
def typed(cmd, wait=0.5):
    w.input.setText(cmd); pump(0.15); w._send_input(); pump(wait)

w.port.setEditText(SLAVE); w.baud.setEditText("9600")
grab("f3_janela")                                            # projeto novo, parado
bar = w.centralWidget().layout().itemAt(0).widget()
grab("f4_barra", bar)
w.toggle_connection()
w.start_log(OUT + "/PTU-D300E_SN_20261214_1019.txt")
pump(0.4)
grab("f5_iniciado")
typed("rts500"); typed("RPS500"); typed("RTS")
comm("f6_passos1a3")
w.clear_comm()
from commbench.ptu.app import question_box
box = question_box(w, "Enviar DS?", needs_confirmation("DS")); box.setStyleSheet("QLabel#qt_msgbox_label{min-width:330px}")
box.show(); pump(0.2); box.adjustSize(); pump(0.3); box.grab().save(f"{OUT}/f7_confirma_ds.png"); box.close()
typed("RPS"); typed("DS")
comm("f8_passos4e5")
w.clear_comm()
power_up(); pump(1.3)
typed("RTS"); typed("RPS")
comm("f9_partida")
w.toggle_log()
print("pty:", SLAVE)
w.session.close()

# ---- recorte das telas de comunicação + destaque (vermelho) das respostas
# Índices = linhas de texto na tela (0 = primeira). Tupla = bloco de linhas.
from PIL import Image, ImageDraw
import numpy as np
MARCAS = {"f6_passos1a3": [2, 5, 8], "f8_passos4e5": [2, 5], "f9_partida": [(1, 3), 6, 9]}
for nome, marcas in MARCAS.items():
    im = Image.open(f"{OUT}/{nome}.png").convert("RGB")
    a = np.asarray(im).astype(int)
    h = a.shape[0]
    rows = [y for y in range(90, h - 140) if (a[y, 40:a.shape[1] - 40].max(axis=1) > 150).sum() > 3]
    grupos, ini, ant = [], rows[0], rows[0]
    for y in rows[1:]:
        if y - ant > 3:
            grupos.append((ini, ant)); ini = y
        ant = y
    grupos.append((ini, ant))
    grupos = [g for g in grupos if g[1] - g[0] > 8]
    dr = ImageDraw.Draw(im)
    for m in marcas:
        i0, i1 = (m, m) if isinstance(m, int) else m
        y0, y1 = grupos[i0][0] - 6, grupos[i1][1] + 6
        xs = np.where((a[y0:y1, 30:a.shape[1] - 40].max(axis=2) > 150).any(axis=0))[0]
        dr.rectangle((24, y0, 30 + xs.max() + 10, y1), outline=(230, 40, 40), width=4)
    im.crop((0, 0, im.width, max(rows) + 30)).save(f"{OUT}/{nome}_c.png")
print("telas em", OUT)
