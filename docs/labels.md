# Compare local listening labels

Listen to each take before looking at VoxFit. Label the whole take once per check. Use 1 for heard and 0 for absent. Omit uncertain judgments. Include negative examples and keep evaluation takes separate from calibration takes.

Run `voxfit check a.wav --json a.json` and repeat for each file. Save `labels.csv` in UTF-8. Paths are relative to the CSV. Copy the exact `checks[].id` from each report.

```csv
report,check,heard
a.json,plosive,1
a.json,sibilance,0
b.json,plosive,0
```

Run `py -3.12 tools/score_labels.py labels.csv` from the checkout. Use trusted local files only. A check is positive if any matching status is fix, review or retake. Both ok and na count as no flag. A missing ID is an error. Precision = TP / (TP + FP). Recall = TP / (TP + FN). A zero denominator gives n/a.

This compares whole-take flags including hints with hearing. It cannot establish event timing or numerical accuracy. The historical study used excerpts. Share only anonymized counts or redacted examples.
