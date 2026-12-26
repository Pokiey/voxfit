"""Drag-and-drop mode used by the "Drag WAV here.bat" launcher in the Windows ZIP.

It only wraps ``voxfit check FILE --visual REPORT.html``: detection, thresholds and
report contents are exactly those of ``check``. It adds file validation, readable
messages, an output name next to the audio and opening the report in the browser.
"""
from datetime import datetime
from io import StringIO
import os
from pathlib import Path
import re
import sys
import tempfile
import traceback

AUDIO = {".wav", ".flac", ".mp3"}
REPORT_SUFFIX = " (VoxFit report).html"

USAGE = """\
VoxFit: no audio file was chosen. / 没有选择音频文件。

How to use / 使用方法
------------------------------------------------------------
1. Find your recording (a .wav file) in File Explorer.
   在文件资源管理器里找到你的录音文件（.wav）。
2. Drag it with the mouse and drop it onto "Drag WAV here.bat".
   用鼠标把它拖到 "Drag WAV here.bat" 上松开。
3. Wait a few seconds. The report opens in your web browser.
   等几秒，报告会在浏览器里打开。

You can drop several files at once. FLAC and MP3 also work.
可以一次拖入多个文件。也支持 FLAC 和 MP3。
Or double-click the launcher (or voxfit.exe) and pick files in the window that opens.
也可以双击启动器（或 voxfit.exe），在弹出的窗口里选择文件。
More help: README-FIRST.txt in this folder. / 更多说明见本文件夹里的 README-FIRST.txt。
"""

MESSAGES = {
    "checking": ("[{i}/{n}] 正在检查：{name}", "[{i}/{n}] Checking: {name}"),
    "missing": ("找不到文件：{path}", "File not found: {path}"),
    "folder": ("这是一个文件夹，不是音频文件：{path}\n请打开文件夹，把里面的 .wav 文件拖进来。",
               "This is a folder, not an audio file: {path}\nOpen the folder and drop the .wav file itself."),
    "type": ("不支持这种文件：{name}\nVoxFit 只能检查 WAV、FLAC 或 MP3。请在宿主软件（DAW）里把人声导出为 WAV 再试。",
             "This file type is not supported: {name}\nVoxFit checks WAV, FLAC or MP3 files. "
             "Export the vocal as WAV from your DAW and try again."),
    "fallback": ("音频所在文件夹无法写入，报告改存到：{folder}",
                 "The audio folder is not writable. The report is saved in: {folder}"),
    "opened": ("已在浏览器中打开报告。", "The report is open in your browser."),
    "open_failed": ("无法自动打开浏览器，请双击上面的报告文件。",
                    "Could not open the browser automatically. Double-click the report file above."),
    "failed": ("检查失败：{name}（原因见上方）", "Check failed: {name} (see the message above)"),
    "summary": ("完成：{ok} 个成功，{bad} 个失败。", "Done: {ok} succeeded, {bad} failed."),
    "crash": ("VoxFit 出现意外错误，详细信息如下。", "VoxFit hit an unexpected error. Details follow."),
    "log": ("错误详情已写入：{path}", "Error details were saved in: {path}"),
    "close": ("按回车键关闭此窗口……", "Press Enter to close this window..."),
    "picking": ("请在弹出的窗口中选择要检查的录音……", "Choose the recordings to check in the window that opened..."),
    "too_many": ("一次选择的文件太多了。请分几次选择，或把文件直接拖到 \"Drag WAV here.bat\" 上。",
                 "Too many files were selected at once. Choose fewer files, or drag them onto \"Drag WAV here.bat\"."),
    "dialog_failed": ("无法打开选择文件的窗口（{detail}）。请把录音直接拖到 \"Drag WAV here.bat\" 上。",
                      "Could not open the file selection window ({detail}). "
                      "Drag the recording onto \"Drag WAV here.bat\" instead."),
}

FNERR_BUFFERTOOSMALL = 0x3003

