"""米国の一次統計を取得して data/raw/us/ に保存する。

- BEA NIPA 年次一括ファイル（NipaDataA.txt, SeriesRegister.txt）から必要系列だけ抜き出す
- FRED: CPI-U（CPIAUCSL, 月次）、1人当たり可処分所得（A229RC0, 月次）
- CMS National Health Expenditure（NHE）: 表 5-2・5-6（sponsor 別）と型・財源別 CSV
"""
from __future__ import annotations

import csv
import io
import zipfile

import sys, pathlib  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, get, save

OUT = RAW / "us"

NIPA_SERIES = {
    "B230RC": "Population (midperiod, thousands)",
    "A065RC": "Personal income",
    "W055RC": "Personal current taxes",
    "A067RC": "Disposable personal income",
    "A229RC": "DPI per capita, current dollars",
    "B228RC": "Employee and self-employed contributions for government social insurance",
    "A061RC": "Contributions for government social insurance, domestic",
    "DPCERC": "Personal consumption expenditures",
    "DTFDRC": "Food and nonalcoholic beverages purchased for off-premises consumption",
    "DFXARC": "Food and beverages purchased for off-premises consumption",
    "DCLORC": "Clothing and footwear",
    "DHUTRC": "Housing and utilities",
    "DOWNRC": "Imputed rental of owner-occupied nonfarm housing",
    "DHLCRC": "PCE: Health care",
    "A2217C": "Rental income of persons: owner-occupied housing, nonfarm",
    "B4923C": "Employer contributions: group health insurance",
}

BEA_BASE = "https://apps.bea.gov/national/Release/TXT/"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
NHE_TABLES = "https://www.cms.gov/files/zip/nhe-tables.zip"
NHE_SOF = (
    "https://www.cms.gov/files/zip/"
    "national-health-expenditures-type-service-source-funds-cy-1960-2024.zip"
)


def fetch_nipa() -> None:
    reg = get(BEA_BASE + "SeriesRegister.txt").decode("utf-8", "ignore")
    data = get(BEA_BASE + "NipaDataA.txt", timeout=300).decode("utf-8", "ignore")
    rows = []
    for rec in csv.reader(io.StringIO(data)):
        if len(rec) == 3 and rec[0] in NIPA_SERIES:
            rows.append((rec[0], int(rec[1]), float(rec[2].replace(",", ""))))
    labels = {}
    for rec in csv.reader(io.StringIO(reg)):
        if rec and rec[0] in NIPA_SERIES:
            labels[rec[0]] = (rec[1], rec[4], rec[5])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["series", "year", "value", "label", "default_scale", "tables"])
    for s, y, v in sorted(rows):
        lab, scale, tabs = labels.get(s, (NIPA_SERIES[s], "", ""))
        w.writerow([s, y, v, lab, scale, tabs])
    save(OUT / "bea_nipa_selected.csv", buf.getvalue().encode())
    missing = set(NIPA_SERIES) - {r[0] for r in rows}
    if missing:
        raise SystemExit(f"NIPA 系列が見つからない: {missing}")


def fetch_fred() -> None:
    for sid in ["CPIAUCSL", "A229RC0"]:
        save(OUT / f"fred_{sid}.csv", get(FRED + sid, ua="curl/8.7.1"))


def fetch_nhe() -> None:
    z = zipfile.ZipFile(io.BytesIO(get(NHE_TABLES, timeout=300)))
    for name in z.namelist():
        if name.startswith(("Table 05-2", "Table 05-6")):
            short = "nhe_table05-2_household.xlsx" if "05-2" in name else "nhe_table05-6_phi_sponsor.xlsx"
            save(OUT / short, z.read(name))
    z2 = zipfile.ZipFile(io.BytesIO(get(NHE_SOF, timeout=300)))
    for name in z2.namelist():
        if name.lower().endswith(".csv"):
            save(OUT / "nhe_type_of_service_source_of_funds.csv", z2.read(name))


if __name__ == "__main__":
    fetch_nipa()
    fetch_fred()
    fetch_nhe()
