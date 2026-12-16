"""日米中の1人当たり実質可処分所得と「真水」（裁量所得）を推計し、
data/processed/series.csv と series.json に書き出す。

定義（1人当たり・年額。各国通貨の名目値 → 各国 CPI 総合で 2020 年価格に実質化）:
  可処分所得 = 名目所得 − 直接税 − 社会保険料（本人負担）
  衣食住     = 食料 + 被服・履物 + 住居（光熱・水道を含む）
  医療       = 自己負担の医療費 + 家計が払う医療保険料（社会保険料として控除済みの分を除く）
               ＋（米国のみ）雇用主が払い個人所得に含まれる団体医療保険料
  真水（主系列）       = 可処分所得 − 衣食住 − 医療
  真水（衣食住のみ）   = 可処分所得 − 衣食住
国ごとの扱いは README.md を参照。
"""
from __future__ import annotations

import json
import math
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from china_yearbook import find, read_table  # noqa: E402
from common import MANUAL, PROCESSED, RAW  # noqa: E402

Y0, Y1 = 1970, 2025
YEARS = list(range(Y0, Y1 + 1))
BASE_INDEX_YEAR = 1980

# ---------------------------------------------------------------- 共通部品


def interp(points: dict[int, float], year: int) -> tuple[float, str]:
    """基準年の点を直線補間する。範囲外は端の値で固定（外挿フラグ）。"""
    ys = sorted(points)
    if year in points:
        return points[year], "benchmark"
    if year < ys[0]:
        return points[ys[0]], "extrapolated"
    if year > ys[-1]:
        return points[ys[-1]], "extrapolated"
    lo = max(y for y in ys if y < year)
    hi = min(y for y in ys if y > year)
    w = (year - lo) / (hi - lo)
    return points[lo] * (1 - w) + points[hi] * w, "interpolated"


def ppp2020() -> dict[str, float]:
    d = pd.read_csv(RAW / "common" / "worldbank_PA.NUS.PRVT.PP.csv")
    d = d[d.year == 2020].set_index("iso3")["ppp_lcu_per_intl_dollar"]
    return {"JP": float(d["JPN"]), "US": float(d["USA"]), "CN": float(d["CHN"])}


# ---------------------------------------------------------------- 米国


