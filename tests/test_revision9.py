import numpy as np

from signals import AudioCase, tone
from voxfit.config import thresholds
from voxfit.report import analyze, next_steps, quiet_channel, render
from voxfit.visual import render_html


class ReportGuidance(AudioCase):
    def test_channel_boundary(self):
        gap = thresholds()["quiet_channel_gap_db"]
        self.assertEqual(gap, 40)
        self.assertIsNone(quiet_channel(dict(M=-12), gap))
        self.assertIsNone(quiet_channel(dict(L=-12, R=-51.99), gap))
        self.assertEqual(quiet_channel(dict(L=-12, R=-52), gap), "R")
        self.assertEqual(quiet_channel(dict(L=None, R=-12), gap), "L")

    def test_mono_guidance_without_verdict_change(self):
        x = np.column_stack((tone(), tone() * .001))
        report = analyze(self.write(x))
        self.assertEqual(report["verdict"]["status"], "na")
        self.assertFalse(report["verdict"]["tasks"])
        for lang, phrase in (("zh", "把左声道提取为单声道"), ("en", "Extract the L channel")):
            for text in (render(report, lang), render_html(report, x, lang)):
                self.assertIn(phrase, text)
                self.assertLess(text.index(report["verdict"]["message"][lang]), text.index(phrase))

    def test_listening_tips_and_order(self):
        report = analyze(self.write(tone()))
        checks = {c["id"]: c for c in report["checks"]}
        for key in ("flat_top", "plosive", "sibilance"):
            checks[key].update(status="review", events=[
                dict(start_s=.1, end_s=.2, channel="M", severity=1, hp100_peak_drop_db=2,
                     hp100_group="possibly_audible")])
        checks["rms"]["value"] = dict(L=-20, R=None)
        checks["noise"]["value"]["denoise_level"] = "light"
        summary = next_steps(report, "zh")[0]
        self.assertLess(summary.index("单声道"), summary.index("1 处可能仍明显的喷麦"))
        self.assertLess(summary.index("喷麦"), summary.index("降噪"))
        for lang, flat, sib in (("zh", "修复削波", "去齿音"), ("en", "de-clipping", "de-essing")):
            text = render(report, lang)
            self.assertIn(flat, text)
            self.assertIn("80–100 Hz", text)
            self.assertNotIn(sib, text)
            self.assertIn(sib, render(report, lang, True))
