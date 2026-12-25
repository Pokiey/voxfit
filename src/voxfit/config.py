import math
from pathlib import Path
import tomllib

# Historical listening evaluation, precision / recall. Conclusion requires
# precision >=80%, otherwise hint requires recall >=70%. No evidence
# of either qualifies only for reference. No detector thresholds here.
VALIDATION = {
    "plosive": "hint",           # 70.6% / 96.0%
    "proximity": "hint",        # recording technique, not a distance estimate
    "background": "hint",       # audition only, no claim about damage
    "sibilance": "reference",    # no eligible predictions / 0%
    "reverb": "reference",       # no positive labels or predictions
    # Synthetic signals and independent numeric checks.
    "clipping": "measured",
    "flat_top": "hint",
    "noise": "measured",
    "sample_peak": "measured",
    "true_peak": "measured",
    "rms": "measured",
    "lufs": "measured",
    "float_over": "measured",
    "dc": "reference",
    "hf_cutoff": "reference",
}
# Historical listening evaluation: only 2/18 (11.1%) of all-clear predictions were confirmed.
ALL_CLEAR_VALIDATED = 2/18 >= .80


def thresholds():
    with Path(__file__).with_name("thresholds.toml").open("rb") as file:
        cfg = tomllib.load(file)
    keys = set("quiet_channel_gap_db full_scale_db flat_min_ms flat_ratio flat_min_db true_peak_dbtp "
               "clip_gap_ms clip_total_ms clip_single_ms plosive_hz plosive_rise_db "
               "plosive_floor_db plosive_strong_db "
               "dc_fraction sibilance_ratio sibilance_floor_db burst_max_ms sibilance_merge_ms noise_db "
               "pop_link_ms near_peak_db near_fraction near_pops_min near_bass_db "
               "snr_db dry_seconds wet_seconds denoise_light_db denoise_medium_db denoise_strong_db "
               "denoise_light_snr denoise_medium_snr denoise_strong_snr".split())
    if (set(cfg) != keys or
            any(type(v) not in (float, int) or not math.isfinite(v) for v in cfg.values()) or
            not -200 < cfg["flat_min_db"] < cfg["full_scale_db"] <= 0 or
            cfg["quiet_channel_gap_db"] <= 0 or
            cfg["clip_gap_ms"] < 0 or min(cfg["clip_total_ms"], cfg["clip_single_ms"]) <= 0 or
            not 0 < cfg["plosive_hz"] < 11025 or cfg["plosive_rise_db"] <= 0 or
            cfg["plosive_floor_db"] >= cfg["plosive_strong_db"] or
            not 0 < cfg["flat_min_ms"] < 1000 or
            not 0 < cfg["flat_ratio"] < 1 or not 0 < cfg["dc_fraction"] < 1 or
            not 0 < cfg["sibilance_ratio"] < 1 or cfg["burst_max_ms"] < 20 or
            cfg["sibilance_merge_ms"] < 0 or
            cfg["pop_link_ms"] < 0 or not 0 < cfg["near_fraction"] <= 1 or
            cfg["near_peak_db"] > 0 or cfg["near_pops_min"] <= 0 or
            not cfg["denoise_light_db"] < cfg["denoise_medium_db"] < cfg["denoise_strong_db"] or
            not cfg["denoise_light_snr"] > cfg["denoise_medium_snr"] > cfg["denoise_strong_snr"] or
            not 0 < cfg["dry_seconds"] < cfg["wet_seconds"]):
        raise ValueError("阈值配置无效 / Invalid thresholds.toml")
    return cfg
