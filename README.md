# Clio

![Version](https://img.shields.io/badge/version-0.2.0-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

One CSV or Excel file in, one readable report out: a single HTML file with charts that opens anywhere, offline.
Named after the muse of history. English and Turkish.

![A report about a made-up café](docs/report.png)

*The café's sales are made up (`--demo`).*

## Start

```sh
git clone https://github.com/fas0ftware/clio && cd clio
python3 -m clio --demo                       # writes clio-demo.html
python3 -m clio sales.csv                    # writes sales.html
python3 -m clio sales.xlsx --sheet 2026      # Excel: one sheet (default: the first one with cells)
python3 -m clio sales.csv --measure Total --date Date --by Product --by City --lang tr
```

Without options it picks the likeliest number, the first date and up to four groups.

## What it works out by itself

- **Encoding and separator**: UTF-8, UTF-16 or Turkish Windows; comma, semicolon, tab or `|`.
- **Numbers**: `1.200,50` and `1,200.50` are told apart by the whole column. When nothing settles what a lone `1.200`
  means, the report says how it was read, and `--decimal` changes it.
- **Dates**: `2026-12-31`, `31.12.2026`, `12/31/2026`; an ambiguous column is read day first, and the report says so.
- **Excel** (`.xlsx`): dates and numbers by the cell's own format, the saved result of formulas, a title above the table
  skipped, hidden sheets left alone. No Excel and no extra package needed. Old `.xls` files must be saved as `.xlsx`.
- **Codes are not numbers**: order numbers, phone numbers and postcodes are never added up.

## What is in the report

- Totals, average, median, and the last *complete* month against the one before, so a half month never looks like a crash.
- The main number over time (days to years, by the length of the data; empty periods are shown as zero).
- The biggest groups, the rest folded into "Other", so the total stays right.
- How the values are spread.
- The data itself: missing cells, copied rows, broken rows, cells that could not be read, values far from the rest.

Every chart shows its values on hover and with the keyboard, and has a table under it. Light and dark follow the reader's system.

## Safe to send

The file loads nothing from the internet, and a Content-Security-Policy allows only its own script (by hash). Cells are
escaped, so a file with HTML inside stays text. The report holds totals and group names, not the rows.

## Tests

```sh
pip install -r requirements-dev.txt
python -m pytest -q
```

## Roadmap

- Two files side by side: this year against last.

## Changes

- **0.2.0** – Excel files. Checked against files written by LibreOffice, openpyxl and XlsxWriter: the same table as the CSV.
- **0.1.0** – First version.

## License

MIT
