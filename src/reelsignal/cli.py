"""Command line interface. Offline, no account connection or external services."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import tempfile
from pathlib import Path

from . import __version__
from .data import FIELDS, DIMENSIONS, load
from .analysis import analyze
from .report import html_report, report_csv, history_csv, csv_rows
from .demo import demo_rows
from .longitudinal import parse_checkpoints


def finite_float(s: str) -> float:
    v = float(s)
    if not math.isfinite(v) or v < 0:
        raise argparse.ArgumentTypeError("expected finite nonnegative number")
    return v


def positive_float(s: str) -> float:
    v = finite_float(s)
    if not v > 0:
        raise argparse.ArgumentTypeError("expected a positive number")
    return v


def nonnegative_int(s: str) -> int:
    v = int(s)
    if v < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return v


def add_input(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("input", type=Path, nargs="+", help="CSV/JSON file(s) containing cumulative snapshots")
    parser.add_argument("--mapping", type=Path, help="JSON object: canonical field → exact header")
    parser.add_argument("--delimiter", choices=["auto","comma","semicolon","tab"], default="auto")
    parser.add_argument("--decimal-comma", action="store_true", help="Treat comma as decimal separator; no grouping punctuation")
    parser.add_argument("--skip-invalid", action="store_true", help="Omit invalid rows, visibly list the omissions")


def add_report_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", type=Path, required=True, help="Output directory (report.html, report.json, posts.csv, history.csv)")
    p.add_argument("--age-hours", type=finite_float, help="Compare one snapshot nearest this post age")
    p.add_argument("--tolerance-hours", type=finite_float, default=2, help="Maximum age mismatch (default 2)")
    p.add_argument("--window-hours", type=positive_float, default=24, help="Recent pace window from latest snapshot (default 24)")
    p.add_argument("--forecast-hours", type=finite_float, default=24, help="Linear scenario horizon (default 24; 0 disables)")
    p.add_argument("--min-reach", type=nonnegative_int, default=0, help="Exclude posts below this observed reach or missing reach (default off)")
    p.add_argument("--min-views", type=nonnegative_int, default=0, help="Exclude posts below this observed views or missing views (default off)")
    p.add_argument("--timeline-hours", help="2–16 increasing elapsed-hour checkpoints, e.g. 8,24,48; complete-cohort analysis")
    p.add_argument("--segment-by", choices=DIMENSIONS, action="append", help="Compare selected metadata dimension; repeat to select multiple (default all four)")
    p.add_argument("--no-segments", action="store_true", help="Do not produce segment tables")
    p.add_argument("--force", action="store_true", help="Replace existing output files")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reelsignal", description="Offline analytics for cumulative short-form video snapshots.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="Check input schema and snapshot integrity")
    add_input(v)
    n = sub.add_parser("normalize", help="Normalize CSV/JSON to canonical JSON")
    add_input(n)
    n.add_argument("--out", required=True, type=Path)
    n.add_argument("--force", action="store_true")
    r = sub.add_parser("report", help="Produce standalone HTML, CSV and structured JSON")
    add_input(r)
    add_report_options(r)
    d = sub.add_parser("demo", help="Generate synthetic snapshots and a demo report (no actual account stats)")
    d.add_argument("--out", required=True, type=Path)
    d.add_argument("--force", action="store_true")
    t = sub.add_parser("template", help="Create a blank canonical CSV template")
    t.add_argument("--out", required=True, type=Path)
    t.add_argument("--force", action="store_true")
    st = sub.add_parser("studio", aliases=["serve"], help="Open the loopback-only browser Studio (no account or Internet access)")
    st.add_argument("--port", type=nonnegative_int, default=8765, help="Local port, 0 chooses a free port")
    st.add_argument("--no-open", action="store_true", help="Print address without opening the default browser")
    sub.add_parser("doctor", help="Display runtime and privacy information")
    return p


def check_targets(paths: list[Path], force: bool) -> None:
    for path in paths:
        if path.is_symlink():
            raise ValueError(f"Refusing to overwrite symbolic link: {path.name}")
        if path.exists() and not force:
            raise ValueError(f"Output already exists: {path.name}; pass --force to replace")
        if path.exists() and not path.is_file():
            raise ValueError(f"Not a file: {path.name}")


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as f:
            temp_name = f.name
            f.write(content)
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)


def json_out(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


REPORT_NAMES = ("report.html", "report.json", "posts.csv", "history.csv")


def render_outputs(data: dict, notices: list[str]) -> dict[str, str]:
    data = dict(data, import_notices=notices)
    return dict(zip(REPORT_NAMES, [html_report(data, notices), json_out(data),
                                  report_csv(data), history_csv(data)]))


def make_report(out: Path, data: dict, notices: list[str], force: bool) -> None:
    files = [out / f for f in REPORT_NAMES]
    check_targets(files, force)
    contents = render_outputs(data, notices)
    for path in files:
        atomic_write(path, contents[path.name])


def load_args(args):
    mapping = json.loads(args.mapping.read_text(encoding="utf-8-sig")) if args.mapping else None
    if mapping is not None and not isinstance(mapping, dict):
        raise ValueError("--mapping must be a JSON object")
    return load(args.input, mapping, args.decimal_comma, args.delimiter, args.skip_invalid)


def main(argv: list[str] | None = None) -> int:
    p = parser()
    args = p.parse_args(argv)
    try:
        if args.command == "doctor":
            print(f"ReelSignal {__version__} / Python {sys.version.split()[0]}\nRuntime dependencies: Python standard library only\nInternet and accounts: not used; optional Studio uses loopback HTTP only")
            return 0
        if args.command == "template":
            check_targets([args.out], args.force)
            atomic_write(args.out, csv_rows([], list(FIELDS)))
            print(f"Blank CSV template → {args.out}")
            return 0
        if args.command in ("studio", "serve"):
            from .studio_server import run_studio
            return run_studio(port=args.port, open_browser=not args.no_open)
        if args.command == "demo":
            rows = demo_rows()
            source = args.out / "synthetic-snapshots.csv"
            report_files = [args.out / x for x in REPORT_NAMES]
            check_targets([source, *report_files], args.force)
            atomic_write(source, csv_rows(rows, list(FIELDS)))
            snapshots, notices = load([source])
            data = analyze(snapshots, age_hours=24, tolerance_hours=0, window_hours=30, forecast_hours=24,
                           timeline_hours=(8, 16, 24, 32, 40, 48))
            make_report(args.out, data, notices + ["Synthetic demo data only; no real creator metrics."], args.force)
            print(f"Synthetic demo: {data['counts']['selected']} posts, {len(snapshots)} snapshots → {args.out}")
            return 0
        snapshots, notices = load_args(args)
        if args.command == "validate":
            print(f"Valid: {len(snapshots)} unique snapshots across {len(set(s.key for s in snapshots))} posts")
            for notice in notices:
                print(notice, file=sys.stderr)
            return 0
        if args.command == "normalize":
            check_targets([args.out], args.force)
            if args.out.resolve() in {path.resolve() for path in args.input}:
                raise ValueError("Output must not overwrite an input file")
            atomic_write(args.out, json_out({"schema_version": 1, "snapshots": [s.as_dict() for s in snapshots]}))
            for notice in notices:
                print(notice, file=sys.stderr)
            print(f"Normalized {len(snapshots)} snapshots → {args.out}")
            return 0
        if args.command == "report":
            outputs = { (args.out / f).resolve() for f in REPORT_NAMES}
            if any(path.resolve() in outputs for path in args.input):
                raise ValueError("Output must not overwrite an input file")
            if args.no_segments and args.segment_by:
                raise ValueError("--no-segments and --segment-by are mutually exclusive")
            dimensions = () if args.no_segments else tuple(args.segment_by or DIMENSIONS)
            data = analyze(snapshots, args.age_hours, args.tolerance_hours, args.window_hours,
                           args.forecast_hours, args.min_reach, args.min_views,
                           dimensions, parse_checkpoints(args.timeline_hours))
            make_report(args.out, data, notices, args.force)
            print(f"Selected {data['counts']['selected']}/{data['counts']['posts_total']} posts from {len(snapshots)} unique snapshots → {args.out}")
            if notices:
                print(f"{len(notices)} import notices; see report", file=sys.stderr)
            return 0
    except (ValueError, OSError, TypeError, csv.Error) as exc:
        print(f"ReelSignal: {exc}", file=sys.stderr)
        return 2
    return 2
