import json
import subprocess
import sys
from pathlib import Path

from tools.calibrate import GRID, calibrate, score
from signals import AudioCase, tone


class Calibration(AudioCase):
    def test_baseline_only(self):
        path = self.write(tone())
        result = calibrate([path])
        self.assertFalse(result["clean_confirmed"])
        self.assertNotIn("sweep", result)
        self.assertIn("checks", result["baseline"][0])

    def test_unavailable_is_a_miss(self):
        row = score([dict(label="unmeasurable", hit=None, positive=True),
                     dict(label="clean", hit=True, positive=False)], .5)
        self.assertEqual(row["miss_rate"], 1)
        self.assertEqual(row["false_alarm_rate"], 1)
        self.assertEqual(row["unavailable"], ["unmeasurable"])

    def test_demo(self):
        tool = Path(__file__).resolve().parents[1]/"tools"/"calibrate.py"
        raw = subprocess.check_output([sys.executable, "-B", str(tool), "--demo"])
        result = json.loads(raw, parse_constant=self.fail)
        self.assertTrue(result["synthetic"])
        self.assertEqual(set(result["sweep"]), {key for key, _ in GRID.values()})
        for group in result["sweep"].values():
            candidates = group["candidates"]
            passing = [row for row in candidates if row["miss_rate"] <= group["max_miss_rate"]]
            if not passing:
                self.assertIsNone(group["selected"])
            else:
                chosen = next(row for row in passing if row["threshold"] == group["selected"])
                self.assertEqual(chosen["false_alarm_rate"], min(r["false_alarm_rate"] for r in passing))
        noisy = result["sweep"]["noise_db"]["candidates"][0]
        self.assertEqual(noisy["positives"], 12)
        self.assertEqual(noisy["unavailable"], [])
