"""米国 BLS 消費者支出調査（Consumer Expenditure Survey, CEX）の年次表の値を取得する。

全世帯平均（All consumer units）と税引前所得の五分位の第III分位（Third 20 percent）を、
BLS の時系列データベース（調査記号 CX）から公開 API で取る。

- 系列 ID: CXU{item}LB01{char}M（LB01=税引前所得の五分位、char 01=全世帯、04=第III分位、M=平均）
- 表の様式（https://www.bls.gov/cex/tables.htm の calendar-year 表）と同じ値が入っている。
- www.bls.gov と download.bls.gov はスクリプトからの取得を 403 で拒むため、api.bls.gov を使う。
  環境変数 BLS_API_KEY があれば v2（20年・50系列/回）、無ければ v1（10年・25系列/回、1日25回まで）。

出力: data/raw/us/cex_lb01.csv（列: series_id, item, char, year, value）
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import pathlib
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import requests  # noqa: E402

from common import RAW, save  # noqa: E402

Y0, Y1 = 1984, 2025

ITEMS = {
    "980010": "Number of persons in consumer unit",
    "INCBEFTX": "Income before taxes",
    "INCAFTTX": "Income after taxes",
    "PERSTAX": "Personal taxes",
    "900000": "Wages and salaries",
    "TOTALEXP": "Average annual expenditures",
    "FOODHOME": "Food at home",
    "APPAREL": "Apparel and services",
    "SHELTER": "Shelter",
    "OWNDWELL": "Owned dwellings",
    "RNTDWELL": "Rented dwellings",
    "OTHLODGE": "Other lodging",
    "UTILS": "Utilities, fuels, and public services",
    "HEALTH": "Healthcare",
    "HLTHINSR": "Health insurance",
    "580901": "Medicare payments",
    "580907": "Medicare prescription drug premiums",
    "INSPENSN": "Personal insurance and pensions",
    "PENSIONS": "Retirement, pensions, and Social Security",
    "800940": "Deductions for Social Security",
    "800910": "Deductions for government retirement",
    "800920": "Deductions for railroad retirement",
    "800931": "Deductions for private pensions",
    "MRTPRINP": "Mortgage principal paid on owned property",
}
CHARS = {"01": "all", "04": "q3"}


def series_ids() -> list[str]:
    return [f"CXU{it}LB01{ch}M" for it in ITEMS for ch in CHARS]


def call(ids: list[str], y0: int, y1: int, key: str | None) -> dict:
    url = "https://api.bls.gov/publicAPI/" + ("v2" if key else "v1") + "/timeseries/data/"
    body = {"seriesid": ids, "startyear": str(y0), "endyear": str(y1)}
    if key:
        body["registrationkey"] = key
    for i in range(3):
        r = requests.post(url, json=body, timeout=120)
        if r.ok:
            d = r.json()
            if d.get("status") == "REQUEST_SUCCEEDED":
                return d
            print("BLS API:", d.get("status"), d.get("message"))
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"BLS API 失敗: {ids[:2]}… {y0}-{y1}")


def main() -> None:
    key = os.environ.get("BLS_API_KEY")
    nser, nyr = (50, 20) if key else (25, 10)
    ids = series_ids()
    rows = []
    msgs = set()
    for i in range(0, len(ids), nser):
        batch = ids[i : i + nser]
        for y0 in range(Y0, Y1 + 1, nyr):
            d = call(batch, y0, min(Y1, y0 + nyr - 1), key)
            for m in d.get("message", []):
                msgs.add(m)
            for s in d["Results"]["series"]:
                sid = s["seriesID"]
                for o in s["data"]:
                    if o["period"] != "A01":
                        continue
                    v = o["value"].replace(",", "")
                    try:
                        val = float(v)
                    except ValueError:
                        continue
                    rows.append((sid, sid[3:-7], sid[-3:-1], int(o["year"]), val))
            time.sleep(1)
    nodata = [m for m in msgs if m.startswith("No Data Available")]
    print(f"  「No Data Available」（系列の開始前・公表停止後の年）: {len(nodata)} 件")
    for m in sorted(set(msgs) - set(nodata)):
        print("  note:", m[:160])
    rows.sort()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["series_id", "item", "char", "year", "value"])
    w.writerows(rows)
    save(RAW / "us" / "cex_lb01.csv", buf.getvalue().encode())
    (RAW / "us" / "cex_items.json").write_text(json.dumps(ITEMS, ensure_ascii=False, indent=1), encoding="utf-8")
    got = {r[0] for r in rows}
    print(f"series={len(got)}/{len(ids)}  rows={len(rows)}")


if __name__ == "__main__":
    main()
