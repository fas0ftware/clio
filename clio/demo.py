"""A made-up café's sales, always the same (fixed seed)."""

from __future__ import annotations

import random
from datetime import date, timedelta


LAST_YEAR = (date(2025, 1, 1), date(2025, 12, 31), 11, ("Cold brew",))
THIS_YEAR = (date(2026, 1, 1), date(2026, 11, 18), 12, ("Orange juice",))


def csv_text(first: date = date(2025, 10, 1), last: date = date(2026, 11, 18), seed: int = 7, without: tuple = ()) -> str:
    rnd = random.Random(seed)   # nosec B311 - sample data, not a secret
    items = {"Filter coffee": 55, "Latte": 85, "Cold brew": 95, "Cheesecake": 140, "Sandwich": 160, "Tea": 35, "Beans 250 g": 320,
             "Cookie": 60, "Orange juice": 90, "Croissant": 75}
    lines = ["Order no;Date;Product;Channel;Quantity;Total"]
    day, n = first, 1000
    while day <= last:
        season = 1 + 0.35 * (day.month in (6, 7, 8)) + (day - date(2025, 10, 1)).days / 900
        for _ in range(int(rnd.gauss(5, 1.5) * season * (1.5 if day.weekday() > 4 else 1))):
            name = rnd.choices(list(items), [9, 10, 4, 5, 6, 5, 2, 5, 3, 6])[0]
            if name in without:
                continue
            qty = rnd.choices([1, 2, 3, 12], [70, 22, 7, 1])[0]
            channel = rnd.choices(["Shop", "Phone app", "Delivery", ""], [60, 25, 14, 1])[0]
            total = f"{items[name] * qty:,.2f}".translate(str.maketrans(",.", ".,"))
            lines.append(f"{n};{day:%d.%m.%Y};{name};{channel};{qty};{total}")
            n += 1
        day += timedelta(days=1)
    return "\n".join(lines) + "\n"
