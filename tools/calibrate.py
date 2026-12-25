"""Batch 1 only. Run from the repository using the installed VoxFit environment."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from scipy.signal import fftconvolve
import soundfile as sf

from voxfit.audio_io import analysis_channel, load
from voxfit.config import thresholds
from voxfit.metrics import clipping, room, sibilance
from voxfit.report import analyze

# Each family is swept separately. Include the user's current setting too.
GRID = {
    "hard": ("full_scale_db", [-.05, -.02, -.01]),
    "soft": ("flat_ratio", [.38, .395, .45]),
    "noise": ("noise_db", [-60, -55, -50]),
    "weak_snr": ("snr_db", [30, 35, 40]),
    "room_audible": ("dry_seconds", [.25, .35, .45]),
    "wet": ("wet_seconds", [.7, .85, 1.0]),
    "sibilance": ("sibilance_ratio", [.35, .45, .55]),
}


def synthetic(path):
    rate = 48000
    t = np.arange(rate)/rate
    phrase = sum(.14/i*np.sin(2*np.pi*i*180*t) for i in range(1, 9))
    x = np.tile(np.r_[phrase, np.zeros(rate*2)], 4)
    x += np.random.default_rng(92).normal(0, .00005, len(x))
    sf.write(path, x, rate, subtype="PCM_24")


def variants(x, sr, rng):
    """Yield family, reproducible injection label, signal and expected local interval."""
    peak = np.max(np.abs(x))
    norm = x/peak
    for drive in (2, 4):
        yield "hard", f"hard_x{drive}", np.clip(norm*drive, -1, 1), None
        yield "soft", f"soft_tanh_x{drive}", .9*np.tanh(norm*drive), None

    t = np.arange(len(x))/sr
    white = rng.normal(size=len(x))
    freq = np.fft.rfftfreq(len(x), 1/sr)
    pink = np.fft.irfft(np.fft.rfft(white)/np.sqrt(np.maximum(20, freq)), n=len(x))
    for name, signal in [("white", white), ("pink", pink),
                         ("hum50", np.sin(2*np.pi*50*t)), ("hum60", np.sin(2*np.pi*60*t))]:
        for db in (-52, -48, -40):
            noisy = x + signal / np.std(signal)*10**(db/20)
            yield "noise", f"{name}_{db}dBFS", noisy, None

    for early in (False, True):
        for decay in (.2, .6, 1.2, 1.6):
            time = np.arange(2*sr)/sr
            ir = rng.normal(size=len(time))*10**(-3*time/decay)
            ir /= np.linalg.norm(ir)
            if early:
                for delay, amplitude in [(0, 1), (.009, .6), (.017, -.4), (.029, .3)]:
                    ir[round(delay*sr)] += amplitude
            y = fftconvolve(x, ir)[:len(x)]
            yield "wet", f"{'room' if early else 'exp'}_{decay}", y*peak/np.max(np.abs(y)), None

    width = round(sr*.12)
    start = int(np.clip(np.argmax(np.abs(x))-width//2, 0, len(x)-width))
    burst = np.fft.rfft(rng.normal(size=width))
    burst[np.abs(np.fft.rfftfreq(width, 1/sr)-6500) > 1500] = 0
    burst = np.fft.irfft(burst, n=width)
    interval = (start/sr, (start+width)/sr)
    for scale in (.5, 1):
        y = x.copy()
        y[start:start+width] += burst/np.std(burst)*scale*peak
        yield "sibilance", f"burst_{scale}", y, interval


def detected(family, x, sr, cfg, interval):
    if family in ("hard", "soft"):
        key = "clipping" if family == "hard" else "flat_top"
        return bool(clipping.detect(x[:, None], sr, cfg, True)[key])
    if family == "sibilance":
        events = sibilance.detect(x, sr, "M", cfg)
        return any(interval is None or e["start_s"] < interval[1] and e["end_s"] > interval[0]
                   for e in events)
    result = room.measure(x, sr, "M", cfg)
    if family == "room_audible":
        return result["category"] != "dry" if result["category"] else None
    if family == "wet":
        if not result["category"]:
            return None
        return result["category"] == "wet" and not result["reasons"]
    if result["noise"] is None:
        return None
    return (result["noise"] > cfg["noise_db"] if family == "noise"
            else result["snr"] < cfg["snr_db"])


def score(cases, setting):
    positives = [c for c in cases if c["positive"]]
    negatives = [c for c in cases if not c["positive"]]
    misses = sum(not c["hit"] for c in positives)
    false_alarms = sum(bool(c["hit"]) for c in negatives)
    return dict(threshold=setting, positives=len(positives), negatives=len(negatives),
                miss_rate=misses/len(positives) if positives else None,
                false_alarm_rate=false_alarms/len(negatives) if negatives else None,
                unavailable=[c["label"] for c in cases if c["hit"] is None],
                missed=[c["label"] for c in positives if not c["hit"]],
                false_alarms=[c["label"] for c in negatives if c["hit"]])


def sweep(paths, cfg):
    trials = {name: {v: [] for v in sorted(set(values+[cfg[key]]))}
              for name, (key, values) in GRID.items()}
    for index, path in enumerate(paths, 1):
        samples, info, _ = load(path)
        sr = info["sample_rate"]
        x, _ = analysis_channel(samples)
        rng = np.random.default_rng(1000+index)

        def evaluate(name, signal, label, positive, interval=None):
            key = GRID[name][0]
            for setting, cases in trials[name].items():
                hit = detected(name, signal, sr, cfg | {key: setting}, interval)
                cases.append(dict(label=f"{index}/{label}", positive=positive, hit=hit))

        for name in GRID:
            evaluate(name, x, "original", False)
        for name, label, signal, interval in variants(x, sr, rng):
            positive = name != "wet" or float(label.split("_")[-1]) >= 1.2
            evaluate(name, signal, label, positive, interval)
            if name == "wet":
                evaluate("room_audible", signal, label, float(label.split("_")[-1]) >= .6)
            if name == "noise":
                evaluate("weak_snr", signal, label, True)

    result = {}
    for name, settings in trials.items():
        key = GRID[name][0]
        limit = 0 if name in ("hard", "wet") else .1
        rows = [score(cases, value) for value, cases in settings.items()]
        passed = [r for r in rows if r["miss_rate"] is not None and r["miss_rate"] <= limit]
        best = min(passed, key=lambda r: (r["false_alarm_rate"], r["miss_rate"],
                                         abs(r["threshold"]-cfg[key])), default=None)
        result[key] = dict(max_miss_rate=limit, candidates=rows,
                           selected=best["threshold"] if best else None)
    return result


def calibrate(paths, confirmed=False, demo=False):
    baseline = [analyze(path) for path in paths]
    result = dict(synthetic=demo, baseline=baseline, clean_confirmed=confirmed,
                  config_snapshot=thresholds())
    if confirmed or demo:
        result["sweep"] = sweep(paths, result["config_snapshot"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--demo", action="store_true", help="Synthetic workflow test only")
    parser.add_argument("--confirm-clean", action="store_true", help="After reviewing Batch 1 baselines")
    args = parser.parse_args()
    if args.demo and (args.files or args.confirm_clean):
        parser.error("Run --demo separately from Batch 1.")
    if not args.demo and not 3 <= len(args.files) <= 5:
        parser.error("Supply 3–5 clean Batch 1 files, or use --demo.")
    try:
        if args.demo:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "demo.wav"
                synthetic(path)
                result = calibrate([path], demo=True)
        else:
            result = calibrate(args.files, args.confirm_clean)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
