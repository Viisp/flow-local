"""Moteur de dictée : enregistrement, transcription locale (faster-whisper), insertion du texte."""
import re
import threading
import time
from pathlib import Path

import keyboard
import numpy as np
import pyperclip
from PySide6.QtCore import QObject, Signal

from . import audio, clipboard

SPEECH_LEVEL = 0.38       # niveau (0..1, échelle -60..0 dB) au-dessus duquel on considère que tu parles
NO_SPEECH_SECONDS = 8.0   # rien dit du tout : on referme
MAX_SECONDS = 180.0
# Phrase d'amorce SANS virgule : Whisper imite le style du texte qu'on lui donne, et une amorce
# pleine de virgules lui en fait mettre une à chaque pause de réflexion (mesuré : 4 contre 0).
BILINGUAL_PRIMER = "Salut on push le commit puis on ouvre une pull request sur GitHub. Okay let's go."
VOCAB_WORDS = 40  # Whisper ne retient que la fin de l'amorce

FILLERS = re.compile(r"\b(euh+|hum+|heu+|um+|uh+|erm+)\b[,.]?\s*", re.IGNORECASE)


def clean_text(text):
    text = FILLERS.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    return text[:1].upper() + text[1:] if text else text


# Commandes vocales : « virgule », « à la ligne »... Les plus longues d'abord (« point virgule » avant « virgule »).
# « point » seul n'en fait pas partie : on le dit aussi dans « point de vue » ou « à ce point ».
# Troisième valeur : la ponctuation que Whisper ajoute autour de la commande est retirée
# des deux côtés ("both"), seulement après une ouverture ("after") ou avant une fermeture ("before").
VOICE_COMMANDS = [
    (r"point\s+d['’]\s*interrogation", "?", "both"),
    (r"point\s+d['’]\s*exclamation", "!", "both"),
    (r"point[\s-]+virgule", ";", "both"),
    (r"deux[\s-]+points", ":", "both"),
    (r"point\s+final", ".", "both"),
    (r"virgule", ",", "both"),
    (r"(?:à|a)\s+la\s+ligne", "\n", "both"),
    (r"nouvelle\s+ligne", "\n", "both"),
    (r"nouveau\s+paragraphe", "\n\n", "both"),
    (r"ouvr(?:e|ez|ir)\s+(?:la\s+|une\s+)?parenth[èe]se", "(", "after"),
    (r"ferm(?:e|ez|er)\s+(?:la\s+)?parenth[èe]se", ")", "before"),
    (r"ouvr(?:e|ez|ir)\s+(?:les\s+|des\s+)?guillemets", "«", "after"),
    (r"ferm(?:e|ez|er)\s+(?:les\s+|des\s+)?guillemets", "»", "before"),
    # tirets : « tiret » = tiret de phrase ou de liste (espacé), « trait d'union » = colle deux mots,
    # « tiret long » = tiret cadratin, « tiret bas » = underscore (code)
    (r"tiret\s+(?:long|cadratin)", "—", "both"),
    (r"tiret\s+(?:du\s+)?(?:bas|six|6)|underscore", "_", "both"),
    (r"trait\s+d['’]\s*union", "h", "both"),
    (r"tiret", "-", "both"),
]
_S, _E = "", ""  # balises provisoires autour d'un signe inséré
_PUNCT = r"[\s,.;:!?]*"      # ponctuation que Whisper a pu ajouter autour de la commande


