"""Micro, sortie audio et niveau sonore (WASAPI sous Windows : noms complets, conversion automatique)."""
import math
import threading
import time
import wave

import numpy as np
import sounddevice as sd

from .config import ASSETS

SAMPLE_RATE = 16000


def _api_index():
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return i
    return sd.default.hostapi


_open = {"streams": 0, "cue_until": 0.0}
_pa_lock = threading.Lock()


def refresh():
    """PortAudio lit la liste des périphériques une seule fois, à son démarrage : un micro branché après
    le lancement (ou prêt après lui, au démarrage de Windows) restait invisible. On la relit, mais
    seulement quand aucun flux n'est ouvert, sinon il serait coupé."""
    with _pa_lock:
        if _open["streams"] or time.time() < _open["cue_until"]:
            return False
        try:
            sd._terminate()
            sd._initialize()
            return True
        except Exception:
            return False


def list_devices(kind):
    """Noms des périphériques d'entrée ('in') ou de sortie ('out'), liste relue à chaque fois."""
    refresh()
    key = "max_input_channels" if kind == "in" else "max_output_channels"
    api = _api_index()
    names = []
    for d in sd.query_devices():
        if d["hostapi"] == api and d[key] > 0 and d["name"] not in names:
            names.append(d["name"])
    return names


def resolve(name, kind):
    """Index PortAudio du périphérique. '' ou introuvable = défaut Windows."""
    key = "max_input_channels" if kind == "in" else "max_output_channels"
    if name:
        for attempt in range(2):
            api = _api_index()
            for i, d in enumerate(sd.query_devices()):
                if d["hostapi"] == api and d["name"] == name and d[key] > 0:
                    return i
            if attempt or not refresh():     # introuvable : peut-être branché depuis, on relit la liste une fois
                break
    api = _api_index()
    default = sd.query_hostapis(api)["default_input_device" if kind == "in" else "default_output_device"]
    return default if default >= 0 else None


def default_name(kind):
    idx = resolve("", kind)
    return sd.query_devices(idx)["name"] if idx is not None else ""


def to_level(rms):
    """RMS -> 0..1 sur une échelle de -60 dB à 0 dB."""
    db = 20 * math.log10(rms + 1e-9)
    return min(1.0, max(0.0, (db + 60) / 60))


class MicStream:
    """Flux micro à 16 kHz mono. keep=True conserve l'audio, sinon ne mesure que le niveau."""

    def __init__(self, device_name="", keep=False):
        self.device_name = device_name
        self.keep = keep
        self.level = 0.0
        self.chunks = []
        self.stream = None
        self._lock = threading.Lock()

    def _callback(self, indata, frames, time_info, status):
        mono = indata[:, 0]
        rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
        target = to_level(rms)
        self.level = target if target > self.level else self.level * 0.8 + target * 0.2
        if self.keep:
            self.chunks.append(mono.copy())

    def start(self):
        idx = resolve(self.device_name, "in")
        try:
            extra = sd.WasapiSettings(auto_convert=True) if "WASAPI" in sd.query_hostapis(
                sd.query_devices(idx)["hostapi"])["name"] else None
            self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=idx,
                                         callback=self._callback, extra_settings=extra, blocksize=512)
        except Exception:
            self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=idx,
                                         callback=self._callback, blocksize=512)
        self.stream.start()
        with _pa_lock:
            _open["streams"] += 1

    def stop(self):
        """Arrête le flux et renvoie l'audio capturé (si keep)."""
        with self._lock:
            if self.stream is not None:
                try:
                    self.stream.stop()
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
                with _pa_lock:
                    _open["streams"] = max(0, _open["streams"] - 1)
        self.level = 0.0
        if self.keep and self.chunks:
            return np.concatenate(self.chunks)
        return np.zeros(0, dtype="float32")


_CUES = {}


def _load_cue(name):
    """Charge assets/sounds/<name>.wav (mono, 16 bits) une seule fois."""
    if name not in _CUES:
        with wave.open(str(ASSETS / "sounds" / f"{name}.wav")) as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype("float32") / 32768
            _CUES[name] = (data, w.getframerate())
    return _CUES[name]


def _play(name, device_name, volume):
    idx = resolve(device_name, "out")
    info = sd.query_devices(idx)
    out_sr = int(info["default_samplerate"])
    data, sr = _load_cue(name)
    if out_sr != sr:
        data = np.interp(np.linspace(0, len(data), int(len(data) * out_sr / sr), endpoint=False),
                         np.arange(len(data)), data).astype("float32")
    stereo = np.column_stack([data * volume, data * volume])  # certains périphériques (Sonar, 7.1) refusent le mono
    wasapi = "WASAPI" in sd.query_hostapis(info["hostapi"])["name"]
    # auto_convert : Windows adapte le nombre de canaux et la fréquence au périphérique
    _open["cue_until"] = time.time() + len(stereo) / out_sr + 0.5   # pas de relecture des périphériques pendant le son
    sd.play(stereo, out_sr, device=idx, extra_settings=sd.WasapiSettings(auto_convert=True) if wasapi else None)


def play_cue(name, device_name="", volume=0.6):
    """Joue le son « start » ou « stop » sur le périphérique de sortie choisi (sans bloquer)."""

    def run():
        try:
            _play(name, device_name, volume)
        except Exception:
            try:
                _play(name, "", volume)  # dernier recours : sortie par défaut de Windows
            except Exception:
                pass

    threading.Thread(target=run, daemon=True).start()
