"""Micro, sortie audio et niveau sonore (WASAPI sous Windows : noms complets, conversion automatique)."""
import math
import threading

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000


def _api_index():
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return i
    return sd.default.hostapi


def list_devices(kind):
    """Noms des périphériques d'entrée ('in') ou de sortie ('out')."""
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
    api = _api_index()
    if name:
        for i, d in enumerate(sd.query_devices()):
            if d["hostapi"] == api and d["name"] == name and d[key] > 0:
                return i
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
        self.level = 0.0
        if self.keep and self.chunks:
            return np.concatenate(self.chunks)
        return np.zeros(0, dtype="float32")


def play_tone(freq, device_name="", duration=0.08, volume=0.22):
    """Joue un court bip sur le périphérique de sortie choisi."""

    def run():
        try:
            idx = resolve(device_name, "out")
            sr = int(sd.query_devices(idx)["default_samplerate"]) if idx is not None else 44100
            t = np.linspace(0, duration, int(sr * duration), False)
            wave = (volume * np.sin(2 * np.pi * freq * t) * np.hanning(t.size)).astype("float32")
            sd.play(wave, sr, device=idx)
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()
