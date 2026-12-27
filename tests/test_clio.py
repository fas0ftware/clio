import io
import re
import zipfile
from datetime import date
from xml.etree import ElementTree

import pytest

from clio import __main__ as cli
from clio import demo, xlsx
from clio.insight import after, analyse, histogram, over_time
from clio.render import Report
from clio.table import TableError, classify, numbers, outliers, read
from clio.words import WORDS


def nums(*cells, decimal=""):
    return numbers(list(cells), decimal)[0]


def test_numbers_are_read_by_the_whole_column():
    assert nums("1.200", "12,50") == [1200, 12.5]
    assert nums("1,200", "12.50") == [1200, 12.5]
    assert nums("1.234.567", "5") == [1234567, 5]
    assert nums("₺1.200,50", "300 TL", "%5", "(120)", "-7") == [1200.5, 300, 5, -120, -7]
    assert nums("0.125", "2.500") == [0.125, 2.5]
    assert numbers(["1.200", "3.400"]) == ([1200, 3400], ["thousands-guess"])
    assert nums("1.200", decimal=".") == [1.2]
    assert nums("1,2,3", "abc", "1e5", "--1", ".", "12.34,5") == [None] * 6


@pytest.mark.parametrize("cells,want", [
    (["2026-02-01", "2026-02-28 14:30"], [date(2026, 2, 1), date(2026, 2, 28)]),
    (["01.02.2026", "3.4.26"], [date(2026, 2, 1), date(2026, 4, 3)]),
    (["01/31/2026", "02/03/2026"], [date(2026, 1, 31), date(2026, 2, 3)]),
    (["31/01/2026", "02/03/2026"], [date(2026, 1, 31), date(2026, 3, 2)])])
def test_dates(cells, want):
    c = classify("d", cells)
    assert (c.kind, c.values) == ("date", want)


def test_kinds():
    assert classify("Order no", ["1001", "1005"]).kind == "category", "a sum of order numbers means nothing"
    assert classify("x", [str(i) for i in range(100, 130)]).kind == "text"
    assert classify("Postcode", ["06100", "35000"]).kind == "category"
    assert classify("x", ["", "N/A"]).kind == "empty"
    c = classify("x", ["5"] * 19 + ["five", ""])
    assert (c.kind, c.odd, c.missing) == ("number", 1, 1)


@pytest.mark.parametrize("raw", ["Şehir;Tutar\nİzmir;5\nAğrı;7\n".encode("cp1254"), "Şehir\tTutar\r\nİzmir\t5\r\nAğrı\t7".encode("utf-8-sig"),
                                 "Şehir|Tutar\nİzmir|5\n\nAğrı|7\n".encode("utf-16")])
def test_encodings_and_separators(raw):
    t = read(raw)
    assert [c.name for c in t.columns] == ["Şehir", "Tutar"] and t.columns[0].values == ["İzmir", "Ağrı"] and t.columns[1].values == [5, 7]


def test_broken_rows_are_counted():
    t = read(b'a,a,\n1,x,"line\nbreak"\n1,x,"line\nbreak"\n2\n3,y,z,extra\n')
    assert [c.name for c in t.columns] == ["a", "a (2)", "column 3"]
    assert (t.rows, t.duplicates, t.ragged) == (4, 1, 2)


@pytest.mark.parametrize("raw", [b"", b"only,a,header\n", b"PK\x03\x04\0\0"])
def test_unusable_files_are_refused(raw):
    with pytest.raises(TableError):
        read(raw)


def test_time_has_no_holes_and_compares_full_periods():
    days = [date(2026, 1, 1), date(2026, 2, 10), date(2026, 4, 3), date(2026, 5, 31), date(2026, 6, 30), date(2026, 7, 2)]
    s = over_time(days, [10, 20, 40, 50, 75, 1])
    assert s.step == "month" or s.step == "week"
    s = over_time(days + [date(2025, 9, 1)], [10, 20, 40, 50, 75, 1, 5])
    assert s.step == "month" and dict(s.points)[date(2026, 3, 1)] == 0
    assert s.last_open and s.change == 50, "July has only started: June is compared with May"
    assert after(date(2026, 12, 1), "quarter") == date(2027, 3, 1)


def test_groups_fold_and_keep_the_total():
    raw = "g,v\n" + "".join(f"g{i},{i}\n" * 2 for i in range(12))
    g = analyse(read(raw.encode()), other="Other ({n})").groups[0]
    assert len(g.bars) == 9 and g.bars[-1][0] == "Other (4)" and sum(v for _, v, _ in g.bars) == 132


