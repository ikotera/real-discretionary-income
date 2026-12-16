"""中国の一次統計を取得して data/raw/china/ に保存する。

- 国家統計局（NBS）『中国統計年鑑』の Excel 表（2005・2008・2010・2013年版）
- NBS「YYYY年居民收入和消费支出情况」（2017〜2025年）の本文から全国値を抽出
- IMF World Economic Outlook（datamapper API）: CPI 上昇率 PCPIPCH（出所は NBS）
- 世界銀行 WDI: 家計最終消費支出（名目）・人口・GDP デフレーター（1970年代の推計用）
"""
from __future__ import annotations

import csv
import io
import json
import re

import sys, pathlib  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, get, save

OUT = RAW / "china"
YB = "https://www.stats.gov.cn/sj/ndsj/{ed}/html/{t}.xls"

YEARBOOK_TABLES = {
    # 2013年版
    ("2013", "Z1102C"): "城乡居民家庭人均收入及恩格尔系数（1978〜2012）",
    ("2013", "Z0301C"): "人口数及构成",
    ("2013", "Z1001C"): "各种价格指数（上年=100）",
    ("2013", "Z1104C"): "城镇居民家庭基本情况",
    ("2013", "Z1117C"): "农村居民家庭基本情况",
    ("2013", "Z1124C"): "分地区农村居民家庭平均每人消费支出(2012年)",
    # 2010年版
    ("2010", "J1005C"): "城镇居民家庭基本情况",
    ("2010", "J1018C"): "农村居民家庭基本情况",
    ("2010", "J1025C"): "农村居民家庭平均每人生活消费支出构成",
    # 2008年版
    ("2008", "J0905C"): "城镇居民家庭基本情况",
    ("2008", "J0918C"): "农村居民家庭基本情况",
    ("2008", "J0925C"): "农村居民家庭平均每人生活消费支出构成",
    # 2005年版
    ("2005", "J1005C"): "城镇居民家庭基本情况",
    ("2005", "J1018C"): "农村居民家庭基本情况",
    ("2005", "J1025C"): "农村居民家庭平均每人生活消费支出构成",
}

# NBS 年次発表「YYYY年居民收入和消费支出情况」
NBS_RELEASES = {
    2017: "https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1899820.html",
    2018: "https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1900203.html",
    2019: "https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1900600.html",
    2020: "https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1900970.html",
    2021: "https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1901342.html",
    2022: "https://www.stats.gov.cn/xxgk/sjfb/zxfb2020/202301/t20230117_1892129.html",
    2023: "https://www.stats.gov.cn/sj/zxfb/202401/t20240116_1946622.html",
    2024: "https://www.stats.gov.cn/sj/zxfb/202501/t20250117_1958325.html",
    2025: "https://www.stats.gov.cn/sj/zxfb/202601/t20260119_1962321.html",
}

PATTERNS = {
    "dpi": r"全国居民人均可支配收入(\d+)元",
    "consumption": r"全国居民人均消费支出(\d+)元",
    "food": r"人均食品烟酒消费支出(\d+)元",
    "clothing": r"人均衣着消费支出(\d+)元",
    "housing": r"人均居住消费支出(\d+)元",
    "medical": r"人均医疗保健消费支出(\d+)元",
}


def fetch_yearbooks() -> None:
    for (ed, t), _ in YEARBOOK_TABLES.items():
        save(OUT / f"yearbook{ed}_{t}.xls", get(YB.format(ed=ed, t=t)))


def fetch_releases() -> None:
    rows = []
    for year, url in NBS_RELEASES.items():
        html = get(url).decode("utf-8", "ignore")
        save(OUT / "nbs_release_html" / f"{year}.html", html.encode())
        text = re.sub(r"\s+|&nbsp;", "", re.sub(r"<[^>]+>", "", html))
        rec = {"year": year, "url": url}
        for k, pat in PATTERNS.items():
            m = re.search(pat, text)
            if not m:
                raise SystemExit(f"{year}: {k} を本文から抽出できない")
            rec[k] = int(m.group(1))
        rows.append(rec)
        print(rec)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["year", *PATTERNS, "url"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    save(OUT / "nbs_releases_2017_2025.csv", buf.getvalue().encode())


def fetch_imf_wb() -> None:
    imf = json.loads(get("https://www.imf.org/external/datamapper/api/v1/PCPIPCH/CHN", ua="curl/8.7.1"))
    vals = imf["values"]["PCPIPCH"]["CHN"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["year", "cpi_inflation_pct"])
    for y in sorted(vals, key=int):
        w.writerow([y, vals[y]])
    save(OUT / "imf_weo_PCPIPCH_CHN.csv", buf.getvalue().encode())

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["indicator", "year", "value"])
    for ind in ["NE.CON.PRVT.CN", "SP.POP.TOTL", "NY.GDP.DEFL.ZS"]:
        url = (
            f"https://api.worldbank.org/v2/country/CHN/indicator/{ind}"
            "?format=json&per_page=200&date=1960:2025"
        )
        d = json.loads(get(url))
        for r in sorted(d[1], key=lambda r: r["date"]):
            w.writerow([ind, r["date"], r["value"]])
    save(OUT / "worldbank_CHN.csv", buf.getvalue().encode())


if __name__ == "__main__":
    fetch_yearbooks()
    fetch_releases()
    fetch_imf_wb()
