"""Choose what is worth showing, and add it up."""

from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .table import Column, Table, TableError

LIKELY = re.compile(r"total|toplam|amount|tutar|revenue|ciro|gelir|sales|satış|price|fiyat|cost|gider", re.I)
TOP = 8


@dataclass
class Series:
    step: str                      # day, week, month, quarter, year
    points: list                   # (first day of the period, value)
    change: float | None = None    # last complete period against the one before, in percent
    last_open: bool = False        # the data stops inside the last period


@dataclass
class Group:
    name: str
    bars: list                     # (label, value, is "other")
    hidden: int = 0


@dataclass
class Insight:
    measure: Column | None
    values: list
    series: Series | None = None
    when: Column | None = None
    groups: list = field(default_factory=list)
    histogram: list = field(default_factory=list)   # (low, high, count)


def start_of(d: date, step: str) -> date:
    if step == "day":
        return d
    if step == "week":
        return d - timedelta(days=d.weekday())
    month = {"month": d.month, "quarter": (d.month - 1) // 3 * 3 + 1, "year": 1}[step]
    return date(d.year, month, 1)


def after(d: date, step: str) -> date:
    if step in ("day", "week"):
        return d + timedelta(days=1 if step == "day" else 7)
    months = {"month": 1, "quarter": 3, "year": 12}[step]
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1)


def step_for(span: int) -> str:
    return "day" if span <= 45 else "week" if span <= 180 else "month" if span <= 1500 else "quarter" if span <= 5000 else "year"


def over_time(days: list, amounts: list) -> Series | None:
    known = [(d, a) for d, a in zip(days, amounts) if d is not None and a is not None]
    if not known:
        return None
    first, last = min(d for d, _ in known), max(d for d, _ in known)
    step = step_for((last - first).days)
    if last.year > 9000:
        return None
    sums: dict = defaultdict(list)
    for d, a in known:
        sums[start_of(d, step)].append(a)
    points, at = [], start_of(first, step)
    while at <= last:             # periods without rows are real zeros, not gaps to draw over
        points.append((at, math.fsum(sums.get(at, []))))
        at = after(at, step)
    if len(points) < 2:
        return None
    last_open = after(points[-1][0], step) - timedelta(days=1) > last
    full = [v for _, v in (points[:-1] if last_open else points)]
    if first > points[0][0]:
        full = full[1:]           # the first period may have started before the data
    change = (full[-1] - full[-2]) / abs(full[-2]) * 100 if len(full) > 1 and full[-2] else None
    return Series(step, points, change, last_open)


def by_group(labels: Column, amounts: list, other: str) -> Group:
    sums: dict = defaultdict(list)
    for label, a in zip(labels.values, amounts):
        if label is not None and a is not None:
            sums[label].append(a)
    ranked = sorted(((k, math.fsum(v)) for k, v in sums.items()), key=lambda x: (-x[1], x[0]))
    bars = [(k, v, False) for k, v in ranked[:TOP]]
    rest = ranked[TOP:]
    if len(rest) == 1:
        bars.append((*rest[0], False))
        rest = []
    if rest:
        bars.append((other.format(n=len(rest)), math.fsum(v for _, v in rest), True))
    return Group(labels.name, bars, len(rest))


def nice_step(span: float, count: int) -> float:
    rough = span / max(1, count)
    power = 10 ** math.floor(math.log10(rough))
    return next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= rough * 0.999)


def histogram(values: list[float]) -> list:
    low, high = min(values), max(values)
    if len(values) < 10 or low == high or len(set(values)) < 5:
        return []
    step = nice_step(high - low, 12)
    first = math.floor(low / step)
    count = math.floor(high / step) - first + 1
    counts = [0] * count
    for v in values:
        counts[min(count - 1, math.floor(v / step) - first)] += 1
    return [((first + i) * step, (first + i + 1) * step, n) for i, n in enumerate(counts)]


def analyse(table: Table, measure: str = "", when: str = "", by: list[str] | None = None, other: str = "Other ({n})") -> Insight:
    """Without a number column the report counts rows instead."""
    if measure:
        m = table.column(measure)
        if m.kind != "number":
            raise TableError(f"{m.name!r} is not a number column")
    else:
        found = table.of("number")
        m = next((c for c in reversed(found) if LIKELY.search(c.name)), found[-1] if found else None)
    amounts = m.values if m else [1.0] * table.rows
    d = table.column(when) if when else next(iter(table.of("date")), None)
    if d is not None and d.kind != "date":
        raise TableError(f"{d.name!r} is not a date column")
    if by:
        groups = [table.column(n) for n in by]
        for g in groups:
            if g.kind not in ("category", "text"):
                raise TableError(f"{g.name!r} cannot be used for groups")
    else:
        groups = [c for c in table.of("category") if c.unique > 1][:4]
    known = [v for v in amounts if v is not None]
    return Insight(m, known, over_time(d.values, amounts) if d else None, d,
                   [by_group(g, amounts, other) for g in groups], histogram(known) if m and known else [])


def numbers_of(values: list[float]) -> dict:
    return {"sum": math.fsum(values), "mean": statistics.fmean(values), "median": statistics.median(values),
            "min": min(values), "max": max(values)}
