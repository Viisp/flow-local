"""Test de bout en bout du moteur : WAV synthétique -> faster-whisper (GPU) -> nettoyage."""
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from flowlocal import system  # noqa: E402

system.add_cuda_dlls()
import numpy as np  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

from flowlocal.config import Config  # noqa: E402
from flowlocal.engine import Engine, clean_text  # noqa: E402
from flowlocal import audio  # noqa: E402

app = QCoreApplication(sys.argv)
cfg = Config()
engine = Engine(cfg)
engine.state.connect(lambda s, t: print("état:", s, "-", t, flush=True))

t0 = time.time()
engine.load_model()
print(f"modèle {engine.model_name} chargé sur {engine.compute} en {time.time() - t0:.1f}s", flush=True)

with wave.open(str(Path(__file__).parent / "out" / "phrase.wav")) as w:
    sr, raw = w.getframerate(), w.readframes(w.getnframes())
x = np.frombuffer(raw, dtype=np.int16).astype("float32") / 32768
x = np.interp(np.linspace(0, len(x), int(len(x) * audio.SAMPLE_RATE / sr), endpoint=False), np.arange(len(x)), x).astype("float32")

for run in range(2):
    t1 = time.time()
    segs, info = engine.model.transcribe(x, language="fr", beam_size=5, vad_filter=True, condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segs)
    print(f"[{run}] {time.time() - t1:.2f}s ({len(x) / audio.SAMPLE_RATE:.1f}s d'audio) -> {text!r}", flush=True)
print("nettoyé :", clean_text(text))
