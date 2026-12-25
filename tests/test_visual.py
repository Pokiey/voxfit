import base64
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from io import BytesIO, StringIO
import json
from time import perf_counter

import numpy as np
import soundfile as sf

from signals import AudioCase, tone, with_bursts
from voxfit.cli import main
from voxfit.metrics import plosives
from voxfit.report import EVENT_LIMIT, analyze
from voxfit.visual import audio_source, highlights, render_html


class Plots(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def find(self, tag):
        return [a for t, a in self.tags if t == tag]


class Visual(AudioCase):
    def test_embed_boundary(self):
        source = self.root/"local.wav"
        self.assertTrue(audio_source(np.zeros(900*8000), 8000, source)[1])
        self.assertEqual(audio_source(np.zeros(900*8000+1), 8000, source),
                         (source.resolve().as_uri(), False))
        with self.assertRaises(ValueError):
            audio_source(np.zeros(900*8000+1), 8000, None)

    def test_channel_escaping_and_language(self):
        x = tone()
        x[24000:24050] = 1
        report = analyze(self.write(x))
        clip = next(c for c in report["checks"] if c["id"] == "clipping")
        clip["events"][0]["channel"] = 'M"><script>1</script>&'
        text = render_html(report, x[:, None], "en")
        plots = Plots(text)
        self.assertEqual(len(plots.find("script")), 1)
        self.assertNotIn('M"><script>', text)
        self.assertEqual(json.loads(plots.find("section")[0]["data-list"])[0][2],
                         clip["events"][0]["channel"])
        with self.assertRaisesRegex(ValueError, "zh.*en"):
            render_html(report, x[:, None], "de")

    def test_analysis_flac(self):
        for left, right, expected in [(1, .001, "L"), (.001, 1, "R"), (1, .8, "mix")]:
            x = np.column_stack((tone()*left, tone()*right))
            report = analyze(self.write(x, subtype="FLOAT"))
            self.assertEqual(report["input"]["analysis_channel"], expected)
            plots = Plots(render_html(report, x, "zh"))
            prefix, data = plots.find("audio")[0]["src"].split(",")
            self.assertEqual(prefix, "data:audio/flac;base64")
            with sf.SoundFile(BytesIO(base64.b64decode(data, validate=True))) as f:
                self.assertEqual((f.format, f.subtype, f.channels, f.samplerate), ("FLAC", "PCM_16", 1, 48000))
                mono = x.mean(axis=1) if expected == "mix" else x[:, "LR".index(expected)]
                np.testing.assert_allclose(f.read(), mono, atol=1/32768)

    def test_mp3_html(self):
        path = self.write(tone(), name="voice.mp3", bitrate_mode="CONSTANT", compression_level=.65)
        for lang in ("zh", "en"):
            output = self.root/"report.html"
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["check", str(path), "--lang", lang, "--visual", str(output)]), 0)
            page = output.read_text(encoding="utf-8")
            self.assertIn(analyze(path)["lossy"]["warning"][lang], page)
            self.assertLess(page.index("MP3 128 kbps"), page.index("<h1>"))
            self.assertNotRegex(page, r"https?://")

    def test_same_segment_order(self):
        check = dict(status="retake", segments=[dict(end_s=.3, status="fix"),
                                                dict(end_s=.9, status="retake")],
                     events=[dict(start_s=t, severity=s) for t, s in
                             [(.1, 30), (.4, 6), (.42, 10), (.44, 10)]])
        self.assertEqual([e["start_s"] for e in highlights(check)], [.42, .44, .4, .1])

    def test_single_long_event(self):
        report = analyze(self.write(tone()))
        report["input"]["duration_s"] = 600
        x = np.broadcast_to(np.zeros(1), (48000*600, 1))
        tail = next(c for c in report["checks"] if c["id"] == "reverb")
        tail["events"] = [dict(start_s=150., end_s=450., channel="M", severity=-5)]
        start = perf_counter()
        text = render_html(report, x, "en")
        self.assertLess(perf_counter()-start, 10)
        plots = Plots(text)
        self.assertEqual(len(plots.find("canvas")), 1)
        self.assertEqual(json.loads(plots.find("section")[0]["data-list"]), [[150., 450., "M"]])
        self.assertTrue(plots.find("audio")[0]["src"].startswith("data:audio/flac;"))

    def test_offline_and_unchanged_reports(self):
        x = with_bursts(3)*.2
        x[72000:72120] = 1
        x[80000:80015] = .74
        path = self.write(x)
        output = self.root/"report.json"
        page = self.root/"report.html"
        for lang in ("en", "zh"):
            args = ["check", str(path), "--json", str(output), "--lang", lang, "--detail"]
            with redirect_stdout(StringIO()) as before, redirect_stderr(StringIO()) as silent:
                self.assertEqual(main(args), 0)
            self.assertEqual(silent.getvalue(), "")
            expected = output.read_bytes()
            self.assertFalse(page.exists())
            with redirect_stdout(StringIO()) as after, redirect_stderr(StringIO()) as notice:
                self.assertEqual(main(args+["--visual", str(page)]), 0)
            self.assertEqual(notice.getvalue(), (
                f"可视化报告已保存：{page.resolve()}（双击用浏览器打开）\n" if lang == "zh" else
                f"Visual report saved: {page.resolve()} (double-click to open in a browser)\n"))
            self.assertEqual(output.read_bytes(), expected)
            self.assertEqual(before.getvalue().encode(), after.getvalue().encode())
            report = json.loads(expected)
            text = page.read_text(encoding="utf-8")
            page.unlink()
            plots = Plots(text)
            counts = {c["id"]: len(c["events"]) for c in report["checks"] if c["events"]}
            self.assertEqual({s["id"]: int(s["data-count"]) for s in plots.find("section")}, counts)
            self.assertEqual(int(plots.find("main")[0]["data-events"]), sum(counts.values()))
            self.assertEqual(len(plots.find("canvas")), len(counts))
            self.assertEqual(len(json.loads(plots.find("main")[0]["data-wave"])), 3200)
            for section in plots.find("section"):
                c = next(c for c in report["checks"] if c["id"] == section["id"])
                self.assertEqual([row[:3] for row in json.loads(section["data-list"])],
                                 [[e["start_s"], e["end_s"], e["channel"]] for e in highlights(c)])
            self.assertFalse(plots.find("image") or plots.find("svg"))
            self.assertNotIn(path.name, text)
            self.assertNotRegex(text, r"(?:https?|file)://")
            policy = next(m["content"] for m in plots.find("meta")
                          if m.get("http-equiv") == "Content-Security-Policy")
            for rule in ("default-src 'none'", "media-src data:", "connect-src 'none'", "script-src 'sha256-"):
                self.assertIn(rule, policy)
            self.assertFalse(any("src" in tag for tag in plots.find("script")))
            self.assertNotIn("embed_limit_seconds", report["config_snapshot"])

    def test_clean_and_protected_output(self):
        path = self.write(tone())
        original = path.read_bytes()
        page = self.root/"index.html"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            for target in (path, self.root/"bad.json", "fixtures/forbidden.html"):
                self.assertEqual(main(["check", str(path), "--visual", str(target)]), 2)
            self.assertEqual(main(["check", str(path), "--visual", str(page)]), 0)
        self.assertEqual(original, path.read_bytes())
        plots = Plots(page.read_text(encoding="utf-8"))
        self.assertFalse(plots.find("canvas"))
        self.assertFalse(plots.find("article"))

    def test_long_take_and_severity_limit(self):
        # Exercise only plotting overhead, without allocating an hour of PCM.
        report = analyze(self.write(tone()))
        report["input"]["duration_s"] = 3600
        x = np.broadcast_to(np.zeros(1), (48000*3600, 1))
        pops = next(c for c in report["checks"] if c["id"] == "plosive")
        pops["events"] = [dict(start_s=i/10, end_s=i/10+.03, channel="M",
                              status="fix", severity=12, hp100_peak_drop_db=1) for i in range(36000)]
        pops["events"][-1].update(status="review", severity=28, hp100_peak_drop_db=5)
        plosives.assign_groups(pops["events"])
        start = perf_counter()
        source = self.root/"a #&音频.wav"
        text = render_html(report, x, "en", source)
        self.assertLess(perf_counter()-start, 15)
        self.assertLess(len(text.encode()), 2_500_000)
        plots = Plots(text)
        self.assertEqual(plots.find("audio")[0]["src"], source.resolve().as_uri())
        self.assertIn("Moving it breaks playback", text)
        self.assertNotIn("data:audio", text)
        self.assertEqual(len(plots.find("canvas")), 1)
        self.assertEqual(plots.find("section")[0]["data-count"], "36000")
        events = json.loads(plots.find("section")[0]["data-list"])
        self.assertEqual(len(events), 36000)
        self.assertEqual(events[0][0], 3599.9)
        self.assertEqual(int(plots.find("div")[-1]["data-limit"]), EVENT_LIMIT)
