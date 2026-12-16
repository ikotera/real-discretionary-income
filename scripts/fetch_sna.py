"""国民経済計算（SNA）の物差しで日米をそろえるための一次データを取得する。

1. OECD Data Explorer（SDMX API、https://sdmx.oecd.org/public/rest/ ）
   - DSD_NASEC10@DF_TABLE14（制度部門別の非金融勘定）: 家計（S14）と家計＋対家計民間非営利団体（S1M）の
     可処分所得（総、B6G）、調整可処分所得（B7G）、所得税等（D5）、社会負担（D61）、社会給付（D62）、
     現物社会移転（D63）、営業余剰（B2G）など
   - DSD_NAMAIN10@DF_TABLE5_T501（米国、COICOP 1999）と DSD_NAMAIN10@DF_TABLE5A_T501（日本、COICOP 2018）:
     家計の目的別最終消費支出（国内概念、名目）
2. 内閣府 経済社会総合研究所（ESRI）国民経済計算
   - 2009年度確報（2000年基準・1993SNA、1980〜2009年）の家計の所得支出勘定（21i5）と目的別消費（21s13n）
     → 日本の 1980〜1993 年を 1994 年の比率でつなぐのに使う
   - 2024年度年次推計（2020年基準・2008SNA、1994〜2024年）の家計の所得支出勘定（2024i5）と目的別消費（2024s12n）
     → OECD の値の検算に使う
3. 世界銀行 WDI: 人口（SP.POP.TOTL）、1人当たり GDP（PPP、2021年国際ドル、NY.GDP.PCAP.PP.KD）、
   GDP の PPP（PA.NUS.PPP）と名目 GDP（NY.GDP.MKTP.CN）（倍率の分解用）
4. BEA NIPA: 個人の移転収入のうち Medicare（W824RC）と Medicaid（W729RC）

出力（data/raw/sna/）:
  oecd_t14.csv, oecd_t5_usa.csv, oecd_t5a_jpn.csv, worldbank_pop_gdppc.csv, bea_medicare_medicaid.csv（テキスト）
  esri_*.xls / esri_*.xlsx（バイナリ。.gitignore の対象で、このスクリプトで取り直す）
"""
from __future__ import annotations

import csv
import io
import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import requests  # noqa: E402

from common import RAW, get, save  # noqa: E402

OUT = RAW / "sna"
OECD = "https://sdmx.oecd.org/public/rest/data/"
OECD_URLS = {
    "oecd_t14.csv": OECD + "OECD.SDD.NAD,DSD_NASEC10@DF_TABLE14,/A.JPN+USA.S14+S1M..........?startPeriod=1970",
    "oecd_t5_usa.csv": OECD + "OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE5_T501,/A.USA..........?startPeriod=1970",
    "oecd_t5a_jpn.csv": OECD + "OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE5A_T501,/A.JPN..........?startPeriod=1970",
}
T14_KEEP = {"B6G", "B7G", "D5", "D51", "D61", "D611", "D613", "D62", "D63", "B2G", "B3G", "B2A3G", "D1", "D12",
            "D4", "D41", "P3", "B5G"}
T5_KEEP = {"_T", "CP01", "CP02", "CP03", "CP04", "CP041", "CP042", "CP043", "CP044", "CP045", "CP06", "CP11", "CP111"}

ESRI = "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/"
ESRI_FILES = {
    "esri_h21_household_21i5.xls": ESRI + "h21/tables/21i5_jp.xls",
    "esri_h21_purpose_21s13n.xls": ESRI + "h21/tables/21s13n_jp.xls",
    "esri_2024_household_2024i5.xlsx": ESRI + "2024/tables/2024i5_jp.xlsx",
    "esri_2024_purpose_2024s12n.xlsx": ESRI + "2024/tables/2024s12n_jp.xlsx",
}
WB = "https://api.worldbank.org/v2/country/JPN;USA/indicator/{ind}?format=json&per_page=1000&date=1970:2025"
NIPA = "https://apps.bea.gov/national/Release/TXT/NipaDataA.txt"


def fetch_oecd() -> None:
    for name, url in OECD_URLS.items():
        # Accept ヘッダーで SDMX-CSV 2.0（コードのみ）を指定する
        r = requests.get(url, headers={"Accept": "application/vnd.sdmx.data+csv;version=2.0.0"}, timeout=600)
        r.raise_for_status()
        raw = r.text
        rows = list(csv.DictReader(io.StringIO(raw)))
        keep = []
        for x in rows:
            if x.get("PRICE_BASE") != "V" or x.get("UNIT_MEASURE") != "XDC":
                continue
            if name == "oecd_t14.csv":
                if x["TRANSACTION"] not in T14_KEEP or x["INSTR_ASSET"] not in ("_Z", "_T"):
                    continue
                keep.append((x["REF_AREA"], x["SECTOR"], x["ACCOUNTING_ENTRY"], x["TRANSACTION"],
                             x["TIME_PERIOD"], x["OBS_VALUE"], x["UNIT_MULT"]))
            else:
                if x["EXPENDITURE"] not in T5_KEEP:
                    continue
                keep.append((x["REF_AREA"], x["SECTOR"], x["TRANSACTION"], x["EXPENDITURE"],
                             x["TIME_PERIOD"], x["OBS_VALUE"], x["UNIT_MULT"]))
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        if name == "oecd_t14.csv":
            w.writerow(["ref_area", "sector", "accounting_entry", "transaction", "year", "value", "unit_mult"])
        else:
            w.writerow(["ref_area", "sector", "transaction", "expenditure", "year", "value", "unit_mult"])
        w.writerows(sorted(keep))
        save(OUT / name, buf.getvalue().encode())


def fetch_esri() -> None:
    for name, url in ESRI_FILES.items():
        save(OUT / name, get(url, timeout=300))


def fetch_wb() -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["iso3", "indicator", "year", "value"])
    for ind in ["SP.POP.TOTL", "NY.GDP.PCAP.PP.KD", "PA.NUS.PPP", "NY.GDP.MKTP.CN"]:
        d = json.loads(get(WB.format(ind=ind)))
        for r in sorted(d[1], key=lambda r: (r["countryiso3code"], r["date"])):
            if r["value"] is not None:
                w.writerow([r["countryiso3code"], ind, r["date"], r["value"]])
    save(OUT / "worldbank_pop_gdppc.csv", buf.getvalue().encode())


def fetch_nipa() -> None:
    data = get(NIPA, timeout=300).decode("utf-8", "ignore")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["series", "year", "value_millions"])
    for rec in csv.reader(io.StringIO(data)):
        if len(rec) == 3 and rec[0] in ("W824RC", "W729RC"):
            w.writerow([rec[0], int(rec[1]), float(rec[2].replace(",", ""))])
    save(OUT / "bea_medicare_medicaid.csv", buf.getvalue().encode())


if __name__ == "__main__":
    fetch_oecd()
    fetch_esri()
    fetch_wb()
    fetch_nipa()
