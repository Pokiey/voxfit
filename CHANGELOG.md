# Changelog

## 0.1.1 (2026-12-26)

A "beginner pack" for the Windows portable ZIP. **Detection is unchanged.** Checks, thresholds, the verdict, terminal text, JSON and the HTML report are the same as in 0.1.0. Only `tool_version` in the JSON report changes to `0.1.1`.

- **Drag-and-drop launcher.** Drop one or more WAV, FLAC or MP3 files onto `Drag WAV here.bat` in the ZIP. VoxFit checks each file, saves `take.wav (VoxFit report).html` (the full file name, so `take.wav` and `take.flac` get separate reports) next to the audio and opens it in the default browser. Paths with spaces, Chinese characters and symbols such as `&` work. A wrong file type, a folder or a missing file gets a readable message, and the window stays open until you press a key. Double-clicking the launcher without a file explains how to use it. The report language follows the Windows display language, as in `check`.
- **New `voxfit drop FILE...` command.** The launcher uses it. It runs the same analysis as `voxfit check FILE --visual REPORT.html`. Checking the same file again replaces its earlier report; a report of a different file is never overwritten. If the audio folder is not writable, the report goes to `VoxFit reports` in the user folder.
- **Double-click to pick files.** Double-clicking the launcher or `voxfit.exe` opens a standard Windows Open dialog (multi-select, audio files or all files) and checks the chosen files. Cancelling shows short instructions. Scripts and terminals never see the dialog.
- **The window never closes by itself.** Dropping files onto `voxfit.exe` or double-clicking it from Explorer now behaves like the launcher and waits for Enter, instead of flashing an argument error. Every launcher path ends with a message and a pause, including when `voxfit.exe` is missing (for example when started from inside the ZIP window) or cannot run. Runs and errors are logged to `VoxFit-log.txt` next to the launcher. Terminal use of `voxfit.exe` is unchanged.
- **`README-FIRST.txt` in the ZIP**, in English and Chinese. It covers unzipping, the launcher, getting past the Windows SmartScreen warning for this unsigned program, reading the report, accuracy limits and where to give feedback.
- **README** now starts with a Download section and three steps. The command-line instructions are kept below for advanced users.

The bundled runtime and libraries are the same versions as in 0.1.0. The LGPL sources and build recipes attached to the v0.1.0 release still apply and are attached to v0.1.1 unchanged.

## 0.1.0

First public release: recording check with terminal, JSON and offline HTML reports.
