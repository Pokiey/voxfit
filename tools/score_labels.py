"""Compare whole-take listening labels with local VoxFit reports."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def score(path):
    counts = defaultdict(Counter)
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        if next(rows, []) != ["report", "check", "heard"]:
            raise ValueError("Expected report,check,heard")
        for report, key, heard in rows:
            source = (path.parent / report).resolve()
            if (heard not in {"0", "1"} or source.suffix.lower() != ".json"
                    or (source, key) in seen):
                raise ValueError(f"Invalid or duplicate row at line {rows.line_num}")
            seen.add((source, key))
            data = json.loads(source.read_text(encoding="utf-8"))
            states = {item["status"] for item in data["checks"] if item["id"] == key}
            if not states or states - {"ok", "na", "fix", "review", "retake"}:
                raise ValueError(f"Missing check or unknown status at line {rows.line_num}")
            flagged = bool(states - {"ok", "na"})
            outcomes = ("FP", "TP") if flagged else ("TN", "FN")
            counts[key][outcomes[int(heard)]] += 1
    if not counts:
        raise ValueError("No labels")
    return counts


def rate(hits, errors):
    return f"{hits / (hits + errors):.1%}" if hits + errors else "n/a"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    try:
        results = score(parser.parse_args().csv)
    except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
    print("check TP FP FN TN precision recall")
    for key, c in sorted(results.items()):
        print(key, c["TP"], c["FP"], c["FN"], c["TN"],
              rate(c["TP"], c["FP"]), rate(c["TP"], c["FN"]))
