import numpy as np
from scipy.signal import find_peaks, peak_widths


def runs(mask):
    changes = np.flatnonzero(np.diff(mask, prepend=False, append=False))
    return changes.reshape(-1, 2).tolist()


def flat_tops(ch, mag, sr, cfg, full):
    """Measure the top and shoulders relative to local peak prominence."""
    floor = 10 ** (cfg["flat_min_db"]/20)
    peaks, props = find_peaks(mag, height=(floor, full), prominence=.2,
                              wlen=round(.03*sr), plateau_size=(None, None))
    if not len(peaks):
        return
    bases = tuple(props[k] for k in ("prominences", "left_bases", "right_bases"))
    width, _, left, right = peak_widths(mag, peaks, .01, prominence_data=bases)
    _, _, outer_l, outer_r = peak_widths(mag, peaks, .10, prominence_data=bases)
    # Compare with the steeper shoulder so a long asymmetric vocal tail
    # does not hide flattening. A smooth parabolic maximum scores ~sqrt(.1).
    shoulder = np.minimum(left-outer_l, outer_r-right)
    ratio = width / (width + 2*shoulder)
    minimum = max(3, int(np.ceil(sr*cfg["flat_min_ms"]/1000)))
    for i in np.flatnonzero((ratio >= cfg["flat_ratio"]) & (mag[peaks] < full)
                            & (mag[peaks] > floor)):
        if props["plateau_sizes"][i] >= minimum:
            # Use exact sample boundaries for hard-limited plateaus.
            a, b = int(props["left_edges"][i]), int(props["right_edges"][i])+1
        else:
            a, b = int(np.ceil(left[i])), int(right[i])+1
        if b-a >= minimum and np.all(ch[a:b]*np.sign(ch[peaks[i]]) > floor):
            yield a, b


def consolidate(spans, sr):
    """Deduplicate each channel, then match L/R one-to-one in sample time."""
    channels = {"M": [], "L": [], "R": []}
    for start, end, channel in sorted(set(spans)):
        track = channels[channel]
        if track and start < track[-1][1]:
            track[-1] = (track[-1][0], max(end, track[-1][1]))
        else:
            track.append((start, end))

    # Never match a merged pair again: closely spaced stereo peaks are
    # distinct events even if their neighbours also fall within 1 ms.
    left, right = channels["L"], channels["R"]
    candidates = []
    first = 0
    gap = sr//1000
    for i, (a, b) in enumerate(left):
        while first < len(right) and right[first][1] < a-gap:
            first += 1
        for j in range(first, len(right)):
            c, d = right[j]
            if c > b+gap:
                break
            overlap = min(b, d)-max(a, c)
            candidates.append((-overlap, abs(a-c), i, j))

    events = []
    used = {name: set() for name in channels}
    for _, _, i, j in sorted(candidates):
        if i in used["L"] or j in used["R"]:
            continue
        used["L"].add(i)
        used["R"].add(j)
        a, b = left[i]
        c, d = right[j]
        events.append(dict(start_s=min(a,c)/sr, end_s=max(b,d)/sr, channel="L+R",
                           severity=max(b,d)-min(a,c), channel_samples={"L": b-a, "R": d-c}))
    for name, track in channels.items():
        for i, (a, b) in enumerate(track):
            if i not in used[name]:
                events.append(dict(start_s=a/sr, end_s=b/sr, channel=name, severity=b-a))
    return sorted(events, key=lambda e: e["start_s"])


def segments(events, sr, cfg, severe):
    """Group sorted detections. Gaps count towards span but never clipped time."""
    groups = []
    for event in events:
        start = round(event["start_s"]*sr)
        end = round(event["end_s"]*sr)
        if not groups or (start-stop)*1000 > cfg["clip_gap_ms"]*sr:
            groups.append([])
            stop = start
        groups[-1].append(event)
        stop = max(stop, end)
    result = []
    for group in groups:
        lengths = [e["severity"] for e in group]
        total = sum(lengths)*1000/sr
        longest = max(lengths)*1000/sr
        light = total < cfg["clip_total_ms"] and longest <= cfg["clip_single_ms"]
        channels = {ch for e in group for ch in e["channel"].split("+")}
        result.append(dict(start_s=group[0]["start_s"], end_s=max(e["end_s"] for e in group),
                           channel="+".join(sorted(channels)), count=len(group), total_ms=total,
                           longest_ms=longest, status="fix" if light else severe))
    return result


def detect(x, sr, cfg, floating=False):
    events = {"clipping": [], "flat_top": []}
    if floating:
        events["float_over"] = []
    full = 10 ** (cfg["full_scale_db"] / 20)
    for name, ch in zip("M" if x.shape[1] == 1 else "LR", x.T):
        mag = np.abs(ch)

        for a, b in runs((mag >= full) & (mag <= 1 if floating else True)):
            if b-a >= 3:
                events["clipping"].append((a, b, name))
        if floating:
            for a, b in runs(mag > 1):
                events["float_over"].append(dict(start_s=a/sr, end_s=b/sr, channel=name,
                                                 severity=b-a))
        for a, b in flat_tops(ch, mag, sr, cfg, full):
            events["flat_top"].append((a, b, name))
    for key in ("clipping", "flat_top"):
        events[key] = consolidate(events[key], sr)
    if floating:
        events["float_over"].sort(key=lambda e: e["start_s"])
    return events
