"""日本の家計調査（二人以上の世帯のうち勤労者世帯）の平均と年間収入五分位の第III分位を、
e-Stat のデータベース「家計調査 家計収支編 二人以上の世帯 用途分類 002 用途分類（年間収入五分位階級別） 年次」
（統計表表示 ID 0002070005、https://www.e-stat.go.jp/dbview?sid=0002070005 ）から取得する。

- e-Stat API（api.e-stat.go.jp）は appId（利用登録）が要るため使わず、画面表示用の
  dbview/api_get_result に、画面と同じ形式（JSON を gzip → base64）の表示条件を POST する。
- 世帯区分は 2 つ取る。
  * 04: 二人以上の世帯のうち勤労者世帯（2000年～、農林漁家世帯を含む）
  * 02: 二人以上の世帯のうち勤労者世帯（農林漁家世帯を除く）（1985～2007年, 2017年）
- 年間収入五分位は 00（平均）と 03（第III分位）。

出力: data/raw/japan/kakei_quintile_kinrou.csv（列: hh, quintile, year, item, value。月額・1世帯当たり）
"""
from __future__ import annotations

import base64
import gzip
import html
import io
import csv
import json
import re
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import requests  # noqa: E402

from common import RAW, UA, save  # noqa: E402

SID = "0002070005"
BASE = "https://www.e-stat.go.jp/"
ITEMS = ["003", "011", "013", "019", "021", "059", "060", "097", "098", "099", "102", "103", "104", "107",
         "122", "140", "193", "194", "197", "198", "199", "200", "201", "203", "210", "233", "264"]
HH = {"04": None, "02": None}
QUINT = {"00": "平均", "03": "年収五分位3"}


def enc(obj) -> str:
    return base64.b64encode(gzip.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"))).decode()


def parse_table(t: str) -> list[list[str]]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)
        rows.append([html.unescape(re.sub(r"<[^>]+>", "\n", c)).strip() for c in cells])
    return rows


def main() -> None:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "Referer": f"{BASE}dbview?sid={SID}"})
    s.get(f"{BASE}dbview?sid={SID}", timeout=60).raise_for_status()
    model = s.post(f"{BASE}dbview/api_get_model?sid={SID}", data={}, timeout=120).json()
    M = {m["matterId"]: m for m in model["matters"].values()}
    lst = lambda mid: list(M[mid]["listData"].values())  # noqa: E731

    def matter(mid: int, codes: list[str] | None, pos: int, with_unit: bool = False) -> dict:
        L = [x for x in lst(mid) if codes is None or x["code"] in codes]
        if codes is not None:
            L.sort(key=lambda x: codes.index(x["code"]))
        data = []
        for x in L:
            d = {"name": x["name"], "code": x["code"], "explanation": ""}
            if with_unit:
                d["unit"] = x.get("unitName") or ""
            data.append(d)
        return {"matterId": mid, "tableName": M[mid]["tableName"], "dispTableName": M[mid]["dispTableName"],
                "positionNum": pos, "listData": data, "allSelected": 1 if codes is None else 0}

    out = []
    for hh in HH:
        for q in QUINT:
            tops = [matter(18, None, 1), matter(4, [hh], 2), matter(1, None, 3), matter(5, [q], 4)]
            rows = [matter(2, None, 1, True)]
            cols = [matter(3, ITEMS, 1, True)]
            data = {
                "rows": enc(rows), "cols": enc(cols), "tops": enc(tops), "apiTops": enc(tops),
                "annotationFlg": 1, "rowNoDataDispFlg": 0, "colNoDataDispFlg": 0, "commaType": 0, "replaceSpChars": 0,
                "graphAxis": "horizontal", "graphBasis": "head", "graphSort": "asc", "graphTitle": "", "graphType": "barChart",
                "inputNumberOfCols": 100, "inputNumberOfRows": 100, "movementId": 0, "leftMoveFlg": 0, "rightMoveFlg": 0,
                "underMoveFlg": 0, "upMoveFlg": 0, "currentCols": "", "currentRows": "", "mode": "table", "layoutName": "",
            }
            r = s.post(f"{BASE}dbview/api_get_result?sid={SID}", data=data, timeout=180).json()
            if r.get("error"):
                raise SystemExit(f"e-Stat エラー hh={hh} q={q}: {r.get('message')}")
            t = parse_table(r["table"])
            hdr = [h.split("\n")[0] for h in t[0]]
            n = 0
            for row in t[1:]:
                y = row[0].replace("年", "")
                for j in range(1, len(row)):
                    v = row[j].replace(",", "")
                    if re.fullmatch(r"-?[0-9.]+", v):
                        out.append((hh, q, int(y), hdr[j], v))
                        n += 1
            print(f"hh={hh} q={q}: {n} cells")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["hh", "quintile", "year", "item", "value"])
    w.writerows(out)
    save(RAW / "japan" / "kakei_quintile_kinrou.csv", buf.getvalue().encode())


if __name__ == "__main__":
    main()