DIALOG = {
    "title": ("选择要检查的录音（可多选）", "Choose recordings to check (you can select several)"),
    "audio": ("音频文件 (*.wav;*.flac;*.mp3)", "Audio files (*.wav;*.flac;*.mp3)"),
    "all": ("所有文件 (*.*)", "All files (*.*)"),
}

LOG_NAME = "VoxFit-log.txt"


def log_path():
    """Log next to the launcher (or voxfit.exe), else in %TEMP%. Set by the launcher as VOXFIT_LOG."""
    if os.environ.get("VOXFIT_LOG"):
        return Path(os.environ["VOXFIT_LOG"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).with_name(LOG_NAME)
    return None


def log(text):
    """Append to the log. Returns the path written, or None. Never raises."""
    target = log_path()
    if target is None:
        return None
    from . import __version__
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} voxfit {__version__} drop: {text.rstrip()}\n"
    for path in (target, Path(tempfile.gettempdir()) / LOG_NAME):
        try:
            with path.open("a", encoding="utf-8") as file:
                file.write(line)
            return path
        except OSError:
            continue
    return None


class Tee:
    """Copy what ``check`` writes to stderr so failures can be logged."""
    def __init__(self, stream):
        self.stream, self.copy = stream, StringIO()

    def write(self, text):
        self.copy.write(text)
        return self.stream.write(text)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def say(key, lang, stream=None, **values):
    zh, en = MESSAGES[key]
    print((zh if lang == "zh" else en).format(**values), file=stream or sys.stdout, flush=True)


def launcher_files(cmdline, launcher):
    """Return the dropped paths from the raw cmd.exe command line (%cmdcmdline%).

    Explorer starts a batch file as ``cmd.exe /c ""<launcher>" <file> "<file with spaces>""``.
    Reading the raw line keeps names with ``&``, ``^``, ``%`` or ``!`` intact; cmd's own
    argument parsing would split or alter them.
    """
    match = re.search(r"\s/c\s", cmdline, re.IGNORECASE)
    if not match:
        return None
    rest = cmdline[match.end():].strip()
    if rest.startswith('""'):
        rest = rest[1:]
        if rest.endswith('"'):
            rest = rest[:-1]
    tokens = [quoted or bare for quoted, bare in re.findall(r'"([^"]*)"|([^\s"]+)', rest)]
    name = Path(launcher).name.lower()
    for index, token in enumerate(tokens):
        if Path(token).name.lower() == name:
            return [t for t in tokens[index + 1:] if t.strip()]
    return None


def writable(folder):
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def is_voxfit_report(path):
    try:
        with path.open("rb") as file:
            head = file.read(4096)
    except OSError:
        return False
    return head.startswith(b"<!doctype html>") and b"<title>VoxFit \xc2\xb7 " in head


def free_name(folder, name):
    """Return ``name`` in ``folder``, or "<name> (VoxFit report 2).html" etc. if it is taken."""
    target, n = folder / (name + REPORT_SUFFIX), 2
    while target.exists():
        target, n = folder / f"{name} (VoxFit report {n}).html", n + 1
    return target


def report_path(source, lang):
    """Report name includes the source extension, so take.wav and take.flac never share a report.

    Next to the audio, "take.wav (VoxFit report).html" can only come from that take.wav, so an
    earlier VoxFit report is replaced. Any other existing file is kept and a numbered name is used.
    In the shared fallback folder, reports from different folders could share a name, so existing
    files are never replaced there.
    """
    if writable(source.parent):
        target = source.parent / (source.name + REPORT_SUFFIX)
        if not target.exists() or is_voxfit_report(target):
            return target
        return free_name(source.parent, source.name)
    folder = Path.home() / "VoxFit reports"
    folder.mkdir(parents=True, exist_ok=True)
    say("fallback", lang, folder=folder)
    return free_name(folder, source.name)


def open_report(path, lang):
    if os.environ.get("VOXFIT_NO_OPEN"):
        return
    try:
        os.startfile(path)  # default browser for .html on Windows
    except (AttributeError, OSError):
        say("open_failed", lang)
    else:
        say("opened", lang)


