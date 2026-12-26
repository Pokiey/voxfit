from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import subprocess
import sys
import os
from pathlib import Path
from unittest.mock import patch

from signals import AudioCase, phrases
from voxfit.cli import main
from voxfit.drop import REPORT_SUFFIX, launcher_files

LAUNCHER = r"C:\Program Files x\voxfit\Drag WAV here.bat"
CMD = r"C:\WINDOWS\system32\cmd.exe /c "


class LauncherCommandLine(AudioCase):
    def test_explorer_command_lines(self):
        cases = [
            (f'""{LAUNCHER}" "', []),
            (f'""{LAUNCHER}" C:\\a.wav"', [r"C:\a.wav"]),
            (f'""{LAUNCHER}" C:\\R&B^1%x%!.wav "D:\\录音 文件\\第 1 条.wav""',
             [r"C:\R&B^1%x%!.wav", r"D:\录音 文件\第 1 条.wav"]),
            (f'"{LAUNCHER}" "C:\\a b.wav"', [r"C:\a b.wav"]),
        ]
        for line, expected in cases:
            self.assertEqual(launcher_files(CMD + line, LAUNCHER), expected, line)

    def test_typed_in_a_prompt_has_no_files(self):
        self.assertIsNone(launcher_files(r'"C:\WINDOWS\system32\cmd.exe" ', LAUNCHER))


