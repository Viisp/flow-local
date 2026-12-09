"""Pages de la fenêtre : Dictée, Audio, Modèle, Historique."""
from datetime import datetime

import pyperclip
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QPlainTextEdit, QProgressBar, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import audio, system
from ..hotkey import combo_state, key_labels
from ..version import VERSION
from . import icons
from .notice import notify
from .theme import C
from .widgets import (Card, CorrectionsEditor, KeyCaps, LevelMeter, PercentSlider, Row, SecondsSlider, Segmented,
                      Select, StatusDot, Toggle, button, label)
from .widgets import make_folds, make_tabs

DEFAULT_LABEL = "Défaut Windows"
LANGUAGES = [("Français + anglais", "fr+en"), ("Français", "fr"), ("English", "en"), ("Español", "es"),
             ("Deutsch", "de"), ("Italiano", "it"), ("Português", "pt"), ("Détection automatique", "auto")]


def page_shell(title, subtitle=""):
    """Colonne avec titre. Renvoie (widget, layout de contenu)."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(32, 28, 32, 28)
    lay.setSpacing(16)
    head = QVBoxLayout()
    head.setSpacing(4)
    head.addWidget(label(title, "h1"))
    if subtitle:
        head.addWidget(label(subtitle, "muted", wrap=True))
    lay.addLayout(head)
    lay.addSpacing(8)
    return w, lay


def divider():
    d = QFrame()
    d.setObjectName("divider")
    d.setFixedHeight(1)
    return d


class HomePage(QWidget):
    open_shortcuts = Signal()

    def __init__(self, engine, cfg, history, capture, parent=None):
        super().__init__(parent)
        self.engine, self.cfg, self.history, self.capture = engine, cfg, history, capture
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 28, 32, 28)
        outer.setSpacing(16)

        # en-tête : titre à gauche, état à droite
        head = QHBoxLayout()
        head.addWidget(label("Dictée", "h1"))
        head.addStretch()
        self.dot = StatusDot()
        self.status = label("Démarrage", "muted")
        head.addWidget(self.dot)
        head.addSpacing(8)
        head.addWidget(self.status)
        outer.addLayout(head)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        self.bar.hide()
        outer.addWidget(self.bar)
        outer.addSpacing(4)

        # raccourci + bouton de test
        hero = Card(24)
        top = QHBoxLayout()
        top.setSpacing(32)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(label("Raccourci global", "h2"))
        self.keys = KeyCaps(key_labels(cfg["hotkey"]), px=14, height=36)
        left.addWidget(self.keys)
        self.hint = label("Maintiens les touches, parle, relâche. Le texte s'écrit là où se trouve ton curseur.",
                          "muted", wrap=True)
        left.addWidget(self.hint)
        top.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(12)
        self.ptt = button("Maintenir pour parler", "record", "mic", C.t1)
        self.ptt.setMinimumHeight(44)
        self.ptt.setMinimumWidth(240)
        self.ptt.pressed.connect(lambda: self.engine.start("window"))
        self.ptt.released.connect(self.engine.stop)
        right.addWidget(self.ptt)
        self.meter = LevelMeter(28)
        right.addWidget(self.meter)
        right.addWidget(label("Depuis la fenêtre, le texte est copié dans le presse-papiers", "faint", wrap=True))
        top.addLayout(right)
        hero.box.addLayout(top)
        hero.box.addSpacing(20)
        hero.box.addWidget(divider())
        hero.box.addSpacing(16)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.mode_text = label("", "muted")
        bottom.addWidget(self.mode_text)
        bottom.addStretch()
        self.change = button("Modifier le raccourci", "secondary", "keyboard")
        self.change.clicked.connect(self.open_shortcuts.emit)
        bottom.addWidget(self.change)
        hero.box.addLayout(bottom)
        outer.addWidget(hero)

        # chiffres du jour
        stats = Card()
        srow = QHBoxLayout()
        srow.setContentsMargins(0, 0, 0, 0)
        srow.setSpacing(0)
        self.stat_words, self.stat_count, self.stat_delay = label("0", "stat"), label("0", "stat"), label("0,0 s", "stat")
        for i, (caption, value) in enumerate([("Mots aujourd'hui", self.stat_words), ("Dictées aujourd'hui", self.stat_count),
                                              ("Délai moyen de transcription", self.stat_delay)]):
            cell = QVBoxLayout()
            cell.setContentsMargins(20, 16, 20, 16)
            cell.setSpacing(4)
            cell.addWidget(label(caption, "faint"))
            cell.addWidget(value)
            wrap = QWidget()
            wrap.setLayout(cell)
            if i:
                v = QFrame()
                v.setObjectName("divider")
                v.setFixedWidth(1)
                srow.addWidget(v)
            srow.addWidget(wrap, 1)
        stats.box.addLayout(srow)
        outer.addWidget(stats)

        # dernière dictée
        last = Card(20)
        lh = QHBoxLayout()
        lh.addWidget(label("Dernière dictée", "h2"))
        lh.addStretch()
        self.meta = label("", "mono")
        lh.addWidget(self.meta)
        self.copy_btn = button("", "ghost", "copy")
        self.copy_btn.setToolTip("Copier le texte")
        self.copy_btn.setFixedSize(36, 36)
        self.copy_btn.setStyleSheet("padding: 0;")
        self.copy_btn.clicked.connect(self.copy_last)
        lh.addWidget(self.copy_btn)
        last.box.addLayout(lh)
        last.box.addSpacing(8)
        self.last_text = label("Aucune dictée pour l'instant", "muted", wrap=True)
        self.last_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        last.box.addWidget(self.last_text)
        outer.addWidget(last)
        outer.addStretch()

        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(lambda: self.meter.set_level(self.engine.level if self.engine.recording else 0.0))
        self.timer.start()
        self.refresh()
        self.refresh_shortcut()

    def refresh_shortcut(self):
        self.keys.set_keys(key_labels(self.cfg["hotkey"]))
        if self.cfg["mode"] == "hold":
            self.hint.setText("Maintiens les touches, parle, relâche. Le texte s'écrit là où se trouve ton curseur.")
            self.mode_text.setText("Mode : maintenir")
        else:
            auto = "elle se ferme toute seule quand tu t'arrêtes" if self.cfg["auto_stop"] else "appuie de nouveau pour terminer"
            self.hint.setText(f"Appuie une fois : la pastille s'ouvre, parle, {auto}. Le texte s'écrit là où se trouve ton curseur.")
            self.mode_text.setText("Mode : un appui")

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_shortcut()

    def refresh(self):
        w, n, avg = self.history.stats()
        self.stat_words.setText(f"{w:,}".replace(",", " "))
        self.stat_count.setText(str(n))
        self.stat_delay.setText(f"{avg:.1f} s".replace(".", ","))
        if self.history.items:
            it = self.history.items[0]
            self.last_text.setObjectName("quote")
            self.last_text.setStyleSheet(f"color: {C.t1}; font-size: 15px;")
            self.last_text.setText(it["text"])
            self.meta.setText(f"{it['w']} mots · {it['s']:.1f} s".replace(".", ","))

    def set_status(self, state, text):
        self.dot.set_state(state)
        self.status.setText(text)

    def set_progress(self, p):
        """Barre fine sous l'en-tête pendant le téléchargement du modèle ; cachée quand p < 0."""
        self.bar.setVisible(p >= 0)
        if p >= 0:
            self.bar.setValue(int(p * 1000))

    def copy_last(self):
        if self.history.items:
            pyperclip.copy(self.history.items[0]["text"])
            notify("Copié", "Le texte est dans le presse-papiers", 1800)

