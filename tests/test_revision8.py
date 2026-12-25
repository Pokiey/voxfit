import unittest
from unittest.mock import patch

from signals import AudioCase, tone
from voxfit import audio_io
from voxfit.config import thresholds
from voxfit.report import analyze, analyze_samples, denoise_level, render
from voxfit.visual import render_html


class AdviceBoundaries(unittest.TestCase):
    def test_noise_boundaries_before_rounding(self):
        cfg = thresholds()
        for boundary, expected in [
            (-80, ("none", "light", "light")),
            (-70, ("light", "medium", "medium")),
            (-60, ("medium", "medium", "strong")),
        ]:
            with self.subTest(boundary=boundary):
                self.assertEqual(tuple(denoise_level(boundary+d, 65, cfg)
                                       for d in (-.001, 0, .001)), expected)

    def test_snr_boundaries_before_rounding(self):
        cfg = thresholds()
        for boundary, expected in [
            (60, ("light", "none", "none")),
            (45, ("medium", "light", "light")),
            (35, ("strong", "medium", "medium")),
        ]:
            with self.subTest(boundary=boundary):
                self.assertEqual(tuple(denoise_level(-85, boundary+d, cfg)
                                       for d in (-.001, 0, .001)), expected)

    def test_worse_reading_wins(self):
        cfg = thresholds()
        tiers = ("none", "light", "medium", "strong")
        for i, noise in enumerate((-85, -74, -65, -55)):
            for j, snr in enumerate((65, 50, 40, 30)):
                with self.subTest(noise=noise, snr=snr):
                    self.assertEqual(denoise_level(noise, snr, cfg), tiers[max(i, j)])


class AdviceReports(AudioCase):
    def setUp(self):
        super().setUp()
        self.x = tone()
        self.path = self.write(self.x, subtype="FLOAT")

    def report(self, noise, snr, method="pause", lossy=False):
        room = dict(noise=noise, snr=snr, method=method, category=None,
                    slope=None, reasons=["few_tails"], events=[])
        samples, info, encoding = audio_io.load(self.path)
        encoding["is_lossy"] = lossy
        with patch("voxfit.report.room.measure", return_value=room):
            report = analyze_samples(samples, info, encoding)
        return report, {c["id"]: c for c in report["checks"]}

    def test_measured_advice_and_original_verdict(self):
        for n, s, level, status, zh, en in [
            (-81, 60, "none", "ok", "不需要降噪", "No noise reduction needed"),
            (-74, 55, "light", "ok", "小档降噪", "light setting"),
            (-71, 50, "light", "fix", "小档降噪", "light setting"),
            (-81, 35, "medium", "ok", "中档降噪", "moderate noise reduction"),
            (-60, 40, "medium", "fix", "中档降噪", "moderate noise reduction"),
            (-55, 40, "strong", "fix", "大档降噪", "strong noise reduction"),
            (-74, 34, "strong", "fix", "大档降噪", "strong noise reduction"),
        ]:
            with self.subTest(noise=n, snr=s):
                report, checks = self.report(n, s)
                noise = checks["noise"]
                self.assertEqual(noise["value"]["denoise_level"], level)
                self.assertEqual((noise["validation"], noise["status"]), ("measured", status))
                self.assertEqual("background" in checks, s < 35)
                self.assertEqual(report["verdict"]["status"], "fix" if status == "fix" else "na")
                self.assertEqual(len(report["verdict"]["tasks"]), int(status == "fix"))
                for lang, phrase in [("zh", zh), ("en", en)]:
                    for text in (render(report, lang), render_html(report, self.x[:, None], lang)):
                        self.assertEqual(text.count(phrase), 1)
                        self.assertIn(f"{n:.1f} dBFS", text)
                        self.assertIn(f"{s:.1f} dB", text)

    def test_spectral_advice_stays_a_hint(self):
        report, checks = self.report(-74, 30, "spectral")
        item = checks["noise"]
        self.assertEqual(item["value"]["denoise_level"], "strong")
        self.assertEqual(item["validation"], "hint")
        self.assertIn("估计值", item["message"]["zh"])
        self.assertIn("大档降噪", item["message"]["zh"])
        self.assertNotIn("background", checks)
        self.assertFalse(report["verdict"]["tasks"])
        self.assertEqual(report["verdict"]["status"], "na")

    def test_unavailable_or_low_confidence_has_no_tier(self):
        clean = analyze(self.path)
        for item in [next(c for c in clean["checks"] if c["id"] == "noise"),
                     self.report(-55, 33, lossy=True)[1]["noise"]]:
            self.assertEqual(item["status"], "na")
            self.assertIsNone(item["value"]["denoise_level"])
            self.assertIn("无法判断", item["message"]["zh"])
            self.assertNotIn("降噪", item["message"]["zh"])
            self.assertFalse(item["advice"]["en"])
