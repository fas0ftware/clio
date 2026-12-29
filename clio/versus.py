"""Two files side by side: this year against last. Only dates that both files cover are added up."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .insight import TOP, Insight, after, start_of, step_for
from .table import Column, Table, TableError

EDGE = 3        # days without rows at an edge (a holiday, a short month) are not a missing part


@dataclass
class Pair:
    """One period or group: the new value, the old value."""
    label: object
    new: float
    old: float
    other: bool = False

    @property
    def change(self) -> float | None:
        return percent(self.new, self.old)


@dataclass
class Versus:
    new_values: list
    old_values: list
    new_span: tuple | None = None          # (first, last) day that was added up, as written in that file
    old_span: tuple | None = None
    left_out: tuple = (0, 0)               # rows outside the shared dates: (new, old)
    undated: tuple = (0, 0)                # rows without a readable date
    step: str = ""
    last_open: bool = False                # the last period is not covered to its end
    series: list = field(default_factory=list)    # Pair, label = (new period's first day, old period's first day)
    groups: list = field(default_factory=list)    # (name, [Pair])


def percent(new: float, old: float) -> float | None:
    return (new - old) / abs(old) * 100 if old else None


def years_later(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:                     # 29 February
        return d.replace(year=d.year + years, day=28)


def shift_for(new: tuple, old: tuple):
    """How a day in the old file finds its place in the new one: the same day some years on, else counted from the first day."""
    months = (new[0].year - old[0].year) * 12 + new[0].month - old[0].month
    years = round(months / 12)
    a, b = (years_later(d, years) for d in old)
    shared = (min(new[1], b) - max(new[0], a)).days + 1
    if shared * 2 >= min((new[1] - new[0]).days, (b - a).days) + 1:
        return (lambda d: years_later(d, years)), (lambda d: years_later(d, -years))
    gap = new[0] - old[0]
    return (lambda d: d + gap), (lambda d: d - gap)


def window(new: tuple, old: tuple) -> tuple[date, date]:
    """The days to add up. Edges that differ by a few days only are left as they are."""
    slack = timedelta(days=EDGE if min(new[1] - new[0], old[1] - old[0]).days >= 27 else 0)
    low = min(new[0], old[0]) if abs(new[0] - old[0]) <= slack else max(new[0], old[0])
    high = max(new[1], old[1]) if abs(new[1] - old[1]) <= slack else min(new[1], old[1])
    return low, high


def _same_column(old: Table, name: str, kinds: tuple, what: str) -> Column:
    c = old.column(name)
    if c.kind not in kinds:
        raise TableError(f"{c.name!r} in the older file is not {what}")
    return c


def _pairs(new_labels: list, new: list, old_labels: list, old: list) -> dict:
    sums: dict = defaultdict(lambda: ([], []))
    for side, (labels, amounts) in enumerate(((new_labels, new), (old_labels, old))):
        for label, a in zip(labels, amounts):
            if label is not None and a is not None:
                sums[label][side].append(a)
    return {k: (math.fsum(a), math.fsum(b)) for k, (a, b) in sums.items()}


def group_pairs(name: str, sums: dict, other: str) -> tuple[str, list[Pair]]:
    ranked = sorted((Pair(k, a, b) for k, (a, b) in sums.items()), key=lambda p: (-max(p.new, p.old), p.label))
    keep = len(ranked) if len(ranked) == TOP + 1 else TOP
    rest = ranked[keep:]
    if rest:
        ranked = [*ranked[:keep], Pair(other.format(n=len(rest)), math.fsum(p.new for p in rest), math.fsum(p.old for p in rest), True)]
    return name, ranked


def compare(new: Table, old: Table, found: Insight, by_hand: bool = False, other: str = "Other ({n})") -> Versus:
    """`found` is what was chosen in the new file; the older one must have the same columns. by_hand: the date column was named."""
    amounts = found.measure.values if found.measure else [1.0] * new.rows
    before = _same_column(old, found.measure.name, ("number",), "a number column").values if found.measure else [1.0] * old.rows
    days, days_before = found.when, None
    if days is not None:
        try:
            days_before = _same_column(old, days.name, ("date",), "a date column")
        except TableError:
            if by_hand:
                raise
    here, there = [True] * new.rows, [True] * old.rows
    v = Versus([], [])
    dated = days_before is not None and any(days.values) and any(days_before.values)
    if dated:
        a, b = ([d for d in c.values if d is not None] for c in (days, days_before))
        ranges = (min(a), max(a)), (min(b), max(b))
        if any(r[1].year > 9000 or r[0].year < 100 for r in ranges):
            raise TableError("a date is too far away to compare: " + ", ".join(str(d) for r in ranges for d in r))
        to_new, to_old = shift_for(*ranges)
        moved = [None if d is None else to_new(d) for d in days_before.values]
        low, high = window(ranges[0], (to_new(ranges[1][0]), to_new(ranges[1][1])))
        here = [d is not None and low <= d <= high for d in days.values]
        there = [d is not None and low <= d <= high for d in moved]
        v.undated = days.values.count(None), days_before.values.count(None)
        v.left_out = here.count(False) - v.undated[0], there.count(False) - v.undated[1]
        used = [d for d, ok in zip(days.values, here) if ok], [d for d, ok in zip(days_before.values, there) if ok]
        v.new_span, v.old_span = ((min(u), max(u)) if u else None for u in used)

    def kept(values, rows):
        return [x if ok else None for x, ok in zip(values, rows)]
    amounts, before = kept(amounts, here), kept(before, there)
    v.new_values, v.old_values = ([x for x in side if x is not None] for side in (amounts, before))
    if dated:
        v.step = step_for((high - low).days)
        sums = _pairs([None if d is None else start_of(d, v.step) for d in days.values], amounts,
                      [None if d is None else start_of(d, v.step) for d in moved], before)
        at, last = start_of(low, v.step), start_of(high, v.step)
        while at <= last:
            v.series.append(Pair((at, to_old(at)), *sums.get(at, (0.0, 0.0))))
            at = after(at, v.step)
        v.last_open = at - timedelta(days=1) > high
        if len(v.series) < 2:
            v.series = []
    for g in found.groups:
        try:
            labels = _same_column(old, g.name, ("category", "text"), "usable for groups")
        except TableError:
            continue
        v.groups.append(group_pairs(g.name, _pairs(new.column(g.name).values, amounts, labels.values, before), other))
    return v
