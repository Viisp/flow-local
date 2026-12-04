"""Pastille flottante affichée pendant la dictée : niveau réel du micro, durée, état."""
from collections import deque

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .theme import C
from .widgets import mono_font

W, H, BARS = 220, 44, 22


class Pill(QWidget):
    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(W, H)
        self.mode = "recording"
        self.levels = deque([0.0] * BARS, maxlen=BARS)
        self.setWindowOpacity(0.0)

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.finished.connect(self._after_fade)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)

    def place(self):
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - W // 2, screen.bottom() - H - 28)

    def show_mode(self, mode):
        self.mode = mode
        if not self.isVisible():
            self.levels = deque([0.0] * BARS, maxlen=BARS)
            self.place()
            self.show()
        self.timer.start()
        self._fade_to(1.0, 140)
        self.update()

    def hide_pill(self):
        self._fade_to(0.0, 100)

    def _fade_to(self, value, ms):
        self.fade.stop()
        self.fade.setDuration(ms)
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(value)
        self.fade.start()

    def _after_fade(self):
        if self.windowOpacity() <= 0.01:
            self.timer.stop()
            self.hide()

    def tick(self):
        self.levels.append(self.engine.level if self.mode == "recording" else 0.0)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(C.line2), 1))
        p.setBrush(QColor(C.surface))
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), H / 2, H / 2)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.accent) if self.mode == "recording" else QColor(C.t3))
        p.drawEllipse(QRectF(18, H / 2 - 4, 8, 8))

        if self.mode == "recording":
            bar_w, gap = 3, 3
            x0 = 40
            p.setBrush(QColor(C.t1))
            for i, lv in enumerate(self.levels):
                h = 4 + lv * (H - 18)
                p.drawRoundedRect(QRectF(x0 + i * (bar_w + gap), (H - h) / 2, bar_w, h), 1.5, 1.5)
            p.setPen(QColor(C.t2))
            p.setFont(mono_font(12))
            sec = int(self.engine.elapsed)
            p.drawText(QRectF(W - 54, 0, 40, H), Qt.AlignRight | Qt.AlignVCenter, f"{sec // 60}:{sec % 60:02d}")
        else:
            p.setPen(QColor(C.t1))
            f = self.font()
            f.setPixelSize(13)
            p.setFont(f)
            p.drawText(QRectF(40, 0, W - 56, H), Qt.AlignLeft | Qt.AlignVCenter, "Transcription")
