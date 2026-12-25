from . import __version__, audio_io, config, mp3
from .config import thresholds
from .i18n import (ADVICE, CONFIDENCE, EVIDENCE, REASONS, ROOM, SYMBOL, VERDICTS, pair)
from .metrics import clipping, levels, plosives, proximity, room, sibilance

EVENT_LIMIT = 10
ACTIONABLE = {"measured", "conclusion"}
LOSSY_WARNING = pair(
    "⚠ 有损压缩可能抹掉削波痕迹。公开基准中，MP3 128 kbps 的 20 段削波仅检出 1 段。"
    "电平仅代表解码后的 PCM，削波和峰值结论仅供参考，建议用原始 WAV。",
    "⚠ Lossy compression can erase clipping traces. The public benchmark detected clipping in only "
    "1 of 20 clipped passages at MP3 128 kbps. Levels describe decoded PCM only. "
    "Clipping and peak results are indicative only. Use the original WAV.")


def denoise_level(noise, snr, cfg):
    """Check the strongest advice first so either reading can set the level."""
    if noise > cfg["denoise_strong_db"] or snr < cfg["denoise_strong_snr"]:
        return "strong"
    if noise >= cfg["denoise_medium_db"] or snr < cfg["denoise_medium_snr"]:
        return "medium"
    if noise >= cfg["denoise_light_db"] or snr < cfg["denoise_light_snr"]:
        return "light"
    return "none"


def gain_advice(peak, mic_hint):
    amount = peak + 6
    if amount <= 0:
        advice = pair("真峰值偏高，请降低整条录音的增益。", "High true peak. Lower the whole recording's gain.")
    else:
        advice = pair(f"整体调小约 {amount:.1f} dB，让峰值落在 -6 dBFS 左右。",
                      f"Turn the whole recording down by about {amount:.1f} dB to peak around -6 dBFS.")
    if mic_hint:
        advice["zh"] += "下次录音把输入调小，或离话筒远一点。"
        advice["en"] += " Next time, lower the input gain or move farther from the mic."
    return advice


def timestamp(seconds):
    ms = round(seconds * 1000)
    minutes, remainder = divmod(ms, 60000)
    return f"{minutes}:{remainder/1000:06.3f}" if minutes else f"{remainder/1000:.3f}"


def verdict(checks):
    eligible = (c for c in checks if c["validation"] in ACTIONABLE
                and c["status"] != "na" and c.get("confidence") != "low")
    ranked = sorted(eligible, key=lambda c: list(SYMBOL).index(c["status"]), reverse=True)
    status = ranked[0]["status"] if ranked else "na"
    tasks = []
    for item in ranked:
        advice = item["advice"]
        if advice["en"] and advice not in tasks:
            tasks.append(advice)
    message = VERDICTS[status]
    if status == "na" or (status == "ok" and not config.ALL_CLEAR_VALIDATED):
        status = "na"
        message = pair("未发现已验证的问题。", "No validated issues detected.")
    if status == "retake" and all(c.get("id") == "clipping" for c in ranked if c["status"] == status):
        message = pair("请核对削波片段的来源，再决定是否补录。", "Check the source of the clipped passages before deciding on a retake.")
    return dict(status=status, message=message, tasks=tasks[:3])


def analyze(path):
    return analyze_samples(*audio_io.load(path))