def apply_voice_commands(text):
    """Remplace les commandes dictées par le signe correspondant, avec les espaces du français
    (rien avant , et . ; une espace avant ? ! : ;) et une majuscule après . ? ! et les retours à la ligne."""
    for words, sign, absorb in VOICE_COMMANDS:
        lead = _PUNCT if absorb in ("both", "before") else r"\s*"
        trail = _PUNCT if absorb in ("both", "after") else r"\s*"
        pattern = re.compile(lead + r"(?<!\w)(?:" + words + r")(?!\w)" + trail, re.IGNORECASE)
        text = pattern.sub(lambda m, s=sign: _S + s + _E, text)
    if _S not in text:
        return text
    text = re.sub(_S + r"([.?!]|\n+)" + _E + r"\s*([^\W\d_])",
                  lambda m: _S + m.group(1) + _E + m.group(2).upper(), text)
    text = re.sub(r"\s*" + _S + r",?" + _E + r"\s*", ", ", text)
    text = re.sub(r"\s*" + _S + r"\." + _E + r"\s*", ". ", text)
    text = re.sub(r"\s*" + _S + r"([?!:;])" + _E + r"\s*", r" \1 ", text)
    text = re.sub(r"\s*" + _S + r"\(" + _E + r"\s*", " (", text)
    text = re.sub(r"\s*" + _S + r"\)" + _E + r"\s*", ") ", text)
    text = re.sub(r"\s*" + _S + r"«" + _E + r"\s*", " « ", text)
    text = re.sub(r"\s*" + _S + r"»" + _E + r"\s*", " » ", text)
    text = re.sub(r"([»)])\s+([,.])", r"\1\2", text)  # « fou », et non « fou » ,
    text = re.sub(r"[ \t]*" + _S + r"(\n+)" + _E + r"\s*", r"\1", text)
    text = re.sub(r"\s*" + _S + r"h" + _E + r"\s*", "-", text)
    text = re.sub(r"\s*" + _S + r"_" + _E + r"\s*", "_", text)
    text = re.sub(r"(^|\n)[ \t]*" + _S + r"-" + _E + r"\s*", r"\1- ", text)
    text = re.sub(r"\s*" + _S + r"-" + _E + r"\s*", " - ", text)
    text = re.sub(r"\s*" + _S + r"—" + _E + r"\s*", " — ", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def apply_corrections(text, pairs):
    """Remplace chaque « mal écrit » par sa version correcte : mots entiers, sans tenir compte de la casse.
    Les entrées les plus longues passent en premier ; les espaces acceptent plusieurs blancs."""
    for src, dst in sorted(pairs, key=lambda p: -len(p[0])):
        src = src.strip()
        if not src:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(src).replace(r"\ ", r"\s+") + r"(?!\w)", re.IGNORECASE)
        text = pattern.sub(lambda m, d=dst: d, text)
    return text


