"""The report: one HTML file that needs nothing else, with charts drawn as SVG."""

from __future__ import annotations

import base64
import hashlib
import math
from html import escape

from .insight import Insight, nice_step, numbers_of
from .table import Table, outliers
from .words import WORDS

CSS = """
:root{color-scheme:light;--bg:#fff;--card:#fff;--ink:#191919;--mute:#666;--line:#e2e2e2;--s1:#257de0;--rest:#9a9a9a}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#111;--card:#191919;--ink:#efefef;--mute:#9c9c9c;--line:#333;--s1:#338ced;--rest:#777}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Poppins,system-ui,sans-serif}
main{max-width:70rem;margin:0 auto;padding:2rem 1.25rem}h1{margin:0;font-size:1.8rem;overflow-wrap:anywhere}h2{margin:0;font-size:1.05rem;overflow-wrap:anywhere}
p{margin:.2rem 0}.mute{color:var(--mute);font-size:.88rem}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.8rem;margin:1.5rem 0}
.kpi,section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:1rem 1.2rem;min-width:0}
.kpi b{display:block;font-size:1.65rem;line-height:1.25;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(27rem,100%),1fr));gap:.8rem}.wide{grid-column:1/-1}
svg{display:block;width:100%;height:auto;margin-top:.8rem;overflow:visible}svg text{fill:var(--mute);font-size:12px}svg .v{fill:var(--ink)}
.g{stroke:var(--line)}.l{fill:none;stroke:var(--s1);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.a{fill:var(--s1);opacity:.1}
.b{fill:var(--s1)}.r{fill:var(--rest)}.dot{fill:var(--s1);stroke:var(--card);stroke-width:2}.hit{fill:transparent;outline:none}
.x{stroke:none}.hit:hover+.x,.hit:focus+.x{stroke:var(--mute)}.hit:hover+.b,.hit:focus+.b,.hit:hover+.r,.hit:focus+.r{opacity:.75}
details{margin-top:.7rem}summary{cursor:pointer;color:var(--mute);font-size:.88rem}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.88rem}th,td{text-align:left;padding:.4rem .6rem;border-top:1px solid var(--line);vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.chart{overflow-x:auto}.wide .chart svg{min-width:44rem}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);border-radius:8px;padding:.35rem .6rem;font-size:.82rem;max-width:18rem}#tip b{display:block}
@media print{section,.kpi{break-inside:avoid}details{display:none}}
"""
JS = """
const tip=document.getElementById("tip");
function show(t,x,y){tip.replaceChildren();const b=document.createElement("b");b.textContent=t.dataset.v;tip.append(b,t.dataset.k);tip.hidden=false;
const w=tip.offsetWidth,h=tip.offsetHeight;tip.style.left=Math.max(4,Math.min(x+12,innerWidth-w-4))+"px";tip.style.top=(y-h-10<4?y+14:y-h-10)+"px"}
for(const t of document.querySelectorAll(".hit")){t.addEventListener("pointermove",e=>show(t,e.clientX,e.clientY));
t.addEventListener("pointerleave",()=>{tip.hidden=true});t.addEventListener("blur",()=>{tip.hidden=true});
t.addEventListener("focus",()=>{const r=t.getBoundingClientRect();show(t,r.left+r.width/2,r.top+20)})}
"""