def analyze_samples(x, info, lossy):
    sr, cfg = info["sample_rate"], thresholds()
    checks = []
    compressed = lossy["is_lossy"]
    if compressed:
        lossy["warning"] = LOSSY_WARNING

    def add(key, value, unit, channel, message, status="ok", advice=None,
            evidence="measurement", confidence=None, events=None, validation=None):
        if confidence == "low" or status == "na":
            status, advice = "na", None
            message = pair("无法判断 · " + message["zh"], "Unable to assess · " + message["en"])
        checks.append(dict(id=key, validation=validation or config.VALIDATION[key], value=value, unit=unit, channel=channel,
                           message=message, status=status, advice=ADVICE[advice] if advice else pair("", ""),
                           evidence_level=evidence, confidence=confidence, events=events or [],
                           degraded_by_lossy=compressed and (evidence != "measurement" or key in ("sample_peak", "true_peak"))))

    data = levels.measure(x, sr)
    detected = clipping.detect(x, sr, cfg, info["subtype"] == "FLOAT")
    for key, label, unit in [
        ("sample_peak", pair("采样峰值", "Sample peak"), "dBFS"),
        ("true_peak", pair("真峰值", "True peak"), "dBTP"),
        ("dc", pair("直流偏移", "DC offset"), "FS"),
    ]:
        value, channel = data[key]
        text = f"{value:z.5f}" if key == "dc" else f"{value:z.2f}"
        issue = (abs(value) >= cfg["dc_fraction"] if key == "dc" else
                 value > cfg["true_peak_dbtp"] if key == "true_peak" else
                 value >= cfg["near_peak_db"])
        action = "dc" if key == "dc" else None
        add(key, value, unit, channel, {k: f"{v} {text} {unit} ({channel})" for k, v in label.items()},
            "fix" if issue else "ok", action if issue else None,
            validation="hint" if compressed and key != "dc" else None)
    rms = data["rms"]
    silent = None in rms.values()
    rms_text = {}
    for lang, missing in pair("无法测量（静音）", "unavailable (silent)").items():
        rms_text[lang] = "RMS  " + "  ".join(
            f"{ch} {v:.2f} dBFS" if v is not None else f"{ch} {missing}" for ch, v in rms.items())
    add("rms", rms, "dBFS", None, rms_text, "na" if silent else "ok")
    loudness = data["lufs"]
    add("lufs", loudness, "LUFS", None,
        pair(f"积分响度 {loudness:.2f} LUFS", f"Integrated loudness {loudness:.2f} LUFS"))

    clipping_types = {
        "clipping": (pair("满幅削波", "Full-scale clipping"), "retake", "clipping"),
        "flat_top": (pair("疑似削波，请试听。平顶", "Possible clipping, please listen. Flat tops"), "review", None),
        "float_over": (pair("浮点超 0 dBFS", "Float above 0 dBFS"), "fix", "gain"),
    }
    for key, events in detected.items():
        label, status, action = clipping_types[key]
        if compressed and key == "clipping":
            label, status = pair("疑似削波", "Possible clipping"), "review"
        totals = {}
        for event in events:
            counts = event.get("channel_samples", {event["channel"]: event["severity"]})
            for ch, count in counts.items():
                totals[ch] = totals.get(ch, 0) + count
        worst = max(sorted(totals), key=totals.get, default=None)
        if events and all(e["channel"] == "L+R" for e in events):
            worst = "L+R"
        duration = sum(e["severity"] for e in events)/sr
        suffix = f" ({worst})" if worst else ""
        noun = "event" if len(events) == 1 else "events"
        msg = pair(f"{label['zh']} {len(events)} 处，共 {duration*1000:.2f} ms{suffix}",
                   f"{label['en']} {len(events)} {noun}, {duration*1000:.2f} ms total{suffix}")
        if not events:
            msg = pair(f"未检出{label['zh']}", f"{label['en']} · none detected")
            if key == "flat_top":
                msg = pair("未检出平顶", "No flat tops detected")
        if compressed and not events:
            msg["zh"] += "，未检出不代表原录音没有削波"
            msg["en"] += ". The original may still have clipped."
        if key != "float_over":
            sections = clipping.segments(events, sr, cfg, status)
            if sections:
                msg["zh"] += f"，共 {len(sections)} 段"
                msg["en"] += f", {len(sections)} segment(s)"
                if all(s["status"] == "fix" for s in sections):
                    status = "fix"
                    action = "touch" if key == "clipping" else None
        if key == "float_over":
            msg = pair("整条录音存在浮点超限", "Recording exceeds digital full scale") if events else msg
            action = None  # whole-take sample peak already carries the gain advice
        add(key, {"count": len(events), "duration_s": duration}, "events", worst, msg,
            status if events else ("na" if compressed else "ok"), action if events else None,
            "indicator" if compressed or key == "flat_top" else "measurement", events=events,
            validation="hint" if compressed else None)
        if key != "float_over":
            checks[-1]["segments"] = sections

    samples, channel = audio_io.analysis_channel(x, info)
    info["analysis_channel"] = channel
    pops = plosives.detect(samples, sr, channel, cfg, detected["clipping"])
    plosives.add_strength(samples, sr, pops)
    clip = next(c for c in checks if c["id"] == "clipping")
    segments = clip["segments"]
    proximity.associate(segments, pops, sr, cfg["pop_link_ms"])
    near = proximity.measure(samples, sr, pops, segments, cfg)
    for check in checks:
        if check["id"] in ("sample_peak", "true_peak") and check["status"] == "fix" and not compressed:
            if clip["status"] == "fix" and clip["validation"] in ACTIONABLE:
                break  # The light-touch advice already recommends lowering the level.
            bass = near["bass_db"]
            mic_hint = bool(pops) or (bass is not None and bass >= cfg["near_bass_db"])
            check["advice"] = ADVICE["gain"] if segments else gain_advice(data["sample_peak"][0], mic_hint)
            break
    pop_status = "review" if any(p["status"] == "review" for p in pops) else "fix"
    add("plosive", len(pops), "events", channel,
        pair(f"可能喷麦 {len(pops)} 处", f"Possible plosives · {len(pops)}") if pops else
        pair("未检出明显喷麦", "No prominent plosives detected"),
        pop_status if pops else "ok", "plosive" if pops else None, "indicator", events=pops)
    if pops:
        checks[-1]["ranking_note"] = pair(
            "hp100_peak_drop_db 为 100 Hz 高通前减去高通后的 150 Hz 以下帧峰值（dB），只用于排序和复听分组。按冲击强度估计，约一半准确，仅供参考。",
            "hp100_peak_drop_db is the sub-150 Hz frame peak before minus after a 100 Hz high-pass (dB), for ranking and listening groups only. Roughly half accurate, for reference only.")
    add("proximity", near, None, channel,
        pair("喷麦多、低频偏重且峰值偏高，建议离话筒远一点。",
             "Frequent plosives, strong bass and high peaks. Try moving farther from the mic.")
        if near["triggered"] else pair("未触发综合提示", "No combined hint"),
        "review" if near["triggered"] else "ok", evidence="indicator")
    bursts = sibilance.detect(samples, sr, channel, cfg)
    add("sibilance", len(bursts), "events", channel,
        (pair(f"齿音可能偏重 {len(bursts)} 处", f"Possible sibilance in {len(bursts)} passage{'s' if len(bursts) != 1 else ''}")
         if bursts else pair("未检出明显齿音", "No prominent sibilance detected")),
        "fix" if bursts else "ok", "sibilance" if bursts else None, "indicator", "low", events=bursts)
    checks[-1]["message"]["zh"] += "（参考，可信度低）"
    checks[-1]["message"]["en"] += " (reference only, low confidence)"

    result = room.measure(samples, sr, channel, cfg)
    noise, snr, method = result["noise"], result["snr"], result["method"]
    spectral = method == "spectral"
    tier = action = None
    if noise is None:
        reason = REASONS[result["reasons"][0]]
        unavailable = "无法测量" if "zero_pause" in result["reasons"] else "无法可靠测量"
        msg = pair(f"底噪与信噪比{unavailable}（{reason['zh']}）",
                   f"Noise and SNR unavailable ({reason['en']})")
        status = "na"
    else:
        label = (pair("停顿底噪", "Pause noise floor") if method == "pause" else
                 pair("底噪（频谱估计值）", "Spectral noise estimate"))
        msg = pair(f"{label['zh']} {noise:.1f} dBFS，信噪比约 {snr:.1f} dB",
                   f"{label['en']} {noise:.1f} dBFS, approximate SNR {snr:.1f} dB")
        status = "fix" if noise > cfg["noise_db"] or snr < cfg["snr_db"] else "ok"
        if not compressed:
            tier = denoise_level(noise, snr, cfg)
            key = f"denoise_{tier}"
            if not spectral and status == "fix" and tier != "none":
                action = key
            else:
                msg["zh"] += "。" + ADVICE[key]["zh"]
                msg["en"] += ". " + ADVICE[key]["en"]
    add("noise", dict(noise_dbfs=noise, snr_db=snr, method=method, denoise_level=tier), "dBFS/dB", channel, msg,
        status, action, "estimate" if spectral else ("indicator" if compressed else "measurement"),
        "low" if compressed else ("medium" if spectral else None),
        validation="hint" if spectral else None)
    if method == "pause" and snr < cfg["snr_db"] and not compressed:
        add("background", snr, "dB", channel,
            pair("背景声明显，请试听。", "Noticeable background sound. Please listen."),
            "review", evidence="indicator")
    category, slope, reasons = result["category"], result["slope"], result["reasons"]
    msg = (pair(f"混响大致{ROOM[category]['zh']}，尾音衰减 {slope:.1f} dB/s",
                f"Reverb roughly {ROOM[category]['en']}, tail slope {slope:.1f} dB/s")
           if category else pair("混响无法测量", "Reverb unavailable"))
    for lang in msg:
        if reasons:
            msg[lang] += " (" + ", ".join(REASONS[r][lang] for r in reasons) + ")"
    status, action = ("retake", "wet") if category == "wet" else ("ok", None)
    add("reverb", dict(category=category, slope_db_s=slope), "dB/s", channel, msg,
        status, action, "estimate", "low" if reasons or not category else ("medium" if compressed else "high"),
        result["events"])
    if compressed:
        cutoff = mp3.cutoff(samples, sr)
        confidence = "medium" if cutoff else "low"
        lossy.update(cutoff_hz=cutoff, cutoff_confidence=confidence)
        message = (pair(f"高频大致截止于 {cutoff/1000:.2f} kHz", f"Approximate cutoff {cutoff/1000:.2f} kHz")
                   if cutoff else pair("高频截止无法可靠估计（宽带证据不足）",
                                       "Cutoff unavailable (insufficient broadband evidence)"))
        add("hf_cutoff", cutoff, "Hz", channel, message, evidence="estimate", confidence=confidence)
    for check in checks:
        if check["validation"] not in ACTIONABLE:
            check["advice"] = pair("", "")
    decision = verdict(checks)
    if compressed and decision["status"] in ("ok", "na"):
        decision.update(status="na", message=pair("请用原始 WAV 核对削波和峰值。",
                                                   "Check clipping and peaks using the original WAV."))
    return dict(schema_version="0.1", tool_version=__version__, config_snapshot=cfg,
                input=info, lossy=lossy, checks=checks, verdict=decision)


