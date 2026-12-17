"""Command-line interface for single and batch extraction."""

import argparse
from pathlib import Path

import yaml
from pdfminer.pdfparser import PDFSyntaxError

from .excel import workbook
from .mapping import DEFAULT, Chart, overrides
from .statements import analyse


def main() -> None:
    parser = argparse.ArgumentParser(prog="fs-extract")
    commands = parser.add_subparsers(required=True, dest="command")
    for command, flag in [("run", "--pdf"), ("batch", "--dir")]:
        sub = commands.add_parser(command)
        sub.add_argument(flag, type=Path, required=True)
        sub.add_argument("--out", type=Path, required=True)
        sub.add_argument("--mapping", type=Path, default=DEFAULT)
        sub.add_argument(
            "--overrides",
            type=Path,
            help="CSV (label,item) or YAML label to item pairs",
        )
    args = parser.parse_args()
    changes = args.overrides
    try:
        chart = Chart(
            args.mapping,
            overrides(changes.name, changes.read_bytes()) if changes else {},
        )
        paths = (
            [args.pdf]
            if args.command == "run"
            else sorted(args.dir.glob("*.[pP][dD][fF]"))
        )
        if not paths:
            parser.error("No PDFs found")
        reports = {}
        for path in paths:
            report = analyse(path.read_bytes(), chart)
            reports[path.name] = report
            print(path.name)
            for title, table in report.statements.items():
                print(title, table.to_string(), sep="\n")
            print("Unmapped lines")
            unmapped = report.mapping[report.mapping["Method"] == "Unmapped"]
            print("None" if unmapped.empty else unmapped.to_string(index=False))
            print(report.validation.to_string(index=False))
        if args.out.suffix.lower() != ".xlsx":
            parser.error("Output must have an .xlsx extension")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(workbook(reports))
    except (ValueError, OSError, yaml.YAMLError, PDFSyntaxError) as exc:
        parser.error(str(exc))