def build_us() -> pd.DataFrame:
    n = pd.read_csv(RAW / "us" / "bea_nipa_selected.csv")
    s = n.pivot(index="year", columns="series", values="value")
    pop = s["B230RC"] * 1e3
    pc = lambda code: s[code] * 1e6 / pop  # noqa: E731  名目・1人当たり（ドル）

    # CMS NHE: 家計 sponsor（1987〜2024）
    hh = pd.read_excel(RAW / "us" / "nhe_table05-2_household.xlsx", header=None)
    years_hh = [int(v) for v in hh.iloc[1, 1:].tolist() if pd.notna(v)]

    def hh_row(key: str) -> pd.Series:
        for i in range(2, 10):
            if key in str(hh.iat[i, 0]):
                vals = hh.iloc[i, 1 : 1 + len(years_hh)].astype(float).values * 1e9
                return pd.Series(vals, index=years_hh)
        raise KeyError(key)

    hh_esi = hh_row("Employer-Sponsored")
    hh_direct = hh_row("Direct Purchase")
    hh_smi = hh_row("Supplementary Medical")
    oop_tab = hh_row("Out-of-Pocket")

    # CMS NHE: 財源別の総額（1960〜2024）
    sof = pd.read_csv(RAW / "us" / "nhe_type_of_service_source_of_funds.csv", header=None, encoding="latin1")
    yr = [int(str(v).strip()) for v in sof.iloc[1, 1:].tolist() if str(v).strip().isdigit()]

    def sof_row(label: str) -> pd.Series:
        for i in range(2, 40):
            if str(sof.iat[i, 0]).strip() == label:
                vals = (
                    sof.iloc[i, 1 : 1 + len(yr)]
                    .astype(str)
                    .str.replace(",", "")
                    .str.strip()
                    .replace({"-": "0", "": "0"})
                    .astype(float)
                    .values
                    * 1e6
                )
                return pd.Series(vals, index=yr)
        raise KeyError(label)

    oop = sof_row("Out of pocket")
    phi = sof_row("Private Health Insurance")
    medicare = sof_row("Medicare")
    assert abs(oop[2024] - oop_tab[2024]) / oop[2024] < 0.01

    # 1987 年の比率で 1970〜1986 年の家計負担保険料を推計
    r_prem = (hh_esi[1987] + hh_direct[1987]) / phi[1987]
    r_smi = hh_smi[1987] / medicare[1987]

    cpi = pd.read_csv(RAW / "us" / "fred_CPIAUCSL.csv")
    cpi["year"] = pd.to_datetime(cpi.iloc[:, 0]).dt.year
    cpi_a = cpi.groupby("year")[cpi.columns[1]].mean()
    cpi_a = cpi_a[cpi_a.index <= Y1]
    cpi_a = cpi_a / cpi_a[2020] * 100

    rows = []
    hc_growth_2025 = s.loc[2025, "DHLCRC"] / s.loc[2024, "DHLCRC"]
    for y in YEARS:
        notes = []
        med_flag = "official"
        if y >= 1987 and y <= 2024:
            prem = hh_esi[y] + hh_direct[y] + hh_smi[y]
            oop_y = oop[y]
        elif y < 1987:
            prem = phi[y] * r_prem + medicare[y] * r_smi
            oop_y = oop[y]
            med_flag = "estimated"
            notes.append("家計負担の医療保険料は1987年の比率で推計")
        else:  # 2025: NHE 未公表 → PCE 医療の伸びで延長
            prem = (hh_esi[2024] + hh_direct[2024] + hh_smi[2024]) * hc_growth_2025
            oop_y = oop[2024] * hc_growth_2025
            med_flag = "estimated"
            notes.append("2025年の医療（NHE）は未公表のため PCE 医療の伸び率で延長")
        p = pop[y]
        rec = dict(
            country="US",
            year=y,
            pop=p,
            gross_income=pc("A065RC")[y] + pc("B228RC")[y],
            tax=pc("W055RC")[y],
            social_ins=pc("B228RC")[y],
            other_noncons=0.0,
            dpi=pc("A067RC")[y],
            food=pc("DTFDRC")[y],
            clothing=pc("DCLORC")[y],
            housing=pc("DHUTRC")[y],
            medical_oop=oop_y / p,
            medical_premium=prem / p,
            medical_employer=pc("B4923C")[y],
            imputed_rent_exp=pc("DOWNRC")[y],
            imputed_rent_inc=pc("A2217C")[y],
            cpi=cpi_a[y],
            quality="official",
            medical_quality=med_flag,
            notes="; ".join(notes),
        )
        rows.append(rec)
    df = pd.DataFrame(rows)
    # 帰属家賃を除く版（支出から帰属家賃、所得から持家の純帰属家賃所得を除く）
    df["dpi_xir"] = df.dpi - df.imputed_rent_inc
    df["housing_xir"] = df.housing - df.imputed_rent_exp
    # 検算: NIPA の DPI/人（A229RC）と一致するか
    chk = s["A229RC"].reindex(YEARS).values
    assert np.nanmax(np.abs(df.dpi.values - chk) / chk) < 0.002, "US DPI per capita mismatch"
    return df


# ---------------------------------------------------------------- 日本


