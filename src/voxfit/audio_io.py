import hashlib
from io import BytesIO
from pathlib import Path
import struct

import numpy as np
import soundfile as sf

from . import mp3

RATES = {44100, 48000, 88200, 96000}
FORMATS = {"WAV": {"PCM_16", "PCM_24", "PCM_32", "FLOAT"},
           "FLAC": {"PCM_16", "PCM_24"}, "MP3": {"MPEG_LAYER_III"}}
INCOMPLETE = "文件不完整或结构错误 / Incomplete or malformed file"
UNSUPPORTED = "不支持的音频格式、编码、采样率或声道数 / Unsupported format, encoding, rate or channels"


def check_wav(data):
    if data[8:12] != b"WAVE" or int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValueError(INCOMPLETE)
    pos, alignment, size = 12, None, None
    missing_pad = False
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError(INCOMPLETE)
        tag, length = struct.unpack_from("<4sI", data, pos)
        pos += 8
        # Some recorders end exactly after an odd, whole-frame data payload.
        missing_pad = tag == b"data" and length % 2 == 1 and pos + length == len(data)
        if not missing_pad and pos + length + (length % 2) > len(data):
            raise ValueError(INCOMPLETE)
        if tag == b"fmt ":
            if length < 16:
                raise ValueError(INCOMPLETE)
            alignment = struct.unpack_from("<H", data, pos + 12)[0]
        if tag == b"data":
            if size is not None:
                raise ValueError(UNSUPPORTED)
            size = length
        pos += length + (length % 2)
    if not alignment or size is None or size % alignment:
        raise ValueError(INCOMPLETE)
    return size // alignment, missing_pad


def load(path: Path):
    data = path.read_bytes()
    if not data:
        raise ValueError("空文件 / Empty file")
    declared, missing_pad = check_wav(data) if data.startswith(b"RIFF") else (None, False)
    lossy = {"is_lossy": False}
    if data.startswith((b"ID3", b"\xff\xfb", b"\xff\xfa", b"\xff\xf3", b"\xff\xf2")):
        lossy = mp3.scan(data)
    try:
        with sf.SoundFile(BytesIO(data)) as file:
            fmt, subtype = file.format, file.subtype
            sr, count = file.samplerate, file.channels
            rates = mp3.RATES if fmt == "MP3" else RATES
            if (subtype not in FORMATS.get(fmt, ()) or sr not in rates
                    or (fmt == "WAV" and declared is None)
                    or count not in (1, 2)):
                raise ValueError(UNSUPPORTED)
            if declared is not None and file.frames != declared:
                raise ValueError(INCOMPLETE)
            expected = file.frames
            if fmt == "MP3":
                if not lossy["is_lossy"]:
                    lossy = mp3.scan(data)
                lossy["info_frames"] = file.frames
                if not lossy["has_xing"]:
                    expected = lossy["audio_frames"] * (1152 if sr >= 32000 else 576)
                extra = file.extra_info
            elif lossy["is_lossy"]:
                raise ValueError(UNSUPPORTED)
            # Read through EOF even if libsndfile estimated a shorter tagless stream.
            blocks = []
            while len(block := file.read(65536, always_2d=True)):
                blocks.append(block)
            if not blocks:
                raise ValueError("没有音频采样 / No audio samples")
            x = np.concatenate(blocks)
            if len(x) != expected:
                raise ValueError(INCOMPLETE)
    except sf.SoundFileError as exc:
        raise ValueError(UNSUPPORTED + " / " + INCOMPLETE) from exc
    if len(x) < sr:
        raise ValueError("录音不足 1 秒 / Recording shorter than one second")
    if not np.isfinite(x).all():
        raise ValueError("采样含 NaN 或 Inf / Non-finite audio samples")
    if not x.any():
        raise ValueError("录音全静音 / Silent recording")
    info = dict(format=fmt, subtype=subtype, sample_rate=sr, channels=count, missing_pad=missing_pad,
                duration_s=len(x) / sr, sha256=hashlib.sha256(data).hexdigest(),
                suffix=path.suffix.lower(), suffix_mismatch=path.suffix.lower() != "." + fmt.lower())
    if lossy["is_lossy"]:
        lossy.update(decoded_frames=len(x), info_delta_samples=lossy["info_frames"]-len(x))
        mp3.bitrate(lossy, extra, len(data), info["duration_s"])
    return x, info, lossy


def analysis_channel(x, info=None):
    if x.shape[1] == 1:
        return x[:, 0], "M"
    power = np.mean(x * x, axis=0)
    corr = None if np.std(x, axis=0).min() == 0 else float(np.corrcoef(x.T)[0, 1])
    if info is not None:
        info["possible_mix"] = corr is not None and corr > .999
    if power.min() * 10**0.6 < power.max() or corr is None or corr < .5:
        index = int(power.argmax())
        return x[:, index], "LR"[index]
    return x.mean(axis=1), "mix"
