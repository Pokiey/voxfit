from unittest.mock import patch

import numpy as np

from signals import AudioCase, RATES, tone, vocal
from voxfit.config import thresholds
from voxfit.metrics import clipping, plosives
from voxfit.report import analyze, render


class RevisionThree(AudioCase):
    def test_vowel_after_silence_with_pressure_burst(self):
        for sr in RATES:
            t = np.arange(2*sr)/sr
            start = sr//2
            vowel = vocal(sr)*np.clip((t-.5)/.025, 0, 1)
            # Also cover a preceding voiced syllable contaminating the
            # distant background while the immediate lead-in is silent.
            previous = .28*np.sin(2*np.pi*100*t)*((t > .18) & (t < .44))
            for base in (vowel, vowel+previous):
                with self.subTest(sr=sr, previous=bool(base[:start].any())):
                    self.assertFalse(plosives.detect(base, sr, "M", thresholds(), []))
                    x = base.copy()
                    u = np.arange(round(.05*sr))/sr
                    x[start:start+len(u)] += .35*np.exp(-30*u)*np.sin(2*np.pi*90*u)
                    event, = plosives.detect(x, sr, "M", thresholds(), [])
                    self.assertAlmostEqual(event["start_s"], .5, delta=.01)
                    self.assertLess(event["end_s"], .6)

    def test_impulses(self):
        for sr in RATES:
            x = vocal(sr)
            cases = [(.25, 30, .08), (.8, 75, .04), (1.4, 120, .02)]
            for start, freq, duration in cases:
                t = np.arange(round(sr*duration))/sr
                i = round(start*sr)
                x[i:i+len(t)] += .55*np.exp(-1.5*t/duration)*np.sin(2*np.pi*freq*t)
            events = plosives.detect(x, sr, "M", thresholds(), [])
            self.assertEqual(len(events), 3, events)
            for event, (start, _, duration) in zip(events, cases):
                self.assertLessEqual(abs(event["start_s"]-start), .010001)
                self.assertLessEqual(abs(event["end_s"]-start-duration), .010001)

    def test_no_pops(self):
        for sr in RATES:
            for freq in (50, 60, 85, 110, 140):
                x = tone(sr, freq, .3)
                self.assertFalse(plosives.detect(x, sr, "M", thresholds(), []))
            fade = np.clip((np.arange(2*sr)/sr-.4)/.03, 0, 1)
            for x in (vocal(sr), tone(sr, 110, .3)):
                self.assertFalse(plosives.detect(x*fade, sr, "M", thresholds(), []))

    def test_pop_report(self):
        x = vocal()
        x[24000:25920] += tone(freq=100, amp=.24)[:1920]
        path = self.write(np.c_[x*.1, x])
        report = analyze(path)
        pop = next(c for c in report["checks"] if c["id"] == "plosive")
        self.assertEqual((pop["channel"], pop["status"], pop["evidence_level"]), ("R", "fix", "indicator"))
        self.assertIn("请试听", render(report, "zh"))
        self.assertIn("Please listen", render(report, "en"))
        self.assertFalse(report["verdict"]["tasks"])
        x[24600:24605] = 1
        report = analyze(self.write(x))
        pop = next(c for c in report["checks"] if c["id"] == "plosive")
        self.assertEqual(pop["status"], "review")
        self.assertTrue(pop["events"][0]["clipped"])

    def test_segment_boundaries(self):
        events = [dict(start_s=i*.051, end_s=i*.051+.001, severity=48, channel="L")
                  for i in range(5)]
        cfg = thresholds()
        short = clipping.segments(events[:4], 48000, cfg, "retake")
        self.assertEqual([s["status"] for s in short], ["fix"])
        for cap in ("review", "retake"):
            segment, = clipping.segments(events, 48000, cfg, cap)
            self.assertEqual((segment["total_ms"], segment["longest_ms"], segment["status"]), (5, 1, cap))
        events.append(dict(start_s=.256, end_s=.258, severity=96, channel="R"))
        self.assertEqual(len(clipping.segments(events, 48000, cfg, "retake")), 2)

    @patch.dict("voxfit.config.VALIDATION", clipping="conclusion")
    def test_segment_levels(self):
        x = tone()
        for i, height in [(4800, 1), (48000, .8)]:
            x[i:i+48] = height
            x[i+5000:i+5049] = height
        report = analyze(self.write(x))
        checks = {c["id"]: c for c in report["checks"]}
        for key, cap in [("clipping", "retake"), ("flat_top", "review")]:
            self.assertEqual([s["status"] for s in checks[key]["segments"]], ["fix", cap])
        self.assertIn("峰值触顶", render(report, "zh"))
