"""Command line: python -m clio sales.csv -o report.html"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, demo
from .insight import analyse
from .render import Report
from .table import TableError, read
from .words import WORDS


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="clio", description="Turn a CSV file into one readable HTML report")
    p.add_argument("file", nargs="?", type=Path, help="the CSV file")
    p.add_argument("--demo", action="store_true", help="a made-up café's sales")
    p.add_argument("-o", "--output", type=Path, help="default: the CSV's name with .html")
    p.add_argument("--measure", default="", metavar="COLUMN", help="the number to add up (default: the likeliest)")
    p.add_argument("--date", default="", metavar="COLUMN", help="the date column")
    p.add_argument("--by", action="append", metavar="COLUMN", help="group by this column (can repeat)")
    p.add_argument("--decimal", choices=(",", "."), default="", help="decimal mark, when the guess is wrong")
    p.add_argument("--title", default="")
    p.add_argument("--lang", choices=("en", "tr"), default="en")
    p.add_argument("--version", action="version", version=f"clio {__version__}")
    a = p.parse_args(argv)
    if a.demo == bool(a.file):
        p.error("give one CSV file, or --demo")
    out = a.output or (Path("clio-demo.html") if a.demo else a.file.with_suffix(".html"))
    try:
        if a.file and out.resolve() == a.file.resolve():
            raise TableError("the report would overwrite the data")
        table = read(demo.csv_text().encode() if a.demo else a.file.read_bytes(), a.decimal)
        found = analyse(table, a.measure, a.date, a.by, WORDS[a.lang]["other"])
        source = "cafe.csv" if a.demo else a.file.name
        out.write_text(Report(table, found, source, a.title or ("Corner Café: sales" if a.demo else ""), a.lang).html(), encoding="utf-8")
    except (TableError, OSError) as exc:
        print(f"clio: {exc}", file=sys.stderr)
        return 1
    print(f"{table.rows} rows, {len(table.columns)} columns -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