@patch.dict(os.environ, VOXFIT_NO_OPEN="1")
class Drop(AudioCase):
    def drop(self, *args, env=None):
        out, err = StringIO(), StringIO()
        with patch.dict(os.environ, env or {}), redirect_stdout(out), redirect_stderr(err):
            code = main(["drop", *map(str, args)])
        return code, out.getvalue() + err.getvalue()

    def test_report_matches_check_visual(self):
        folder = self.root / "我的 录音 & take"
        folder.mkdir()
        path = self.write(phrases(), name="我的 录音 & take/第 1 条 vocal.wav")
        code, text = self.drop(path, "--lang", "en")
        self.assertEqual(code, 0, text)
        report = folder / ("第 1 条 vocal.wav" + REPORT_SUFFIX)
        self.assertIn(f"Visual report saved: {report}", text)
        expected = self.root / "expected.html"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(["check", str(path), "--visual", str(expected), "--lang", "en"]), 0)
        self.assertEqual(report.read_bytes(), expected.read_bytes())

    def test_launcher_environment_and_errors(self):
        good = self.write(phrases(), name="a.wav")
        (self.root / "notes.txt").write_text("x")
        files = [good, self.root / "notes.txt", self.root, self.root / "gone.wav"]
        line = CMD + f'""{LAUNCHER}" ' + " ".join(f'"{p}"' for p in files) + '"'
        code, text = self.drop("--lang", "zh", env=dict(VOXFIT_CMDLINE=line, VOXFIT_LAUNCHER=LAUNCHER))
        self.assertEqual(code, 2)
        for phrase in ("[1/4] 正在检查：a.wav", "不支持这种文件：notes.txt", "这是一个文件夹",
                       "找不到文件", "完成：1 个成功，3 个失败。"):
            self.assertIn(phrase, text)
        self.assertTrue((self.root / ("a.wav" + REPORT_SUFFIX)).is_file())

    def test_no_file_shows_usage(self):
        code, text = self.drop(env=dict(VOXFIT_CMDLINE=CMD + f'""{LAUNCHER}" "',
                                        VOXFIT_LAUNCHER=LAUNCHER))
        self.assertEqual(code, 1)
        self.assertIn("no audio file was chosen", text)
        self.assertIn("没有选择音频文件", text)

    def test_launcher_double_click_opens_dialog(self):
        wav = self.write(phrases(), name="chosen.wav")
        env = dict(VOXFIT_CMDLINE=CMD + f'""{LAUNCHER}" "', VOXFIT_LAUNCHER=LAUNCHER)
        with patch("voxfit.drop.launcher_double_clicked", return_value=True), \
                patch("voxfit.drop.choose_files", return_value=[str(wav)]) as dialog:
            code, text = self.drop(env=env)
        self.assertEqual((code, dialog.call_count), (0, 1), text)
        self.assertTrue((self.root / ("chosen.wav" + REPORT_SUFFIX)).is_file())
        with patch("voxfit.drop.launcher_double_clicked", return_value=True), \
                patch("voxfit.drop.choose_files", return_value=[]):
            code, text = self.drop(env=env)
        self.assertEqual(code, 1)
        self.assertIn("no audio file was chosen", text)
        # Not started by Explorer (script, CI, hidden console): never a dialog.
        with patch("voxfit.drop.launcher_double_clicked", return_value=False), \
                patch("voxfit.drop.choose_files", side_effect=AssertionError("no dialog")):
            self.assertEqual(self.drop(env=env)[0], 1)

    def test_launcher_double_click_detection(self):
        from voxfit import drop
        cases = [(True, 2, ["cmd.exe", "explorer.exe"], True), (False, 2, ["cmd.exe", "explorer.exe"], False),
                 (True, 1, ["cmd.exe", "explorer.exe"], False), (True, 2, ["cmd.exe", "python.exe"], False)]
        for tty, count, chain, expected in cases:
            with patch.object(drop, "interactive_streams", return_value=tty), \
                    patch.object(drop, "console_count", return_value=count), \
                    patch.object(drop, "process_chain", return_value=chain):
                self.assertEqual(drop.launcher_double_clicked(), expected)

    def test_unreadable_audio_fails_readably(self):
        bad = self.root / "broken.wav"
        bad.write_bytes(b"not audio")
        code, text = self.drop(bad, "--lang", "en")
        self.assertEqual(code, 2)
        self.assertIn("Check failed: broken.wav", text)
        self.assertFalse(Path(str(bad) + REPORT_SUFFIX).exists())

    def test_report_names_never_clash_across_sources(self):
        wav = self.write(phrases(), name="take.wav")
        flac = self.write(phrases(), name="take.flac")
        self.assertEqual(self.drop(wav, flac, "--lang", "en")[0], 0)
        wav_report, flac_report = (self.root / (p.name + REPORT_SUFFIX) for p in (wav, flac))
        self.assertTrue(wav_report.is_file() and flac_report.is_file())
        self.assertFalse((self.root / ("take" + REPORT_SUFFIX)).exists())
        # Re-checking the same source replaces its own earlier report.
        before = flac_report.read_bytes()
        wav_report.write_bytes(wav_report.read_bytes().replace(b"</html>", b"<!-- old --></html>"))
        self.assertEqual(self.drop(wav, "--lang", "en")[0], 0)
        self.assertNotIn(b"<!-- old -->", wav_report.read_bytes())
        self.assertEqual(flac_report.read_bytes(), before)
        self.assertEqual(len(list(self.root.glob("*.html"))), 2)

    def test_foreign_file_with_report_name_is_kept(self):
        wav = self.write(phrases(), name="take.wav")
        foreign = self.root / ("take.wav" + REPORT_SUFFIX)
        foreign.write_text("my own notes", encoding="utf-8")
        code, text = self.drop(wav, "--lang", "en")
        self.assertEqual(code, 0, text)
        self.assertEqual(foreign.read_text(encoding="utf-8"), "my own notes")
        self.assertTrue((self.root / "take.wav (VoxFit report 2).html").is_file())

    def test_fallback_folder_never_overwrites(self):
        home = self.root / "home"
        sources = []
        for folder in ("song a", "song b"):
            (self.root / folder).mkdir()
            sources.append(self.write(phrases(), name=f"{folder}/take.wav"))
        with patch("voxfit.drop.writable", return_value=False), \
                patch("voxfit.drop.Path.home", return_value=home):
            code, text = self.drop(*sources, "--lang", "en")
        self.assertEqual(code, 0, text)
        self.assertIn("not writable", text)
        names = sorted(p.name for p in (home / "VoxFit reports").iterdir())
        self.assertEqual(names, ["take.wav (VoxFit report 2).html", "take.wav (VoxFit report).html"])


