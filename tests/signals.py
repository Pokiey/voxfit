from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.signal import fftconvolve
import soundfile as sf

RATES = (44100, 48000, 88200, 96000)


class AudioCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, x, sr=48000, name="干声.wav", **options):
        path = self.root / name
        sf.write(path, x, sr, **options)
        return path


def tone(sr=48000, freq=1000, amp=10**(-23/20), seconds=2):
    return amp * np.sin(2*np.pi*freq*np.arange(sr*seconds)/sr)


def vocal(sr=48000, seconds=2):
    return sum(tone(sr, 220*i, .12/i, seconds) for i in range(1, 9))


def pink(length, sr=48000):
    rng = np.random.default_rng(4321)
    spectrum = np.fft.rfft(rng.normal(size=length))
    signal = np.fft.irfft(spectrum/np.sqrt(np.maximum(40, np.fft.rfftfreq(length, 1/sr))), n=length)
    return signal / signal.std()


def phrases(decay=None, sr=48000):
    x = np.tile(np.r_[vocal(sr, 1), np.zeros(sr*2)], 4)
    if decay:
        t = np.arange(sr*2)/sr
        # Dense synthetic impulse response with a known amplitude envelope.
        ir = np.random.default_rng(42).normal(size=len(t))*10**(-3*t/decay)
        x = fftconvolve(x, ir)[:len(x)]
        x *= .5/np.max(np.abs(x))
    x += pink(len(x), sr)*.0001
    return np.pad(x, sr)


def with_bursts(strength=1):
    x = vocal()
    rng = np.random.default_rng(15)
    for a in (12000, 48000, 84000):
        band = np.fft.rfft(rng.normal(size=4800))
        band[np.abs(np.fft.rfftfreq(4800, 1/48000)-6000) > 500] = 0
        x[a:a+4800] += strength*np.fft.irfft(band)
    return x


def example(path):
    x = phrases(.2)
    x[60000:64800] = with_bursts()[12000:16800]*.6
    x[201600:201840] = 1
    sf.write(path, x, 48000, subtype="PCM_24")
