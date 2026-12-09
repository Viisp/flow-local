"""Composants maison : carte, ligne de réglage, interrupteur, contrôle segmenté, touches, vumètre."""
from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from . import icons
from .theme import C


def mono_font(px):
    f = QFont()
    f.setFamilies(["Cascadia Mono", "Consolas"])
    f.setPixelSize(px)
    return f


def label(text, name="", wrap=False):
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


class Card(QFrame):
    """Carte : lignes séparées par des filets, ou contenu libre."""

    def __init__(self, padding=0):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(padding, padding, padding, padding)
        self.box.setSpacing(0)

    def add_row(self, row):
        if self.box.count():
            div = QFrame()
            div.setObjectName("divider")
            div.setFixedHeight(1)
            self.box.addWidget(div)
        self.box.addWidget(row)


class Row(QWidget):
    """Titre + description à gauche, contrôle à droite. Hauteur minimale 64."""

    def __init__(self, title, desc="", control=None, vertical=False, compact=False):
        super().__init__()
        self.title = title          # pour la recherche Ctrl + K
        self.setMinimumHeight(48 if compact else 50)
        outer = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        outer.setContentsMargins(16, 6, 16, 6) if compact else outer.setContentsMargins(18, 8, 18, 8)
        outer.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "h2"))
        if desc:                                   # explication au survol : la page reste légère
            self.setToolTip(desc)
        outer.addLayout(texts, 1)
        if control is not None:
            if vertical:
                outer.addWidget(control)
            else:
                outer.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)


class Toggle(QAbstractButton):
    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 24)
        self._x = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._slide)

    def set_checked(self, on):
        """Met à jour l'état sans émettre de signal ni animer (resynchronisation avec la config)."""
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._x = 1.0 if on else 0.0
        self.update()

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._x)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def _get(self):
        return self._x

    def _set(self, v):
        self._x = v
        self.update()

    knob = Property(float, _get, _set)

    def paintEvent(self, _):
        # interrupteur façon Geist (référence de Tom) : piste pilule, rond clair avec une ombre fine, accent quand activé
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        w, h = self.width(), self.height()
        off, on = QColor("#0a0a0a"), QColor(C.accent)
        mix = QColor(*(int(off.getRgb()[i] + (on.getRgb()[i] - off.getRgb()[i]) * self._x) for i in range(3)))
        p.setBrush(mix)
        p.setPen(QPen(QColor(255, 255, 255, 60 if self.hasFocus() else 36), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), (h - 1) / 2, (h - 1) / 2)
        d = h - 2
        x = 1 + (w - d - 2) * self._x
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(QRectF(x - 0.5, 1.5, d + 1, d + 1))
        p.setBrush(QColor("#ededed"))
        p.drawEllipse(QRectF(x, 1, d, d))