def quiet_channel(rms, gap):
    if "L" in rms and "R" in rms:
        for quiet, active in ("LR", "RL"):
            if rms[active] is not None and (rms[quiet] is None or rms[active] - rms[quiet] >= gap):
                return quiet


def next_steps(report, lang):
    zh = lang == "zh"
    checks = {c["id"]: c for c in report["checks"]}
    quiet = quiet_channel(checks["rms"]["value"], report["config_snapshot"]["quiet_channel_gap_db"])
    actions, lines = [], []
    if quiet:
        side, keep = ("右", "左") if quiet == "R" else ("左", "右")
        actions.append("转成单声道" if zh else "Convert to mono")
        lines.append(f"{side}声道几乎无声，可能是单声道人声录成了立体声。建议在 DAW 里把{keep}声道提取为单声道，否则人声会偏到一边。"
                     if zh else f"The {quiet} channel is nearly silent. This may be a mono vocal recorded in stereo. "
                     f"Extract the {'L' if quiet == 'R' else 'R'} channel as mono in your DAW to center the vocal.")
    if report["lossy"]["is_lossy"]:
        actions.append("用原始 WAV 核对" if zh else "Check the original WAV")
    if checks["clipping"]["events"] and checks["clipping"]["validation"] in ACTIONABLE:
        actions.append("核对触顶片段" if zh else "Check full-scale passages")
    if any(checks[k]["advice"][lang] for k in ("sample_peak", "true_peak")):
        actions.append("降低增益" if zh else "Lower gain")
    flat = checks["flat_top"]
    if flat["events"] and flat["validation"] == "hint":
        count = len(flat["events"])
        actions.append(f"试听 {count} 处疑似削波" if zh else f"Listen for possible clipping ({count})")
    pops = checks["plosive"]["events"]
    if pops and checks["plosive"]["validation"] == "hint":
        subtle = sum(e["hp100_group"] == "possibly_subtle" for e in pops)
        priority = len(pops) - subtle
        actions.append(f"试听 {priority} 处可能仍明显的喷麦（另有 {subtle} 处高通后可能不明显）" if zh else
                       f"Review {priority} potentially audible plosives ({subtle} others may be subtle after high-pass filtering)")
        clipped = sum(bool(e.get("clipped")) for e in pops)
        if clipped:
            lines.append(f"其中 {clipped} 处喷麦提示伴随削波，请单独核对失真，高通无法修复削波。" if zh else
                         f"Check {clipped} plosive(s) overlapping clipping separately. A high-pass cannot repair clipping.")
        if clipped < len(pops):
            lines.append(ADVICE["plosive"][lang])
    tier = checks["noise"]["value"]["denoise_level"]
    if tier in ("light", "medium", "strong"):
        strength = {"light": "小", "medium": "中", "strong": "大"}[tier]
        actions.append(f"降噪用{strength}档并对比试听" if zh else f"Compare before and after denoising ({tier})")
    if actions:
        summary = ("建议：" if zh else "Next steps: ") + "  ".join(
            f"{i}. {action}" for i, action in enumerate(actions, 1))
    else:
        summary = "暂无额外处理建议。" if zh else "No additional processing suggested."
    return [summary, *lines]


