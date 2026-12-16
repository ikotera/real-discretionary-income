"""『中国統計年鑑』の Excel 表（xls）を読む小さな解析器。

表は「1列目が項目名、見出し行に年」の形。年の見出し行を探し、項目名（空白除去）→ 年 → 値 の辞書を返す。
同じ項目名が金額と構成比で2回出る表では、最初の出現（金額）を使う。
"""
from __future__ import annotations

import re

import pandas as pd


def _clean(s) -> str:
    return re.sub(r"[\s\u3000#()（）元%:：]", "", str(s)) if pd.notna(s) else ""


def year_header(df: pd.DataFrame) -> tuple[int, dict[int, int]]:
    """年が3つ以上並ぶ最初の行を見出しとみなし、(行番号, {列: 年}) を返す。"""
    for r in range(min(15, len(df))):
        cols = {}
        for c in range(1, df.shape[1]):
            v = df.iat[r, c]
            try:
                y = int(float(str(v).strip()))
            except ValueError:
                continue
            if 1950 <= y <= 2030:
                cols[c] = y
        if len(cols) >= 3:
            return r, cols
    raise ValueError("年の見出し行が見つからない")


def read_table(path, *, after: str | None = None, stop: str | None = None) -> dict[str, dict[int, float]]:
    """項目名→{年: 値}。after を含む行より下だけを対象にし、stop を含む行で止める。"""
    df = pd.read_excel(path, header=None)
    hr, cols = year_header(df)
    out: dict[str, dict[int, float]] = {}
    started = after is None
    for r in range(hr + 1, len(df)):
        lab = _clean(df.iat[r, 0])
        if not started:
            if after and after in lab:
                started = True
            else:
                continue
        if stop and stop in lab and out:
            break
        if not lab or lab in out:
            continue
        vals = {}
        for c, y in cols.items():
            v = pd.to_numeric(df.iat[r, c], errors="coerce")
            if pd.notna(v):
                vals[y] = float(v)
        if vals:
            out[lab] = vals
    return out


def find(tab: dict[str, dict[int, float]], *keys: str) -> dict[int, float]:
    """項目名に keys のどれかを含む最初の行を返す。"""
    for k in keys:
        for lab, v in tab.items():
            if k in lab:
                return v
    raise KeyError(f"{keys} が表にない: {list(tab)[:40]}")
