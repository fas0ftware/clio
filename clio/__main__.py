"""Command line: python -m clio sales.xlsx -o report.html"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, demo
from .insight import analyse
from .render import Report, VersusReport
from .table import TableError, read
from .versus import compare
from .words import WORDS


def two_names(new: Path, new_sheet: str, old: Path, old_sheet: str) -> tuple[str, str]:
    """Short names for the two sides: the sheets when they tell them apart, else the files."""
    if new_sheet and old_sheet and new_sheet != old_sheet:
        return new_sheet, old_sheet
    return (new.stem, old.stem) if new.stem != old.stem else (str(new), str(old))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="clio", description="Turn a CSV or Excel file into one readable HTML report")
    p.add_argument("file", nargs="?", type=Path, help="the .csv or .xlsx file")
    p.add_argument("--against", type=Path, metavar="FILE", help="an older file with the same columns, such as last year's")
    p.add_argument("--demo", nargs="?", const="one", choices=("one", "against"), help="a made-up café's sales; with 'against', two years of them")
    p.add_argument("-o", "--output", type=Path, help="default: the file's name with .html")
    p.add_argument("--sheet", default="", metavar="NAME", help="Excel sheet (default: the first one with cells)")
    p.add_argument("--against-sheet", default="", metavar="NAME", help="the sheet in the older file")
    p.add_argument("--measure", default="", metavar="COLUMN", help="the number to add up (default: the likeliest)")
    p.add_argument("--date", default="", metavar="COLUMN", help="the date column")
    p.add_argument("--by", action="append", metavar="COLUMN", help="group by this column (can repeat)")
    p.add_argument("--decimal", choices=(",", "."), default="", help="decimal mark, when the guess is wrong")
    p.add_argument("--title", default="")
    p.add_argument("--lang", choices=("en", "tr"), default="en")
    p.add_argument("--version", action="version", version=f"clio {__version__}")
    a = p.parse_args(argv)
    if bool(a.demo) == bool(a.file) or a.demo and a.against:
        p.error("give one file, or --demo")
    if a.against_sheet and not a.against:
        p.error("--against-sheet needs --against")
    out = a.output or (Path("clio-demo.html") if a.demo else a.file.with_suffix(".html"))
    try:
        if out.resolve() in [f.resolve() for f in (a.file, a.against) if f]:
            raise TableError("the report would overwrite the data")
        if a.demo == "against":
            table, old = (read(demo.csv_text(*year).encode()) for year in (demo.THIS_YEAR, demo.LAST_YEAR))
            names = "2026", "2025"
        else:
            table = read(demo.csv_text().encode() if a.demo else a.file.read_bytes(), a.decimal, a.sheet)
            old = read(a.against.read_bytes(), a.decimal, a.against_sheet) if a.against else None
            names = two_names(a.file, table.sheet, a.against, old.sheet) if old else ("", "")
        found = analyse(table, a.measure, a.date, a.by, WORDS[a.lang]["other"])
        source = "cafe.csv" if a.demo else a.file.name + (f" ({table.sheet})" if table.sheet else "")
        title = a.title or ("Corner Café: sales" if a.demo else "")
        if old:
            versus = compare(table, old, found, bool(a.date), WORDS[a.lang]["other"])
            page = VersusReport(table, found, versus, old, names, title, a.lang).html()
        else:
            page = Report(table, found, source, title, a.lang).html()
        out.write_text(page, encoding="utf-8")
    except (TableError, OSError) as exc:
        print(f"clio: {exc}", file=sys.stderr)
        return 1
    print(f"{table.rows} rows, {len(table.columns)} columns -> {out}")
    if old:
        print(f"compared: {names[0]} with {names[1]}")
    if table.other_sheets:
        print(f"read the sheet {table.sheet!r}; also there: {', '.join(table.other_sheets)} (choose with --sheet)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
