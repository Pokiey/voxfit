from unittest.mock import patch

from signals import AudioCase, tone, with_bursts
from voxfit.config import thresholds
from voxfit.i18n import ADVICE
from voxfit.metrics import proximity
from voxfit.report import analyze, render


class RevisionFour(AudioCase):
    def test_link_window(self):
        segments = [dict(start_s=.5, end_s=.6)]
        pops = [dict(start_s=a, end_s=b) for a,b in
                [(.4,.449),(.41,.45),(.55,.57),(.65,.7),(.651,.75)]]
        proximity.associate(segments, pops, 48000, 50)
        self.assertEqual(segments[0]["plosive_indices"], [1, 2, 3])
        self.assertEqual(segments[0]["cause"], "plosive")

    def test_proximity(self):
        x = tone(freq=150, amp=.4) + tone(freq=1500, amp=.05)
        cfg = thresholds()
        self.assertFalse(proximity.measure(x, 48000, [], [], cfg)["triggered"])
        self.assertFalse(proximity.measure(tone(), 48000, [{}], [], cfg)["triggered"])
        self.assertFalse(proximity.measure(x, 48000, [{}], [], cfg)["triggered"])
        x[12000:12100] = 1
        self.assertFalse(proximity.measure(x, 48000, [], [], cfg)["triggered"])
        self.assertTrue(proximity.measure(x, 48000, [{}], [], cfg)["triggered"])
        with patch("voxfit.report.plosives.detect", return_value=[
                dict(start_s=.25, end_s=.26, status="fix", channel="M", severity=12)]):
            result = analyze(self.write(x))
        checks = {c["id"]: c for c in result["checks"]}
        self.assertEqual(checks["proximity"]["status"], "review")
        self.assertEqual(checks["proximity"]["validation"], "hint")
        self.assertEqual(result["verdict"]["tasks"][0], ADVICE["clipping"])
        self.assertIn("建议离话筒远一点", render(result, "zh"))
        self.assertIn("moving farther", render(result, "en"))

    def test_reference_only(self):
        result = analyze(self.write(with_bursts(3)*.2))
        check = next(c for c in result["checks"] if c["id"] == "sibilance")
        self.assertEqual((check["status"], check["confidence"]), ("na", "low"))
        self.assertTrue(check["events"])
        self.assertNotIn(ADVICE["sibilance"], result["verdict"]["tasks"])
        self.assertIn("有效停顿不足 1 秒", render(result, "zh", True))
        self.assertIn("less than 1 s of usable pauses", render(result, "en", True))

    def test_missing_plosives_preserves_gain_advice(self):
        x = tone(freq=150, amp=.4) + tone(freq=1500, amp=.05)
        x[12000:12005] = 1
        report = analyze(self.write(x))
        items = {item["id"]: item for item in report["checks"]}
        self.assertFalse(items["proximity"]["value"]["triggered"])
        self.assertIn(ADVICE["touch"], report["verdict"]["tasks"])
        self.assertNotIn("离话筒远一点", render(report, "zh"))

    def test_linked_advice(self):
        x = tone(freq=1200, amp=.15)
        x[24000:25920] += tone(freq=100, amp=.45)[:1920]
        x[24600:24605] = 1
        result = analyze(self.write(x))
        checks = {c["id"]: c for c in result["checks"]}
        self.assertEqual(checks["clipping"]["segments"][0]["plosive_indices"], [0])
        self.assertEqual(checks["clipping"]["advice"], ADVICE["touch"])
        self.assertNotIn("喷麦造成的削波", render(result, "zh"))
