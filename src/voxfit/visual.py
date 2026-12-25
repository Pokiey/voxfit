"""Self-contained, interactive listening report."""
import base64
import hashlib
from html import escape
from io import BytesIO
import json
from pathlib import Path
import tomllib

import numpy as np
import soundfile as sf

from .metrics import plosives
from .report import EVENT_LIMIT, listening_tip, next_steps, plosive_label


COLORS = dict(clipping="#ff7266", float_over="#ffa364", flat_top="#f6ca57",
              plosive="#38d6bd", sibilance="#95acff", reverb="#d39af6")
LABELS = dict(clipping=("满幅削波", "Full-scale clipping"), float_over=("浮点超限", "Float above 0 dBFS"),
              flat_top=("平顶 · 疑似削波，请试听", "Flat tops · Possible clipping, please listen"),
              plosive=("可能喷麦", "Possible plosives"), sibilance=("齿音可能偏重", "Possible sibilance"),
              reverb=("尾音衰减", "Tail decay"))
LEVELS = dict(measured=("测量", "Measurement"), conclusion=("结论", "Verdict"),
              hint=("提示", "Listening hint"), reference=("参考，未经验证", "Unverified reference"))


def highlights(check):
    """Sort by segment grade, severity, then time."""
    if check.get("id") == "plosive":
        return plosives.ranked(check["events"])

    def ranked():
        segments = iter(check.get("segments", []))
        group = next(segments, None)
        for event in check["events"]:
            while group and event["start_s"] >= group["end_s"]:
                group = next(segments, None)
            status = (group or event).get("status", check["status"])
            rank = {"retake": 3, "review": 2, "fix": 1}.get(status, 0)
            # A less negative decay slope means a longer tail.
            yield (rank, event["severity"], -event["start_s"]), event

    return [event for _, event in sorted(ranked(), key=lambda pair: pair[0], reverse=True)]


def asset(name):
    return Path(__file__).with_name(name).read_text(encoding="utf-8")


def audio_source(samples, sr, source):
    limit = tomllib.loads(asset("visual.toml"))["embed_limit_seconds"]
    if type(limit) is not int or limit <= 0:
        raise ValueError("无效的音频嵌入上限 / Invalid embedding limit")
    if len(samples) > sr * limit:
        uri = Path(source).resolve().as_uri() if source else ""
        if not uri.startswith("file:///") or uri.startswith("file:////"):
            raise ValueError("超长录音需要本地文件 / Long recordings require a local file")
        return uri, False
    buffer = BytesIO()
    sf.write(buffer, samples, sr, subtype="PCM_16", format="FLAC")
    return "data:audio/flac;base64," + base64.b64encode(buffer.getbuffer()).decode("ascii"), True


def envelope(samples):
    starts = np.linspace(0, len(samples), min(3200, len(samples)), endpoint=False, dtype=int)
    bounds = np.column_stack((np.minimum.reduceat(samples, starts), np.maximum.reduceat(samples, starts)))
    return np.rint(bounds * (32767 / max(1e-12, float(np.max(abs(bounds)))))).astype(int).tolist()


def digest(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode("ascii")


def render_html(report, samples, lang, source=None):
    if lang not in ("zh", "en"):
        raise ValueError("报告语言必须是 zh 或 en / Expected report language zh or en")
    en = int(lang == "en")

    def tr(zh, english):
        return english if en else zh

    info = report["input"]
    sr, channel = info["sample_rate"], info["analysis_channel"]
    mono = samples.mean(axis=1) if channel == "mix" else samples[:, 1 if channel == "R" else 0]
    src, embedded = audio_source(mono, sr, source)
    script, style = asset("player.js"), asset("player.css")
    media = "data:" if embedded else "file:"
    policy = (f"default-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'; "
              f"media-src {media}; script-src 'sha256-{digest(script)}'; style-src 'sha256-{digest(style)}'")
    checks = [c for c in report["checks"] if c["events"]]
    count = sum(len(c["events"]) for c in checks)
    title = tr("录音体检", "Recording check")
    decision = report["verdict"]
    parts = [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{escape(policy)}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>VoxFit · {title}</title><style>{style}</style></head><body>',
        f'<main data-events="{count}" data-duration="{len(mono)/sr}" data-wave="{json.dumps(envelope(mono))}">',
        f'<header><b>VoxFit</b> / {title} · {sr} Hz · {info["channels"]} ch</header>']
    if report["lossy"]["is_lossy"]:
        parts.append(f'<p>{escape(report["lossy"]["warning"][lang])}</p>')
    if info.get("possible_mix"):
        parts.append("<p>" + tr("可能是导出的混音，请用原始录音核对。", "Possible mix. Check the original take.") + "</p>")
    parts.append(f'<h1>{escape(decision["message"][lang])}</h1>')
    parts.extend(f'<p>{escape(line)}</p>' for line in next_steps(report, lang))
    noise = next(c for c in report["checks"] if c["id"] == "noise")
    parts.extend(f'<p>{escape(t[lang])}</p>' for t in decision["tasks"] if t != noise["advice"])
    parts.append(f'<p>{escape(noise["message"][lang])} {escape(noise["advice"][lang])}</p>')
    notice = (tr("播放的是分析声道的无损副本", "Playing a lossless copy of the analysis channel")
              + f' · {escape(channel)} · FLAC 16 bit' if embedded else
              tr("播放原文件，原文件移动后无法播放。", "Playing the original file. Moving it breaks playback."))
    parts.extend([
        f'<p class="note">{notice}</p>',
        f'<audio preload="metadata" src="{escape(src)}"></audio>',
        '<div class="transport">',
        f'<button id="play">{tr("播放", "Play")}</button>',
        f'<label><input type="checkbox" id="loop"> {tr("循环播放", "Loop")}</label>',
        '<output></output><span role="alert"></span></div>',
        '<p class="note">' + tr("空格播放或暂停。点击标记或列表试听前后各半秒，拖动波形自选区间。",
                              "Space to play or pause. Click a marker or row for ±0.5 s of context, or drag to select.")
        + '</p>' if checks else '<p>' + tr("没有带时间点的事件。", "No timed events.") + '</p>'])
    for c in checks:
        key = c["id"]
        name = LABELS[key][en]
        if key == "clipping" and report["lossy"]["is_lossy"]:
            name = tr("疑似削波", "Possible clipping")
        events = []
        for e in highlights(c):
            row = [e["start_s"], e["end_s"], e["channel"]]
            if key == "plosive":
                row.append(plosive_label(e, lang) if e["hp100_group"] == "possibly_audible" else None)
            events.append(row)
        data = escape(json.dumps(events, separators=(",", ":")))
        parts.extend([
            f'<section id="{key}" data-count="{len(events)}" data-color="{COLORS[key]}" data-list="{data}">',
            f'<h2>{name} · {len(events)} <small>{LEVELS[c["validation"]][en]}</small></h2>',
            f'<div class="plot"><canvas aria-label="{name}"></canvas><i hidden></i><em></em><b hidden></b></div>',
            '<div class="axis"></div>'])
        if key == "plosive":
            parts.append('<div class="legend"><span class="priority">' +
                         tr("可能仍听得到", "May still be audible") + '</span><span class="subtle">' +
                         tr("高通后可能不明显", "May be subtle after high-pass filtering") + '</span></div>')
        if tip := listening_tip(c, lang):
            parts.append(f'<p>{escape(tip)}</p>')
        parts.append(f'<div class="rows" data-limit="{EVENT_LIMIT}"></div></section>')
    parts.append(f'</main><script>{script}</script></body></html>')
    return "\n".join(parts)