def jp_old() -> pd.DataFrame:
    """1970〜1999年: 日本の長期統計系列 表20-2-c（全国、農林漁家世帯を除く）。月額・1世帯当たり。"""
    j = pd.read_excel(RAW / "japan" / "kakei_20-02-c_1963_2010.xls", header=None)
    hdr = {}
    for c in range(j.shape[1]):
        h = "/".join(str(v).strip() for v in j.iloc[7:16, c].tolist() if pd.notna(v) and str(v).strip())
        hdr[c] = h
    want = {
        "persons": "世帯人員",
        "income": "実収入",
        "noncons": "非消費支出",
        "tax": "直接税",
        "si": "社会保険料",
        "other_nc": "他の非消費支出",
        "dpi": "可処分所得",
        "food": "食料",
        "alcohol": "酒類",
        "eatout": "一般外食",
        "housing": "住居",
        "utilities": "光熱・水道",
        "clothing": "被服及び履物",
        "medical": "保健医療",
    }
    col = {}
    for k, lab in want.items():
        col[k] = next(c for c, h in hdr.items() if h.startswith(lab))
    out = []
    # 「全国」ブロック: 1列目が「全国」の行の次から、「人口５万人以上の市」の行まで
    start = next(i for i in range(j.shape[0]) if str(j.iat[i, 0]).strip() == "全国")
    for i in range(start + 1, j.shape[0]):
        try:
            y = int(str(j.iat[i, 1]).strip())
        except ValueError:
            break
        rec = {"year": y}
        for k, c in col.items():
            rec[k] = pd.to_numeric(j.iat[i, c], errors="coerce")
        out.append(rec)
    return pd.DataFrame(out).set_index("year")


def jp_new() -> pd.DataFrame:
    """2000〜2025年: e-Stat 家計調査 長期時系列 表2（勤労者世帯、農林漁家世帯を含む）。"""
    x = pd.read_excel(RAW / "japan" / "kakei_estat_t2_kinrou_2000_.xlsx", sheet_name="支出金額（年）", header=None)
    ycol = {}
    for c in range(x.shape[1]):
        v = str(x.iat[9, c])
        if v.endswith("年") and v[:4].isdigit():
            ycol[int(v[:4])] = c

    def label(r: int) -> str:
        parts = [str(v).strip() for v in x.iloc[r, 0:16].tolist() if isinstance(v, str) and v.strip()]
        return parts[-1] if parts else ""

    labels: dict[str, int] = {}
    for r in range(13, x.shape[0]):
        lab = label(r)
        if lab and lab not in labels:  # 同名（交際費の「食料」等）は最初の出現を使う
            labels[lab] = r

    def row(name: str, *, startswith: bool = False) -> int:
        if name in labels:
            return labels[name]
        for lab, r in labels.items():
            if (lab.startswith(name) if startswith else name in lab):
                return r
        raise KeyError(name)

    want = {
        "persons": row("世帯人員(人)"),
        "income": row("実収入"),
        "noncons": row("非消費支出"),
        "tax": row("直接税"),
        "si": row("社会保険料"),
        "other_nc": row("他の非消費支出"),
        "dpi": row("可処分所得", startswith=True),
        "food": row("食料"),
        "alcohol": row("酒類"),
        "eatout": row("一般外食"),
        "housing": row("住居"),
        "utilities": row("光熱・水道"),
        "clothing": row("被服及び履物"),
        "medical": row("保健医療"),
    }
    out = []
    for y, c in sorted(ycol.items()):
        rec = {"year": y}
        for k, r in want.items():
            rec[k] = pd.to_numeric(x.iat[r, c], errors="coerce")
        out.append(rec)
    return pd.DataFrame(out).set_index("year")


def build_jp() -> pd.DataFrame:
    old, new = jp_old(), jp_new()
    cpi = pd.read_csv(RAW / "japan" / "cpi2020_longtime_annual.csv", encoding="cp932", header=None, low_memory=False)
    ci = next(i for i, v in enumerate(cpi.iloc[0]) if str(v) == "持家の帰属家賃を除く総合")
    cpi_s = {}
    for i in range(6, len(cpi)):
        try:
            cpi_s[int(str(cpi.iat[i, 0]).strip())] = float(cpi.iat[i, ci])
        except ValueError:
            continue
    rows = []
    for y in YEARS:
        src = old if y < 2000 else new
        r = src.loc[y]
        k = 12.0 / r.persons  # 月額・世帯 → 年額・1人
        food_ess = r.food - r.alcohol - r.eatout
        rec = dict(
            country="JP",
            year=y,
            pop=np.nan,
            gross_income=r.income * k,
            tax=r.tax * k,
            social_ins=r.si * k,
            other_noncons=r.other_nc * k,
            dpi=r.dpi * k,
            food=food_ess * k,
            clothing=r.clothing * k,
            housing=(r.housing + r.utilities) * k,
            medical_oop=r.medical * k,
            medical_premium=0.0,
            medical_employer=0.0,
            imputed_rent_exp=0.0,
            imputed_rent_inc=0.0,
            cpi=cpi_s[y],
            quality="official",
            medical_quality="official",
            notes="農林漁家世帯を除く" if y < 2000 else "農林漁家世帯を含む",
        )
        rows.append(rec)
    df = pd.DataFrame(rows)
    df["dpi_xir"] = df.dpi
    df["housing_xir"] = df.housing
    # 継ぎ目の確認用（2000年の新旧差）
    o = old.loc[2000]
    n = new.loc[2000]
    seam = (n.dpi / n.persons) / (o.dpi / o.persons) - 1
    print(f"JP seam 2000: 1人当たり可処分所得 新/旧 - 1 = {seam:+.3%}")
    return df


