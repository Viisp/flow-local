"""Réglages rapides : petit panneau qui s'ouvre près de l'icône de la zone de notification."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .. import audio
from .pages import DEFAULT_LABEL, LANGUAGES
from .widgets import PercentSlider, Row, SecondsSlider, Segmented, Select, StatusDot, Toggle, button, label

WIDTH = 440


def _divider():
    d = QFrame()
    d.setObjectName("divider")
    d.setFixedHeight(1)
    return d


class QuickSettings(QWidget):
    """Les réglages de tous les jours au même endroit. La fenêtre complète garde le reste."""
    open_window = Signal()
    quit_app = Signal()
    changed = Signal()  # une valeur a changé : la fenêtre principale se resynchronise

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        # Popup : se ferme toute seule au clic ailleurs
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        root = QFrame()
        root.setObjectName("popup")
        outer.addWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(16, 14, 16, 10)
        head.addWidget(label("Réglages rapides", "h2"))
        head.addStretch()
        self.dot = StatusDot()
        self.status = label("Prêt", "muted")
        head.addWidget(self.dot)
        head.addSpacing(8)
        head.addWidget(self.status)
        lay.addLayout(head)
        lay.addWidget(_divider())

        self.mic = Select([(DEFAULT_LABEL, "")])
        self.mic.setFixedWidth(210)
        self.mic.currentIndexChanged.connect(lambda: self._set("input_device", self.mic.currentData()))
        self.lang = Select(LANGUAGES)
        self.lang.setFixedWidth(210)
        self.lang.currentIndexChanged.connect(lambda: self._set("language", self.lang.currentData()))
        self.mode = Segmented([("toggle", "Un appui"), ("hold", "Maintenir")], cfg["mode"])
        self.mode.changed.connect(self._on_mode)
        self.silence = SecondsSlider(cfg["silence_seconds"], width=130)
        self.silence.changed.connect(lambda v: self._set("silence_seconds", v))
        self.beeps = Toggle(cfg["beeps"])
        self.beeps.toggled.connect(self._on_beeps)
        self.volume = PercentSlider(cfg["cue_volume"], width=130)
        self.volume.changed.connect(lambda v: self._set("cue_volume", v))
        self.volume.released.connect(
            lambda: audio.play_cue("start", cfg["output_device"], cfg["cue_volume"]))
        self.voice = Toggle(cfg["voice_commands"])
        self.voice.toggled.connect(lambda v: self._set("voice_commands", v))

        self.silence_row = Row("Pause avant de refermer", "", self.silence, compact=True)
        self.volume_row = Row("Volume", "", self.volume, compact=True)
        for i, row in enumerate([Row("Micro", "", self.mic, compact=True),
                                 Row("Langue", "", self.lang, compact=True),
                                 Row("Mode", "", self.mode, compact=True),
                                 self.silence_row,
                                 Row("Sons de début et de fin", "", self.beeps, compact=True),
                                 self.volume_row,
                                 Row("Commandes vocales", "", self.voice, compact=True)]):
            if i:
                lay.addWidget(_divider())
            lay.addWidget(row)

        lay.addWidget(_divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(12, 10, 12, 12)
        open_btn = button("Ouvrir la fenêtre complète", "secondary")
        open_btn.clicked.connect(self._open)
        quit_btn = button("Quitter", "ghost")
        quit_btn.clicked.connect(self._quit)
        foot.addWidget(open_btn)
        foot.addStretch()
        foot.addWidget(quit_btn)
        lay.addLayout(foot)

    # --- état affiché
    def set_status(self, state, text):
        self.dot.set_state(state)
        self.status.setText(text)

    def refresh(self):
        """Relit la config et la liste des micros (un micro branché depuis l'ouverture apparaît)."""
        c = self.cfg
        self.mic.blockSignals(True)
        self.mic.clear()
        for text, data in [(DEFAULT_LABEL, "")] + [(n, n) for n in audio.list_devices("in")]:
            self.mic.addItem(text, data)
        self.mic.blockSignals(False)
        self.mic.set_data(c["input_device"], silent=True)
        self.lang.set_data(c["language"], silent=True)
        self.mode.set_value(c["mode"])
        self.silence.set_value(c["silence_seconds"])
        self.beeps.set_checked(c["beeps"])
        self.volume.set_value(c["cue_volume"])
        self.voice.set_checked(c["voice_commands"])
        self._enable_rows()

    def _enable_rows(self):
        self.silence_row.setEnabled(self.cfg["mode"] == "toggle")
        self.volume_row.setEnabled(self.cfg["beeps"])

    # --- actions
    def _set(self, key, value):
        self.cfg.set(key, value)
        self.changed.emit()

    def _on_mode(self, mode):
        self._set("mode", mode)
        self._enable_rows()

    def _on_beeps(self, on):
        self._set("beeps", on)
        self._enable_rows()

    def _open(self):
        self.hide()
        self.open_window.emit()

    def _quit(self):
        self.hide()
        self.quit_app.emit()

    def show_near_cursor(self):
        """S'affiche juste au-dessus de l'endroit où l'utilisateur vient de cliquer (icône de la zone de notification)."""
        self.refresh()
        self.adjustSize()
        pos = QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(pos.x() - self.width() // 2, area.left() + 8), area.right() - self.width() - 8)
        y = min(max(pos.y() - self.height() - 12, area.top() + 8), area.bottom() - self.height() - 8)
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
