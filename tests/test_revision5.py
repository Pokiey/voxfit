from unittest.mock import patch

from signals import AudioCase, tone
from voxfit.report import analyze, render


class ValidationLevels(AudioCase):
    @patch.dict("voxfit.config.VALIDATION", clipping="reference", sample_peak="reference", true_peak="reference")
    def test_reference_does_not_set_verdict(self):
        x = tone()
        x[12000:12100] = 1
        report = analyze(self.write(x))
        clip = next(c for c in report["checks"] if c["id"] == "clipping")
        self.assertEqual((clip["validation"], clip["status"]), ("reference", "retake"))
        self.assertEqual(report["verdict"]["status"], "na")
        self.assertFalse(report["verdict"]["tasks"])
        for lang, neutral, heading, item, promise in [
            ("zh", "未发现已验证的问题", "参考，未经验证", "满幅削波", "可直接用"),
            ("en", "No validated issues detected", "Reference, unverified", "Full-scale clipping", "Ready to mix"),
        ]:
            default = render(report, lang)
            detail = render(report, lang, True)
            self.assertIn(neutral, default)
            self.assertNotIn(item, default)
            self.assertNotIn(promise, detail)
            self.assertLess(detail.index(heading), detail.index(item))

    @patch.dict("voxfit.config.VALIDATION", sample_peak="reference", true_peak="reference")
    def test_change_level_without_changing_events(self):
        x = tone()
        x[12000:12100] = 1
        path = self.write(x)
        events = []
        for level in ("reference", "hint", "conclusion"):
            with patch.dict("voxfit.config.VALIDATION", clipping=level, plosive="reference"):
                report = analyze(path)
            clip = next(c for c in report["checks"] if c["id"] == "clipping")
            events.append(clip["events"])
            text = render(report, "zh")
            self.assertEqual("请试听" in text, level == "hint")
            self.assertEqual("满幅削波" in text, level != "reference")
            self.assertEqual(bool(report["verdict"]["tasks"]), level == "conclusion")
            self.assertEqual(report["verdict"]["status"], "retake" if level == "conclusion" else "na")
        self.assertEqual(events[0], events[1])
        self.assertEqual(events[1], events[2])

    def test_all_clear_requires_separate_validation(self):
        with patch.dict("voxfit.config.VALIDATION", clipping="conclusion"):
            path = self.write(tone())
            result = analyze(path)
            self.assertNotIn("请试听", render(result, "zh"))
            self.assertIn("未发现已验证的问题", render(result, "zh"))
            with patch("voxfit.config.ALL_CLEAR_VALIDATED", True):
                self.assertEqual(analyze(path)["verdict"]["status"], "ok")
