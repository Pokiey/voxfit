"""Transient low-frequency pressure bursts, not a diagnosis of their source."""
import numpy as np
from scipy.signal import butter, find_peaks, sosfilt, sosfiltfilt


def _levels(x, edges):
    # Pair 5 ms blocks, flooring sample boundaries even at 44.1 kHz.
    power = np.add.reduceat(x[:edges[-1]]**2, edges[:-1])
    mean = (power[:-1]+power[1:]) / (edges[2:]-edges[:-2])
    return 10*np.log10(np.maximum(mean, 1e-12))


def add_strength(samples, sr, events):
    """Listening4 peak drop, for ordering only. Preserve chronological indices."""
    if not events:
        return
    edges = np.arange(len(samples)*200//sr+1)*sr//200
    low = butter(4, 150, fs=sr, output="sos")
    high = butter(4, 100, btype="highpass", fs=sr, output="sos")
    before = _levels(sosfiltfilt(low, samples), edges)
    after = _levels(sosfiltfilt(low, sosfilt(high, samples)), edges)
    for event in events:
        # Frame i covers blocks i and i+1. Both must lie inside the event.
        window = slice(round(event["start_s"]*200), round(event["end_s"]*200)-1)
        event["hp100_peak_drop_db"] = float(before[window].max() - after[window].max())
    assign_groups(events)


def ranked(events):
    return sorted(events, key=lambda e: (-e["hp100_peak_drop_db"], e["start_s"]))


def assign_groups(events):
    """Round the top third up, then include clipping overlaps without displacing others."""
    count = len(events)
    limit = count if count < 3 else (count + 2) // 3
    for index, event in enumerate(ranked(events)):
        priority = index < limit or event.get("clipped")
        event["hp100_group"] = "possibly_audible" if priority else "possibly_subtle"


def detect(samples, sr, channel, cfg, clips):
    centered = samples - samples.mean()
    low = sosfiltfilt(butter(4, cfg["plosive_hz"], fs=sr, output="sos"), centered)
    edges = np.arange(len(samples)*200//sr+1)*sr//200
    bass, voice = _levels(low, edges), _levels(centered-low, edges)
    peaks, _ = find_peaks(bass, height=cfg["plosive_floor_db"], distance=8)
    events = []
    for p in peaks:
        if p < 16 or p+16 >= len(bass):
            continue
        # A previous syllable can dominate the distant baseline. For a
        # bass-dominant peak we also accept a rapid rise in the last 30 ms.
        before = np.median(bass[max(0,p-30):p-15])
        after = np.median(bass[p+16:p+31])
        if bass[p] > voice[p] and bass[p]-bass[p-6] >= cfg["plosive_rise_db"]:
            before = min(before, bass[p-6])
        # Still require decay after the peak to exclude sustained vowel onsets.
        background = max(before, after)
        rise = bass[p]-background
        if rise < cfg["plosive_rise_db"] or bass[p] < voice[p]-3:
            continue
        limit = max(background+3, bass[p]-16)
        a = b = int(p)
        while a and bass[a-1] >= limit and p-a < 30:
            a -= 1
        while b+1 < len(bass) and bass[b+1] >= limit and b-p < 30:
            b += 1
        if b-a+2 > 30:
            continue
        start, end = a/200, (b+2)/200
        if events and events[-1]["end_s"] >= start and end-events[-1]["start_s"] <= .15:
            prior = events.pop()
            start, end = prior["start_s"], max(end, prior["end_s"])
            rise = max(rise, prior["severity"])
            peak = max(bass[p], prior["low_dbfs"])
        else:
            peak = bass[p]
        clipped = any(c["start_s"] < end and start < c["end_s"] for c in clips)
        strong = clipped or peak >= cfg["plosive_strong_db"]
        events.append(dict(start_s=start, end_s=end, channel=channel, severity=float(rise),
                           low_dbfs=float(peak), clipped=clipped, status="review" if strong else "fix"))
    return events
