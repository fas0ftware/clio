"""Read a CSV (or an Excel sheet) the way people really export them, and work out what each column holds."""

from __future__ import annotations

import csv
import io
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from . import xlsx

MAX_BYTES = 200 * 1024 * 1024
EMPTY = {"", "-", "n/a", "na", "null", "none", "nan", "yok"}
MONEY = re.compile(r"[\s\u00a0₺$€£%]|(?:\b(?:TL|TRY|USD|EUR|GBP)\b)", re.I)
PLAIN = re.compile(r"[+-]?\d+")
DATE = re.compile(r"(\d{1,4})([-./])(\d{1,2})\2(\d{1,4})(?:[ T]\d{1,2}:\d{2}.*)?")


class TableError(ValueError):
    pass


@dataclass
class Column:
    name: str
    kind: str                 # number, date, category, text, empty
    values: list              # parsed, None where missing or unreadable
    missing: int = 0
    odd: int = 0              # filled in, but not readable as the column's kind
    unique: int = 0
    notes: list = field(default_factory=list)   # keys into words.py


@dataclass
class Table:
    columns: list
    rows: int
    duplicates: int
    ragged: int               # rows with too few or too many cells
    sheet: str = ""           # Excel only: the sheet that was read, and the ones that were not
    other_sheets: list = field(default_factory=list)

    def column(self, name: str) -> Column:
        for c in self.columns:
            if c.name.casefold() == name.casefold():
                return c
        raise TableError(f"no column called {name!r}; there are: " + ", ".join(c.name for c in self.columns))

    def of(self, kind: str) -> list:
        return [c for c in self.columns if c.kind == kind]


def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1254", "replace")    # what Excel writes on a Turkish Windows


def delimiter(text: str) -> str:
    """The separator that cuts the first lines into the same number of cells, and the most of them."""
    head = "\n".join(text.splitlines()[:30])
    best, best_score = ",", (0.0, 0)
    for d in ",;\t|":
        sizes = [len(r) for r in csv.reader(io.StringIO(head), delimiter=d) if r]
        if not sizes or sizes[0] < 2:
            continue
        score = (sum(n == sizes[0] for n in sizes) / len(sizes), sizes[0])
        if score > best_score:
            best, best_score = d, score
    return best


def csv_lines(raw: bytes) -> list[list[str]]:
    text = decode(raw)
    if "\0" in text:
        raise TableError("this is neither a CSV nor an .xlsx file")
    try:
        return [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter(text)) if any(c.strip() for c in r)]
    except csv.Error as exc:
        raise TableError(f"cannot read the CSV: {exc}") from None


def read(raw: bytes, decimal: str = "", sheet: str = "") -> Table:
    if len(raw) > MAX_BYTES:
        raise TableError("the file is larger than 200 MB")
    if xlsx.is_old_excel(raw):
        raise TableError("an old .xls file or one with a password: open it in Excel and save it as .xlsx without a password")
    tab, others = "", []
    if xlsx.is_xlsx(raw):
        try:
            lines, tab, tabs = xlsx.read(raw, sheet)
        except xlsx.XlsxError as exc:
            raise TableError(str(exc)) from None
        others = [n for n in tabs if n != tab]
    elif sheet:
        raise TableError("only an Excel file has sheets")
    else:
        lines = csv_lines(raw)
    if len(lines) < 2:
        raise TableError("the file needs a header row and at least one row of data")
    names: list[str] = []
    for i, cell in enumerate(lines[0], 1):
        name = " ".join("".join(c if c.isprintable() else " " for c in cell).split())[:80] or f"column {i}"
        base, n = name, 2
        while name in names:
            name, n = f"{base} ({n})", n + 1
        names.append(name)
    width, body = len(names), lines[1:]
    ragged = sum(len(r) != width for r in body)
    body = [[c.strip() for c in (r + [""] * width)[:width]] for r in body]
    duplicates = len(body) - len({tuple(r) for r in body})
    return Table([classify(n, [r[i] for r in body], decimal) for i, n in enumerate(names)], len(body), duplicates, ragged, tab, others)


