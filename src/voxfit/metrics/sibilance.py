import numpy as np

from .clipping import runs


def spectra(samples, sr):
    size = round(sr*.02)
    frames = np.lib.stride_tricks.sliding_window_view(samples, size)
    # At 22.05 kHz adjacent hops alternate between 220 and 221 samples.
    starts = np.arange((len(samples)-size)*100//sr+1)*sr//100
    window = np.hanning(size)
    for offset in range(0, len(starts), 512):
        block = frames[starts[offset:offset+512]]
        yield np.mean(block**2, axis=1), np.abs(np.fft.rfft(block * window))**2


def detect(samples, sr, channel, cfg):
    bins = np.fft.rfftfreq(round(sr*.02), 1/sr)
    band = (bins >= 4000) & (bins <= 10000)
    ratios, centers, periodicity = [], [], []
    for power, spectrum in spectra(samples, sr):
        energy = spectrum[:, band]
        total = energy.sum(axis=1)
        ratio = total / np.maximum(spectrum.sum(axis=1), 1e-100)
        # Reject nearly tonal harmonics and very quiet hiss.
        ratio[(power < 10**(cfg["sibilance_floor_db"]/10)) |
              (energy.max(axis=1) > .5 * total)] = 0
        ratios.extend(ratio)
        centers.extend((energy * bins[band]).sum(axis=1) / np.maximum(total, 1e-100))
        # The inverse power spectrum gives autocorrelation. A harmonic stack
        # repeats even when no individual bin dominates. Only score candidates.
        candidates = ratio > cfg["sibilance_ratio"]
        repetition = np.zeros(len(power))
        if candidates.any():
            selected = spectrum[candidates]
            selected[:, ~band] = 0
            ac = np.fft.irfft(selected, n=round(sr*.02))
            lags = ac[:, round(sr*.00055):round(sr*.006)]
            repetition[candidates] = lags.max(axis=1)/ac[:, 0]
        periodicity.extend(repetition)
    threshold = cfg["sibilance_ratio"]
    groups = []
    for a, b in runs(np.asarray(ratios) > threshold):
        # b-a overlapping 20 ms frames span 20 + (b-a-1)*10 ms.
        if (b-a+1)*10 > cfg["burst_max_ms"]:
            continue
        # Judge the entire burst so partial onset/offset frames cannot leak
        # through as separate events around an otherwise periodic vowel.
        if np.median(periodicity[a:b]) >= .60:
            continue
        # Merge accepted bursts only. The last frame ends one hop past b.
        if not groups or (a-groups[-1][-1][1]-1)*10 > cfg["sibilance_merge_ms"]:
            groups.append([])
        groups[-1].append((a, b))
    return [dict(start_s=group[0][0]*.01, end_s=min((group[-1][1]+1)*.01, len(samples)/sr),
                 channel=channel, center_hz=float(np.mean([f for a,b in group for f in centers[a:b]])),
                 severity=float(max(max(ratios[a:b]) for a,b in group)-threshold))
            for group in groups]