# ---------------------------------------------------------------- 中国


def cn_cpi(urban_defl: dict[int, float], rural_defl: dict[int, float], ushare: dict[int, float]) -> dict[int, float]:
    """CPI（1978=100 → 後で 2020=100）。NBS 年鑑の値を優先し、欠けている年を IMF WEO で埋める。
    1979年は NBS の都市・農村の実質化指数から暗黙デフレーターを人口加重。1970〜77年は世界銀行の GDP デフレーター。"""
    # Z1001C は行=年、列=指数種別（列1=居民消费价格指数、上年=100）
    z = pd.read_excel(RAW / "china" / "yearbook2013_Z1001C.xls", header=None)
    nbs_yoy = {}
    for i in range(len(z)):
        try:
            y = int(float(str(z.iat[i, 0]).strip()))
        except ValueError:
            continue
        v = pd.to_numeric(z.iat[i, 1], errors="coerce")
        if 1978 <= y <= 2012 and pd.notna(v):
            nbs_yoy[y] = float(v) / 100 - 1
    imf = pd.read_csv(RAW / "china" / "imf_weo_PCPIPCH_CHN.csv").set_index("year")["cpi_inflation_pct"] / 100
    idx = {1978: 100.0}
    src = {1978: "base"}
    for y in range(1979, Y1 + 1):
        if y == 1979:
            g_u = urban_defl[1979] / urban_defl[1978]
            g_r = rural_defl[1979] / rural_defl[1978]
            g = ushare[1979] * g_u + (1 - ushare[1979]) * g_r - 1
            src[y] = "implicit"
        elif y in nbs_yoy:
            g = nbs_yoy[y]
            src[y] = "nbs"
        else:
            g = float(imf[y])
            src[y] = "imf"
        idx[y] = idx[y - 1] * (1 + g)
    wb = pd.read_csv(RAW / "china" / "worldbank_CHN.csv")
    defl = wb[wb.indicator == "NY.GDP.DEFL.ZS"].set_index("year")["value"].astype(float)
    for y in range(1977, Y0 - 1, -1):
        idx[y] = idx[y + 1] * defl[y] / defl[y + 1]
        src[y] = "wb_gdp_deflator"
    return idx, src


