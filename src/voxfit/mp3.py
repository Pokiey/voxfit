"""MPEG-1/2 Layer III frame boundaries. Decoding and gapless trim belong to libsndfile."""
import re

import numpy as np

from .metrics.sibilance import spectra

RATES = {22050, 24000, 32000, 44100, 48000}
BITRATES = {
    3: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
INCOMPLETE = "文件不完整或 MP3 帧结构错误 / Incomplete file or malformed MP3 frames"


def tag_length(data):
    if not data.startswith(b"ID3"):
        return 0
    if len(data) < 10 or max(data[6:10]) >= 128:
        raise ValueError(INCOMPLETE)
    length = 0
    for byte in data[6:10]:
        length = (length << 7) | byte
    footer = 10 if data[3] == 4 and data[5] & 16 else 0
    return length + 10 + footer


def scan(data):
    pos = offset = tag_length(data)
    end = len(data) - (128 if data[-128:-125] == b"TAG" else 0)
    frames = 0
    header = None
    declared = None
    lame = False
    sr = None
    while pos < end:
        if end-pos < 4:
            raise ValueError(INCOMPLETE)
        sync, flags, codes, mode = data[pos:pos+4]
        version = (flags >> 3) & 3
        index, freq = codes >> 4, (codes >> 2) & 3
        if (sync != 255 or flags & 0xe6 != 0xe2 or version not in BITRATES
                or index in (0, 15) or freq == 3):
            raise ValueError(INCOMPLETE)
        mpeg1 = version == 3
        rate = (44100, 48000, 32000)[freq] // (1 if mpeg1 else 2)
        if sr is not None and sr != rate:
            raise ValueError(INCOMPLETE)
        sr = rate
        kbps = BITRATES[version][index]
        size = (144000 if mpeg1 else 72000)*kbps//sr + ((codes >> 1) & 1)
        if pos+size > end:
            raise ValueError(INCOMPLETE)
        if pos == offset:
            mono = mode >> 6 == 3
            side = (17 if mono else 32) if mpeg1 else (9 if mono else 17)
            frame = data[pos:pos+size]
            pointer = 4 + side
            if not flags & 1 and frame[pointer:pointer+4] not in (b"Xing", b"Info"):
                pointer += 2
            if frame[pointer:pointer+4] in (b"Xing", b"Info"):
                if pointer + 12 > len(frame):
                    raise ValueError(INCOMPLETE)
                header = frame[pointer:pointer+4].decode("ascii")
                fields = int.from_bytes(frame[pointer+4:pointer+8], "big")
                if not fields & 1:
                    raise ValueError("Xing/Info 缺少帧数 / Missing Xing/Info frame count")
                declared = int.from_bytes(frame[pointer+8:pointer+12], "big")
                pointer += 8 + sum(n for bit, n in [(1, 4), (2, 4), (4, 100), (8, 4)] if fields & bit)
                if pointer > len(frame):
                    raise ValueError(INCOMPLETE)
            lame = frame[pointer:pointer+4] == b"LAME"
        frames += 1
        pos += size
    audio_frames = frames - int(bool(header))
    if audio_frames <= 0 or (declared is not None and declared != audio_frames):
        raise ValueError(INCOMPLETE)
    return dict(is_lossy=True, has_xing=bool(header), header=header, has_lame=lame,
                timing_warning=not header, id3v2_bytes=offset, audio_frames=audio_frames,
                declared_frames=declared)


def bitrate(meta, extra, size, duration):
    match = re.search(r"bitrate mode\s*:\s*(\w+)", extra)
    mode = {"constant": "CBR", "average": "ABR", "variable": "VBR"}.get(
        match[1] if match else None, "unknown")
    value = re.search(r"(?:bitrate|ABR target)\s*:\s*(\d+)", extra)
    if value and mode != "VBR":
        rate, source = int(value[1]), "extra_info"
    else:
        rate = (size-meta["id3v2_bytes"])*8/duration/1000
        source = "estimated"
    meta.update(bitrate_mode=mode, bitrate_kbps=rate, bitrate_source=source)


def cutoff(samples, sr):
    # Require multiple energetic broadband frames and a sustained steep drop.
    freq = np.fft.rfftfreq(round(.02*sr), 1/sr)
    total = np.zeros_like(freq)
    count = 0
    for power, energy in spectra(samples, sr):
        energy_sum = energy.sum(axis=1)
        wide = (power > .0001) & (energy.max(axis=1) < .1*energy_sum)
        wide &= energy[:, freq >= 4000].sum(axis=1) > .1*energy_sum
        total += energy[wide].sum(axis=0)
        count += int(wide.sum())
    if count < 5:
        return None
    reference = total[(freq >= 4000) & (freq <= 8000)].mean()
    for i in np.flatnonzero((freq >= 8000) & (freq < sr/2-1000)):
        if (total[i-10:i].mean() > reference*.02 and
                total[i:].max() < reference*.001):
            return int(round(freq[i]))
    return None