class Report:
    def __init__(self, table: Table, insight: Insight, source: str, title: str = "", lang: str = "en"):
        self.t, self.i, self.lang, self.w = table, insight, lang, WORDS[lang]
        self.source, self.title = source, title or source
        self.measure = insight.measure.name if insight.measure else self.w["count"]

    # ---------- numbers and dates ----------
    def num(self, v: float, digits: int | None = None) -> str:
        if digits is None:
            digits = 0 if v == int(v) or abs(v) >= 1000 else 2
        text = f"{v:,.{digits}f}"
        text = "0" if text in ("-0", "-0.00") else text
        return text.translate(str.maketrans(",.", ".,")) if self.lang == "tr" else text

    def short(self, v: float) -> str:
        for size, en, tr in ((1e9, "B", " Mr"), (1e6, "M", " Mn"), (1e4, "K", " B")):
            if abs(v) >= size:
                size = 1e3 if size == 1e4 else size
                x = v / size
                return self.num(x, 0 if x == int(x) or abs(x) >= 100 else 1) + (tr if self.lang == "tr" else en)
        return self.num(v)

    def period(self, d, step: str) -> str:
        if step == "month":
            return d.strftime("%m.%Y" if self.lang == "tr" else "%Y-%m")
        if step == "quarter":
            return f"{d.year} {'Ç' if self.lang == 'tr' else 'Q'}{(d.month - 1) // 3 + 1}"
        if step == "year":
            return str(d.year)
        return d.strftime("%d.%m.%Y" if self.lang == "tr" else "%Y-%m-%d")

    # ---------- charts ----------
    def scale(self, low: float, high: float, count: int = 4) -> list[float]:
        """Clean tick values that always include zero."""
        low, high = min(0.0, low), max(0.0, high)
        if low == high:
            high = 1.0
        step = nice_step(high - low, count)
        return [k * step for k in range(math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9) + 1)]

    def frame(self, ticks, y, left, right) -> str:
        return "".join(f'<line class="g" x1="{left}" x2="{right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                       f'<text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{self.short(v)}</text>' for v in ticks)

    def line(self) -> str:
        s = self.i.series
        w, h, left, right, top, bottom = 1000, 260, 58, 950, 22, 226
        ticks = self.scale(min(v for _, v in s.points), max(v for _, v in s.points))

        def y(v):
            return bottom - (v - ticks[0]) / (ticks[-1] - ticks[0]) * (bottom - top)
        gap = (right - left) / (len(s.points) - 1)
        xy = [(left + i * gap, y(v)) for i, (_, v) in enumerate(s.points)]
        path = " ".join(f"{x:.1f},{yy:.1f}" for x, yy in xy)
        every = max(1, math.ceil(len(xy) / 9))
        labels = "".join(f'<text x="{xy[i][0]:.1f}" y="{h - 12}" text-anchor="middle">{self.period(s.points[i][0], s.step)}</text>'
                         for i in range(0, len(xy), every))
        hits = "".join(self.hit(x - gap / 2, top, gap, bottom - top, self.num(v), self.period(d, s.step))
                       + f'<line class="x" x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{bottom}"/>'
                       for (x, _), (d, v) in zip(xy, s.points))
        ex, ey = xy[-1]
        return (f'<svg viewBox="0 0 {w} {h}">{self.frame(ticks, y, left, right)}'
                f'<polygon class="a" points="{left},{y(0):.1f} {path} {right},{y(0):.1f}"/>{labels}{hits}'
                f'<polyline class="l" points="{path}" pointer-events="none"/><circle class="dot" cx="{ex:.1f}" cy="{ey:.1f}" r="5" pointer-events="none"/>'
                f'<text class="v" x="{ex + 9:.1f}" y="{ey + 4:.1f}">{self.short(s.points[-1][1])}</text></svg>')

    def hit(self, x, y, w, h, value: str, label: str) -> str:
        v, k = escape(value), escape(label)
        return (f'<rect class="hit" tabindex="0" role="img" aria-label="{k}: {v}" data-v="{v}" data-k="{k}" '
                f'x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"/>')

    def bars(self, group) -> str:
        w, row, left, right = 560, 32, 170, 480
        low, high = min(0.0, *(v for _, v, _ in group.bars)), max(0.0, *(v for _, v, _ in group.bars))
        if low < 0:
            left += 60             # room for the value beside a bar that points left
        unit = (right - left) / ((high - low) or 1)
        zero = left - low * unit
        out = []
        for i, (label, v, other) in enumerate(group.bars):
            yy, size = i * row + 6, max(1.5, abs(v) * unit)
            r = min(4, size)
            if v >= 0:
                d = f"M{zero:.1f} {yy}h{size - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{20 - 2 * r:.1f}q0 {r:.1f} {-r:.1f} {r:.1f}h{r - size:.1f}z"
                at, anchor = zero + size + 7, "start"
            else:
                d = f"M{zero:.1f} {yy}h{r - size:.1f}q{-r:.1f} 0 {-r:.1f} {r:.1f}v{20 - 2 * r:.1f}q0 {r:.1f} {r:.1f} {r:.1f}h{size - r:.1f}z"
                at, anchor = zero - size - 7, "end"
            short = label if len(label) <= 22 else label[:21] + "…"
            out.append(f'<text x="160" y="{yy + 14}" text-anchor="end" class="v">{escape(short)}</text>'
                       + self.hit(0, i * row, w, row, self.num(v), label) + f'<path class="{"r" if other else "b"}" d="{d}" pointer-events="none"/>'
                       f'<text x="{at:.1f}" y="{yy + 14}" text-anchor="{anchor}">{self.short(v)}</text>')
        height = len(group.bars) * row
        return (f'<svg viewBox="0 0 {w} {height + 2}">{"".join(out)}'
                f'<line class="g" x1="{zero:.1f}" x2="{zero:.1f}" y1="0" y2="{height}"/></svg>')

    def columns(self) -> str:
        bins = self.i.histogram
        w, h, left, right, top, bottom = 560, 250, 50, 550, 12, 214
        ticks = [t for t in self.scale(0, max(n for *_, n in bins)) if t == int(t)]

        def y(v):
            return bottom - v / ticks[-1] * (bottom - top)
        gap = (right - left) / len(bins)
        out, every = [], max(1, math.ceil(len(bins) / 6))
        for i, (a, b, n) in enumerate(bins):
            x, size = left + i * gap + 1, bottom - y(n)
            r = min(4.0, size)
            wide = gap - 2
            out.append(self.hit(x - 1, top, gap, bottom - top, f"{self.num(n)} {self.w['rows']}", f"{self.num(a)} – {self.num(b)}"))
            out.append(f'<path class="b" pointer-events="none" d="M{x:.1f} {bottom}v{r - size:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{wide - 2 * r:.1f}'
                       f'q{r:.1f} 0 {r:.1f} {r:.1f}v{size - r:.1f}z"/>' if n else "")
            if i % every == 0:
                out.append(f'<text x="{x - 1:.1f}" y="{bottom + 18}" text-anchor="middle">{self.short(a)}</text>')
        return f'<svg viewBox="0 0 {w} {h}">{self.frame(ticks, y, left, right)}{"".join(out)}</svg>'

    # ---------- page ----------
    def card(self, title: str, chart: str, rows: list, heads: tuple, note: str = "", wide: bool = False) -> str:
        body = "".join(f'<tr><td>{escape(a)}</td><td class="n">{escape(b)}</td></tr>' for a, b in rows)
        return (f'<section{" class=wide" if wide else ""}><h2>{escape(title)}</h2>{f"<p class=mute>{escape(note)}</p>" if note else ""}<div class="chart">{chart}</div>'
                f'<details><summary>{self.w["table"]}</summary><div class="scroll"><table><thead><tr><th>{escape(heads[0])}</th>'
                f'<th class="n">{escape(heads[1])}</th></tr></thead><tbody>{body}</tbody></table></div></details></section>')

    def kpis(self) -> str:
        w = self.w
        items = [(self.num(self.t.rows), w["rows"])]
        if self.i.measure and self.i.values:
            n = numbers_of(self.i.values)
            items += [(self.short(n["sum"]), f"{self.measure}: {w['sum']}"), (self.short(n["mean"]), w["mean"]), (self.short(n["median"]), w["median"])]
        s = self.i.series
        if s and s.change is not None:
            arrow = "▲" if s.change > 0 else "▼" if s.change < 0 else "="
            items.append((f"{arrow} {self.num(abs(s.change), 1)}%", w["change"].format(step=w[s.step])))
        return "".join(f'<div class="kpi"><b>{escape(v)}</b><span class="mute">{escape(k)}</span></div>' for v, k in items)

    def quality(self, wide: bool) -> str:
        w, t = self.w, self.t
        notes = [w[k].format(n=self.num(n)) for k, n in (("duplicates", t.duplicates), ("ragged", t.ragged)) if n] or [w["clean"]]
        rows = []
        for c in t.columns:
            remarks = [w[n] for n in c.notes]
            if c.odd:
                remarks.append(w["odd"].format(n=self.num(c.odd)))
            known = [v for v in c.values if v is not None]
            if c.kind == "number" and (far := outliers(known)):
                remarks.append(w["outliers"].format(n=self.num(far)))
            if c.kind == "date" and known:
                remarks.insert(0, f"{self.period(min(known), 'day')} – {self.period(max(known), 'day')}")
            rows.append(f'<tr><td>{escape(c.name)}</td><td>{w[c.kind]}</td><td class="n">{self.num(c.missing)}</td>'
                        f'<td class="n">{self.num(c.unique)}</td><td>{escape("; ".join(remarks))}</td></tr>')
        return (f'<section{" class=wide" if wide else ""}><h2>{w["quality"]}</h2><p class="mute">{escape(" ".join(notes))}</p><div class="scroll"><table><thead><tr>'
                f'<th>{w["column"]}</th><th>{w["kind"]}</th><th class="n">{w["missing"]}</th><th class="n">{w["unique"]}</th><th>{w["remark"]}</th>'
                f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>')

    def html(self) -> str:
        w, i, cards = self.w, self.i, []
        if i.series:
            s = i.series
            cards.append(self.card(w["over"].format(m=self.measure, step=w[s.step]), self.line(),
                                   [(self.period(d, s.step), self.num(v)) for d, v in s.points], (w[s.step], self.measure),
                                   w["open"].format(step=w[s.step]) if s.last_open else "", True))
        for g in i.groups:
            if g.bars:
                cards.append(self.card(w["by"].format(m=self.measure, g=g.name), self.bars(g),
                                       [(k, self.num(v)) for k, v, _ in g.bars], (g.name, self.measure)))
        if i.histogram:
            cards.append(self.card(w["spread"].format(m=self.measure), self.columns(),
                                   [(f"{self.num(a)} – {self.num(b)}", self.num(n)) for a, b, n in i.histogram], (w["range"], w["rows"]), w["spread_sub"]))
        digest = base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()   # only this one script may run
        return (f'<!doctype html>\n<html lang="{self.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'sha256-{digest}\'">'
                f"<title>{escape(self.title)}</title><style>{CSS}</style></head><body><main><h1>{escape(self.title)}</h1>"
                f'<p class="mute">{escape(w["made"].format(f=self.source))}</p><div class="kpis">{self.kpis()}</div>'
                f'<div class="grid">{"".join(cards)}{self.quality((len(cards) - bool(i.series)) % 2 == 0)}</div></main><div id="tip" hidden></div><script>{JS}</script></body></html>')