class Segmented(QFrame):
    """Choix exclusif : un fond glisse sous l'option choisie."""

    changed = Signal(str)

    def __init__(self, options, value, tips=None):
        super().__init__()
        self.setObjectName("seg")
        tips = tips or {}                  # explication propre à chaque choix, au survol
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.thumb = QFrame(self)
        self.thumb.setObjectName("segthumb")
        self.thumb.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.thumb.hide()
        self._anim = QPropertyAnimation(self.thumb, b"geometry", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for key, text in options:
            b = QPushButton(text)
            b.setObjectName("segbtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(key == value)
            if tips.get(key):
                b.setToolTip(tips[key])
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[key] = b

    def _pick(self, key):
        self._move(True)
        self.changed.emit(key)

    def _move(self, animate):
        b = self.group.checkedButton()
        if b is None:
            self.thumb.hide()
            return
        g = b.geometry()
        self._anim.stop()
        if animate and self.thumb.isVisible():
            self._anim.setStartValue(self.thumb.geometry())
            self._anim.setEndValue(g)
            self._anim.start()
        else:
            self.thumb.setGeometry(g)
        self.thumb.show()
        self.thumb.lower()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._move(False)

    def showEvent(self, e):
        super().showEvent(e)
        self._move(False)

    def set_value(self, key):
        """Sélectionne une option ; si la valeur est personnalisée, aucune option n'est cochée."""
        self.group.setExclusive(False)
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self.group.setExclusive(True)
        self._move(True)


class Select(QComboBox):
    def __init__(self, items, value=None):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setMaxVisibleItems(10)
        self.setFixedWidth(300)
        self.view().setMinimumWidth(460)
        for text, data in items:
            self.addItem(text, data)
        if value is not None:
            self.set_data(value)
        self._chev = icons.pixmap("chevron", C.t2, 16)

    def set_data(self, data, silent=False):
        i = self.findData(data)
        if silent:
            self.blockSignals(True)
        self.setCurrentIndex(i if i >= 0 else 0)
        if silent:
            self.blockSignals(False)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.drawPixmap(self.width() - 28, (self.height() - 16) // 2, self._chev)


class KeyCaps(QWidget):
    """Les touches du raccourci dessinées comme des touches de clavier."""

    def __init__(self, keys=(), px=13, height=32):
        super().__init__()
        self.keys = list(keys)
        self.px = px
        self.cap_h = height
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_keys(self, keys):
        self.keys = list(keys)
        self.updateGeometry()
        self.update()

    def _widths(self):
        fm = QFontMetrics(mono_font(self.px))
        return [max(self.cap_h, fm.horizontalAdvance(k) + 24) for k in self.keys]

    def sizeHint(self):
        w = sum(self._widths()) + 8 * max(0, len(self.keys) - 1)
        return QSize(w + 2, self.cap_h + 4)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(mono_font(self.px))
        x = 1.0
        for k, w in zip(self.keys, self._widths()):
            body = QRectF(x, 0.5, w, self.cap_h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#0a0a0a"))
            p.drawRoundedRect(body.translated(0, 3), 4, 4)
            p.setBrush(QColor(C.raised))
            p.setPen(QPen(QColor(C.line2), 1))
            p.drawRoundedRect(body, 4, 4)
            p.setPen(QColor(C.t1))
            p.drawText(body, Qt.AlignCenter, k)
            x += w + 8


class LevelMeter(QWidget):
    """Vumètre à graduations : niveau réel du micro."""

    def __init__(self, ticks=36):
        super().__init__()
        self.ticks = ticks
        self.level = 0.0
        self.setFixedHeight(16)
        self.setMinimumWidth(240)

    def set_level(self, v):
        if abs(v - self.level) > 0.004:
            self.level = v
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = self.ticks
        gap = 3
        w = (self.width() - gap * (n - 1)) / n
        p.setPen(Qt.NoPen)
        for i in range(n):
            lit = (i + 1) / n <= self.level
            if lit:
                p.setBrush(QColor(C.accent) if i >= n - 3 else QColor(C.t1))
            else:
                p.setBrush(QColor(C.line2))
            p.drawRoundedRect(QRectF(i * (w + gap), 0, w, self.height()), 1.5, 1.5)


class StatusDot(QWidget):
    COLORS = {"ready": C.t1, "recording": C.accent, "working": C.t2, "loading": C.t3, "error": C.accent}

    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 10)
        self.state = "loading"

    def set_state(self, s):
        self.state = s
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.COLORS.get(self.state, C.t3)))
        p.drawEllipse(QRectF(1, 1, 8, 8))


class SecondsSlider(QWidget):
    """Curseur de durée en secondes (pas de 0,1 s) avec sa valeur affichée à droite."""
    changed = Signal(float)

    def __init__(self, value, low=0.8, high=8.0, width=220):
        super().__init__()
        from PySide6.QtWidgets import QSlider

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(low * 10), int(high * 10))
        self.slider.setValue(int(round(value * 10)))
        self.slider.setFixedWidth(width)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.value_label = label("", "mono")
        self.value_label.setFixedWidth(48)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.slider.valueChanged.connect(self._moved)
        lay.addWidget(self.slider)
        lay.addWidget(self.value_label)
        self._show(self.slider.value())

    def set_value(self, seconds):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(seconds * 10)))
        self.slider.blockSignals(False)
        self._show(self.slider.value())

    def _show(self, v):
        self.value_label.setText(f"{v / 10:.1f} s".replace(".", ","))

    def _moved(self, v):
        self._show(v)
        self.changed.emit(v / 10)