class ShortcutsPage(QWidget):
    PRESETS = [("ctrl+alt", "Ctrl + Alt"), ("ctrl+windows", "Ctrl + Win"), ("right ctrl", "Ctrl droite"),
               ("f9", "F9")]

    def __init__(self, cfg, capture, parent=None):
        super().__init__(parent)
        self.cfg, self.capture = cfg, capture
        w, lay = page_shell("Raccourcis", "Le raccourci qui déclenche la dictée, depuis n'importe quelle application.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(w)

        card = Card()
        cell = QWidget()
        cl = QHBoxLayout(cell)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        self.keys = KeyCaps(key_labels(cfg["hotkey"]), px=14, height=36)
        cl.addWidget(self.keys)
        self.change = button("Modifier", "secondary", "keyboard")
        self.change.clicked.connect(self.start_capture)
        cl.addWidget(self.change)
        card.add_row(Row("Push-to-talk", "Clique sur Modifier, puis appuie sur la combinaison voulue", cell))

        self.presets = Segmented(self.PRESETS, cfg["hotkey"])
        self.presets.changed.connect(self.set_hotkey)
        card.add_row(Row("Suggestions", "Des combinaisons qui entrent rarement en conflit avec les autres applications",
                         self.presets))

        self.mode = Segmented([("toggle", "Un appui"), ("hold", "Maintenir")], cfg["mode"],
                              {"toggle": "Un appui ouvre la pastille, tu parles, un second appui termine",
                               "hold": "Tu parles tant que tu tiens les touches"})
        self.mode.changed.connect(self.on_mode)
        card.add_row(Row("Mode", "Comment le raccourci lance la dictée",
                         self.mode))

        self.auto = Toggle(cfg["auto_stop"])
        self.auto.toggled.connect(lambda v: cfg.set("auto_stop", v))
        self.auto_row = Row("Fermer au silence", "En mode un appui, la pastille se referme toute seule quand tu arrêtes de parler", self.auto)
        card.add_row(self.auto_row)
        self.auto_row.setEnabled(cfg["mode"] == "toggle")

        self.silence = SecondsSlider(cfg["silence_seconds"])
        self.silence.changed.connect(lambda v: cfg.set("silence_seconds", v))
        self.silence_row = Row("Pause avant de refermer",
                               "Si tu réfléchis en parlant, allonge cette durée : la pastille attend plus longtemps avant de se refermer",
                               self.silence)
        card.add_row(self.silence_row)
        self.silence_row.setEnabled(cfg["mode"] == "toggle")

        probe = QWidget()
        pl = QHBoxLayout(probe)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(8)
        self.probe_dot = StatusDot()
        self.probe_dot.set_state("loading")
        self.probe_text = label("En attente", "muted")
        pl.addWidget(self.probe_dot)
        pl.addWidget(self.probe_text)
        lay.addWidget(card)
        lay.addStretch()

        capture.captured.connect(self.on_captured)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.probe)

    def sync(self):
        """Relit la config (modifiée depuis les réglages rapides) sans déclencher de signaux."""
        c = self.cfg
        self.keys.set_keys(key_labels(c["hotkey"]))
        self.presets.set_value(c["hotkey"])
        self.mode.set_value(c["mode"])
        self.auto.set_checked(c["auto_stop"])
        self.silence.set_value(c["silence_seconds"])
        self.auto_row.setEnabled(c["mode"] == "toggle")
        self.silence_row.setEnabled(c["mode"] == "toggle")

    def probe(self):
        try:
            down, foreign = combo_state(self.cfg["hotkey"])
            down = down and not foreign
        except Exception:
            down = False
        self.probe_dot.set_state("recording" if down else "loading")
        self.probe_text.setText("Détecté" if down else "En attente")

    def showEvent(self, e):
        super().showEvent(e)
        self.timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def on_mode(self, mode):
        self.cfg.set("mode", mode)
        self.auto_row.setEnabled(mode == "toggle")
        self.silence_row.setEnabled(mode == "toggle")

    def set_hotkey(self, combo):
        self.cfg.set("hotkey", combo)
        self.keys.set_keys(key_labels(combo))

    def start_capture(self):
        self.change.setEnabled(False)
        self.keys.set_keys(["Appuie sur la combinaison"])
        self.capture.start()

    def on_captured(self, combo):
        self.change.setEnabled(True)
        if combo:
            self.set_hotkey(combo)
        else:
            self.keys.set_keys(key_labels(self.cfg["hotkey"]))
        self.presets.set_value(self.cfg["hotkey"])


