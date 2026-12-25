import argparse
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .i18n import language
from . import audio_io
from .report import analyze_samples, render


def output_path(destination, source, suffix):
    target = destination.resolve()
    fixtures = Path(__file__).resolve().parents[2] / "fixtures"
    if (target == source.resolve() or target.is_relative_to(fixtures.resolve())
            or target.is_relative_to(Path("fixtures").resolve())
            or target.suffix.lower() != suffix):
        raise ValueError(f"请选择独立的 {suffix} 输出文件 / Choose a separate {suffix} destination")
    return target


def save(text, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False, mode="w", encoding="utf-8") as file:
        temp = Path(file.name)
    try:
        temp.write_text(text + "\n", encoding="utf-8")
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="voxfit")
    check = parser.add_subparsers(required=True).add_parser("check")
    check.add_argument("input", type=Path)
    check.add_argument("--lang", choices=["zh", "en"], default=language())
    check.add_argument("--detail", action="store_true")
    check.add_argument("--json", type=Path)
    check.add_argument("--visual", type=Path, metavar="REPORT.html",
                       help="交互波形与试听报告（含音频） / Interactive waveform report with audio")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        x, info, lossy = audio_io.load(args.input)
        report = analyze_samples(x, info, lossy)
        text = render(report, args.lang, args.detail)
        if args.json:
            target = output_path(args.json, args.input, ".json")
        if args.visual:
            from .visual import render_html
            visual = output_path(args.visual, args.input, ".html")
            save(render_html(report, x, args.lang, args.input), visual)
        if args.json:
            save(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), target)
    except (OSError, ValueError, OverflowError) as exc:
        print(f"VoxFit  {exc}", file=sys.stderr)
        return 2
    print(text)
    if args.visual:
        print(f"可视化报告已保存：{visual}（双击用浏览器打开）" if args.lang == "zh" else
              f"Visual report saved: {visual} (double-click to open in a browser)", file=sys.stderr)
    return 0
