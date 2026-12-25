import itertools

import numpy as np
import soundfile as sf

from signals import AudioCase, tone, vocal
from voxfit import mp3
from voxfit.audio_io import load
from voxfit.report import analyze, render


def independent_lufs(x, sr):
    # Fixed reference biquads. Evaluate the response on a zero-padded FFT grid
    # instead of calling VoxFit's filter, block accumulator or gates.
    if sr == 48000:
        shelf = [1.53512486, -2.69169619, 1.19839281]
        poles = [1, -1.69065929, .73248077]
        highpass = [1, -1.99004745, .99007225]
    else:
        shelf = [1.53084123, -2.65097999, 1.16907908]
        poles = [1, -1.66365511, .71259543]
        highpass = [1, -1.98916967, .98919904]
    n = 2*len(x)
    z = np.exp(-2j*np.pi*np.fft.rfftfreq(n))
    response = np.polynomial.polynomial.polyval(z, shelf) * (1-z)**2
    for denominator in (poles, highpass):
        response /= np.polynomial.polynomial.polyval(z, denominator)
    y = np.fft.irfft(np.fft.rfft(x, n, axis=0)*response[:, None], axis=0)[:len(x)]
    width = int(.4*sr)
    p = np.array([np.mean((y[t:t+width]**2).sum(axis=1))
                  for t in range(0, len(y)-width+1, int(.1*sr))])
    p = p[10*np.log10(p)-.691 > -70]
    return 10*np.log10(p[p > np.mean(p)*.1].mean())-.691