def run(files, lang, detail=False):
    """Check each file. Never raises: unexpected errors are printed and logged (exit code 3)."""
    try:
        return checks(files, lang, detail)
    except Exception:  # noqa: BLE001 - a beginner must always see what went wrong
        details = traceback.format_exc()
        say("crash", lang)
        print(details, flush=True)
        written = log("unexpected error\n" + details)
        if written:
            say("log", lang, path=written)
        return 3


def checks(files, lang, detail):
    from .cli import main

    if not files:
        print(USAGE)
        log("no file was dropped (help shown)")
        return 1
    ok = bad = 0
    problems = []
    for i, raw in enumerate(files, 1):
        source = Path(raw)
        print(flush=True)
        say("checking", lang, i=i, n=len(files), name=source.name or raw)
        if source.is_dir():
            say("folder", lang, path=source)
            problems.append(f"folder, not a file: {source}")
        elif not source.is_file():
            say("missing", lang, path=source)
            problems.append(f"file not found: {source}")
        elif source.suffix.lower() not in AUDIO:
            say("type", lang, name=source.name)
            problems.append(f"unsupported file type: {source}")
        else:
            target = report_path(source.resolve(), lang)
            args = ["check", str(source), "--visual", str(target), "--lang", lang]
            tee = Tee(sys.stderr)
            sys.stderr = tee
            try:
                code = main(args + ["--detail"] * detail)
            finally:
                sys.stderr = tee.stream
            if code == 0:
                ok += 1
                open_report(target, lang)
                continue
            say("failed", lang, name=source.name)
            problems.append(f"check failed (exit {code}): {source}: {tee.copy.getvalue().strip()}")
        bad += 1
    if len(files) > 1:
        print()
        say("summary", lang, ok=ok, bad=bad)
    written = log(f"{ok} succeeded, {bad} failed" + "".join("\n    " + p for p in problems))
    if bad and written:
        say("log", lang, path=written)
    return 0 if not bad else 2


def from_launcher(paths, lang, detail=False):
    cmdline, launcher = os.environ.get("VOXFIT_CMDLINE"), os.environ.get("VOXFIT_LAUNCHER")
    if not paths and cmdline and launcher:
        paths = launcher_files(cmdline, launcher)
        # Launcher double-clicked in Explorer (no file): let the user pick files instead.
        if paths == [] and launcher_double_clicked():
            paths = choose_files(lang)
    return run([str(p) for p in paths or []], lang, detail)


def process_chain(depth=2):
    """Lower-case executable names of the parent, grandparent, ... ("" when unknown; Windows only)."""
    try:
        import ctypes
        from ctypes import wintypes
    except ImportError:
        return [""] * depth

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except (AttributeError, OSError):
        return [""] * depth
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:  # INVALID_HANDLE_VALUE
        return [""] * depth
    names, parents = {}, {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            names[entry.th32ProcessID] = entry.szExeFile.lower()
            parents[entry.th32ProcessID] = entry.th32ParentProcessID
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    chain, pid = [], os.getpid()
    for _ in range(depth):
        pid = parents.get(pid)
        chain.append(names.get(pid, "") if pid else "")
    return chain


def parent_process_name():
    return process_chain(1)[0]


def interactive_streams():
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError, OSError):
        return False


def console_count():
    try:
        import ctypes
        return ctypes.windll.kernel32.GetConsoleProcessList((ctypes.c_uint * 4)(), 4)
    except (AttributeError, OSError):
        return 0


def owns_console():
    """True only for an interactive start from Windows Explorer (double-click or drop).

    All of these must hold: this process is alone in its console (Explorer gave it a new
    one), stdin and stdout are that console, and the parent process is explorer.exe.
    Scripts, GUIs and CI (hidden consoles, pipes, other parents) and terminals fail at least
    one test, so they keep the normal command line and never wait for Enter.
    """
    return console_count() == 1 and interactive_streams() and parent_process_name() == "explorer.exe"


