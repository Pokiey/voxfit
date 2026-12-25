import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.score_labels import rate, score


class LabelTests(unittest.TestCase):
    def test_counts_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "labels.csv"
            rows = ["report,check,heard"]
            for i, status in enumerate(("fix", "review", "na", "ok")):
                report = {"checks": [{"id": "plosive", "status": status}]}
                (root / f"{i}.json").write_text(json.dumps(report), encoding="utf-8")
                rows.append(f"{i}.json,plosive,{i % 2}")
            path.write_text("\n".join(rows), encoding="utf-8-sig")
            self.assertEqual(score(path)["plosive"], dict(TP=1, FP=1, FN=1, TN=1))
            path.write_text("\n".join(rows + rows[-1:]), encoding="utf-8")
            with self.assertRaises(ValueError):
                score(path)
            self.assertEqual(rate(0, 0), "n/a")
            self.assertEqual(rate(2, 1), "66.7%")