def build_cn() -> pd.DataFrame:
    R = RAW / "china"
    z1102 = pd.read_excel(R / "yearbook2013_Z1102C.xls", header=None)
    ann = {}
    for i in range(len(z1102)):
        try:
            y = int(float(str(z1102.iat[i, 0]).strip()))
        except ValueError:
            continue
        if 1978 <= y <= 2012:
            vals = [pd.to_numeric(z1102.iat[i, c], errors="coerce") for c in range(1, 7)]
            ann[y] = dict(u_inc=vals[0], u_idx=vals[1], r_inc=vals[2], r_idx=vals[3], u_engel=vals[4], r_engel=vals[5])
    ann = pd.DataFrame(ann).T.sort_index().astype(float)
    ann["u_engel"] = ann["u_engel"].interpolate()
    ann["r_engel"] = ann["r_engel"].interpolate()
    # 暗黙デフレーター（名目 ÷ 実質指数）
    u_defl = (ann.u_inc / ann.u_inc[1978]) / (ann.u_idx / 100)
    r_defl = (ann.r_inc / ann.r_inc[1978]) / (ann.r_idx / 100)

    # 人口（年末、万人）
    z = pd.read_excel(R / "yearbook2013_Z0301C.xls", header=None)
    popu = {}
    for i in range(len(z)):
        try:
            y = int(float(str(z.iat[i, 0]).strip()))
        except ValueError:
            continue
        tot, urb = pd.to_numeric(z.iat[i, 1], errors="coerce"), pd.to_numeric(z.iat[i, 6], errors="coerce")
        if pd.notna(tot) and pd.notna(urb):
            popu[y] = (float(tot) * 1e4, float(urb) / float(tot))
    ushare = {y: v[1] for y, v in popu.items()}

    # 都市の基準年（城镇居民家庭基本情况）
    U = {}
    for f in ["yearbook2005_J1005C", "yearbook2008_J0905C", "yearbook2010_J1005C", "yearbook2013_Z1104C"]:
        t = read_table(R / f"{f}.xls")
        tot = find(t, "全部年收入")
        dpi = find(t, "可支配收入")
        cons = find(t, "消费性支出", "现金消费支出")
        for y in dpi:
            U[y] = dict(
                tot=tot[y], dpi=dpi[y], cons=cons[y], food=find(t, "食品")[y], cloth=find(t, "衣着")[y],
                house=find(t, "居住")[y], med=find(t, "医疗保健")[y],
            )
    # 農村の基準年（农村居民家庭基本情况 + 生活消费支出构成）
    Rb = {}
    for f in ["yearbook2005_J1018C", "yearbook2008_J0918C", "yearbook2010_J1018C", "yearbook2013_Z1117C"]:
        t = read_table(R / f"{f}.xls")
        net = find(t, "平均每人年纯收入", "纯收入")
        cons = find(t, "生活消费支出", "消费支出")
        tax = find(t, "税费支出")
        for y in net:
            if y in cons and y in tax:
                Rb.setdefault(y, {}).update(net=net[y], cons=cons[y], taxfee=tax[y])
    Rc = {}
    for f in ["yearbook2005_J1025C", "yearbook2008_J0925C", "yearbook2010_J1025C"]:
        t = read_table(R / f"{f}.xls")
        for y, v in find(t, "食品").items():
            Rc[y] = dict(food=v / 100, cloth=find(t, "衣着")[y] / 100, house=find(t, "居住")[y] / 100,
                         med=find(t, "医疗保健")[y] / 100)
    z24 = pd.read_excel(R / "yearbook2013_Z1124C.xls", header=None)
    nat = next(i for i in range(len(z24)) if str(z24.iat[i, 0]).replace(" ", "").replace("\u3000", "") == "全国")
    v = [float(z24.iat[nat, c]) for c in range(1, 10)]
    Rc[2012] = dict(food=v[1] / v[0], cloth=v[2] / v[0], house=v[3] / v[0], med=v[7] / v[0])

    u_apc = {y: d["cons"] / d["dpi"] for y, d in U.items()}
    u_tax = {y: (d["tot"] - d["dpi"]) / d["dpi"] for y, d in U.items()}
    u_sh = {k: {y: d[k] / d["cons"] for y, d in U.items()} for k in ["cloth", "house", "med"]}
    r_apc = {y: d["cons"] / d["net"] for y, d in Rb.items()}
    r_tax = {y: d["taxfee"] / d["net"] for y, d in Rb.items()}
    r_sh = {k: {y: d[k] for y, d in Rc.items()} for k in ["cloth", "house", "med"]}

    cpi_idx, cpi_src = cn_cpi(u_defl.to_dict(), r_defl.to_dict(), ushare)

    rows = []
    for y in range(1978, 2013):
        a = ann.loc[y]
        flags = []

        def ip(pts):
            v, f = interp(pts, y)
            flags.append(f)
            return v

        # 都市
        ui = a.u_inc
        ucons = ip(u_apc) * ui
        u = dict(dpi=ui, tax=ip(u_tax) * ui, food=a.u_engel / 100 * ucons, cloth=ip(u_sh["cloth"]) * ucons,
                 house=ip(u_sh["house"]) * ucons, med=ip(u_sh["med"]) * ucons)
        # 農村
        ri = a.r_inc
        rcons = ip(r_apc) * ri
        r = dict(dpi=ri, tax=ip(r_tax) * ri, food=a.r_engel / 100 * rcons, cloth=ip(r_sh["cloth"]) * rcons,
                 house=ip(r_sh["house"]) * rcons, med=ip(r_sh["med"]) * rcons)
        w = ushare[y]
        nat_ = {k: w * u[k] + (1 - w) * r[k] for k in u}
        q = "extrapolated" if "extrapolated" in flags else ("interpolated" if "interpolated" in flags else "benchmark")
        rows.append(dict(year=y, pop=popu[y][0], **nat_, quality=q))
    old = pd.DataFrame(rows).set_index("year")

    # 1970〜1977年: 1978年の値を世界銀行の家計消費（名目・1人当たり）で遡及、比率は1978年で固定
    wb = pd.read_csv(R / "worldbank_CHN.csv")
    hc = wb[wb.indicator == "NE.CON.PRVT.CN"].set_index("year")["value"].astype(float)
    wpop = wb[wb.indicator == "SP.POP.TOTL"].set_index("year")["value"].astype(float)
    hcpc = hc / wpop
    base = old.loc[1978]
    est = []
    for y in range(Y0, 1978):
        k = hcpc[y] / hcpc[1978]
        rec = {c: base[c] * k for c in ["dpi", "tax", "food", "cloth", "house", "med"]}
        rec.update(year=y, pop=popu.get(y, (wpop[y], None))[0], quality="estimated_low")
        est.append(rec)
    old = pd.concat([pd.DataFrame(est).set_index("year"), old]).sort_index()

    # 2013〜2016年（年鑑2017 表6-1 を転記）と 2017〜2025年（NBS 年次発表）
    m = pd.read_csv(MANUAL / "china_national_2013_2016_yearbook2017_t6-1.csv").set_index("year")
    rel = pd.read_csv(R / "nbs_releases_2017_2025.csv").set_index("year")
    wb_pop = wpop
    new_rows = []
    for y in range(2013, Y1 + 1):
        src = m.loc[y] if y in m.index else rel.loc[y]
        rec = dict(year=y, pop=wb_pop.get(y, np.nan), dpi=src.dpi, tax=np.nan, food=src.food, cloth=src.clothing,
                   house=src.housing, med=src.medical, quality="official")
        if y in m.index:  # 帰属家賃を除く近似: 現金ベースの居住・財産純収入
            rec["housing_xir"] = src.cash_housing
            rec["dpi_xir"] = src.dpi - (src.property_net_income - src.cash_property_net_income)
            rec["xir_quality"] = "official"
        else:  # 2017年以降は現金・現物の内訳が未公表 → 2016年の比率で推計
            s16 = m.loc[2016]
            rec["housing_xir"] = src.housing * s16.cash_housing / s16.housing
            rec["dpi_xir"] = src.dpi * (1 - (s16.property_net_income - s16.cash_property_net_income) / s16.dpi)
            rec["xir_quality"] = "estimated"
        new_rows.append(rec)
    new = pd.DataFrame(new_rows).set_index("year")

    allc = pd.concat([old, new]).sort_index()
    cpi = pd.Series(cpi_idx).sort_index()
    cpi = cpi / cpi[2020] * 100
    out = []
    for y in YEARS:
        r = allc.loc[y]
        notes = []
        if y < 1978:
            notes.append("1970〜77年は1978年値を世界銀行の家計消費/人で遡及した低確度の推計（構成比は1978年で固定）")
        elif y <= 2012:
            notes.append("都市（可処分所得）と農村（純収入）を人口加重。支出構成は年鑑の基準年から補間")
        else:
            notes.append("全国住民調査（2013年〜、帰属家賃を所得・居住に含む）")
        out.append(dict(
            country="CN", year=y, pop=r["pop"],
            gross_income=(r.dpi + r.tax) if pd.notna(r.tax) else np.nan,
            tax=r.tax, social_ins=np.nan, other_noncons=0.0, dpi=r.dpi,
            food=r.food, clothing=r.cloth, housing=r.house, medical_oop=r.med,
            medical_premium=0.0, medical_employer=0.0,
            imputed_rent_exp=np.nan, imputed_rent_inc=np.nan,
            dpi_xir=r.get("dpi_xir", np.nan) if y >= 2013 else r.dpi,
            housing_xir=r.get("housing_xir", np.nan) if y >= 2013 else r.house,
            cpi=cpi[y], quality=r.quality, medical_quality=r.quality,
            xir_quality=r.get("xir_quality", r.quality) if y >= 2013 else r.quality,
            notes="; ".join(notes) + f"; CPI={cpi_src[y]}",
        ))
    df = pd.DataFrame(out)
    seam = new.loc[2013, "dpi"] / old.loc[2012, "dpi"] - 1
    print(f"CN seam 2012→2013 (名目DPI/人の伸び): {seam:+.2%}")
    return df


