# Contributing to VoxFit

Install from source using the [README](README.md). Run the complete suite from the checkout with `.\.venv\Scripts\python.exe -B -m unittest discover -s tests`. Use a new branch and describe what changed, why and how to reproduce the result. Include a synthetic regression test and update both report languages for user-facing changes. Document dependency licenses before adding packages.

For a missed or incorrect detection, use the detection issue template. Include sanitized JSON, your own listening labels, the recording format and relevant time range. [Compare your labels](docs/labels.md) before and after a detector change. Keep threshold tuning and evaluation recordings separate.

**Sharing audio and results.** You never need to upload audio to help. Do not upload recordings that contain someone else's copyrighted backing track or beat, or any recording you do not want to be public. Issues, discussions and commits are public and may be copied or indexed. The most useful thing to share is the summary printed by `tools/score_labels.py` (see [labels](docs/labels.md)). It contains only counts per check. If you share JSON, remove the input hash, file names and personal metadata first.

Keep audio, HTML players, local paths, identifying metadata and proprietary presets out of issues and commits. No audio upload is required. Put local experiments in `out/`. The optional `tools/calibrate.py --demo` uses synthetic inputs. Keep private evaluation excerpts and answer keys out of the repository.
