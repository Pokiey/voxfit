from unittest.mock import patch

import numpy as np

from signals import AudioCase, RATES, pink, tone, vocal
from voxfit.config import thresholds
from voxfit.metrics import room
from voxfit.report import analyze, render


def at_rms(signal, dbfs):
    return signal * 10**(dbfs/20) / np.sqrt(np.mean(signal**2))


def shaped_noise(sr, shape):
    white = np.random.default_rng(2026).standard_normal(6 * sr)
    hz = np.fft.rfftfreq(len(white), 1/sr)
    return np.fft.irfft(np.fft.rfft(white) * shape(hz))


def continuous_errors():
    for sr in RATES:
        for source in (tone, vocal):
            x = source(sr)
            for kind, w in [("white", np.random.default_rng(42).normal(size=len(x))),
                            ("pink", pink(len(x), sr)), ("hum50", tone(sr, 50)),
                            ("hum60", tone(sr, 60))]:
                for level in (-80, -55, -30):
                    added = w * 10**(level/20) / np.sqrt(np.mean(w**2))
                    result = room.measure(x + added, sr, "M", thresholds())
                    assert result["method"] == "spectral" and "no_pause" in result["reasons"]
                    yield kind, sr, source.__name__, level, result["noise"] - level


class RevisionSeven(AudioCase):
    def test_no_pause_accuracy(self):
        for case in continuous_errors():
            self.assertLessEqual(abs(case[-1]), 3, case)

    def test_clean_controls(self):
        for sr in RATES:
            for x in (tone(sr), vocal(sr), tone(sr, 81.3), tone(sr, 131.7)):
                report = analyze(self.write(x, sr, subtype="PCM_24"))
                self.assertEqual(report["verdict"]["status"], "na")
                self.assertFalse(report["verdict"]["tasks"])
                for c in report["checks"]:
                    self.assertIn(c["status"], ("ok", "na"), c)
                    self.assertFalse(c["events"])

    def test_spectral_is_only_a_hint(self):
        x = vocal() + .02*pink(96000)
        report = analyze(self.write(x))
        checks = {c["id"]: c for c in report["checks"]}
        noise = checks["noise"]
        self.assertEqual(noise["value"]["method"], "spectral")
        self.assertEqual((noise["validation"], noise["evidence_level"]), ("hint", "estimate"))
        self.assertEqual(checks["reverb"]["confidence"], "low")
        self.assertNotIn("background", checks)
        self.assertFalse(report["verdict"]["tasks"])
        self.assertIn("底噪（频谱估计值）", render(report, "zh"))
        self.assertIn("去底噪插件", render(report, "zh"))
        self.assertIn("Spectral noise estimate", render(report, "en"))
        self.assertNotIn("补录", render(report, "zh"))
        paused = np.r_[vocal(), .0001*pink(96000), vocal()]
        self.assertEqual(room.measure(paused, 48000, "M", thresholds())["method"], "pause")

    def test_spectral_fallback_for_unusable_pauses(self):
        voice = vocal() + .001*pink(96000)
        for gap, reason in ((np.zeros(96000), "zero_pause"), (.0001*pink(24000), "short_pause")):
            result = room.measure(np.r_[voice, gap, voice], 48000, "M", thresholds())
            self.assertIn(reason, result["reasons"])
            self.assertEqual(result["method"], "spectral")

    def test_mains_drift_and_harmonics(self):
        sr = 48000
        voice = tone(sr, 220, .3, 6)
        for hz in (49.5, 50.05, 50.1, 50.2, 50.5, 59.8, 60.2, 60.5,
                   100, 120, 150, 180, 200, 240, 198, 242):
            with self.subTest(hz=hz):
                x = voice + at_rms(tone(sr, hz, seconds=6), -55)
                self.assertAlmostEqual(room.spectral_floor(x, sr), -55, delta=1)
        long = tone(sr, 220, .3, 60) + at_rms(tone(sr, 50.02, seconds=60), -55)
        self.assertAlmostEqual(room.spectral_floor(long, sr), -55, delta=1)
        t = np.arange(len(voice))/sr
        drifting = np.sin(2*np.pi*(60*t + .4/6*t**2 - .4*t))
        self.assertAlmostEqual(room.spectral_floor(voice + at_rms(drifting, -55), sr), -55, delta=1)
        # Independent 50/60 Hz supplies and a detuned harmonic stack.
        for frequencies in ((50, 60), (50.4, 100.8, 151.2, 201.6)):
            hum = sum(tone(sr, hz, seconds=6) for hz in frequencies)
            self.assertAlmostEqual(room.spectral_floor(voice + at_rms(hum, -55), sr), -55, delta=1)
        for hz in (49, 51, 59, 61):
            self.assertIsNone(room.spectral_floor(voice + tone(sr, hz, seconds=6), sr))

    def test_band_limited_noise(self):
        for sr in RATES:
            voice = vocal(sr, 6)
            for exponent in (0, .5):
                with self.subTest(sr=sr, exponent=exponent):
                    lower = 20 if exponent else 0
                    w = shaped_noise(sr, lambda f: ((f >= lower) & (f < 16000))
                                     / np.maximum(f, 1)**exponent)
                    result = room.measure(voice + at_rms(w, -50), sr, "M", thresholds())
                    self.assertEqual(result["method"], "spectral")
                    self.assertAlmostEqual(result["noise"], -50, delta=3)

    def test_breathy_vocals_never_trigger_background(self):
        for sr in (44100, 48000):
            voice = tone(sr, 220, .22, 6)
            for shape in (lambda f: (f >= 1500) / np.sqrt(1 + (f/12000)**4),
                          lambda f: 1/np.sqrt(np.maximum(20, f))):
                x = voice + at_rms(shaped_noise(sr, shape), -45)
                report = analyze(self.write(x, sr, subtype="FLOAT"))
                checks = {c["id"]: c for c in report["checks"]}
                self.assertEqual(checks["noise"]["value"]["method"], "spectral")
                self.assertLess(checks["noise"]["value"]["snr_db"], 35)
                self.assertIn("去底噪插件", render(report, "zh"))
                self.assertNotIn("background", checks)
                self.assertNotIn("Noticeable background", render(report, "en", True))
                self.assertFalse(report["verdict"]["tasks"])

    def test_known_spectral_limits(self):
        # Brown noise is steeper than either model and is underestimated.
        sr = 48000
        brown = shaped_noise(sr, lambda f: 1/np.maximum(f, 20))
        estimate = room.spectral_floor(vocal(sr, 6) + at_rms(brown, -50), sr)
        self.assertIsNotNone(estimate)
        self.assertLess(estimate, -60)
        # A sustained bass note at mains frequency is indistinguishable from hum.
        for hz in (50, 60):
            bass = sum(tone(sr, i*hz, .18/i, 6) for i in range(1, 9))
            report = analyze(self.write(bass, sr))
            noise = next(c for c in report["checks"] if c["id"] == "noise")
            self.assertEqual((noise["validation"], noise["status"]), ("hint", "fix"))
            self.assertGreater(noise["value"]["noise_dbfs"], -25)
            self.assertFalse(report["verdict"]["tasks"])

    def test_vibrato_crossing_hum_frequencies(self):
        sr = 48000
        t = np.arange(6*sr)/sr
        for hz in (80, 100, 120, 150, 180, 200, 240, 260):
            phase = hz*(2*np.pi*t + .015/5*np.sin(2*np.pi*5*t))
            x = sum(.15/i*np.sin(i*phase) for i in range(1, 9))
            floor = room.spectral_floor(x, sr)
            self.assertTrue(floor is None or floor <= -72, (hz, floor))

    def test_flat_alone(self):
        for length in (24, 288):
            x = tone()
            x[24000:24000+length] = .7
            report = analyze(self.write(x))
            flat = next(c for c in report["checks"] if c["id"] == "flat_top")
            self.assertEqual(flat["validation"], "hint")
            self.assertEqual(len(flat["segments"]), 1)
            self.assertIn("疑似削波，请试听", render(report, "zh"))
            self.assertIn("Possible clipping, please listen", render(report, "en"))
            self.assertEqual(report["verdict"]["status"], "na")
            self.assertFalse(report["verdict"]["tasks"])

    def test_lossy_never_clears_clipping(self):
        path = self.write(tone(), name="compressed.mp3", bitrate_mode="CONSTANT",
                          compression_level=.65).rename(self.root/"disguised.wav")
        report = analyze(path)
        for lang, advice in (("zh", "原始 WAV"), ("en", "original WAV")):
            text = render(report, lang)
            self.assertIn("MP3 128 kbps", text.splitlines()[0])
            self.assertIn(advice, text.splitlines()[0])
            self.assertNotIn("✓ 未检出", text)
        for item in report["checks"]:
            if item["id"] in ("flat_top", "clipping", "sample_peak", "true_peak"):
                self.assertTrue(item["degraded_by_lossy"])
                self.assertEqual(item["validation"], "hint")
                if item["id"] in ("flat_top", "clipping"):
                    self.assertEqual(item["status"], "na")
        self.assertEqual(report["verdict"]["status"], "na")

    def test_lossy_flat_top_in_both_reports(self):
        for mode, name in (("CONSTANT", "no_extension"), ("VARIABLE", "voice.mp3")):
            path = self.write(tone(freq=440, amp=.5), name="encoded.mp3",
                              bitrate_mode=mode, compression_level=.65).rename(self.root/name)
            report = analyze(path)
            self.assertEqual(report["input"]["suffix_mismatch"], mode == "CONSTANT")
            for lang, title in (("zh", "仅供参考"), ("en", "For information only")):
                for detail in (False, True):
                    text = render(report, lang, detail)
                    self.assertTrue(text.startswith(report["lossy"]["warning"][lang]))
                    section = text.split(f"\n{title}\n", 1)[1].split("\n\n", 1)[0]
                    for key in ("clipping", "flat_top"):
                        check = next(c for c in report["checks"] if c["id"] == key)
                        self.assertEqual(check["status"], "na")
                        self.assertIn(check["message"][lang], section)
                        self.assertEqual(text.count(check["message"][lang]), 1)

    def test_low_sample_peak_high_true_peak(self):
        # The signs of an Annex 2 phase align to produce a true peak
        # above 0 dBTP despite every sample being at most half scale.
        for freq, mic in ((1000, False), (160, True)):
            x = tone(freq=freq)
            x[24000:24012] = .5*np.array([-1, 1, -1, 1, -1, 1, 1, -1, 1, -1, 1, -1])
            report = analyze(self.write(x, subtype="FLOAT"))
            items = {c["id"]: c for c in report["checks"]}
            self.assertLessEqual(items["sample_peak"]["value"], -6)
            self.assertGreater(items["true_peak"]["value"], 0)
            self.assertEqual(len(report["verdict"]["tasks"]), 1)
            advice = report["verdict"]["tasks"][0]
            self.assertIn("真峰值偏高", advice["zh"])
            self.assertNotIn("-6 dBFS", advice["en"])
            self.assertEqual("下次录音" in advice["zh"], mic)
            self.assertEqual("Next time" in advice["en"], mic)

    def test_light_touch_single_action_and_float_over(self):
        for floating in (False, True):
            x = tone()
            x[24000:24005] = 1
            if floating:
                x[48000:48005] = 1.2
            report = analyze(self.write(x, subtype="FLOAT" if floating else "PCM_24"))
            items = {c["id"]: c for c in report["checks"]}
            if floating:
                self.assertEqual(items["float_over"]["value"]["count"], 1)
            self.assertEqual(items["clipping"]["status"], "fix")
            self.assertEqual(items["sample_peak"]["status"], "fix")
            self.assertEqual(report["verdict"]["tasks"], [items["clipping"]["advice"]])
            for lang, phrase in (("zh", "峰值触顶"), ("en", "Peaks reached full scale")):
                text = render(report, lang)
                self.assertEqual(text.count(phrase), 1)
                self.assertNotIn("-6 dBFS", text)
                self.assertNotIn("整体调小，下次把输入调小", text)
        x[24000:24240] = 1
        report = analyze(self.write(x, subtype="FLOAT"))
        self.assertEqual(report["verdict"]["status"], "retake")
        self.assertIn("补录", report["verdict"]["tasks"][0]["zh"])

    def test_dc_is_reference_only(self):
        report = analyze(self.write(tone() + .02, subtype="FLOAT"))
        dc = next(c for c in report["checks"] if c["id"] == "dc")
        self.assertEqual((dc["validation"], dc["status"]), ("reference", "fix"))
        self.assertEqual(report["verdict"]["status"], "na")
        self.assertFalse(report["verdict"]["tasks"])

    def test_gain_from_sample_peak(self):
        for freq, pop in [(1000, False), (200, False), (1000, True)]:
            events = [dict(start_s=.5, end_s=.55, status="fix", channel="M", severity=12)] if pop else []
            with patch("voxfit.report.plosives.detect", return_value=events):
                report = analyze(self.write(tone(freq=freq, amp=10**(-.8/20)), subtype="FLOAT"))
            text = render(report, "zh")
            self.assertEqual(text.count("整体调小约 5.2 dB，让峰值落在 -6 dBFS 左右"), 1)
            self.assertIn("5.2 dB", render(report, "en"))
            self.assertEqual("下次录音把输入调小，或离话筒远一点" in text, pop or freq == 200)
            self.assertNotIn("压缩", text)
        x = tone()
        x[24000:24240] = 1
        self.assertNotIn("-6 dBFS", render(analyze(self.write(x)), "zh"))
