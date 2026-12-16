"""3か国共通: 世界銀行 WDI の購買力平価（家計最終消費支出の PPP 換算係数）。"""
from __future__ import annotations

import csv
import io
import json

import sys, pathlib  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, get, save

IND = "PA.NUS.PRVT.PP"  # PPP conversion factor, households and NPISHs final consumption (LCU per intl $)

if __name__ == "__main__":
    url = (
        f"https://api.worldbank.org/v2/country/JPN;USA;CHN/indicator/{IND}"
        "?format=json&per_page=500&date=2015:2024"
    )
    d = json.loads(get(url))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["iso3", "year", "ppp_lcu_per_intl_dollar"])
    for r in sorted(d[1], key=lambda r: (r["countryiso3code"], r["date"])):
        w.writerow([r["countryiso3code"], r["date"], r["value"]])
    save(RAW / "common" / "worldbank_PA.NUS.PRVT.PP.csv", buf.getvalue().encode())