@patch.dict(os.environ, VOXFIT_NO_OPEN="1")
class ExplorerStart(AudioCase):
    def run_main(self, argv, owns=True, stdin="", picked=()):
        from voxfit import cli
        out = StringIO()
        with patch.object(cli.sys, "argv", ["voxfit", *map(str, argv)]), \
                patch("voxfit.drop.owns_console", return_value=owns), \
                patch("builtins.input", side_effect=lambda *a: stdin) as waited, \
                patch("voxfit.drop.interactive_streams", return_value=True), \
                patch("voxfit.drop.choose_files", return_value=list(picked)) as dialog, \
                patch.dict(os.environ, VOXFIT_LOG=str(self.root / "VoxFit-log.txt")), \
                redirect_stdout(out), redirect_stderr(out):
            try:
                code = cli.main()
            except SystemExit as exc:
                code = exc.code
        self.dialog_calls = dialog.call_count
        return code, out.getvalue(), waited.call_count

    def test_double_click_voxfit_exe_picks_files(self):
        wav = self.write(phrases(), name="picked.wav")
        code, text, waited = self.run_main([], picked=[str(wav)])
        self.assertEqual((code, waited, self.dialog_calls), (0, 1, 1), text)
        self.assertTrue((self.root / ("picked.wav" + REPORT_SUFFIX)).is_file())

    def test_file_dropped_on_voxfit_exe(self):
        wav = self.write(phrases(), name="take.wav")
        code, text, waited = self.run_main([wav])
        self.assertEqual((code, waited), (0, 1), text)
        self.assertTrue((self.root / ("take.wav" + REPORT_SUFFIX)).is_file())
        self.assertTrue("Press Enter" in text or "按回车键" in text)

    def test_double_clicked_voxfit_exe_cancelled_shows_help_and_waits(self):
        code, text, waited = self.run_main([])
        self.assertEqual((code, waited, self.dialog_calls), (1, 1, 1))
        self.assertIn("没有选择音频文件", text)

    def test_terminal_use_is_unchanged(self):
        code, text, waited = self.run_main([], owns=False)
        self.assertEqual((code, waited, self.dialog_calls), (2, 0, 0))
        self.assertIn("usage: voxfit", text)

    def test_failures_and_crashes_are_logged(self):
        bad = self.root / "broken.wav"
        bad.write_bytes(b"not audio")
        code, text, _ = self.run_main([bad, self.root / "notes.txt"])
        self.assertEqual(code, 2)
        log = (self.root / "VoxFit-log.txt").read_text("utf-8")
        self.assertIn("0 succeeded, 2 failed", log)
        self.assertIn("check failed (exit 2)", log)
        self.assertIn("file not found", log)
        self.assertIn("VoxFit-log.txt", text)
        with patch("voxfit.drop.checks", side_effect=RuntimeError("boom")):
            code, text, waited = self.run_main([bad])
        self.assertEqual((code, waited), (3, 1))
        self.assertIn("RuntimeError: boom", text)
        self.assertIn("RuntimeError: boom", (self.root / "VoxFit-log.txt").read_text("utf-8"))


