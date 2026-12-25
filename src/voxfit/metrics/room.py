import numpy as np
from scipy.signal.windows import blackmanharris

from .clipping import runs
from .levels import db


def effective_bins(power):
    """Trim empty high bands after a low-pass cutoff, in 500 Hz steps."""
    bins = power.shape[1] - 1
    # A low time quantile of the band medians resists transients and tones.
    # Only trim a quiet tail with a clear drop, not a gentle spectral tilt.
    width = 200  # 2.5 Hz per bin
    blocks = power[:, :bins//width*width].reshape(len(power), -1, width)
    floor = np.percentile(np.median(blocks, axis=2), 25, axis=0)
    tail = np.maximum.accumulate(floor[::-1])[::-1]
    for i in range(3, len(floor)):
        if tail[i]*bins < 1e-9 and tail[i]*100 < np.median(floor[i-3:i]):
            return i*width
    return bins


def mains_power(spectrum, window):
    """Track local peaks without requiring phase coherence between frames."""
    # Through 240 Hz plus one search bin and three surrounding bins.
    amplitude = abs(spectrum[:, :24*4+5]) / window.sum()
    log_amplitude = np.log(np.maximum(amplitude, 1e-30))
    rows = np.arange(len(amplitude))
    total = 0.
    for fundamental in (20, 24):  # 50 / 60 Hz in 2.5 Hz bins
        for multiple in range(1, 5):
            center = fundamental * multiple
            # The fourth harmonic can shift by 2 Hz, into the next bin.
            k = center - 1 + amplitude[:, center-1:center+2].argmax(axis=1)
            left, peak, right = (log_amplitude[rows, k+j] for j in (-1, 0, 1))
            curvature = 2*peak - left - right
            offset = (right-left) / (2*np.maximum(curvature, 1e-12))
            # Quadratic interpolation of the log magnitude, with a small
            # tolerance for interpolation error at the search boundary.
            local = (abs(offset) <= .5) & (abs(k-center+offset)*2.5 <= .5*multiple + .01)
            sides = np.maximum(amplitude[rows, k-2], amplitude[rows, k+2])
            local &= amplitude[rows, k] > 1.7*sides
            if multiple > 1:
                # Vocal vibrato can keep its centre on a mains harmonic.
                # Reject broad skirts outside the narrow Blackman-Harris lobe.
                # Do not apply this to the closely spaced 50 + 60 Hz pair.
                skirts = np.maximum(amplitude[rows, k-3], amplitude[rows, k+3])
                local &= skirts < .09*amplitude[rows, k]
            if np.mean(local) < .75:
                continue
            heights = np.exp((peak + .25*(right-left)*offset)[local])
            median = np.median(heights)
            # At least three quarters of all frames must agree within 3 dB.
            if np.count_nonzero(abs(20*np.log10(heights/median)) <= 3) >= .75*len(rows):
                total += 2*median**2
    return total


def spectral_floor(samples, sr):
    """Estimate stationary broadband power and locally steady mains hum."""
    size = sr * 2 // 5  # 400 ms, exact 2.5 Hz bins at every supported rate
    frames = samples[:len(samples)//size*size].reshape(-1, size)
    # Exclude digital padding and bound the FFT workspace on long takes.
    indices = np.flatnonzero(np.any(frames, axis=1))
    if len(indices) < 2:
        return None
    if len(indices) > 64:
        indices = indices[np.linspace(0, len(indices)-1, 64, dtype=int)]
    window = blackmanharris(size, sym=False)
    spectrum = np.fft.rfft(frames[indices] * window)
    power = abs(spectrum)**2 * (2 / (size * np.sum(window**2)))

    # The median resists narrow harmonics. For Gaussian noise the median
    # bin power is ln(2) times its mean. Ignore the lowest tenth (voice).
    bins = effective_bins(power)
    bands = power[:, :bins].reshape(len(indices), 10, -1)[:, 1:]
    density = np.percentile(np.median(bands, axis=2), 25, axis=0) / np.log(2)
    # Use the quieter bands unless the levels consistently follow 1/f.
    # For pink noise f*PSD is constant. Integrate it down to 20 Hz.
    scaled = density * (np.arange(1, 10) + .5) / 10
    pink = np.median(scaled)
    if np.count_nonzero(abs(scaled - pink) <= .3 * pink) >= 7:
        broadband = bins * pink * np.log((bins * sr/size) / 20)
    else:
        broadband = bins * np.percentile(density, 25)

    total = broadband + mains_power(spectrum, window)
    # Numerical leakage from an otherwise pure tone is not noise evidence.
    return db(np.sqrt(total)) if total > 1e-12 else None


def tail_slope(level, start, stop, reference):
    # Work back from the pause to the last crossing of each level.
    phrase = level[start:stop]
    near = np.flatnonzero(phrase >= reference-5)
    far = np.flatnonzero(phrase >= reference-25)
    if not len(near) or not len(far) or far[-1]-near[-1] < 2:
        return None
    segment = phrase[near[-1]:far[-1]+1]
    if np.min(segment) < reference-35:
        return None
    slope = np.polyfit(np.arange(len(segment))*.01, segment, 1)[0]
    return float(slope) if slope < 0 else None


def measure(samples, sr, channel, cfg):
    edges = np.arange(len(samples)*100//sr+1)*sr//100
    power = np.add.reduceat(samples[:edges[-1]]**2, edges[:-1])/np.diff(edges)
    level = 10*np.log10(np.maximum(power, 1e-100))
    active = level[power > 0]
    # Bootstrap from loud frames before estimating the median voice level.
    reference = np.percentile(active, 95) if len(active) else -1000
    voice = level[level >= reference-20]
    reference = float(np.median(voice))
    pauses = [(a, b) for a, b in runs(level <= reference-30) if b-a >= 30]
    quiet = np.zeros(len(level), dtype=bool)
    slopes, start = [], 0
    for a, b in pauses:
        quiet[a:b] = True
        slope = tail_slope(level, start, a, reference)
        if slope is not None:
            slopes.append(dict(start_s=start*.01, end_s=a*.01, channel=channel, severity=slope))
        start = b
    quiet[:50] = quiet[-50:] = False
    candidates = np.sort(power[quiet & (power > 0)])
    noise = snr = None
    if len(candidates) >= 100:
        noise = db(np.sqrt(candidates[:len(candidates)//5].mean()))
        snr = reference-noise
    reasons = []
    if not pauses:
        reasons.append("no_pause")
    elif quiet.any() and not len(candidates):
        reasons.append("zero_pause")
    elif noise is None:
        reasons.append("short_pause")
    elif snr < 30:
        reasons.append("masked")
    if len(slopes) < 3:
        reasons.append("few_tails")
    slope = category = None
    if slopes:
        slope = float(np.median([item["severity"] for item in slopes]))
        equivalent = -60/slope
        category = ("dry" if equivalent < cfg["dry_seconds"] else
                    "wet" if equivalent >= cfg["wet_seconds"] else "medium")
    method = "pause"
    if noise is None:
        noise = spectral_floor(samples, sr)
        method = "spectral" if noise is not None else None
        snr = reference-noise if noise is not None else None
    return dict(noise=noise, snr=snr, method=method, slope=slope, category=category,
                reasons=reasons, events=slopes)