def launcher_double_clicked():
    """The launcher was started by Explorer without files: cmd.exe (from explorer.exe) runs us
    in its console, and stdin/stdout are that console. Same rules as owns_console, one level up."""
    return interactive_streams() and console_count() == 2 and process_chain(2) == ["cmd.exe", "explorer.exe"]


def load_comdlg32():
    import ctypes
    return ctypes.WinDLL("comdlg32")


def choose_files(lang):
    """Standard Windows "Open" dialog (comdlg32 GetOpenFileNameW, no extra dependency).

    Multi-select; filter audio files or all files. Returns a list of paths, or [] if cancelled
    or failed. Failures (CommDlgExtendedError, DLL load) are shown and logged.
    """
    import ctypes
    from ctypes import wintypes
    try:
        comdlg32 = load_comdlg32()
    except (AttributeError, OSError) as exc:
        detail = f"comdlg32 could not be loaded: {exc}"
        say("dialog_failed", lang, detail=detail)
        log("file dialog failed: " + detail)
        return []
    say("picking", lang)

    class OpenFileName(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND),
                    ("hInstance", wintypes.HINSTANCE), ("lpstrFilter", wintypes.LPCWSTR),
                    ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD),
                    ("nFilterIndex", wintypes.DWORD), ("lpstrFile", wintypes.LPWSTR),
                    ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", wintypes.LPWSTR),
                    ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                    ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD),
                    ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD),
                    ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
                    ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR),
                    ("pvReserved", ctypes.c_void_p), ("dwReserved", wintypes.DWORD),
                    ("FlagsEx", wintypes.DWORD)]

    comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OpenFileName)]
    comdlg32.GetOpenFileNameW.restype = wintypes.BOOL
    comdlg32.CommDlgExtendedError.argtypes = []
    comdlg32.CommDlgExtendedError.restype = wintypes.DWORD
    pick = lambda key: DIALOG[key][0 if lang == "zh" else 1]
    patterns = "*.wav;*.flac;*.mp3"
    filters = f"{pick('audio')}\0{patterns}\0{pick('all')}\0*.*\0\0"
    size = 1 << 16
    buffer = ctypes.create_unicode_buffer(size)
    dialog = OpenFileName()
    dialog.lStructSize = ctypes.sizeof(OpenFileName)
    dialog.lpstrFilter = filters
    dialog.nFilterIndex = 1
    dialog.lpstrFile = ctypes.cast(buffer, wintypes.LPWSTR)
    dialog.nMaxFile = size
    dialog.lpstrTitle = pick("title")
    # OFN_EXPLORER | OFN_ALLOWMULTISELECT | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
    dialog.Flags = 0x80000 | 0x200 | 0x1000 | 0x800 | 0x8
    if not comdlg32.GetOpenFileNameW(ctypes.byref(dialog)):
        code = comdlg32.CommDlgExtendedError()
        if code == 0:  # the user cancelled
            return []
        if code == FNERR_BUFFERTOOSMALL:
            say("too_many", lang)
            log("file dialog: too many files selected (FNERR_BUFFERTOOSMALL 0x3003)")
        else:
            detail = f"CommDlgExtendedError 0x{code:04X}"
            say("dialog_failed", lang, detail=detail)
            log("file dialog failed: " + detail)
        return []
    parts = ctypes.wstring_at(ctypes.addressof(buffer), size).split("\0")
    parts = parts[:parts.index("")] if "" in parts else parts
    if len(parts) == 1:
        return parts
    return [str(Path(parts[0]) / name) for name in parts[1:]]


def explorer_start(argv, lang):
    """voxfit.exe double-clicked (no arguments) or files dropped onto voxfit.exe itself.

    Without this, argparse would print an error and Explorer would close the window at once.
    A double-click opens the file dialog. The window stays open until Enter is pressed, but
    only if stdin is an interactive console.
    """
    try:
        files = list(argv) or choose_files(lang)
        code = run(files, lang)
    finally:
        if interactive_streams():
            print()
            say("close", lang)
            try:
                input()
            except (EOFError, OSError, RuntimeError):
                pass
    return code