class ConsoleDetection(AudioCase):
    """voxfit.exe may only switch to the Explorer flow (and wait for Enter) when Explorer started it."""

    def detect(self, alone=True, tty=True, parent="explorer.exe"):
        import ctypes
        from voxfit import drop
        with patch.object(ctypes.windll.kernel32, "GetConsoleProcessList", return_value=1 if alone else 2), \
                patch.object(drop.sys, "stdin", isatty=lambda: tty), \
                patch.object(drop.sys, "stdout", isatty=lambda: True), \
                patch.object(drop, "parent_process_name", return_value=parent):
            return drop.owns_console()

    def test_only_a_real_explorer_start_qualifies(self):
        self.assertTrue(self.detect())
        self.assertFalse(self.detect(parent="python.exe"))       # script, GUI or CI with a hidden console
        self.assertFalse(self.detect(tty=False))                 # piped stdin
        self.assertFalse(self.detect(alone=False))               # shared terminal

    def test_no_wait_without_interactive_stdin(self):
        from voxfit.drop import explorer_start
        with patch("voxfit.drop.sys.stdin", isatty=lambda: False), \
                patch("voxfit.drop.choose_files", return_value=[]), \
                patch("builtins.input", side_effect=AssertionError("must not wait")), \
                patch.dict(os.environ, VOXFIT_LOG=str(self.root / "log.txt")), \
                redirect_stdout(StringIO()):
            self.assertEqual(explorer_start([], "en"), 1)

    def run_real(self, args, **options):
        log = self.root / "VoxFit-log.txt"
        import voxfit
        # The base interpreter (not the venv redirector) is alone in its console, like voxfit.exe.
        env = dict(os.environ, VOXFIT_LOG=str(log), VOXFIT_NO_OPEN="1",
                   PYTHONPATH=str(Path(voxfit.__file__).resolve().parents[1]))
        python = getattr(sys, "_base_executable", sys.executable)
        p = subprocess.run([python, "-m", "voxfit", *args], env=env, timeout=60,
                           capture_output=True, **options)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn(b"usage: voxfit", p.stderr)
        self.assertFalse(log.exists(), "argument errors must not run the drop flow")

    def test_hidden_console_does_not_hang(self):
        for args in ([], ["bogus"]):
            self.run_real(args, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            self.run_real(args, creationflags=subprocess.CREATE_NO_WINDOW)

    def test_new_console_with_piped_stdin(self):
        for args in ([], ["bogus"]):
            self.run_real(args, stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def test_normal_terminal(self):
        for args in ([], ["bogus"]):
            self.run_real(args, stdin=subprocess.DEVNULL)


class FileDialogErrors(AudioCase):
    """GetOpenFileNameW returning FALSE: cancel, too many files, other errors, DLL missing."""

    def pick(self, result=0, error=0, load_error=None):
        from unittest.mock import MagicMock
        from voxfit import drop
        api = MagicMock()
        api.GetOpenFileNameW.return_value = result
        api.CommDlgExtendedError.return_value = error
        loader = MagicMock(side_effect=load_error) if load_error else MagicMock(return_value=api)
        log = self.root / "VoxFit-log.txt"
        out = StringIO()
        with patch.object(drop, "load_comdlg32", loader), patch.dict(os.environ, VOXFIT_LOG=str(log)), \
                redirect_stdout(out):
            files = drop.choose_files("en")
        return files, out.getvalue(), log.read_text("utf-8") if log.exists() else ""

    def test_cancel_is_silent(self):
        files, text, log = self.pick(error=0)
        self.assertEqual(files, [])
        self.assertIn("Choose the recordings", text)
        self.assertNotIn("Could not", text)
        self.assertEqual(log, "")

    def test_too_many_files(self):
        files, text, log = self.pick(error=0x3003)
        self.assertEqual(files, [])
        self.assertIn("Too many files were selected at once", text)
        self.assertIn("FNERR_BUFFERTOOSMALL 0x3003", log)

    def test_other_dialog_error(self):
        files, text, log = self.pick(error=0x0002)
        self.assertEqual(files, [])
        self.assertIn("Could not open the file selection window (CommDlgExtendedError 0x0002)", text)
        self.assertIn("CommDlgExtendedError 0x0002", log)

    def test_dll_load_failure(self):
        files, text, log = self.pick(load_error=OSError("missing"))
        self.assertEqual(files, [])
        self.assertNotIn("Choose the recordings", text)  # no "pick a file" prompt without a dialog
        self.assertIn("comdlg32 could not be loaded", text)
        self.assertIn("comdlg32 could not be loaded: missing", log)

    def test_zh_messages(self):
        from unittest.mock import MagicMock
        from voxfit import drop
        api = MagicMock()
        api.GetOpenFileNameW.return_value = 0
        api.CommDlgExtendedError.return_value = 0x3003
        out = StringIO()
        with patch.object(drop, "load_comdlg32", return_value=api), \
                patch.dict(os.environ, VOXFIT_LOG=str(self.root / "l.txt")), redirect_stdout(out):
            drop.choose_files("zh")
        self.assertIn("一次选择的文件太多了", out.getvalue())
