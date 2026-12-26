"""Every word of the report, in English and Turkish."""

WORDS = {
    "en": {"rows": "rows", "sum": "total", "mean": "average", "median": "median", "count": "Rows", "change": "last full {step}",
           "over": "{m} by {step}", "by": "{m} by {g}", "spread": "How {m} is spread", "spread_sub": "number of rows in each range",
           "day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year", "open": "The last {step} is not complete yet.",
           "other": "Other ({n})", "table": "Show the numbers", "quality": "The data itself", "column": "Column", "kind": "Holds",
           "missing": "Missing", "unique": "Different", "remark": "Remarks", "number": "numbers", "date": "dates", "category": "groups",
           "text": "text", "empty": "nothing", "duplicates": "{n} rows are exact copies of another row.", "ragged": "{n} rows have too few or too many cells.",
           "clean": "No copied or broken rows.", "odd": "{n} cells could not be read and were left out", "outliers": "{n} values far from the rest",
           "thousands-guess": "a value like 1.200 was read as one thousand two hundred (change with --decimal)",
           "day-first-guess": "read as day/month/year", "made": "Made with Clio from {f}", "from": "from", "to": "to", "range": "Range"},
    "tr": {"rows": "satır", "sum": "toplam", "mean": "ortalama", "median": "ortanca", "count": "Satır sayısı", "change": "son tam {step}",
           "over": "{m}, {step} bazında", "by": "{g} bazında {m}", "spread": "{m} dağılımı", "spread_sub": "her aralıktaki satır sayısı",
           "day": "gün", "week": "hafta", "month": "ay", "quarter": "çeyrek", "year": "yıl", "open": "Son {step} henüz tamamlanmadı.",
           "other": "Diğer ({n})", "table": "Sayıları göster", "quality": "Verinin kendisi", "column": "Sütun", "kind": "İçerik",
           "missing": "Eksik", "unique": "Farklı", "remark": "Notlar", "number": "sayı", "date": "tarih", "category": "grup",
           "text": "metin", "empty": "boş", "duplicates": "{n} satır başka bir satırın birebir kopyası.", "ragged": "{n} satırda eksik ya da fazla hücre var.",
           "clean": "Kopya ya da bozuk satır yok.", "odd": "{n} hücre okunamadı ve hesaba katılmadı", "outliers": "{n} değer diğerlerinden çok uzakta",
           "thousands-guess": "1.200 gibi bir değer bin iki yüz olarak okundu (--decimal ile değişir)",
           "day-first-guess": "gün/ay/yıl olarak okundu", "made": "Clio ile {f} dosyasından hazırlandı", "from": "ilk", "to": "son", "range": "Aralık"},
}