class AudioPage(QWidget):
    def __init__(self, engine, cfg, parent=None):
        super().__init__(parent)
        self.engine, self.cfg = engine, cfg
        self.monitor = None
        w, lay = page_shell("Audio", "Choisis le micro qui écoute et la sortie qui joue les bips. Les sons se règlent dans Réglages.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(w)

        card = Card()
        mics = [(DEFAULT_LABEL, "")] + [(n, n) for n in audio.list_devices("in")]
        self.mic_select = Select(mics, cfg["input_device"])
        self.mic_select.currentIndexChanged.connect(self.on_mic)
        card.add_row(Row("Micro", "Le périphérique d'entrée utilisé pour la dictée", self.mic_select))

        self.meter = LevelMeter(32)
        self.meter.setMinimumWidth(320)
        card.add_row(Row("Niveau du micro", "Parle pour vérifier que le signal arrive. Le test s'arrête quand tu quittes cette page.",
                         self.meter))

        outs = [(DEFAULT_LABEL, "")] + [(n, n) for n in audio.list_devices("out")]
        self.out_select = Select(outs, cfg["output_device"])
        self.out_select.currentIndexChanged.connect(lambda: cfg.set("output_device", self.out_select.currentData()))
        card.add_row(Row("Sortie audio", "Le périphérique qui joue les bips de début et de fin", self.out_select))

        test = button("Tester le son", "secondary", "play")
        test.clicked.connect(self.play_test)
        card.add_row(Row("Test de la sortie", "Joue le son de début puis le son de fin sur la sortie choisie", test))

        lay.addWidget(card)
        lay.addStretch()

        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)

    def sync(self):
        c = self.cfg
        self.mic_select.set_data(c["input_device"], silent=True)
        self.out_select.set_data(c["output_device"], silent=True)

    def play_test(self):
        vol = self.cfg["cue_volume"]
        audio.play_cue("start", self.cfg["output_device"], vol)
        QTimer.singleShot(650, lambda: audio.play_cue("stop", self.cfg["output_device"], vol))

    def on_mic(self):
        self.cfg.set("input_device", self.mic_select.currentData())
        self.restart_monitor()

    def restart_monitor(self):
        self.stop_monitor()
        if self.isVisible() and not self.engine.recording:
            try:
                self.monitor = audio.MicStream(self.cfg["input_device"])
                self.monitor.start()
            except Exception:
                self.monitor = None

    def stop_monitor(self):
        if self.monitor:
            self.monitor.stop()
            self.monitor = None
        self.meter.set_level(0.0)

    def tick(self):
        if self.engine.recording and self.monitor:
            self.stop_monitor()
        self.meter.set_level(self.monitor.level if self.monitor else 0.0)

    def showEvent(self, e):
        super().showEvent(e)
        self.restart_monitor()
        self.timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()
        self.stop_monitor()