class Engine(QObject):
    # état : loading | ready | recording | working | error
    state = Signal(str, str)
    result = Signal(str, float, int)     # texte, secondes de traitement, nombre de mots
    model_ready = Signal(str)            # "GPU" ou "CPU"
    progress = Signal(float)             # 0..1 pendant le téléchargement du modèle, -1 une fois fini

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.model = None
        self.lang_model = None
        self._device = ("cpu", "int8")
        self.model_name = None
        self.compute = ""
        self.mic = None
        self.recording = False
        self.busy = False
        self.source = "hotkey"
        self.started_at = 0.0
        self._lock = threading.Lock()

    @property
    def level(self):
        return self.mic.level if self.mic else 0.0

    @property
    def elapsed(self):
        return time.time() - self.started_at if self.recording else 0.0

    # --- modèle
    def _model_path(self, name):
        """Dossier du modèle. Au premier lancement, le télécharge en signalant la progression."""
        from faster_whisper.utils import download_model

        try:
            return download_model(name, local_files_only=True)
        except Exception:
            pass
        stop = threading.Event()
        threading.Thread(target=self._watch_download, args=(name, stop), daemon=True).start()
        try:
            return download_model(name)
        finally:
            stop.set()
            self.progress.emit(-1.0)

    def _watch_download(self, name, stop):
        """Mesure la taille déjà téléchargée dans le cache Hugging Face et la compare à la taille attendue."""
        try:
            from fnmatch import fnmatch

            from faster_whisper.utils import _MODELS
            from huggingface_hub import HfApi, constants

            repo = name if "/" in name else _MODELS[name]
            wanted = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]
            info = HfApi().model_info(repo, files_metadata=True)
            total = sum((s.size or 0) for s in info.siblings if any(fnmatch(s.rfilename, p) for p in wanted))
            blobs = Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--")) / "blobs"
        except Exception:
            return
        while not stop.is_set() and total:
            done = sum(f.stat().st_size for f in blobs.glob("*")) if blobs.exists() else 0
            pct = min(done / total, 0.99)
            self.progress.emit(pct)
            self.state.emit("loading", f"Téléchargement du modèle : {int(pct * 100)} %")
            time.sleep(0.5)

    def load_model(self):
        name = self.cfg["model"]
        self.state.emit("loading", "Chargement du modèle")
        try:
            from faster_whisper import WhisperModel

            path = self._model_path(name)
            self.state.emit("loading", "Chargement du modèle")
            try:
                self.model = WhisperModel(path, device="cuda", compute_type="float16")
                self.compute, self._device = "GPU", ("cuda", "float16")
            except Exception:
                self.model = WhisperModel(path, device="cpu", compute_type="int8")
                self.compute, self._device = "CPU", ("cpu", "int8")
            self.model_name = name

            # Petit modèle réservé à la détection de langue : 0,11 s contre 0,73 s avec le grand modèle,
            # pour le même résultat (mesuré). Sans lui on retombe sur le grand modèle.
            try:
                self.lang_model = WhisperModel(self._model_path("tiny"), device=self._device[0],
                                               compute_type=self._device[1])
            except Exception:
                self.lang_model = None

            self.state.emit("loading", "Préparation du modèle")
            if not self._warm_up() and self._device[0] == "cuda":
                # la carte graphique s'est chargée mais ne sait pas transcrire (pilote, bibliothèques CUDA) :
                # sans ce repli, l'app afficherait « Prêt » et chaque dictée échouerait
                self.model = WhisperModel(path, device="cpu", compute_type="int8")
                self.compute, self._device = "CPU", ("cpu", "int8")
                try:
                    self.lang_model = WhisperModel(self._model_path("tiny"), device="cpu", compute_type="int8")
                except Exception:
                    self.lang_model = None
                if not self._warm_up():
                    raise RuntimeError("le modèle ne transcrit pas, même sur le processeur")
            self.model_ready.emit(self.compute)
            self.state.emit("ready", "Prêt")
        except Exception as e:
            self.state.emit("error", f"Modèle indisponible : {e}")

    def _warm_up(self):
        """La toute première inférence est ~5 fois plus lente (4,9 s contre 1,0 s mesurés) : on la fait ici,
        avant d'annoncer « Prêt », sur un bruit léger (sans filtre de voix, qui ignorerait du silence).
        Renvoie False si le grand modèle n'arrive pas à transcrire."""
        noise = (np.random.default_rng(0).standard_normal(audio.SAMPLE_RATE * 2) * 0.01).astype("float32")
        try:
            for _ in range(2):
                segments, _ = self.model.transcribe(noise, language="fr", beam_size=5, vad_filter=False,
                                                    condition_on_previous_text=False)
                list(segments)
        except Exception:
            return False
        if self.lang_model is not None:
            try:
                for _ in range(2):
                    self.lang_model.detect_language(noise)
            except Exception:
                self.lang_model = None      # le grand modèle détectera la langue lui-même
        return True

    # --- enregistrement
    def start(self, source="hotkey"):
        with self._lock:
            if self.recording or self.busy or self.model is None:
                return
            self.source = source
            mic = audio.MicStream(self.cfg["input_device"], keep=True)
            try:
                mic.start()
            except Exception as e:
                self.state.emit("error", f"Micro indisponible : {e}")
                return
            self.mic = mic
            self.started_at = time.time()
            self.recording = True
        if self.cfg["beeps"]:
            audio.play_cue("start", self.cfg["output_device"], self.cfg["cue_volume"])
        self.state.emit("recording", "Écoute")
        threading.Thread(target=self._watch_silence, daemon=True).start()

    def _watch_silence(self):
        """Ferme l'écoute après un silence (mode un appui), ou après une durée maximale."""
        auto = self.cfg["auto_stop"] and self.cfg["mode"] == "toggle" and self.source == "hotkey"
        heard, quiet_since, begin = False, None, time.time()
        while self.recording:
            time.sleep(0.05)
            now = time.time()
            if self.level > SPEECH_LEVEL:
                heard, quiet_since = True, None
            elif heard and quiet_since is None:
                quiet_since = now
            if now - begin > MAX_SECONDS:
                break
            if auto and heard and quiet_since and now - quiet_since > self.cfg["silence_seconds"]:
                break
            if auto and not heard and now - begin > NO_SPEECH_SECONDS:
                break
        self.stop()

    def stop(self):
        with self._lock:
            if not self.recording:
                return
            self.recording = False
            samples = self.mic.stop()
        if self.cfg["beeps"]:
            audio.play_cue("stop", self.cfg["output_device"], self.cfg["cue_volume"])
        if samples.size < audio.SAMPLE_RATE * 0.4:
            self.state.emit("ready", "Trop court, ignoré")
            return
        self.busy = True
        self.state.emit("working", "Transcription")
        threading.Thread(target=self._transcribe, args=(samples, self.source), daemon=True).start()

    def cancel(self):
        """Ferme l'écoute sans rien transcrire (une autre touche a été pressée avec le raccourci)."""
        with self._lock:
            if not self.recording:
                return
            self.recording = False
            self.mic.stop()
        self.state.emit("ready", "Annulé")

    def toggle(self, source="hotkey"):
        if self.recording:
            self.stop()
        else:
            self.start(source)

    # --- transcription
    def _transcribe(self, samples, source):
        t0 = time.time()
        try:
            setting = self.cfg["language"]
            lang = self._pick_language(samples) if setting == "fr+en" else (None if setting == "auto" else setting)
            prompt = self._build_prompt(setting == "fr+en" and lang == "fr")
            segments, _ = self.model.transcribe(
                samples, language=lang, beam_size=5, vad_filter=True, condition_on_previous_text=False,
                initial_prompt=prompt)
            text = " ".join(s.text.strip() for s in segments).strip()
            if self.cfg["voice_commands"]:
                text = apply_voice_commands(text)
            if self.cfg["clean_fillers"]:
                text = clean_text(text)
            text = apply_corrections(text, self.cfg["corrections"])
            seconds = time.time() - t0
            if not text:
                self.state.emit("ready", "Rien entendu")
                return
            self._deliver(text, source)
            self.result.emit(text, seconds, len(text.split()))
            self.state.emit("ready", "Texte inséré" if source == "hotkey" else "Copié dans le presse-papiers")
        except Exception as e:
            self.state.emit("error", f"Erreur de transcription : {e}")
        finally:
            self.busy = False

    def _build_prompt(self, with_primer):
        """Texte d'amorce de Whisper : phrase mêlant français et anglais (garde les termes anglais en
        anglais) + vocabulaire de l'utilisateur, séparé par des espaces et non par des virgules."""
        words = [w.strip() for w in re.split(r"[,;\n]", self.cfg["vocabulary"]) if w.strip()]
        vocab = " ".join(words[-VOCAB_WORDS:])
        return (f"{BILINGUAL_PRIMER} {vocab}" if with_primer else vocab).strip() or None

    def _pick_language(self, samples):
        """Français ou anglais, avec un biais vers le français : une phrase française contenant
        des mots anglais reste française, seule une phrase clairement anglaise passe en anglais."""
        try:
            detector = self.lang_model or self.model
            _, _, probs = detector.detect_language(samples, vad_filter=True)
            p = dict(probs)
            fr, en = p.get("fr", 0.0), p.get("en", 0.0)
            return "en" if en > 0.5 and en > fr * 1.5 else "fr"
        except Exception:
            return "fr"

    def _deliver(self, text, source):
        """Colle le texte dans l'application active (raccourci) ou le copie seulement (bouton de la fenêtre)."""
        if source != "hotkey":
            pyperclip.copy(text)
            return
        saved = clipboard.snapshot()     # tout ce qui était copié : texte, image, fichiers...
        previous = None
        if saved is None:                # copie impossible ou trop lourde : on garde au moins le texte
            try:
                previous = pyperclip.paste()
            except Exception:
                previous = None
        pyperclip.copy(text)
        time.sleep(0.03)
        keyboard.send("ctrl+v")
        time.sleep(0.5)  # laisse le temps à l'application (même lente) de lire le presse-papiers avant de le remettre
        try:
            if saved is not None:
                clipboard.restore(saved)
            elif previous is not None:
                pyperclip.copy(previous)
        except Exception:
            pass