def classify(name: str, cells: list[str], decimal: str = "") -> Column:
    filled = [c for c in cells if c.lower() not in EMPTY]
    missing, unique = len(cells) - len(filled), len(set(filled))
    if not filled:
        return Column(name, "empty", [None] * len(cells), missing)
    for kind, reader in (("date", dates), ("number", numbers)):
        parsed, notes = reader(filled, decimal)
        good = sum(p is not None for p in parsed)
        if good >= 0.9 * len(filled):
            found = iter(parsed)
            values = [next(found) if c.lower() not in EMPTY else None for c in cells]
            if kind == "number" and is_code(name, filled, unique):
                break
            return Column(name, kind, values, missing, len(filled) - good, unique, notes)
    values = [c if c.lower() not in EMPTY else None for c in cells]
    kind = "category" if unique <= 50 and (unique <= 12 or unique <= len(filled) / 2) else "text"
    return Column(name, kind, values, missing, 0, unique)


def is_code(name: str, filled: list[str], unique: int) -> bool:
    """Order numbers, phone numbers and postcodes are names made of digits: a sum of them means nothing."""
    if re.search(r"(^|[\s_-])(id|no|nr|kod|kodu|code|zip|phone|telefon|tel|numara|numarası)$", name.strip(), re.I):
        return True
    return any(re.fullmatch(r"0\d+", c) for c in filled) or (
        len(filled) > 20 and unique == len(filled) and all(PLAIN.fullmatch(c) for c in filled)
        and [int(c) for c in filled] == list(range(int(filled[0]), int(filled[0]) + len(filled))))


def numbers(cells: list[str], decimal: str = "") -> tuple[list, list]:
    """1.200,50 and 1,200.50 are read by the whole column, not by one cell: other rows settle what a lone 1.200 is."""
    bare = [MONEY.sub("", c) for c in cells]
    bare = ["-" + c[1:-1] if re.fullmatch(r"\([\d.,]+\)", c) else c for c in bare]   # (120) is -120 in accounting
    notes: list[str] = []
    if not decimal:
        votes: Counter = Counter()
        open_question = False
        for c in bare:
            seps = re.findall(r"[.,]", c)
            if len(set(seps)) == 2:
                votes[seps[-1]] += 1
            elif len(seps) > 1:
                votes["," if seps[0] == "." else "."] += 1
            elif seps and not re.fullmatch(r"[+-]?[1-9]\d{0,2}[.,]\d{3}", c):
                votes[seps[0]] += 1
            elif seps:
                open_question = True
        if votes:
            decimal = votes.most_common(1)[0][0]
        else:
            decimal = "," if any("." in c for c in bare) else "."
            if open_question:
                notes.append("thousands-guess")
    other = "." if decimal == "," else ","
    shape = re.compile(rf"[+-]?(?:\d+|\d{{1,3}}(?:{re.escape(other)}\d{{3}})+)?(?:{re.escape(decimal)}\d+)?")
    return [float(c.replace(other, "").replace(decimal, ".")) if len(c) < 40 and re.search(r"\d", c) and shape.fullmatch(c)
            else None for c in bare], notes


def dates(cells: list[str], _decimal: str = "") -> tuple[list, list]:
    parts = [DATE.fullmatch(c) for c in cells]
    if sum(p is not None for p in parts) < 0.9 * len(cells):
        return [None] * len(cells), []
    first = [int(p[1]) for p in parts if p and len(p[1]) <= 2]
    second = [int(p[3]) for p in parts if p and len(p[1]) <= 2]
    month_first = any(n > 12 for n in second) and not any(n > 12 for n in first)
    unsure = bool(first) and max(first) <= 12 and max(second) <= 12 and "/" in {p[2] for p in parts if p}
    out = []
    for p in parts:
        try:
            if p is None:
                out.append(None)
            elif len(p[1]) == 4:
                out.append(date(int(p[1]), int(p[3]), int(p[4])))
            else:
                d, m, y = int(p[1]), int(p[3]), int(p[4])
                if month_first:
                    d, m = m, d
                out.append(date(y + 2000 if len(p[4]) <= 2 else y, m, d))
        except ValueError:
            out.append(None)
    return out, ["day-first-guess"] if unsure else []


def outliers(values: list[float]) -> int:
    """Values far outside the middle half (3 x the interquartile range)."""
    if len(values) < 20:
        return 0
    q1, _, q3 = statistics.quantiles(values, n=4)
    span = 3 * (q3 - q1)
    return sum(v < q1 - span or v > q3 + span for v in values) if span else 0