# ---------------------------------------------------------------- 結合・派生


def derive(df: pd.DataFrame, ppp: dict[str, float]) -> pd.DataFrame:
    df = df.copy()
    df["xir_quality"] = df["xir_quality"].fillna(df["quality"])
    df["medical"] = df.medical_oop + df.medical_premium + df.medical_employer
    df["essential_ffh"] = df.food + df.clothing + df.housing
    df["essential_main"] = df.essential_ffh + df.medical
    df["disc_ffh"] = df.dpi - df.essential_ffh
    df["disc_main"] = df.dpi - df.essential_main
    df["disc_main_xir"] = df.dpi_xir - (df.food + df.clothing + df.housing_xir + df.medical)
    df["ratio_ffh"] = df.essential_ffh / df.dpi
    df["ratio_main"] = df.essential_main / df.dpi
    nominal = ["gross_income", "tax", "social_ins", "other_noncons", "dpi", "food", "clothing", "housing",
               "medical_oop", "medical_premium", "medical_employer", "medical", "essential_ffh", "essential_main",
               "disc_ffh", "disc_main", "dpi_xir", "housing_xir", "disc_main_xir"]
    for c in nominal:
        df["r_" + c] = df[c] * 100 / df.cpi
        df["p_" + c] = df["r_" + c] / df.country.map(ppp)
    for c in ["dpi", "disc_ffh", "disc_main"]:
        b = df[df.year == BASE_INDEX_YEAR].set_index("country")["r_" + c]
        df["i_" + c] = df["r_" + c] / df.country.map(b) * 100
    return df


def main() -> None:
    ppp = ppp2020()
    parts = [build_jp(), build_us(), build_cn()]
    df = derive(pd.concat(parts, ignore_index=True), ppp)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(PROCESSED / "series.csv", index=False, float_format="%.6g")

    def clean(v):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        if isinstance(v, (np.floating,)):
            return None if np.isnan(v) else round(float(v), 4)
        if isinstance(v, (np.integer,)):
            return int(v)
        return v

    recs = [{k: clean(v) for k, v in r.items()} for r in df.to_dict(orient="records")]
    meta = dict(
        years=[Y0, Y1],
        base_price_year=2020,
        index_base_year=BASE_INDEX_YEAR,
        ppp_2020=ppp,
        currency={"JP": "円", "US": "ドル", "CN": "元"},
    )
    (PROCESSED / "series.json").write_text(json.dumps({"meta": meta, "rows": recs}, ensure_ascii=False), encoding="utf-8")
    print(f"rows={len(df)}  countries={sorted(df.country.unique())}")
    # 真水が負の年
    neg = df[df.disc_main < 0][["country", "year", "disc_main"]]
    print("negative disc_main:", neg.to_dict(orient="records") or "なし")


if __name__ == "__main__":
    main()
