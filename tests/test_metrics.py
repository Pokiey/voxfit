import math
import unittest

import numpy as np

from signals import RATES, phrases, tone, vocal, with_bursts
from voxfit.audio_io import analysis_channel
from voxfit.config import thresholds
from voxfit.metrics import clipping, levels, room, sibilance


class Metrics(unittest.TestCase):
    def test_duplicate_flat_peaks(self):
        # Two equal local maxima share the same 1% width crossings.
        x = np.zeros(48000)
        x[100:196] = .799
        x[[120, 160]] = .8
        cfg = thresholds()
        self.assertEqual(list(clipping.flat_tops(x, abs(x), 48000, cfg, .999)),
                         [(100, 196), (100, 196)])
        for channels, label in [(x[:, None], "M"), (np.c_[x, x], "L+R")]:
            events = clipping.detect(channels, 48000, cfg)["flat_top"]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["channel"], label)
            self.assertEqual(events[0]["severity"], 96)

    def test_cross_channel_gap_and_same_side(self):
        for sr in RATES:
            for gap, labels in [(-12, ["L+R"]), (sr//1000, ["L+R"]),
                                (sr//1000+1, ["L", "R"])]:
                x = np.zeros((sr, 2))
                x[100:148, 0] = 1
                x[148+gap:196+gap, 1] = 1
                events = clipping.detect(x, sr, thresholds())["clipping"]
                self.assertEqual([e["channel"] for e in events], labels)
                if len(events) == 1:
                    self.assertEqual(events[0]["channel_samples"], {"L": 48, "R": 48})
                    self.assertEqual(events[0]["severity"], 96+gap)
        self.assertEqual(len(clipping.consolidate([(1, 10, "L"), (12, 30, "L")], 48000)), 2)
        dense = [(a, a+9, ch) for a in (1, 12, 23) for ch in "LR"]
        paired = clipping.consolidate(dense, 48000)
        self.assertEqual([e["channel"] for e in paired], ["L+R"]*3)
        self.assertEqual([e["severity"] for e in paired], [9]*3)

    def test_sibilance_gap_and_severity(self):
        cfg = thresholds() | {"sibilance_ratio": .45}
        t = np.arange(480)/48000
        burst = sum(np.sin(2*np.pi*f*t) for f in range(5000, 7100, 100))
        for gap in (0, 20, 30):
            x = tone(freq=200, amp=.025)
            x[4800:5280] += .02*burst
            start = 6240+48*gap
            x[start:start+480] += .05*burst
            events = sibilance.detect(x, 48000, "M", cfg)
            self.assertEqual(len(events), 1 if gap <= 20 else 2)
            if gap == 20:
                split = sibilance.detect(x, 48000, "M", cfg | {"sibilance_merge_ms": 10})
                self.assertEqual(len(split), 2)
                self.assertEqual(events[0]["start_s"], split[0]["start_s"])
                self.assertEqual(events[0]["end_s"], split[1]["end_s"])
                self.assertEqual(events[0]["severity"], max(e["severity"] for e in split))

    def waveforms(self):
        for sr in RATES:
            for freq in (80, 110, 150, 220, 400):
                phase = 2*np.pi*freq*np.arange(sr)/sr
                for count in (1, 8):
                    x = sum(np.sin(i*phase)/i for i in range(1, count+1))
                    yield sr, freq, count, x/np.max(np.abs(x))

    def test_clean_peaks_are_not_flat(self):
        cfg = thresholds()
        for sr, freq, count, x in self.waveforms():
            for db in (-.5, -1, -3, -6):
                with self.subTest(sr=sr, hz=freq, harmonics=count, db=db):
                    clean = x*10**(db/20)
                    stereo = np.c_[clean, np.round(clean*32768)/32768]
                    self.assertEqual(len(clipping.detect(stereo, sr, cfg)["flat_top"]), 0)

    def test_limited_peaks_are_flat(self):
        cfg = thresholds()
        peak = 10**(-3/20)
        for sr, freq, count, x in self.waveforms():
            for kind, y in [("hard", np.clip(x, -peak, peak)),
                            ("soft", peak*np.tanh(4*x)), ("soft2", .9*np.tanh(2*x))]:
                with self.subTest(sr=sr, hz=freq, harmonics=count, kind=kind):
                    result = clipping.detect(y[:, None], sr, cfg)
                    self.assertFalse(result["clipping"])
                    self.assertTrue(result["flat_top"])
                    self.assertTrue(all(e["severity"]*1000/sr >= cfg["flat_min_ms"]
                                        for e in result["flat_top"]))

    def test_peak_rms_lufs(self):
        for sr in RATES:
            x = tone(sr)
            for y, target in [(x[:, None], -26), (np.c_[x, x], -23), (np.c_[x, -x], -23)]:
                with self.subTest(sr=sr, target=target):
                    result = levels.measure(y, sr)
                    self.assertAlmostEqual(result["sample_peak"][0], -23, delta=.1)
                    for rms in result["rms"].values():
                        self.assertAlmostEqual(rms, -26.01, delta=.1)
                    self.assertAlmostEqual(result["lufs"], target, delta=.1)

    def test_true_peak(self):
        for sr in RATES:
            with self.subTest(sr=sr):
                x = 1.1*np.sin(np.arange(sr)*np.pi/2 + np.pi/4)
                result = levels.measure(np.c_[x/4, x], sr)
                self.assertLess(result["sample_peak"][0], 0)
                value, ch = result["true_peak"]
                self.assertGreater(value, 0)
                self.assertEqual(ch, "R")
                self.assertAlmostEqual(value, 20*math.log10(1.1), delta=.1)
                left_value, left_ch = levels.measure(np.c_[x, x/4], sr)["true_peak"]
                self.assertEqual(left_ch, "L")
                self.assertAlmostEqual(left_value, value, delta=.001)
                self.assertAlmostEqual(levels.db(levels.true_peak(tone(sr, 100), sr)), -23, delta=.05)

    def test_true_peak_no_padding_overshoot(self):
        for sr in RATES:
            x = .9*np.cos(2*np.pi*1000*np.arange(sr)/sr)
            for signal in (x, x[::-1]):
                self.assertAlmostEqual(levels.db(levels.true_peak(signal, sr)), levels.db(.9), delta=.05)
        impulse = np.zeros(48000)
        impulse[-1] = 1
        self.assertEqual(levels.true_peak(impulse, 48000), 1)

    def test_dc_and_channel(self):
        x = tone()
        stereo = np.c_[x, -x*2-.01]
        self.assertEqual(analysis_channel(stereo)[1], "R")
        self.assertEqual(analysis_channel(np.c_[x, x/3])[1], "L")
        self.assertEqual(analysis_channel(np.c_[x, x])[1], "mix")
        dc, ch = levels.measure(stereo, 48000)["dc"]
        self.assertEqual(ch, "R")
        self.assertAlmostEqual(dc, -.01)

    def test_clipping(self):
        x = np.c_[tone(), tone()]
        x[100, 0] = x[500:502, 1] = 1
        x[12000:12003, 0] = 1
        x[36000:36100, 1] = -1
        x[50000:50004, 0] = .85
        x[60000:60010, 1] = np.linspace(1.01, 1.2, 10)
        result = clipping.detect(x, 48000, thresholds(), True)
        self.assertEqual(len(result["clipping"]), 2)
        for event, a, b, ch in zip(result["clipping"], [12000, 36000], [12003, 36100], "LR"):
            self.assertAlmostEqual(event["start_s"], a/48000, delta=.001)
            self.assertAlmostEqual(event["end_s"], b/48000, delta=.001)
            self.assertEqual(event["channel"], ch)
        self.assertEqual([e["severity"] for e in result["flat_top"]], [4])
        self.assertEqual([e["severity"] for e in result["float_over"]], [10])

    def test_sibilance(self):
        self.assertFalse(sibilance.detect(with_bursts(), 48000, "M", thresholds()))
        events = sibilance.detect(with_bursts(strength=3), 48000, "M", thresholds())
        self.assertEqual(len(events), 3)
        for item, start in zip(events, (.25, 1, 1.75)):
            self.assertLessEqual(abs(round(item["start_s"]*1000) - start*1000), 10)
            self.assertLessEqual(abs(round(item["end_s"]*1000) - (start*1000+100)), 10)
            self.assertAlmostEqual(item["center_hz"], 6000, delta=1000)
            self.assertGreater(item["severity"], 0)

    def test_negative_sibilance(self):
        noise = np.random.default_rng(19).normal(size=96000)
        for x in [vocal(), .0002*noise, .03*noise, tone(freq=1500)+tone(freq=6000, amp=.2)]:
            self.assertFalse(sibilance.detect(x, 48000, "M", thresholds()))

    def test_short_high_harmonic_stacks(self):
        for sr in RATES:
            for fundamental in (1500, 1475, 440, 220):
                with self.subTest(sr=sr, fundamental=fundamental):
                    t = np.arange(sr//5)/sr
                    x = np.zeros(sr)
                    x[sr//2:sr//2+len(t)] = sum(
                        .05*np.sin(2*np.pi*f*t) for f in range(fundamental, 10001, fundamental)
                        if f >= 4000)
                    self.assertFalse(sibilance.detect(x, sr, "M", thresholds()))

    def test_noise(self):
        result = room.measure(phrases(), 48000, "M", thresholds())
        self.assertAlmostEqual(result["noise"], -80, delta=2)

    def test_digital_zero_pauses(self):
        x = np.r_[vocal(), np.zeros(72000), vocal()]
        result = room.measure(x, 48000, "M", thresholds())
        self.assertIsNone(result["noise"])
        self.assertIsNone(result["snr"])
        self.assertIn("zero_pause", result["reasons"])
        self.assertNotIn("no_pause", result["reasons"])

    def test_reverb(self):
        results = [room.measure(phrases(t), 48000, "M", thresholds()) for t in (.2, .6, 1.2)]
        self.assertEqual([r["category"] for r in results], ["dry", "medium", "wet"])
        self.assertLess(results[0]["slope"], results[1]["slope"])
        self.assertLess(results[1]["slope"], results[2]["slope"])

    def test_no_pauses(self):
        result = room.measure(vocal(), 48000, "M", thresholds())
        self.assertIsNone(result["noise"])
        self.assertIn("no_pause", result["reasons"])