class ModelPage(QWidget):
    MODELS = [("small", "Léger"), ("large-v3-turbo", "Précis"), ("large-v3", "Maximum")]

    def __init__(self, engine, cfg, reload_model, parent=None):
        super().__init__(parent)
        self.engine, self.cfg, self.reload_model = engine, cfg, reload_model
        w, lay = page_shell("Modèle", "La transcription tourne entièrement sur ce PC avec Whisper. Aucun compte, aucun envoi.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        outer.addWidget(scroll)

        card = Card()
        self.seg = Segmented(self.MODELS, cfg["model"], {"small": "Va vite", "large-v3-turbo": "Recommandé",
                                                          "large-v3": "Le plus fidèle, un peu plus lent"})
        self.seg.changed.connect(self.on_model)
        card.add_row(Row("Précision", "Le modèle qui écrit ce que tu dis", self.seg))

        self.hw = label("Chargement…", "mono")
        card.add_row(Row("Calcul", "Le matériel qui exécute le modèle", self.hw))

        self.lang = Select(LANGUAGES, cfg["language"])
        self.lang.setFixedWidth(220)
        self.lang.currentIndexChanged.connect(lambda: cfg.set("language", self.lang.currentData()))
        card.add_row(Row("Langue parlée", "Français + anglais : pour parler français avec des mots anglais, ou une phrase entière en anglais",
                         self.lang))

        lay.addWidget(card)
        lay.addStretch()

    def sync(self):
        c = self.cfg
        self.lang.set_data(c["language"], silent=True)

    def set_compute(self, compute):
        self.hw.setText(f"{compute} · {self.engine.model_name}")

    def on_model(self, name):
        self.cfg.set("model", name)
        self.hw.setText("Chargement…")
        self.reload_model()


class SettingsPage(QWidget):
    """Réglages généraux de l'app : démarrage avec Windows et mises à jour."""

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        w, lay = page_shell("Réglages", "Le texte inséré, les sons, le démarrage avec Windows et les mises à jour.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        outer.addWidget(scroll)

        lay.addWidget(label("Texte", "h2"))
        card = Card()
        self.fillers = Toggle(cfg["clean_fillers"])
        self.fillers.toggled.connect(lambda v: cfg.set("clean_fillers", v))
        card.add_row(Row("Retirer les hésitations", "Supprime les « euh » et les « hum » du texte inséré", self.fillers))

        self.voice = Toggle(cfg["voice_commands"])
        self.voice.toggled.connect(lambda v: cfg.set("voice_commands", v))
        card.add_row(Row("Commandes vocales", "Dire « virgule », « point d'interrogation », « deux points », « à la ligne », "
                         "« nouveau paragraphe », « ouvre les guillemets », « tiret » ou « trait d'union » écrit le signe correspondant", self.voice))

        self.vocab = QPlainTextEdit(cfg["vocabulary"])
        self.vocab.setPlaceholderText("Prénoms, marques, termes métier, séparés par des virgules")
        self.vocab.setFixedHeight(84)
        self.vocab.textChanged.connect(lambda: cfg.set("vocabulary", self.vocab.toPlainText()))
        card.add_row(Row("Vocabulaire", "Des mots que le modèle doit savoir écrire (les 40 derniers comptent). "
                         "Pour un mot qui résiste, utilise plutôt les corrections.", self.vocab, vertical=True))

        self.corr = CorrectionsEditor(cfg["corrections"])
        self.corr.changed.connect(lambda pairs: cfg.set("corrections", pairs))
        card.add_row(Row("Corrections", "Remplace automatiquement un mot mal écrit par le bon, après la transcription. "
                         "Sans limite de taille, sans tenir compte des majuscules.", self.corr, vertical=True))

        lay.addWidget(card)
        lay.addSpacing(8)

        lay.addWidget(label("Sons", "h2"))
        card = Card()
        self.beeps = Toggle(cfg["beeps"])
        self.beeps.toggled.connect(self.on_beeps)
        card.add_row(Row("Sons de début et de fin", "Un son confirme que l'écoute commence et se termine", self.beeps))

        self.volume = PercentSlider(cfg["cue_volume"])
        self.volume.changed.connect(lambda v: cfg.set("cue_volume", v))
        self.volume.released.connect(lambda: audio.play_cue("start", cfg["output_device"], cfg["cue_volume"]))
        self.volume_row = Row("Volume des sons", "Relâche le curseur pour entendre le résultat", self.volume)
        card.add_row(self.volume_row)
        self.volume_row.setEnabled(cfg["beeps"])
        lay.addWidget(card)
        lay.addSpacing(8)

        lay.addWidget(label("Windows", "h2"))
        card = Card()
        self.auto = Toggle(system.autostart_enabled())
        self.auto.toggled.connect(self.on_autostart)
        card.add_row(Row("Lancer au démarrage de Windows", "L'app démarre réduite dans la zone de notification", self.auto))
        lay.addWidget(card)
        lay.addSpacing(8)

        lay.addWidget(label("Mises à jour", "h2"))
        card2 = Card()
        self.upd = Toggle(cfg["auto_update"])
        self.upd.toggled.connect(lambda v: cfg.set("auto_update", v))
        card2.add_row(Row("Mettre à jour automatiquement",
                          "Activé : la nouvelle version s'installe toute seule, jamais pendant une dictée. "
                          "Désactivé : Flow Local demande d'abord", self.upd))
        card2.add_row(Row("Version installée", "Flow Local regarde au démarrage s'il en existe une plus récente",
                          label(VERSION, "mono")))
        lay.addWidget(card2)
        lay.addStretch()
        make_tabs(lay, cfg, "settings", side=True)

    def sync(self):
        c = self.cfg
        self.voice.set_checked(c["voice_commands"])
        self.fillers.set_checked(c["clean_fillers"])
        self.beeps.set_checked(c["beeps"])
        self.volume.set_value(c["cue_volume"])
        self.volume_row.setEnabled(c["beeps"])
        self.upd.set_checked(c["auto_update"])

    def on_beeps(self, on):
        self.cfg.set("beeps", on)
        self.volume_row.setEnabled(on)

    def on_autostart(self, on):
        import sys
        from ..config import APP_DIR, FROZEN

        if FROZEN:
            cmd = f'"{sys.executable}" --hidden'
        else:
            cmd = f'"{APP_DIR / ".venv" / "Scripts" / "pythonw.exe"}" "{APP_DIR / "main.py"}" --hidden'
        try:
            system.set_autostart(on, cmd)
        except OSError:
            pass
        self.cfg.set("autostart", on)


class HistoryPage(QWidget):
    def __init__(self, history, parent=None):
        super().__init__(parent)
        self.history = history
        w, lay = page_shell("Historique", "Tes dictées restent sur cet ordinateur. Clique sur une ligne pour la copier.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(w)

        bar = QHBoxLayout()
        self.count = label("", "faint")
        bar.addWidget(self.count)
        bar.addStretch()
        clear = button("Effacer l'historique", "danger", "trash", C.accent)
        clear.clicked.connect(self.clear)
        bar.addWidget(clear)
        lay.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder = QWidget()
        self.list = QVBoxLayout(self.holder)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(0)
        self.scroll.setWidget(self.holder)
        lay.addWidget(self.scroll, 1)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def clear(self):
        self.history.clear()
        self.refresh()

    def refresh(self):
        while self.list.count():
            it = self.list.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        items = self.history.items
        self.count.setText(f"{len(items)} dictée" + ("s" if len(items) > 1 else ""))
        if not items:
            self.list.addWidget(label("Rien pour l'instant. Tes dictées apparaîtront ici.", "muted"))
            self.list.addStretch()
            return
        card = Card()
        for it in items:
            card.add_row(HistoryRow(it))
        self.list.addWidget(card)
        self.list.addStretch()


class HistoryRow(QWidget):
    def __init__(self, item):
        super().__init__()
        self.text = item["text"]
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Copier")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(16)
        t = datetime.fromisoformat(item["t"])
        when = t.strftime("%H:%M") if t.date() == datetime.now().date() else t.strftime("%d/%m %H:%M")
        stamp = label(when, "mono")
        stamp.setFixedWidth(88)
        lay.addWidget(stamp, 0, Qt.AlignTop)
        body = label(self.text, "", wrap=True)
        lay.addWidget(body, 1)
        self.setAttribute(Qt.WA_Hover)

    def mousePressEvent(self, e):
        pyperclip.copy(self.text)
        notify("Copié", "Le texte est dans le presse-papiers", 1800)
        super().mousePressEvent(e)