def plosive_label(event, lang):
    drop = event["hp100_peak_drop_db"]
    label = f"降幅 {drop:.2f} dB" if lang == "zh" else f"Drop {drop:.2f} dB"
    if event.get("clipped"):
        label += " · 伴随削波" if lang == "zh" else " · Clipping overlap"
    return label


def listening_tip(item, lang):
    key = item["id"]
    if item["validation"] == "hint" and key == "background":
        return pair("先听停顿处，确认背景声后再降噪。", "Check pauses for background sound before reducing noise.")[lang]
    if not item["events"] or item["validation"] in ACTIONABLE:
        return ""
    if key in ("flat_top", "clipping"):
        return pair("若听到失真，核对原始录音，尝试局部修复削波。",
                    "If it sounds distorted, check the original and try local de-clipping.")[lang]
    if key == "plosive":
        return pair("按冲击强度估计，约一半准确，仅供参考。下次录音用防喷罩、稍微偏轴或后退。",
                    "Estimated from impact strength, roughly half accurate, for reference only. Use a pop filter, sing off-axis or step back.")[lang]
    if key == "sibilance":
        return ADVICE[key][lang]
    return ""


def render(report, lang, detail=False):
    info = report["input"]
    zh = lang == "zh"
    lines = []
    if info["suffix_mismatch"]:
        ext, fmt = info["suffix"], info["format"]
        if ext:
            lines.append(f"⚠ 文件后缀是 {ext}，实际是 {fmt}" if zh else f"⚠ Extension {ext}, actual format {fmt}")
        else:
            lines.append(f"⚠ 文件无后缀，实际是 {fmt}" if zh else f"⚠ No extension, actual format {fmt}")
    lines.append(f"VoxFit  {info['format']} {info['subtype']}  {info['sample_rate']} Hz  "
                 f"{info['channels']} ch  {info['duration_s']:.3f} s")
    lines.append("客观项按测量结果判断，试听提示不影响结论。" if zh else
                 "Objective checks use signal measurements. Listening hints do not affect the verdict.")
    if info.get("possible_mix"):
        lines.append("这可能是导出的混音文件；想测录音本身，请用录音软件保存的原始干声文件。" if zh else
                     "This may be an exported mix. To check the recording itself, use the original raw take saved by your recording software.")
    lossy = report["lossy"]
    if lossy["is_lossy"]:
        lines.insert(0, lossy["warning"][lang])
        label = lossy["bitrate_mode"]
        if lossy["bitrate_source"] == "estimated":
            label += " 平均码率（估算）" if zh else " estimated average bitrate"
        elif label == "ABR":
            label += " 目标码率" if zh else " target"
        lines.append(f"{label} {lossy['bitrate_kbps']:.1f} kbps")
        if lossy["timing_warning"]:
            lines.append("⚠ 时间点可能整体偏后约 25 ms，无法确认文件是否完整。" if zh else
                         "⚠ Timestamps may be about 25 ms late. File completeness cannot be confirmed.")
        if detail:
            lines.append("有损编码可能让电平读数偏低约 0.3–0.5 dB" if zh else
                         "Lossy encoding may lower the readings by about 0.3–0.5 dB.")
    if info["analysis_channel"] in ("L", "R"):
        ch = info["analysis_channel"]
        lines.append(f"声道相关性低或电平失衡，喷麦、齿音和房间分析取 {ch}" if zh else
                     f"Low correlation or channel imbalance. Using {ch} for plosive, sibilance and room analysis.")
    decision = report["verdict"]
    lines.append(SYMBOL[decision["status"]] + " " + decision["message"][lang])
    lines.extend(next_steps(report, lang))
    lines.extend(f"{i}. {t[lang]}" for i, t in enumerate(decision["tasks"], 1))
    sections = {
        "measured": "测量事实与处理建议" if zh else "Measurements and recommendations",
        "conclusion": "结论依据" if zh else "Verdict evidence",
        "info": "仅供参考" if zh else "For information only",
        "hint": "请试听" if zh else "Please listen",
        "reference": "参考，未经验证" if zh else "Reference, unverified",
    }
    def section(item):
        if item["validation"] == "hint" and item["status"] in ("ok", "na") and (
                item["id"] in ("noise", "sample_peak", "true_peak") or
                (lossy["is_lossy"] and item["id"] in ("clipping", "flat_top"))):
            return "info"
        return item["validation"]

    shown = None
    for item in sorted(report["checks"], key=lambda c: list(sections).index(section(c))):
        layer = section(item)
        if layer == "reference" and not detail:
            continue
        if layer == "hint" and item["status"] in ("ok", "na"):
            continue
        if layer != shown:
            lines.extend(["", sections[layer]])
            shown = layer
        mark = SYMBOL[item["status"]] if layer in ACTIONABLE or item["status"] == "na" else "·"
        text = mark + " " + item["message"][lang]
        if item["degraded_by_lossy"]:
            text += " · 有损影响" if zh else " · affected by lossy encoding"
        if item["confidence"] and item["id"] != "sibilance":
            text += " · " + ("置信度" if zh else "confidence ") + CONFIDENCE[item["confidence"]][lang]
        if detail:
            text += " [" + EVIDENCE[item["evidence_level"]][lang] + "]"
        if layer in ACTIONABLE and item["advice"][lang] and item["advice"] not in decision["tasks"]:
            text += " — " + item["advice"][lang]
        lines.append(text)
        if tip := listening_tip(item, lang):
            lines.append(("  处理：" if zh else "  Tip: ") + tip)
        if item["id"] == "float_over" or (item["id"] == "reverb" and not detail):
            continue
        displayed = item.get("segments", item["events"])
        if item["id"] == "plosive":
            displayed = plosives.ranked(displayed)
        for event in displayed[:EVENT_LIMIT]:
            start, end = event["start_s"], event["end_s"]
            unit = "" if round(end*1000) >= 60000 else " s"
            text = f"  {timestamp(start)}–{timestamp(end)}{unit}  {event['channel']}"
            if "center_hz" in event:
                text += f"  {event['center_hz']/1000:.2f} kHz"
                text += (f"  超阈值 {event['severity']*100:.1f} 个百分点" if zh else
                         f"  {event['severity']*100:.1f} percentage points above threshold")
            elif item["id"] == "reverb":
                text += f"  {event['severity']:.1f} dB/s"
            elif "total_ms" in event:
                text += f"  {event['total_ms']:.2f} ms " + ("累计，最长" if zh else "total, longest")
                text += f" {event['longest_ms']:.2f} ms"
                if layer in ACTIONABLE:
                    text += f"  {SYMBOL[event['status']]}"
                if (layer in ACTIONABLE and event["status"] == "fix" and item["id"] == "clipping"
                      and item["status"] != "fix" and item["advice"][lang]):
                    text += " " + ADVICE["touch"][lang]
            elif item["id"] == "plosive":
                text += "  " + plosive_label(event, lang)
                if layer in ACTIONABLE:
                    text += f"  {SYMBOL[event['status']]}"
            lines.append(text)
        extra = len(displayed) - EVENT_LIMIT
        if extra > 0:
            lines.append(f"  另有 {extra} 处，详见 JSON" if zh else f"  {extra} more events. See JSON for details.")
    if detail:
        factor = 2 if info["sample_rate"] >= 88200 else 4
        lines.extend([
            ("有效停顿不足 1 秒时，按有效带宽内的功率低分位数、50 / 60 Hz 嗡声及其谐波估计底噪。气声和稳态低音可能抬高估计，突发杂音可能漏检。"
             if zh else "With less than 1 s of usable pauses, noise is estimated from lower power percentiles within the effective bandwidth, 50 / 60 Hz hum and its harmonics. Breath and steady bass notes may inflate it. Transients may be missed."),
            ("真峰值按 ITU-R BS.1770-4 附录 2，" if zh else "True peak ITU-R BS.1770-4 Annex 2, ")
            + str(factor) + (" 倍过采样" if zh else "× oversampling"),
            "LUFS  K / 400 ms / 75% / −70 LUFS / −10 LU",
            ("直流偏移取采样均值，RMS 逐声道计算，底噪取有效停顿中最安静的 20%"
             if zh else "DC from the sample mean, RMS per channel, noise from the quietest 20% of usable pauses"),
            ("满幅连续 ≥3 采样，齿音 4–10 kHz，帧长/步长 20/10 ms，停顿 ≥300 ms，尾音 −5 至 −25 dB"
             if zh else "Full scale ≥3 samples, sibilance 4–10 kHz, frame/hop 20/10 ms, pauses ≥300 ms, tails −5 to −25 dB"),
            "  ".join(f"{key}={value}" for key, value in report["config_snapshot"].items()),
        ])
    return "\n".join(lines)
