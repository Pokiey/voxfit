import numpy as np
import soundfile as sf

from signals import AudioCase, RATES, tone
from test_mp3 import independent_lufs
from voxfit.i18n import ADVICE
from voxfit.report import analyze, render


class Measured(AudioCase):
    def test_independent_pcm_levels(self):
        # Annex 2 coefficients by phase. Apply with sliding dot products,
        # independently of the production convolution and filter table.
        taps = np.array([[14,90,-161,272,-487,1125,7964,-838,390,-218,122,-68],
                         [-239,240,-424,730,-1364,3810,6388,-1641,832,-477,271,-155]])/8192
        phases = np.vstack([taps, taps[::-1, ::-1]])
        for sr in RATES:
            signal = .99*np.sin(np.pi*np.arange(sr)/2 + .63)
            path = self.write(signal, sr, subtype="PCM_24")
            x, _ = sf.read(path)
            c = {item["id"]: item for item in analyze(path)["checks"]}
            for key in ("true_peak", "sample_peak", "lufs", "rms"):
                self.assertEqual(c[key]["validation"], "measured")
            windows = np.lib.stride_tricks.sliding_window_view(x, 12)
            bank = phases[::2] if sr >= 88200 else phases
            peak = max(abs(x).max(), abs(windows @ bank[:, ::-1].T).max())
            self.assertAlmostEqual(c["true_peak"]["value"], 20*np.log10(peak), places=8)
            self.assertAlmostEqual(c["sample_peak"]["value"], 20*np.log10(abs(x).max()))
            self.assertAlmostEqual(c["rms"]["value"]["M"], 10*np.log10(np.mean(x*x)))
            if sr in (44100, 48000):
                self.assertAlmostEqual(c["lufs"]["value"], independent_lufs(x[:, None], sr), delta=.01)

    def test_plateau_samples_and_grades(self):
        for sr in RATES:
            x = tone(sr)
            x[5000:5020] = 1
            x[20000:20200] = -1
            x[30000:30150] = .75
            path = self.write(x, sr, subtype="FLOAT")
            y, _ = sf.read(path)
            report = analyze(path)
            c = {item["id"]: item for item in report["checks"]}
            for key, value in (("clipping", 1), ("flat_top", .75)):
                expected = np.flatnonzero(abs(y) == value)
                events = c[key]["events"]
                actual = np.concatenate([np.arange(round(e["start_s"]*sr), round(e["end_s"]*sr))
                                         for e in events])
                np.testing.assert_array_equal(actual, expected)
                self.assertEqual(c[key]["validation"], "hint" if key == "flat_top" else "measured")
                self.assertAlmostEqual(c[key]["value"]["duration_s"], len(expected)/sr)
            self.assertEqual([s["status"] for s in c["clipping"]["segments"]], ["fix", "retake"])
            self.assertEqual(report["verdict"]["status"], "retake")
            self.assertIn("补录", render(report, "zh"))

    def test_pause_noise_and_background(self):
        for sr in RATES:
            voice = tone(sr, amp=.1, seconds=1)
            pause = tone(sr, amp=.002, seconds=2)
            pause[:sr//2] *= .9
            path = self.write(np.r_[voice, pause, voice], sr, subtype="PCM_24")
            y, _ = sf.read(path)
            frames = y[sr:3*sr].reshape(200, -1)
            expected = 10*np.log10(np.sort(np.mean(frames**2, axis=1))[:40].mean())
            report = analyze(path)
            c = {item["id"]: item for item in report["checks"]}
            self.assertAlmostEqual(c["noise"]["value"]["noise_dbfs"], expected)
            self.assertEqual(c["noise"]["validation"], "measured")
            self.assertEqual(c["background"]["validation"], "hint")
            self.assertEqual(report["verdict"]["tasks"], [ADVICE["denoise_strong"]])
            self.assertEqual(report["verdict"]["status"], "fix")
            text = render(report, "zh")
            self.assertIn("背景声明显，请试听", text)
            self.assertIn("建议开大档降噪，用去底噪插件处理", text)
            self.assertNotIn("补录", text)

    def test_whole_take_gain(self):
        x = tone()
        x[1000::9600] = 1.05
        report = analyze(self.write(x, subtype="FLOAT"))
        text = render(report, "zh")
        self.assertEqual(text.count("整体调小约 6.4 dB"), 1)
        self.assertNotIn("0.021–", text)
        self.assertEqual(len(report["verdict"]["tasks"]), 1)