class MP3(AudioCase):
    def encode(self, x, sr, level=.65, mode="CONSTANT"):
        return self.write(x, sr, "音频.mp3", bitrate_mode=mode, compression_level=level)

    def test_decoded_pcm_and_codec_bias(self):
        for sr, source, channels, (level, kbps, limit) in itertools.product(
                (44100, 48000), (tone, vocal), (1, 2), ((.65, 128, .5), (.4, 192, .3))):
            with self.subTest(sr=sr, source=source.__name__, channels=channels, kbps=kbps):
                x = np.tile(source(sr)[:, None], (1, channels))
                wav = self.write(x, sr, subtype="PCM_24")
                original, _ = sf.read(wav, always_2d=True)
                path = self.encode(original, sr, level)
                decoded, _ = sf.read(path, always_2d=True)
                report = analyze(path)
                self.assertEqual(report["lossy"]["bitrate_kbps"], kbps)
                self.assertEqual(report["lossy"]["bitrate_mode"], "CBR")
                values = {c["id"]: c["value"] for c in report["checks"]}
                rms = list(values["rms"].values())
                np.testing.assert_allclose(rms, 10*np.log10(np.mean(decoded**2, axis=0)), atol=.01, rtol=0)
                self.assertAlmostEqual(values["lufs"], independent_lufs(decoded, sr), delta=.01)
                np.testing.assert_allclose(rms, 10*np.log10(np.mean(original**2, axis=0)), atol=limit, rtol=0)
                self.assertAlmostEqual(values["lufs"], independent_lufs(original, sr), delta=limit)

    def test_timing_and_truncation(self):
        for sr, (level, rate) in itertools.product((44100, 48000), ((.65, 128000), (.4, 192000))):
            with self.subTest(sr=sr, rate=rate):
                x = np.zeros(2*sr)
                x[sr//2] = .8
                path = self.encode(x, sr, level)
                raw = path.read_bytes()
                samples, _, meta = load(path)
                self.assertTrue(meta["has_xing"] and meta["has_lame"])
                self.assertFalse(meta["timing_warning"])
                self.assertAlmostEqual(np.argmax(samples)/sr, .5, delta=.001)
                bare = raw[144*rate//sr+((raw[2]>>1)&1):]
                path.write_bytes(bare)
                report = analyze(path)
                self.assertTrue(report["lossy"]["timing_warning"])
                if sr == 44100:
                    self.assertNotEqual(report["lossy"]["info_delta_samples"], 0)
                self.assertIn("25 ms", render(report, "en"))
                self.assertIn("无法确认文件是否完整", render(report, "zh", True))
                for truncated in [bare[:-1], raw[:-1], raw[:len(raw)//2], raw[:len(raw)-144*rate//sr]]:
                    path.write_bytes(truncated)
                    with self.assertRaisesRegex(ValueError, "文件不完整"):
                        load(path)

    def test_mismatched_info_count(self):
        path = self.encode(tone(), 48000)
        data = bytearray(path.read_bytes())
        pos = data.index(b"Info")+8
        data[pos:pos+4] = (1).to_bytes(4, "big")
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "文件不完整"):
            load(path)

    def test_short_xing_frame(self):
        # MPEG-2 mono, 24 kHz, 8 kbps. Only three bytes remain for the
        # declared frame count. The next frame cannot complete that field.
        header = b"\xff\xf3\x14\xc0"
        packet = header + bytes(9) + b"Xing" + (1).to_bytes(4, "big") + (1).to_bytes(3, "big")
        with self.assertRaisesRegex(ValueError, "文件不完整"):
            mp3.scan(packet + header + bytes(20))
        # A 48-byte frame has room for the count but not a 100-byte TOC.
        header = b"\xff\xf3\x24\xc0"
        packet = header + bytes(9) + b"Info" + (5).to_bytes(4, "big") + (1).to_bytes(4, "big")
        with self.assertRaisesRegex(ValueError, "文件不完整"):
            mp3.scan(packet + bytes(23) + header + bytes(44))

    def test_mpeg2_tagless_and_partial_frames(self):
        for sr in (22050, 24000):
            with self.subTest(sr=sr):
                path = self.encode(tone(sr), sr)
                raw = path.read_bytes()
                self.assertEqual((raw[1] >> 3) & 3, 2)
                self.assertEqual(sf.info(path).samplerate, sr)
                self.assertEqual(raw[2] >> 4, 8)  # 64 kbps
                bare = raw[72000*64//sr + ((raw[2] >> 1) & 1):]
                path.write_bytes(bare)
                report = analyze(path)
                meta = report["lossy"]
                self.assertEqual(meta["decoded_frames"], 576*meta["audio_frames"])
                self.assertTrue(meta["timing_warning"])
                self.assertIn("无法确认文件是否完整", render(report, "zh"))
                self.assertIn("completeness cannot be confirmed", render(report, "en"))
                for partial in (raw[:-1], bare[:-1]):
                    path.write_bytes(partial)
                    with self.assertRaisesRegex(ValueError, "文件不完整"):
                        load(path)

    def test_natural_rolloff_wav(self):
        rng = np.random.default_rng(42)
        f = np.fft.rfftfreq(96000, 1/48000)
        x = np.fft.irfft(np.fft.rfft(rng.normal(size=96000))/(1+(f/8000)**4))*.1
        self.assertIsNone(mp3.cutoff(x, 48000))
        report = analyze(self.write(x))
        self.assertFalse(report["lossy"]["is_lossy"])
        self.assertNotIn("cutoff_hz", report["lossy"])
        self.assertNotIn("hf_cutoff", [item["id"] for item in report["checks"]])

    def test_loudness_gates(self):
        x = np.concatenate([tone(amp=a) for a in (.1, .000001, .001, .05)])
        x = np.c_[x, x*.2]
        report = analyze(self.write(x, subtype="FLOAT"))
        measured = next(c["value"] for c in report["checks"] if c["id"] == "lufs")
        self.assertAlmostEqual(measured, independent_lufs(x, 48000), delta=.01)

    def test_mp3_warnings_and_suffix(self):
        path = self.encode(vocal(), 48000).rename(self.root / "a.wav")
        report = analyze(path)
        text = render(report, "zh", True)
        for part in ("实际是 MP3", "有损", "解码后的 PCM", "未检出不代表原录音没有削波",
                     "无法可靠估计", "0.3–0.5 dB"):
            self.assertIn(part, text)
        for item in report["checks"]:
            if item["id"] in ("clipping", "flat_top", "plosive", "proximity", "sibilance", "noise", "reverb", "hf_cutoff"):
                self.assertTrue(item["degraded_by_lossy"])
                self.assertNotEqual(item["evidence_level"], "measurement")
            else:
                self.assertEqual(item["evidence_level"], "measurement")

    def test_vbr_and_abr(self):
        for mode in ("VARIABLE", "AVERAGE"):
            path = self.encode(tone(), 48000, mode=mode)
            raw = path.read_bytes()
            path.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x20"+bytes(32)+raw)
            report = analyze(path)
            meta = report["lossy"]
            if mode == "VARIABLE":
                self.assertEqual(meta["bitrate_mode"], "VBR")
                self.assertAlmostEqual(meta["bitrate_kbps"], len(raw)*8/2000)
                self.assertIn("平均码率（估算）", render(report, "zh"))
            else:
                self.assertEqual(meta["bitrate_mode"], "ABR")
                self.assertEqual(meta["bitrate_source"], "extra_info")

    def test_mpeg_rates(self):
        for rate in (22050, 24000, 32000):
            report = analyze(self.encode(tone(rate), rate))
            self.assertEqual(report["input"]["sample_rate"], rate)
        with self.assertRaises(ValueError):
            load(self.encode(tone(16000), 16000))

    def test_broadband_cutoff(self):
        x = np.random.default_rng(0).normal(size=(96000, 2))*.1
        meta = analyze(self.encode(x, 48000))["lossy"]
        self.assertIsNotNone(meta["cutoff_hz"])
        self.assertTrue(13000 < meta["cutoff_hz"] < 20000)
