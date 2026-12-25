from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
import struct
from unittest.mock import patch

import numpy as np

from signals import AudioCase, tone, phrases, with_bursts
from voxfit.audio_io import load
from voxfit.cli import main
from voxfit.i18n import language, pair
from voxfit.report import analyze, render, timestamp, verdict


class Check(AudioCase):
    @patch.dict("voxfit.config.VALIDATION", clipping="conclusion")
    def test_mix_hint_and_advice(self):
        x = tone()
        x[1000:1100] = 1
        for y, hint in [(x, False), (np.c_[x,x], True), (np.c_[x,-x], False),
                        (np.c_[x,np.zeros_like(x)], False)]:
            report = analyze(self.write(y))
            self.assertEqual(report["verdict"]["status"], "retake")
            for lang, phrase, mix in [("zh", "降低导出电平重新导出再测", "原始干声文件"),
                                      ("en", "lower the export level", "original raw take")]:
                text = render(report, lang)
                self.assertEqual(mix in text, hint)
                self.assertIn(phrase, text)
        x[1004:1100] = 0
        self.assertIn("峰值触顶，降低录音或导出电平即可", render(analyze(self.write(x)), "zh"))

    def test_stereo_event_counts_and_duration(self):
        x = tone()
        x[12000:12240] = 1
        x[24000:24240] = .8
        path = self.write(np.c_[x, x])
        output = self.root / "stereo.json"
        text = self.invoke(path, "--json", output, "--lang", "zh", "--detail")
        self.assertEqual(text.count("  L+R  5.00 ms"), 2)
        checks = {c["id"]: c for c in json.loads(output.read_bytes())["checks"]}
        for key in ("clipping", "flat_top"):
            item = checks[key]
            self.assertEqual(item["value"], {"count": 1, "duration_s": .005})
            self.assertEqual([e["channel"] for e in item["events"]], ["L+R"])

    def invoke(self, path, *args, expected=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["check", str(path), *map(str, args)])
        self.assertEqual(code, expected, err.getvalue())
        if expected:
            self.assertTrue(err.getvalue())
            self.assertEqual(out.getvalue(), "")
        return out.getvalue()

    def test_formats(self):
        for name, subtypes in [("a.wav", ("PCM_16", "PCM_24", "PCM_32", "FLOAT")),
                               ("a.flac", ("PCM_16", "PCM_24"))]:
            for subtype in subtypes:
                path = self.write(tone(), name=name, subtype=subtype)
                self.assertEqual(load(path)[1]["subtype"], subtype)

    def test_rejected_subtypes(self):
        for subtype in ("PCM_U8", "DOUBLE", "IMA_ADPCM", "ULAW", "ALAW"):
            with self.subTest(subtype=subtype):
                self.invoke(self.write(tone(), subtype=subtype), expected=2)

    def test_mp3_in_wave(self):
        frames = self.write(tone(), name="a.mp3").read_bytes()
        fmt = struct.pack("<HHIIHHHHIHHH", 0x55, 1, 48000, 16000, 1, 0, 12, 1, 2, 384, 1, 0)
        chunks = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt
        chunks += b"data" + struct.pack("<I", len(frames)) + frames
        path = self.root / "wrapped.wav"
        path.write_bytes(b"RIFF" + struct.pack("<I", len(chunks)) + chunks)
        self.invoke(path, expected=2)

    def test_bad_audio(self):
        for x in (np.zeros(48000), tone()[:47000], tone(amp=.00001),
                  np.zeros((48000, 3)), *[np.r_[v, tone()] for v in [np.nan, np.inf, -np.inf]]):
            self.invoke(self.write(x, subtype="FLOAT"), expected=2)
        self.invoke(self.write(tone(32000), sr=32000), expected=2)

    def test_malformed(self):
        path = self.root / "a.m4a"
        output = self.root / "new.json"
        for contents in (b"", b"\x00\x00\x00\x20ftypM4A " + bytes(60)):
            path.write_bytes(contents)
            self.invoke(path, "--json", output, expected=2)
            self.assertFalse(output.exists())

    def test_truncated_wave(self):
        path = self.write(tone())
        raw = path.read_bytes()
        for data in [raw[:-4], raw[:4]+(len(raw)-12).to_bytes(4, "little")+raw[8:-4]]:
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "文件不完整"):
                load(path)

    def test_odd_chunk_requires_padding(self):
        path = self.write(tone())
        raw = path.read_bytes() + b"JUNK" + struct.pack("<I", 1) + b"x"
        for pad in (b"", b"\x00"):
            data = raw + pad
            path.write_bytes(data[:4] + struct.pack("<I", len(data)-8) + data[8:])
            if pad:
                self.assertEqual(load(path)[1]["format"], "WAV")
            else:
                with self.assertRaisesRegex(ValueError, "文件不完整"):
                    load(path)

    def test_final_pcm24_pad_exception(self):
        path = self.write(tone()[:-1], subtype="PCM_24")
        raw = path.read_bytes()
        self.assertFalse(load(path)[1]["missing_pad"])

        def riff(data):
            return data[:4] + struct.pack("<I", len(data)-8) + data[8:]

        unpadded = riff(raw[:-1])
        path.write_bytes(unpadded)
        self.assertTrue(analyze(path)["input"]["missing_pad"])
        self.assertEqual(path.read_bytes(), unpadded)
        offset = raw.index(b"data")
        payload = raw[offset+8:-3]
        partial = raw[:offset+4] + struct.pack("<I", len(payload)) + payload
        middle = raw[:offset] + b"JUNK" + struct.pack("<I", 1) + b"x" + raw[offset:]
        for bad in (raw[:-1], riff(partial), riff(middle), riff(unpadded + b"JUNK" + bytes(4))):
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "文件不完整"):
                load(path)

    def test_truncated_flac(self):
        path = self.write(tone(), name="test.flac")
        data = path.read_bytes()
        for cut in (100, len(data)//2):
            path.write_bytes(data[:-cut])
            self.invoke(path, expected=2)

    def test_single_side_clipping(self):
        for index, channel in enumerate("LR"):
            stereo = np.c_[tone(), tone()]
            stereo[4800:5040, index] = -1
            report = analyze(self.write(stereo))
            item = next(c for c in report["checks"] if c["id"] == "clipping")
            self.assertEqual(item["channel"], channel)
            self.assertEqual([e["channel"] for e in item["events"]], [channel])
            self.assertEqual(item["status"], "retake")

    def test_suffix(self):
        path = self.write(tone(), name="a.flac").rename(self.root / "a.wav")
        self.assertIn("实际是 FLAC", self.invoke(path, "--lang", "zh"))

    def test_no_extension_or_pause(self):
        path = self.write(tone()).rename(self.root / "voice")
        text = self.invoke(path, "--lang", "zh", "--detail")
        self.assertIn("文件无后缀，实际是 WAV", text)
        self.assertEqual(text.count("没有停顿"), 2)
        self.assertIn("No extension, actual format WAV", self.invoke(path, "--lang", "en"))

    def test_digital_silence_message(self):
        path = self.write(np.r_[tone(), np.zeros(72000), tone()])
        text = self.invoke(path, "--lang", "zh", "--detail")
        self.assertIn("底噪与信噪比无法测量（停顿内只有数字零）", text)

    def test_event_cap_times_and_durations(self):
        self.assertEqual(timestamp(59.9999), "1:00.000")
        self.assertEqual(timestamp(122.345), "2:02.345")
        x = tone()
        for offset, magnitude in [(0, 1), (1000, .8), (2000, 1.2)]:
            for i in range(12):
                start = 4800*(i+1)+offset
                x[start:start+240] = magnitude
        output = self.root/"events.json"
        path = self.write(x, subtype="FLOAT")
        zh = self.invoke(path, "--lang", "zh", "--json", output, "--detail")
        self.assertEqual(zh.count("另有 2 处，详见 JSON"), 2)
        self.assertEqual(zh.count("  M  5.00 ms"), 20)
        self.assertIn("整条录音存在浮点超限", zh)
        self.assertIn("0.100–0.105 s", zh)
        self.assertNotIn("1.200–1.205", zh)
        report = json.loads(output.read_text(encoding="utf8"))
        for item in report["checks"]:
            if item["id"] in ("clipping", "float_over", "flat_top"):
                self.assertEqual(len(item["events"]), 12)
        en = render(report, "en", True)
        self.assertEqual(en.count("2 more events. See JSON"), 2)

    def test_preserve_source_and_existing_output(self):
        path = self.write(tone()).rename(self.root / "original.json")
        raw = path.read_bytes()
        self.invoke(path, "--json", path, expected=2)
        self.assertEqual(path.read_bytes(), raw)
        self.invoke(self.write(np.zeros(50000)), "--json", path, expected=2)
        self.assertEqual(path.read_bytes(), raw)

    def test_locale(self):
        with patch("locale.getlocale") as loc, patch("ctypes.windll", create=True) as win:
            win.kernel32.GetUserDefaultUILanguage.return_value = 0
            for key, expected in [(None, "zh"), ("Chinese (Simplified)_China", "zh"),
                                  ("zh_CN", "zh"), ("en_US", "en")]:
                loc.return_value = (key, None)
                self.assertEqual(language(), expected)
            win.kernel32.GetUserDefaultUILanguage.return_value = 2052
            self.assertEqual(language(), "zh")

    def test_json_language_and_schema(self):
        path = self.write(np.c_[with_bursts(), np.zeros(96000)], subtype="FLOAT")
        output = self.root / "a.json"
        results = []
        for lang in ("zh", "en"):
            text = self.invoke(path, "--json", output, "--lang", lang, "--detail")
            self.assertIn("1770-4", text)
            self.assertIn("参考，未经验证" if lang == "zh" else "Reference, unverified", text)
            report = json.loads(output.read_text(encoding="utf8"), parse_constant=self.fail)
            self.assertEqual(text.strip(), render(report, lang, True))
            results.append(report)
        self.assertEqual(*results)
        self.assertEqual(set(report), set("input lossy checks config_snapshot schema_version tool_version verdict".split()))
        self.assertEqual(report["schema_version"], "0.1")
        self.assertEqual(report["input"]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        for item in report["checks"]:
            keys = set("id validation evidence_level confidence status value unit channel events degraded_by_lossy message advice".split())
            if item["id"] in ("clipping", "flat_top"):
                keys.add("segments")
            self.assertEqual(set(item), keys)
            for key in ("message", "advice"):
                self.assertEqual(set(item[key]), {"zh", "en"})
            for event in item["events"]:
                self.assertTrue({"start_s", "end_s", "channel", "severity"} <= event.keys())
        self.assertIsNone(next(c for c in report["checks"] if c["id"] == "rms")["value"]["R"])

    def test_float_over(self):
        x = tone()
        x[500:510] = np.linspace(1.01, 1.2, 10)
        result = analyze(self.write(x, subtype="FLOAT"))
        checks = {c["id"]: c for c in result["checks"]}
        self.assertTrue(checks["float_over"]["events"])
        self.assertFalse(checks["clipping"]["events"])

    @patch("voxfit.config.ALL_CLEAR_VALIDATED", True)
    def test_verdict(self):
        items = []
        for status in ("ok", "fix", "review", "retake"):
            items.append(dict(status=status, validation="conclusion", advice=pair(status, status)))
            result = verdict(items)
            self.assertEqual(result["status"], status)
            self.assertLessEqual(len(result["tasks"]), 3)
            self.assertEqual(result["tasks"][0]["en"], status)

    @patch.dict("voxfit.config.VALIDATION", clipping="conclusion")
    @patch("voxfit.config.ALL_CLEAR_VALIDATED", True)
    def test_end_to_end_verdict(self):
        x = phrases(.2)
        self.assertEqual(analyze(self.write(x, subtype="FLOAT"))["verdict"]["status"], "ok")
        x[60000:64800] = with_bursts(strength=3)[12000:16800] * .2
        self.assertEqual(analyze(self.write(x, subtype="FLOAT"))["verdict"]["status"], "ok")
        self.assertEqual(analyze(self.write(tone()))["verdict"]["status"], "ok")
        x[45000:45010] = 1
        self.assertEqual(analyze(self.write(x))["verdict"]["status"], "fix")
        x[45000:45100] = 1
        self.assertEqual(analyze(self.write(x))["verdict"]["status"], "retake")

    @patch.dict("voxfit.config.VALIDATION", sample_peak="conclusion", reverb="conclusion")
    @patch("voxfit.config.ALL_CLEAR_VALIDATED", True)
    def test_low_confidence_wet_reverb_is_excluded(self):
        room = dict(noise=-80, snr=50, method="pause", category="wet", slope=-40,
                    reasons=["few_tails"], events=[])
        path = self.write(tone())
        with patch("voxfit.report.room.measure", return_value=room):
            report = analyze(path)
            reverb = next(c for c in report["checks"] if c["id"] == "reverb")
            self.assertEqual((reverb["status"], reverb["confidence"]), ("na", "low"))
            self.assertEqual(reverb["advice"], pair("", ""))
            self.assertEqual(report["verdict"]["status"], "ok")
            self.assertFalse(report["verdict"]["tasks"])
            self.assertIn("— 无法判断 · 混响", render(report, "zh"))
            self.assertIn("fewer than three usable tails", render(report, "en"))
            room["reasons"] = []
            self.assertEqual(analyze(path)["verdict"]["status"], "retake")

    def test_unmeasurable_and_no_eligible_checks(self):
        report = analyze(self.write(np.c_[tone(), np.zeros(96000)]))
        items = {c["id"]: c for c in report["checks"]}
        for key in ("noise", "rms", "reverb", "sibilance"):
            self.assertEqual(items[key]["status"], "na")
            self.assertEqual(items[key]["advice"], pair("", ""))
        self.assertEqual(verdict([items["noise"]])["status"], "na")
        self.assertFalse(report["verdict"]["tasks"])
