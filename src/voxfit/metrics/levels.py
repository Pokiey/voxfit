import math

import numpy as np
from scipy.signal import sosfilt

# ITU-R BS.1770-4 Annex 2, first six rows in exact units of 2^-13.
_HALF = np.array([[14, -239, -155, -68], [90, 240, 271, 122],
                  [-161, -424, -477, -218], [272, 730, 832, 390],
                  [-487, -1364, -1641, -838], [1125, 3810, 6388, 7964]])
FIR = np.vstack((_HALF, _HALF[::-1, ::-1])).T / 8192


def db(amplitude):
    return 20 * math.log10(amplitude) if amplitude > 0 else None


def k_weighting(sr):
    def section(freq, q, high, middle):
        k = math.tan(math.pi * freq / sr)
        u, v = k / q, k * k
        a0 = 1 + u + v
        b = ([1, -2, 1] if high is None else
             [(high + middle*u + v)/a0, 2*(v-high)/a0, (high - middle*u + v)/a0])
        return b + [1, 2*(v-1)/a0, (1-u+v)/a0]

    gain = 10 ** (3.999843853973347 / 20)
    return [section(1681.974450955533, .7071752369554196, gain, gain**.4996667741545416),
            section(38.13547087602444, .5003270373238773, None, None)]


def integrated(x, sr):
    weighted = sosfilt(k_weighting(sr), x, axis=0)
    hop = sr // 10
    power = np.sum(weighted ** 2, axis=1)
    steps = power[:len(power)//hop*hop].reshape(-1, hop).mean(axis=1)
    blocks = np.convolve(steps, np.full(4, .25), "valid")
    gated = blocks[blocks > 10 ** ((-70 + .691) / 10)]
    if not len(gated):
        raise ValueError("响度未通过 -70 LUFS 门限 / Below the -70 LUFS gate")
    return -.691 + 10 * math.log10(gated[gated > gated.mean() / 10].mean())


def true_peak(x, sr):
    phases = FIR[::2] if sr >= 88200 else FIR
    # Do not invent a step to/from zero outside the file. Retain original
    # samples at both ends and only interpolate where all 12 taps exist.
    return max(float(np.abs(x).max()),
               *(float(np.abs(np.convolve(x, phase, "valid")).max()) for phase in phases))


def measure(x, sr):
    channels = "M" if x.shape[1] == 1 else "LR"
    results = {}
    for key, values in [
        ("sample_peak", np.abs(x).max(axis=0)),
        ("true_peak", [true_peak(ch, sr) for ch in x.T]),
        ("dc", x.mean(axis=0)),
    ]:
        index = int(np.argmax(np.abs(values)))
        value = float(values[index])
        results[key] = (value if key == "dc" else db(value), channels[index])
    results["rms"] = {name: db(np.sqrt(np.mean(ch**2))) for name, ch in zip(channels, x.T)}
    results["lufs"] = integrated(x, sr)
    return results