class PercentSlider(QWidget):
    """Curseur de 0 à 100 % avec sa valeur à droite. `released` part quand on lâche le curseur."""
    changed = Signal(float)
    released = Signal()

    def __init__(self, value, width=220):
        super().__init__()
        from PySide6.QtWidgets import QSlider

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setValue(int(round(value * 100)))
        self.slider.setFixedWidth(width)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.value_label = label("", "mono")
        self.value_label.setFixedWidth(48)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.slider.valueChanged.connect(self._moved)
        self.slider.sliderReleased.connect(self.released.emit)
        lay.addWidget(self.slider)
        lay.addWidget(self.value_label)
        self.value_label.setText(f"{self.slider.value()} %")

    def set_value(self, fraction):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(fraction * 100)))
        self.slider.blockSignals(False)
        self.value_label.setText(f"{self.slider.value()} %")

    def _moved(self, v):
        self.value_label.setText(f"{v} %")
        self.changed.emit(v / 100)


class CorrectionsEditor(QWidget):
    """Liste de paires « ce que le modèle écrit » -> « ce que tu veux »."""
    changed = Signal(list)

    def __init__(self, pairs):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        self.rows_lay = QVBoxLayout()
        self.rows_lay.setSpacing(8)
        outer.addLayout(self.rows_lay)
        for a, b in pairs:
            self._add(a, b, emit=False)
        if not pairs:
            self._add("", "", emit=False)
        add = button("Ajouter une correction", "secondary", "plus")
        add.clicked.connect(lambda: self._add("", ""))
        outer.addWidget(add, 0, Qt.AlignLeft)

    def _add(self, src, dst, emit=True):
        from PySide6.QtWidgets import QLineEdit

        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        a, b = QLineEdit(src), QLineEdit(dst)
        first = self.rows_lay.count() == 0
        a.setPlaceholderText("pi side six" if first else "Ce que le modèle écrit")
        b.setPlaceholderText("PySide6" if first else "Ce que tu veux")
        arrow = QLabel()
        arrow.setPixmap(icons.pixmap("arrow", C.t3, 16))
        arrow.setFixedWidth(16)
        rm = button("", "ghost", "trash")
        rm.setFixedSize(36, 36)
        rm.setStyleSheet("padding: 0;")
        rm.setToolTip("Supprimer")
        for w in (a, b):
            w.textChanged.connect(self._emit)
        rm.clicked.connect(lambda: self._remove(row))
        lay.addWidget(a, 1)
        lay.addWidget(arrow)
        lay.addWidget(b, 1)
        lay.addWidget(rm)
        row.fields = (a, b)
        self.rows_lay.addWidget(row)
        if emit:
            a.setFocus()

    def _remove(self, row):
        self.rows_lay.removeWidget(row)
        row.deleteLater()
        if self.rows_lay.count() == 0:
            self._add("", "", emit=False)
        self._emit()

    def _emit(self, *_):
        pairs = []
        for i in range(self.rows_lay.count()):
            w = self.rows_lay.itemAt(i).widget()
            if w is None or not hasattr(w, "fields"):
                continue
            a, b = w.fields[0].text().strip(), w.fields[1].text().strip()
            if a:
                pairs.append([a, b])
        self.changed.emit(pairs)


