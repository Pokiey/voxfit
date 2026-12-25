"""Whole-take proximity estimate. An indicator cannot establish mic distance."""
import numpy as np


def associate(segments, pops, sr, gap_ms):
    gap = round(sr * gap_ms / 1000)
    first = 0
    for segment in segments:
        start = round(segment["start_s"] * sr) - gap
        end = round(segment["end_s"] * sr) + gap
        while first < len(pops) and round(pops[first]["end_s"] * sr) < start:
            first += 1
        indices = []
        for i in range(first, len(pops)):
            if round(pops[i]["start_s"] * sr) > end:
                break
            indices.append(i)
        if indices:
            segment.update(cause="plosive", plosive_indices=indices)


def measure(samples, sr, pops, segments, cfg):
    size = round(.04 * sr)
    frames = samples[:len(samples)//size*size].reshape(-1, size)
    power = np.mean(frames**2, axis=1)
    active = frames[power >= max(np.percentile(power, 95)/100, 1e-10)]
    low = mid = 0.
    peaks = 0
    window = np.hanning(size)
    bins = np.fft.rfftfreq(size, 1/sr)
    for i in range(0, len(active), 512):
        block = active[i:i+512]
        peaks += np.count_nonzero(np.max(abs(block), axis=1) >= 10**(cfg["near_peak_db"]/20))
        spectrum = abs(np.fft.rfft(block * window))**2
        low += spectrum[:, (bins >= 100) & (bins < 300)].sum()
        mid += spectrum[:, (bins >= 1000) & (bins < 4000)].sum()
    bass = float(10*np.log10(low/mid)) if low and mid else None
    density = len(pops)*60*sr/len(samples)
    fraction = int(peaks)/max(len(active), 1)
    linked = sum("plosive_indices" in s for s in segments)
    support = sum((density >= cfg["near_pops_min"], fraction >= cfg["near_fraction"],
                   bass is not None and bass >= cfg["near_bass_db"]))
    triggered = support == 3
    return dict(bass_db=bass, pops_per_min=density, peak_fraction=fraction,
                linked_segments=linked, support=support, triggered=triggered)
