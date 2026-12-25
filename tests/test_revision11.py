import json

import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt

from signals import AudioCase, tone, vocal
from test_visual import Plots
from voxfit.metrics import plosives
from voxfit.report import analyze, render
from voxfit.visual import render_html


class PlosiveRanking(AudioCase):
    def test_whole_take_independent_frame_peaks(self):
        for sr in (44100, 48000, 88200, 96000):
            x = tone(sr, 73) + tone(sr, 145) + .004
            events = [dict(start_s=.105, end_s=.115), dict(start_s=.255, end_s=.32)]
            plosives.add_strength(x, sr, events)
            low = butter(4, 150, fs=sr, output="sos")
            high = butter(4, 100, "highpass", fs=sr, output="sos")
            original = sosfiltfilt(low, x)
            filtered = sosfiltfilt(low, sosfilt(high, x))
            for event, frames in zip(events, (range(21, 22), range(51, 63))):
                def peak(y):
                    return max(np.mean(y[i*sr//200:(i+2)*sr//200]**2) for i in frames)

                expected = 10*np.log10(peak(original)/peak(filtered))
                self.assertAlmostEqual(event["hp100_peak_drop_db"], expected, places=9)

    def test_sorted_views_keep_chronological_indices(self):
        x = vocal()
        x[24000:25920] += tone(freq=100, amp=.24)[:1920]
        report = analyze(self.write(x))
        item = next(c for c in report["checks"] if c["id"] == "plosive")
        self.assertIn("hp100_peak_drop_db", item["events"][0])
        self.assertIn("只用于排序", item["ranking_note"]["zh"])
        self.assertEqual(item["validation"], "hint")
        self.assertFalse(report["verdict"]["tasks"])
        item["events"] = [
            dict(start_s=t, end_s=t+.025, channel="M", severity=10-drop, hp100_peak_drop_db=drop,
                 clipped=t == .2, status="review" if t == .2 else "fix")
            for t, drop in [(.2, -1), (.4, 5), (.6, 5)]]
        plosives.assign_groups(item["events"])
        original = json.dumps(report)
        for lang, warning, note in [("zh", "伴随削波", "约三分之一"), ("en", "Clipping overlap", "about a third")]:
            for detail in (False, True):
                text = render(report, lang, detail)
                self.assertLess(text.index("0.400–"), text.index("0.600–"))
                self.assertLess(text.index("0.600–"), text.index("0.200–"))
                self.assertIn(warning, text)
                self.assertIn(note, text)
            page = render_html(report, x[:, None], lang)
            section = next(s for s in Plots(page).find("section") if s["id"] == "plosive")
            rows = json.loads(section["data-list"])
            self.assertEqual([row[0] for row in rows], [.4, .6, .2])
            self.assertIn(warning, rows[-1][3])
            self.assertIn(note, page)
        self.assertEqual(json.dumps(report), original)

    def test_only_clipped_no_high_pass_recommendation(self):
        x = vocal()
        x[24000:25920] += tone(freq=100, amp=.24)[:1920]
        x[24600:24605] = 1
        report = analyze(self.write(x))
        for text in (render(report, "zh"), render_html(report, x[:, None], "zh")):
            self.assertIn("高通无法修复削波", text)
            self.assertNotIn("80–100 Hz", text)
            self.assertNotIn("三分之一", text)