def button(text, kind="secondary", icon_name=None, icon_color=None):
    """Bouton du thème. primary, secondary et danger sont en verre (GlassButton) ; les autres types
    (ghost, nav...) gardent leur style à plat."""
    if kind in ("primary", "secondary", "danger"):
        from .glass import PAD, GlassButton
        b = GlassButton(text, kind, {"text": C.t1, "ink": C.on_accent, "accent": C.accent})
        b.setFixedHeight(36 + 2 * PAD)              # la marge sert au verre pour gonfler sans être rogné
        if icon_name:
            b.setIcon(icons.icon(icon_name, C.on_accent if kind == "primary" else (icon_color or C.t2)))
            b.setIconSize(QSize(16, 16))
        return b
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if icon_name:
        b.setIcon(icons.icon(icon_name, icon_color or C.t2))
        b.setIconSize(QSize(16, 16))
    return b


def make_folds(lay, cfg, keep_open=()):
    """Sections repliables : chaque titre (QLabel « h2 ») devient un bouton ▸ / ▾ qui cache ou montre ce qui le suit,
    jusqu'au titre suivant. L'état est gardé dans les réglages (clé folds). keep_open : titres ouverts par défaut."""
    from PySide6.QtWidgets import QLabel, QVBoxLayout as _V
    items, i = [], 0
    while i < lay.count():
        items.append(lay.itemAt(i))
        i += 1
    groups, cur = [], None
    for it in items:
        w = it.widget()
        if isinstance(w, QLabel) and w.objectName() == "h2":
            cur = [w, []]
            groups.append(cur)
        elif cur is not None and w is not None:
            cur[1].append(w)
        elif w is None:
            cur = None                                  # espace ou ressort : fin de la section
    state = dict(cfg["folds"] or {})
    for title, ws in groups:
        if not ws:
            continue
        name = title.text()
        box = QWidget()
        bl = _V(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(lay.spacing() if lay.spacing() >= 0 else 8)
        pos = lay.indexOf(ws[0])
        for w in ws:
            lay.removeWidget(w)
            bl.addWidget(w)
        lay.insertWidget(pos, box)
        head = QPushButton()
        head.setObjectName("fold")
        head.setCursor(Qt.PointingHandCursor)
        head.setStyleSheet("QPushButton#fold { background: transparent; border: none; text-align: left; padding: 2px 0;"
                           " min-height: 26px; font-size: 13px; font-weight: 500; }"
                           "QPushButton#fold:hover { color: white; }")
        lay.replaceWidget(title, head)
        title.hide()

        def apply(open_, head=head, box=box, name=name):
            head.setText(("▾  " if open_ else "▸  ") + name)
            box.setVisible(open_)

        def flip(_=False, name=name, apply=apply):
            st = dict(cfg["folds"] or {})
            st[name] = not st.get(name, name in keep_open)
            cfg.set("folds", st)
            apply(st[name])

        head.clicked.connect(flip)
        apply(state.get(name, name in keep_open))

def make_tabs(lay, cfg, page_key, side=False):
    """Onglets en haut de la page : chaque titre (QLabel « h2 ») devient un onglet, une seule partie visible à la
    fois (comme les réglages d'OBS ou de Discord). Le dernier onglet ouvert est gardé (clé tabs)."""
    from PySide6.QtWidgets import QVBoxLayout as _V
    groups, cur = [], None
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if isinstance(w, QLabel) and w.objectName() == "h2":
            cur = [w, []]
            groups.append(cur)
        elif cur is not None and w is not None:
            cur[1].append(w)
        elif w is None:
            cur = None
    groups = [g for g in groups if g[1]]
    if not groups:
        return
    first = lay.indexOf(groups[0][0])
    boxes = {}
    for title, ws in groups:
        box = QWidget()
        bl = _V(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(lay.spacing() if lay.spacing() >= 0 else 8)
        pos = lay.indexOf(ws[0])
        for w in ws:
            lay.removeWidget(w)
            bl.addWidget(w)
        lay.insertWidget(pos, box)
        lay.removeWidget(title)
        title.hide()
        boxes[title.text()] = box
    names = list(boxes)
    state = dict(cfg["tabs"] or {})
    current = state.get(page_key) if state.get(page_key) in boxes else names[0]
    if side and _side_menu(lay, cfg, page_key, boxes, current):
        return
    tabs = Segmented([(n, n) for n in names], current)

    def show(name):
        for n, b in boxes.items():
            b.setVisible(n == name)
        st = dict(cfg["tabs"] or {})
        st[page_key] = name
        cfg.set("tabs", st)

    tabs.changed.connect(show)
    for n, b in boxes.items():          # Ctrl + K : ouvrir l'onglet qui contient le réglage cherché
        b.tab_name = n
        b.reveal_tab = lambda n=n: (tabs.set_value(n), show(n))
    holder = QWidget()
    hl = QHBoxLayout(holder)
    hl.setContentsMargins(0, 0, 0, 4)
    hl.addWidget(tabs)
    hl.addStretch()
    lay.insertWidget(first, holder)
    for n, b in boxes.items():
        b.setVisible(n == current)


def _side_menu(lay, cfg, page_key, boxes, current):
    """Variante des onglets pour les Réglages : menu des parties à gauche (fixe), la partie choisie à droite, lignes
    sans carte autour, séparées par des filets."""
    from PySide6.QtWidgets import QButtonGroup, QScrollArea, QVBoxLayout as _V
    scroll = lay.parentWidget()
    while scroll is not None and not isinstance(scroll, QScrollArea):
        scroll = scroll.parentWidget()
    outer = scroll.parentWidget().layout() if scroll is not None and scroll.parentWidget() else None
    if outer is None or outer.indexOf(scroll) < 0:
        return False
    idx = outer.indexOf(scroll)
    outer.removeWidget(scroll)
    holder = QWidget()
    hl = QHBoxLayout(holder)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(0)
    menu = QWidget()
    menu.setObjectName("submenu")
    menu.setFixedWidth(150)
    menu.setStyleSheet(
        f"QPushButton {{ background: transparent; color: {C.t2}; border: none; border-radius: 4px; text-align: left;"
        f" padding: 0 10px; min-height: 32px; max-height: 32px; font-size: 13px; }}"
        f"QPushButton:hover {{ color: {C.t1}; }}"
        f"QPushButton:checked {{ background: {C.raised}; color: {C.t1}; }}")
    ml = _V(menu)
    om = outer.contentsMargins()                     # aligné sur le contenu, que la page ait ses marges dehors ou dedans
    ml.setContentsMargins(max(0, 16 - om.left()), lay.contentsMargins().top(), 16, 0)
    ml.setSpacing(2)
    group = QButtonGroup(menu)
    group.setExclusive(True)
    buttons = {}

    def show(name):
        for n, b in boxes.items():
            b.setVisible(n == name)
        buttons[name].setChecked(True)
        scroll.verticalScrollBar().setValue(0)
        st = dict(cfg["tabs"] or {})
        st[page_key] = name
        cfg.set("tabs", st)

    for n in boxes:
        b = QPushButton(n)
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, n=n: show(n))
        group.addButton(b)
        ml.addWidget(b)
        buttons[n] = b
    ml.addStretch()
    line = QFrame()
    line.setFixedWidth(1)
    line.setStyleSheet(f"background: {C.line};")
    hl.addWidget(menu)
    hl.addWidget(line)
    hl.addSpacing(24)
    hl.addWidget(scroll, 1)
    outer.insertWidget(idx, holder, 1)
    for n, box in boxes.items():
        box.tab_name = n
        box.reveal_tab = lambda n=n: show(n)
        for card in box.findChildren(QFrame, "card"):
            card.setStyleSheet("QFrame#card { background: transparent; border: none; }")
        box.setVisible(n == current)
    buttons[current].setChecked(True)
    return True
