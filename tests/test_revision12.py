import json

from signals import AudioCase, tone
from test_visual import Plots
from voxfit.metrics.plosives import assign_groups
from voxfit.report import analyze, render
from voxfit.visual import render_html


class ListeningGroups(AudioCase):
    def test_thirds_small_sets_and_ties(self):
        for n, expected in enumerate((0, 1, 2, 1, 2, 2, 2, 3)):
            events = [dict(start_s=i, hp100_peak_drop_db=1) for i in range(n)]
            assign_groups(events)
            self.assertEqual([e["start_s"] for e in events], list(range(n)))
            self.assertEqual([e["hp100_group"] for e in events],
                             ["possibly_audible"]*expected + ["possibly_subtle"]*(n-expected))

    def test_clipping_promoted_without_displacing_top_third(self):
        x = tone()
        report = analyze(self.write(x))
        item = next(c for c in report["checks"] if c["id"] == "plosive")
        events = [dict(start_s=i/10, end_s=i/10+.03, channel="M", clipped=i == 2,
                       hp100_peak_drop_db=drop) for i, drop in enumerate([1, 8, -1, 7, 5, 6])]
        assign_groups(events)
        item.update(events=events, status="review", value=6)
        self.assertEqual([e["start_s"] for e in events if e["hp100_group"] == "possibly_audible"],
                         [.1, .2, .3])
        before = json.dumps(report)
        for lang, summary, caution in (
            ("zh", "试听 3 处可能仍明显的喷麦（另有 3 处高通后可能不明显）", "按冲击强度估计，约一半准确，仅供参考"),
            ("en", "Review 3 potentially audible plosives", "roughly half accurate"),
        ):
            page = render_html(report, x[:, None], lang)
            for text in (page, render(report, lang), render(report, lang, True)):
                self.assertIn(summary, text)
                self.assertIn(caution, text)
            section = next(s for s in Plots(page).find("section") if s["id"] == "plosive")
            rows = json.loads(section["data-list"])
            self.assertEqual([r[0] for r in rows if r[3]], [.1, .3, .2])
            self.assertEqual([r[0] for r in rows if r[3] is None], [.5, .4, 0])
            self.assertIn('class="priority"', page)
            self.assertIn('class="subtle"', page)
        self.assertEqual(json.dumps(report), before)