def test_histogram_counts_everything():
    values = [float(v) for v in range(-7, 94)] + [93.0]
    bins = histogram(values)
    assert sum(n for *_, n in bins) == len(values) and bins[0][0] <= -7 and bins[-1][1] >= 93
    assert histogram([1.0] * 50) == []
    assert outliers([float(i % 10) for i in range(100)] + [500.0]) == 1


def test_choosing_columns():
    t = read(b"when,price,qty,kind\n2026-01-01,5,1,a\n2026-01-03,6,2,b\n")
    assert analyse(t).measure.name == "price" and analyse(t, "QTY").values == [1, 2]
    for bad in ({"measure": "kind"}, {"measure": "none"}, {"when": "qty"}, {"by": ["qty"]}):
        with pytest.raises(TableError):
            analyse(t, **bad)


def charts(page):
    return [ElementTree.fromstring(s) for s in re.findall(r"<svg.*?</svg>", page, re.S)]


@pytest.mark.parametrize("lang", ["en", "tr"])
def test_report_is_complete_and_well_formed(lang):
    t = read(demo.csv_text().encode())
    page = Report(t, analyse(t), "cafe.csv", lang=lang).html()
    assert len(charts(page)) == 4 and "nan" not in page.lower().split("<style>")[0]
    assert "http" not in page.replace("http-equiv", ""), "nothing is loaded from anywhere"
    assert WORDS["en"].keys() == WORDS["tr"].keys()


def test_hostile_cells_stay_text():
    x = '"<img src=x onerror=alert(1)>"'
    t = read(f"{x},v\n{x},1\nb,2\n".encode())
    page = Report(t, analyse(t), "<b>.csv", title="</title><script>").html()
    assert "<img" not in page and page.count("<script") == 1 and "<b>.csv" not in page
    charts(page)


@pytest.mark.parametrize("raw", ["v\n0\n0\n", "k,v\na,-5\nb,3\n", "k,v\na,-5\nb,-3\n", "k\na\nb\n", "d\n2026-01-01\n2026-01-09\n",
                                 "d,v\n2026-01-01,-5\n2026-01-09,-2\n", "v\n" + "\n".join(str(i * 1e-7)[:12] for i in range(1)) + "\n1\n",
                                 "a,b\n,\n-,x\n", "d,v\n0001-01-01,1\n9999-12-31,2\n"])
def test_awkward_tables_still_make_a_report(raw):
    t = read(raw.encode())
    charts(Report(t, analyse(t), "x.csv").html())


def test_command_line(tmp_path, capsys):
    f = tmp_path / "s.csv"
    f.write_text("a,b\nx,1\ny,2\n")
    assert cli.main([str(f), "--lang", "tr"]) == 0 and "satır" in (tmp_path / "s.html").read_text()
    assert cli.main([str(f), "-o", str(f)]) == 1 and f.read_text().startswith("a,b")
    assert cli.main([str(tmp_path / "none.csv")]) == 1
    with pytest.raises(SystemExit):
        cli.main([])


# --- Excel -----------------------------------------------------------------------
def excel(sheets, shared=(), styles=(0, 14, 164, 2), book="", extra=None, strict=False):
    """A small .xlsx: sheets is [(name, sheetData XML, state)]."""
    rel = "http://purl.oclc.org/ooxml/officeDocument/relationships" if strict else "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    main = "http://purl.oclc.org/ooxml/spreadsheetml/main" if strict else "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    pack = "http://schemas.openxmlformats.org/package/2006/relationships"
    parts = {
        "_rels/.rels": f'<Relationships xmlns="{pack}"><Relationship Id="r1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{rel}">{book}<sheets>' + "".join(
            f'<sheet name="{n}" sheetId="{i}" r:id="s{i}"{" state=" + chr(34) + st + chr(34) if st else ""}/>' for i, (n, _, st) in enumerate(sheets, 1)) + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{pack}">' + "".join(
            f'<Relationship Id="s{i}" Type="{rel}/worksheet" Target="{"/xl/" if i % 2 else ""}worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
            + f'<Relationship Id="x" Type="{rel}/sharedStrings" Target="sharedStrings.xml"/><Relationship Id="y" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst xmlns="{main}">' + "".join(f"<si>{s}</si>" for s in shared) + "</sst>",
        "xl/styles.xml": f'<styleSheet xmlns="{main}"><numFmts><numFmt numFmtId="164" formatCode="dd\\.mm\\.yyyy hh:mm"/></numFmts><cellStyleXfs><xf numFmtId="14"/></cellStyleXfs><cellXfs>'
            + "".join(f'<xf numFmtId="{n}"/>' for n in styles) + "</cellXfs></styleSheet>",
        **{f"xl/worksheets/sheet{i}.xml": f'<worksheet xmlns="{main}"><sheetData>{d}</sheetData></worksheet>' for i, (_, d, _) in enumerate(sheets, 1)},
        **(extra or {})}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return out.getvalue()


