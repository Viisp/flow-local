"""Capture chaque page et la pastille en PNG pour contrôle visuel (sans charger le modèle)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from flowlocal import system  # noqa: E402

system.add_cuda_dlls()
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from flowlocal.config import Config  # noqa: E402
from flowlocal.engine import Engine  # noqa: E402
from flowlocal.history import History  # noqa: E402
from flowlocal.hotkey import HotkeyCapture, HotkeyWatcher  # noqa: E402
from flowlocal.ui.pill import Pill  # noqa: E402
from flowlocal.ui.theme import QSS  # noqa: E402
from flowlocal.ui.window import MainWindow  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

app = QApplication(sys.argv)
app.setStyle("Fusion")
f = QFont("Segoe UI Variable Text")
f.setPixelSize(13)
app.setFont(f)
app.setStyleSheet(QSS)

cfg, hist = Config(), History()
hist.path = OUT / "history.json"  # jamais l'historique réel
hist.items = []
if not hist.items:
    hist.add("Salut Tom, peux-tu m'envoyer le devis avant midi ? Je le valide dès que je l'ai reçu.", 0.8, 17)
    hist.add("Rappelle-moi de commander le micro cravate demain matin.", 0.6, 9)
engine = Engine(cfg)
engine.model_name = "large-v3-turbo"
watcher = HotkeyWatcher(engine, cfg)
win = MainWindow(engine, cfg, hist, HotkeyCapture(watcher), lambda: None)
win.home.set_status("ready", "Prêt")
win.model.set_compute("GPU")
win.home.refresh()
win.show()


def shoot(i):
    names = ["home", "shortcuts", "audio", "model", "history"]
    if i >= len(names):
        pill = Pill(engine)
        pill.mode = "recording"
        import math
        for k in range(22):
            pill.levels.append(0.15 + 0.5 * abs(math.sin(k / 2.5)))
        pill.setWindowOpacity(1)
        pill.grab().save(str(OUT / "pill.png"))
        pill.mode = "working"
        pill.grab().save(str(OUT / "pill_working.png"))
        from flowlocal.ui.quick import QuickSettings
        q = QuickSettings(cfg)
        q.refresh()
        q.adjustSize()
        q.set_status("ready", "Prêt")
        q.grab().save(str(OUT / "quick.png"))
        app.quit()
        return
    win.stack.setCurrentIndex(i)
    win.group.buttons()[i].setChecked(True)
    QTimer.singleShot(400, lambda: (win.grab().save(str(OUT / f"{names[i]}.png")), shoot(i + 1)))


QTimer.singleShot(600, lambda: shoot(0))
app.exec()
print("done")
