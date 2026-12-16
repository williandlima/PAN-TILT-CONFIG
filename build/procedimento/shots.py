"""Telas do PAN-TILT CONFIG para o procedimento PTC (versão 0.5.x).

Roda o programa real contra o PTU EMULADO de tests/fake_ptu.py (respostas do
procedimento com Docklight, firmware v3.5.0) e grava as figuras do documento.
A porta aparece como COM10 só nas figuras: o emulador é um socket local.

Uso (na raiz do repositório):
    echo '{"screens":[{"name":"t","x":0,"y":0,"width":3840,"height":2160,"dpr":2}]}' > tela.json
    QT_QPA_PLATFORM=offscreen:configfile=tela.json QT_SCALE_FACTOR=2 PYTHONPATH=src:tests python build/procedimento/shots.py <pasta>
(tela virtual grande com escala 2: figuras nítidas e diálogos com a largura normal)
f2_gerenciador.png (tela do Windows, tirada do PDF original) é copiada à parte.
"""
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())

import commbench.ptu.app as A  # noqa: E402
from commbench.gui import theme  # noqa: E402
from fake_ptu import FakePtu  # noqa: E402

app = QApplication([])
theme.apply(app)
QMessageBox.information = staticmethod(lambda *a, **k: None)
_shot_next_question = []          # nome do arquivo para a próxima pergunta


def _ask(parent, title, text, buttons=A._YES_NO):
    if _shot_next_question:
        box = A.question_box(parent, title, text, buttons)
        box.show()
        pump(0.3)
        box.grab().save(str(OUT / _shot_next_question.pop()))
        box.close()
    return QMessageBox.StandardButton.Yes


A.ask = _ask


def _ask_password(parent, title, label):
    """Mostra o diálogo de senha (figura) e responde a senha de fábrica."""
    from PySide6.QtWidgets import QInputDialog, QLineEdit
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextEchoMode(QLineEdit.EchoMode.Password)
    dlg.setOkButtonText("OK")
    dlg.setCancelButtonText("Cancelar")
    dlg.setTextValue("••••••••••")
    dlg.show()
    pump(0.3)
    dlg.grab().save(str(OUT / "f12_senha.png"))
    dlg.close()
    return FIG_PW, True


A.ask_password = _ask_password
FIG_PW = "figura1234"          # senha só destas figuras (a inicial obriga troca no 1º acesso)


def pump(s, until=lambda: False):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        if until():
            return
        time.sleep(0.01)


def crop(widget, w, name):
    """Recorte de um widget da janela w (na escala da tela)."""
    img = w.grab()
    p = widget.mapTo(w, QPoint(0, 0))
    k = img.devicePixelRatio()
    r = QRect(p, widget.size()).adjusted(-6, -6, 6, 6)
    r = QRect(int(r.x() * k), int(r.y() * k), int(r.width() * k), int(r.height() * k)).intersected(img.rect())
    img.copy(r).save(str(OUT / name))


def window(f, mode):
    w = A.MainWindow()
    w._save_settings = lambda: None
    w._port_desc = lambda: "COM10 9600 8N1"
    w.resize(1400, 860)
    w.show()
    if mode == A.ENG:
        w.set_eng_password(FIG_PW)
    w.set_op_mode(mode)
    w.port.setEditText(f.url)
    return w


def fill(w):
    w.serie.setText("PTU-0457")
    w.operador.setText("J. Silva")
    w.op_id.setText("IF-1234")


def fake_port(w):
    # depois de conectado o texto da porta é só exibição
    w.port.setEditText("COM10")
    w.session.transport.describe = lambda: "COM10 · 9600 8N1"
    w._update_state()
    pump(0.2)


def close(w, f, d=None):
    w.pending_ds = False
    if w.session.is_open:
        w.session.close()
    w.dirty = False
    if d:
        d.close()
    w.close()
    f.close()


# ---------------------------------------------------- produção, APROVADO
f = FakePtu(reset_s=3)
w = window(f, A.PROD)
w.port.setEditText("COM10")
pump(0.3)
w.grab().save(str(OUT / "f3_janela.png"))                       # vazia, modo produção
crop(w.mode_btns[A.ENG].parentWidget(), w, "f4_barra.png")
fill(w)
pump(0.2)
crop(w.serie.parentWidget().parentWidget(), w, "f5_dados.png")
w.port.setEditText(f.url)
_shot_next_question.append("f6_confirma.png")
w.start_production()
fake_port(w)
pump(15, lambda: w.seq.current is not None and w.seq.current.comando == "R")
pump(1.0)
w.grab().save(str(OUT / "f7_reset.png"))                         # reset em andamento
pump(30, lambda: not w.running)
pump(0.5)
d = w.report_dlg
d.hide()
pump(0.2)
w.grab().save(str(OUT / "f8_aprovado.png"))
d.resize(900, 1100)
d.show()
pump(0.4)
d.grab().save(str(OUT / "f9_folha.png"))
close(w, f, d)

# ---------------------------------------------------- produção, REPROVADO (limite TN fora)
f = FakePtu(limits={"TN": -7600})
w = window(f, A.PROD)
fill(w)
w.start_production()
fake_port(w)
pump(30, lambda: not w.running)
pump(0.5)
d = w.report_dlg
d.resize(900, 1100)
pump(0.4)
img = d.grab()                                                    # só o topo: veredito, falhas, etapas
k = img.devicePixelRatio()
img.copy(0, 0, img.width(), int(760 * k)).save(str(OUT / "f10_reprovado.png"))
close(w, f, d)

# ---------------------------------------------------- engenharia
f = FakePtu()
w = window(f, A.ENG)
fill(w)
w.toggle_connection()
fake_port(w)
pump(15, lambda: w.eng_initial is not None)
pump(0.5)
w.grab().save(str(OUT / "f11_engenharia.png"))
pd = A.PasswordDialog(w, check_current=lambda pw: True)          # Modo › Alterar senha da engenharia
pd.current.setText("senha-atual")
pd.new.setText("nova-senha")
pd.confirm.setText("nova-senha")
pd.show()
pump(0.3)
pd.grab().save(str(OUT / "f13_alterar_senha.png"))
pd.close()
close(w, f)
print("figuras em", OUT)

# 300 dpi na largura do documento (6,6") basta, e telas de programa cabem em 256
# cores sem perder nitidez: o .docx fica abaixo do limite de 4 MB de download
from PIL import Image  # noqa: E402
for png in OUT.glob("f*.png"):
    im = Image.open(png).convert("RGB")
    if im.width > 2000:
        im = im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS)
    im.quantize(256).save(png, optimize=True)
