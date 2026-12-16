"""日本の一次統計を取得して data/raw/japan/ に保存する。

- 総務省統計局 家計調査（二人以上の世帯のうち勤労者世帯）
  * 日本の長期統計系列 表20-2-c（1963〜2010年、農林漁家世帯を除く、全国）
  * e-Stat 長期時系列 表2 用途分類 勤労者世帯（2000年〜、農林漁家世帯を含む）
- 総務省統計局 消費者物価指数 2020年基準 長期時系列 品目別価格指数 全国 年平均（1970年〜）
"""
from __future__ import annotations

import sys, pathlib  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, get, save

OUT = RAW / "japan"

URLS = {
    "kakei_20-02-c_1963_2010.xls": "https://www.stat.go.jp/data/kakei/longtime/zuhyou/20-02-c.xls",
    "kakei_estat_t2_kinrou_2000_.xlsx": (
        "https://www.e-stat.go.jp/stat-search/file-download?statInfId=000040270658&fileKind=4"
    ),
    "cpi2020_longtime_annual.csv": (
        "https://www.e-stat.go.jp/stat-search/file-download?statInfId=000032103938&fileKind=1"
    ),
}

if __name__ == "__main__":
    for name, url in URLS.items():
        save(OUT / name, get(url, timeout=300))
