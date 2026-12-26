# VoxFit 0.1.1

## Download for Windows (no setup needed)

**[Download voxfit-0.1.1-windows-x64.zip](https://github.com/Pokiey/voxfit/releases/latest/download/voxfit-0.1.1-windows-x64.zip)** (Windows 10 or 11, 64-bit). You do not need a GitHub account, Python or the command line.

1. **Unzip.** Right-click the ZIP, choose *Extract All...* and open the extracted `voxfit` folder.
2. **Double-click `Drag WAV here.bat` and pick a WAV, or drag a WAV onto it.** FLAC and MP3 also work, and you can choose several files at once.
3. **Read the report.** It opens in your browser and is saved next to your audio with the full file name in front, for example `take.wav (VoxFit report).html`.

VoxFit is not code-signed, so Windows may show *Windows protected your PC*. Click *More info*, then *Run anyway*. `README-FIRST.txt` in the ZIP explains this in English and Chinese, along with how to read the report. All versions are on the [Releases page](https://github.com/Pokiey/voxfit/releases).

## About

Check a dry vocal recording locally before mixing. VoxFit measures levels, flags recording problems and marks passages to replay. Get a terminal report in English or Chinese, structured JSON and an offline waveform player. It does not edit audio, compare reference tracks or export DAW presets.

**This is an early release. We want your feedback.** VoxFit 0.1.x is shared to get help and ideas, not as a finished product. The most useful contributions are:

1. **Report inaccurate detections.** Use the *Inaccurate detection* issue template for false alarms and missed problems.
2. **Run the self-test on your own dry vocals and share the summary.** Label what you hear, then score VoxFit with [`tools/score_labels.py`](docs/labels.md). Post only the summary counts. No audio is needed.
3. **Share ideas** about the detection methods or about v0.2, which is planned to compare a take against a reference song. Use the *Idea / suggestion* template or GitHub Discussions.

## What it looks like

The demo uses a synthetic test signal (CC0), not a human recording.

![HTML report with verdict, next steps, player and full-scale clipping marked on the waveform](docs/images/02-html-report-top.png)

The offline HTML report shows the verdict and next steps, then marks clipped passages on the waveform.

![Terminal summary from voxfit check take.wav --lang en](docs/images/01-terminal-summary.png)

The terminal summary lists the verdict, level measurements, clipping segments and passages to replay.

![Possible plosives card with two marker colors and replay loops](docs/images/03-html-plosive-flags.png)

The plosive card groups markers by impact strength so you can replay the stronger ones first.

## Check one take

Use a raw take or export one vocal track with effects off. Use at least one second of mono or stereo audio. WAV (16/24/32-bit PCM or 32-bit float) and FLAC (16/24-bit) support 44.1, 48, 88.2 and 96 kHz. MP3 supports 22.05, 24, 32, 44.1 and 48 kHz. Very quiet takes can fall below the loudness gate.

The steps below are for advanced users. On Windows x64, extract the entire portable ZIP. Keep `_internal` alongside the executable. In PowerShell, replace `take.wav` with your file.

```powershell
.\voxfit.exe check take.wav --lang en
.\voxfit.exe check take.wav --json out/check.json --visual out/check.html --lang zh --detail
```

The launcher runs `voxfit.exe drop FILE...`. For each WAV, FLAC or MP3 file it runs the same check as `check FILE --visual "FILE (VoxFit report).html"`, where the name keeps the extension (`take.wav (VoxFit report).html`). It saves the report next to the audio and opens it in the default browser. Checking the same file again replaces its earlier report. Any other existing file with that name is kept and a numbered name such as `take.wav (VoxFit report 2).html` is used. If the audio folder is not writable, the report goes to `VoxFit reports` in your user folder, where existing files are never replaced. `--lang` and `--detail` work as in `check`. Double-clicking the launcher or `voxfit.exe` in Explorer opens a standard Open dialog (multi-select; audio files or all files) and checks the chosen files; cancelling shows the help. Files dropped onto `voxfit.exe` itself get the same treatment, and its window waits for Enter. This applies only when Explorer started it, so scripts and terminal use are unchanged. The launcher appends a line per run and any errors to `VoxFit-log.txt` next to it (or in `%TEMP%`). The log contains local file paths.

To install from a source checkout with Python 3.12, run these commands from the project root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\voxfit.exe check take.wav --lang en --detail
```

Open the HTML locally and click a marker to replay it. Drag to select a range and press Space to play or pause. [English example](docs/examples/en.txt) · [Chinese example](docs/examples/zh.txt)

**Privacy.** Analysis runs on your computer. VoxFit never uploads audio. HTML embeds the analyzed channel by default. Above 15 minutes it references the original local file and can expose its path. Keep HTML private. Remove identifying metadata and the input hash before sharing JSON.

## How to read the verdict

On lossless input, full-scale runs, floating-point overs, sample and true peaks and measured pause noise can trigger action. RMS and integrated loudness provide context. Independent synthetic checks covered sample positions, frame power and four-phase true peak. Loudness agreed within 0.01 LU at 44.1 and 48 kHz. These checks establish measurement behavior. They cannot establish whether distortion is audible. MP3 levels describe decoded audio only. Low-confidence checks do not drive the verdict.

**Listen before acting.** The following [historical blind test](docs/delivery_v0.1.md) used 59 selected excerpts and one listener. Precision tells you how often a flag matched a label. Recall tells you how often a label was detected. The figures are approximate and do not predict performance on a new voice.

| Listening comparison | Precision | Recall |
|---|---:|---:|
| Plosives | 71% | 96% |
| Sibilance | No flags | 0% |
| Close or loud delivery | 67% | 8% |
| Audible noise vs. noise flag | 11% | 22% |
| Audible distortion vs. full scale or flat top | 27% | 40% |
| Audible distortion vs. full scale alone | 33% | 20% |
| Reverb | No flags | No positive labels |

**Accuracy notes.**

- Mouth noise and breath detection are not available yet. VoxFit does not flag clicks, smacks or breaths.
- Noise reduction levels (light, medium, strong) are suggestions only. They do not change any check or the verdict.
- Flat tops, plosives, audible background noise, sibilance and reverb tails are listening hints or reference information. They never enter the verdict.
- Plosive markers use two colors grouped by impact strength. Only about half of the markers are accurate. Replay the stronger group first.

Flat tops alone, background alerts and spectral noise estimates lack separate validated listening rates. Proximity does not measure distance. DC offset and high-frequency cutoff are reference information. Use `--detail` for reference checks including sibilance and reverb. Only 2 of 18 historically unflagged excerpts were labeled clean. A verdict of `na` offers no all-clear. Check the source and export level before deciding to re-record.

[Contribute](CONTRIBUTING.md) · [Score your own labels](docs/labels.md) · [MIT license](LICENSE)