SALES = ('<row r="2"><c r="B2" t="inlineStr"><is><t>Satış raporu</t></is></c></row>'
         '<row r="4"><c r="B4" t="s"><v>0</v></c><c r="C4" t="s"><v>1</v></c><c r="D4" t="inlineStr"><is><t>Tutar</t></is></c></row>'
         '<row r="5"><c r="B5" s="1"><v>46387</v></c><c r="C5" t="s"><v>2</v></c><c r="D5"><f>1+1</f><v>1.234</v></c></row>'
         '<row r="6"><c r="B6" s="2"><v>46388.4375</v></c><c r="D6"><v>2.5E3</v></c></row>'
         '<row r="7"/><row r="8"><c r="B8" s="1"><v>46389</v></c><c r="C8" t="str"><v>Çay</v></c><c r="D8" t="e"><v>#DIV/0!</v></c></row>')
WORDS_IN = ("<t>Tarih</t>", "<t>Ürün</t>", "<r><t>Kah</t></r><r><t>ve</t></r><rPh><t>no</t></rPh>")


@pytest.mark.parametrize("strict", [False, True])
def test_excel_sheet(strict):
    t = read(excel([("Boş", "", ""), ("Gizli", SALES, "hidden"), ("Satış", SALES, ""), ("Öbür", SALES, "")], WORDS_IN, strict=strict))
    assert (t.sheet, t.other_sheets, t.rows, t.ragged) == ("Satış", ["Boş", "Öbür"], 3, 0)
    assert [(c.name, c.kind) for c in t.columns] == [("Tarih", "date"), ("Ürün", "category"), ("Tutar", "number")]
    assert t.columns[0].values == [date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)]
    assert t.columns[1].values == ["Kahve", None, "Çay"]
    assert t.columns[2].values == [1.234, 2500, None], "1.234 from a number cell is not 1,234"


def test_excel_details():
    old = excel([("a", '<row><c t="inlineStr"><is><t>d</t></is></c><c t="inlineStr"><is><t>n</t></is></c></row><row><c s="1"><v>0</v></c><c><v>1</v></c></row>', "")],
                book='<workbookPr date1904="1"/>')
    assert read(old).columns[0].values == [date(1904, 1, 1)], "Excel for Mac once counted from 1904"
    assert [xlsx.is_date_format(f) for f in ("yyyy-mm-dd", 'd" gün"', "[$-41F]d mmmm yyyy", "h:mm", '0.00" days"', "[Red]0.00", "General")] == [True] * 3 + [False] * 4
    assert [xlsx._number(v, False, None) for v in ("12", "0.1", "-3.50", "1e-7", "0.30000000000000004", "x")] == ["12", "0.1", "-3.5", "0.0000001", "0.3", "x"]
    with pytest.raises(TableError, match="there are: a"):
        read(old, sheet="b")
    with pytest.raises(TableError, match="only an Excel"):
        read(b"a,b\n1,2\n", sheet="b")
    with pytest.raises(TableError, match="old .xls"):
        read(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600)


def test_hostile_excel(monkeypatch):
    bomb = '<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><worksheet><sheetData><row><c t="str"><v>&b;</v></c></row></sheetData></worksheet>'
    with pytest.raises(TableError, match="document type"):
        read(excel([("a", "", "")], extra={"xl/worksheets/sheet1.xml": bomb}))
    good = excel([("a", SALES, "")], WORDS_IN)
    for bad in (excel([("a", '<row><c r="ZZZZZZ1"><v>1</v></c></row>', "")]), excel([("a", '<row><c s="x"><v>1</v></c></row>', "")]),
                excel([("a", SALES, "hidden")], WORDS_IN), good[:len(good) // 2]):
        with pytest.raises(TableError):
            read(bad)
    for i in range(0, len(good), 7):       # one damaged byte: a table or a plain error, never a crash
        try:
            read(good[:i] + bytes([good[i] ^ 0x55]) + good[i + 1:])
        except TableError:
            pass
    monkeypatch.setattr(xlsx, "MAX_XML", 500)
    with pytest.raises(TableError, match="too large"):
        read(good)


def test_excel_on_the_command_line(tmp_path, capsys):
    f = tmp_path / "s.xlsx"
    f.write_bytes(excel([("Ocak", SALES, ""), ("Şubat", SALES, "")], WORDS_IN))
    assert cli.main([str(f), "--sheet", "şubat", "--lang", "tr"]) == 0
    assert "also there: Ocak" in capsys.readouterr().out and "s.xlsx (Şubat)" in (tmp_path / "s.html").read_text()
