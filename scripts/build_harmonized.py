"""日米の1人当たり「真水」を、物差し（統計の範囲・定義）をそろえて作り直し、米国/日本の倍率を比べる。

物差し（basis）:
  current               既存の推計（日本＝家計調査 勤労者世帯、米国＝NIPA＋NHE）。series.csv から
  sna                   国民経済計算（OECD、家計 S14）。可処分所得＝B6G、支出＝COICOP 01/03/04/06
  sna_no_inkind         sna の米国から Medicare・Medicaid（NIPA の移転収入として所得に、PCE の保健に入る）を
                        所得と医療の両方から除いた版（日本ではこれらは現物社会移転 D63 で、B6G にも 06 にも入らない）
  sna_oop               sna の米国の医療を NHE の自己負担だけにし、保健 06 との差（公的・民間保険が払った分）を
                        所得からも除いた版（日本の 06 は自己負担なので、医療の範囲が最も近い）
  survey_mean           家計調査（日本：二人以上の世帯のうち勤労者世帯の平均）、CEX（米国：全消費単位の平均）
  survey_q3             同じく、年間収入（米国は税引前所得）の五分位の第III分位
  survey_mean_mortgage  住居に住宅ローンの返済（と米国は持家の費用）を含めた版
  survey_q3_mortgage    同上（第III分位）

真水＝可処分所得 −（食料＋衣服＋住居＋医療）。名目・自国通貨・1人当たり年額を、各国 CPI で 2020 年価格に
実質化し、2020 年 PPP（家計最終消費支出）で米ドルにする（既存の series.csv と同じ）。

出力: data/processed/harmonized.csv（長い形式）、harmonized_ratio.csv（米国/日本の倍率）、
      harmonized_decomp.csv（主要年の項目別分解）、harmonized.json（HTML 用）
"""
from __future__ import annotations

import json
import math
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import PROCESSED, RAW  # noqa: E402

Y0, Y1 = 1970, 2025
YEARS = list(range(Y0, Y1 + 1))
KEY_YEARS = [1984, 1990, 2000, 2010, 2020]
ITEMS = ["gross_income", "dpi", "food", "clothing", "housing", "medical", "disc"]
SNA = RAW / "sna"


# ------------------------------------------------------------------ 共通
def load_common():
    s = pd.read_csv(PROCESSED / "series.csv")
    s = s[s.country.isin(["JP", "US"])]
    cpi = {c: s[s.country == c].set_index("year")["cpi"] for c in ["JP", "US"]}
    ppp = pd.read_csv(RAW / "common" / "worldbank_PA.NUS.PRVT.PP.csv")
    ppp = ppp[ppp.year == 2020].set_index("iso3")["ppp_lcu_per_intl_dollar"]
    ppp = {"JP": float(ppp["JPN"]), "US": float(ppp["USA"])}
    wb = pd.read_csv(SNA / "worldbank_pop_gdppc.csv")
    pop = {c: wb[(wb.iso3 == i) & (wb.indicator == "SP.POP.TOTL")].set_index("year")["value"].astype(float)
           for c, i in [("JP", "JPN"), ("US", "USA")]}
    gdppc = {c: wb[(wb.iso3 == i) & (wb.indicator == "NY.GDP.PCAP.PP.KD")].set_index("year")["value"].astype(float)
             for c, i in [("JP", "JPN"), ("US", "USA")]}
    return s, cpi, ppp, pop, gdppc


def rec(basis, c, y, quality="official", note="", **kw):
    r = dict(basis=basis, country=c, year=y, quality=quality, note=note)
    r.update(kw)
    return r


# ------------------------------------------------------------------ current（既存）
def build_current(s: pd.DataFrame) -> list[dict]:
    out = []
    for _, r in s.iterrows():
        q = r.medical_quality if r.country == "US" else r.quality
        out.append(rec("current", r.country, int(r.year), "official" if q in ("official", "benchmark") else "estimated",
                       gross_income=r.gross_income, dpi=r.dpi, food=r.food, clothing=r.clothing, housing=r.housing,
                       medical=r.medical, dpi_xir=r.dpi_xir, housing_xir=r.housing_xir))
    return out


# ------------------------------------------------------------------ SNA
def esri_row(path, sheet, label, startswith=True) -> pd.Series:
    x = pd.read_excel(path, sheet_name=sheet, header=None)
    years = [int(v) for v in x.iloc[6, 1:].tolist() if str(v).strip().isdigit()]
    for i in range(7, len(x)):
        lab = str(x.iat[i, 0]).replace("\u3000", "").strip()
        if (lab.startswith(label) if startswith else label in lab):
            vals = pd.to_numeric(x.iloc[i, 1 : 1 + len(years)], errors="coerce").values * 1e9
            return pd.Series(vals, index=years)
    raise KeyError(label)


def build_sna(pop, s_current) -> tuple[list[dict], dict]:
    t14 = pd.read_csv(SNA / "oecd_t14.csv")
    t14["v"] = t14.value * 10.0 ** t14.unit_mult

    def g(c, sec, ent, tr):
        d = t14[(t14.ref_area == c) & (t14.sector == sec) & (t14.accounting_entry == ent) & (t14.transaction == tr)]
        return d.set_index("year")["v"]

    t5 = pd.concat([pd.read_csv(SNA / "oecd_t5_usa.csv"), pd.read_csv(SNA / "oecd_t5a_jpn.csv")])
    t5["v"] = t5.value * 10.0 ** t5.unit_mult

    def cp(c, code):
        d = t5[(t5.ref_area == c) & (t5.expenditure == code)]
        return d.set_index("year")["v"]

    info = {}
    # 日本: 1994〜は OECD（2020年基準）、1980〜1993 は ESRI 2000年基準を 1994 年の比率でつなぐ
    h21_i5 = SNA / "esri_h21_household_21i5.xls"
    h21_p = SNA / "esri_h21_purpose_21s13n.xls"
    old = {
        "B6G": esri_row(h21_i5, "暦年（２）", "（再掲）可処分所得（総）"),
        "D5": esri_row(h21_i5, "暦年（２）", "2.1"),
        "D61": esri_row(h21_i5, "暦年（２）", "2.2"),
        "B2G": esri_row(h21_i5, "暦年（１）", "（１）営業余剰（持ち家）（総）"),
        "CP01": esri_row(h21_p, "暦年", "１．食料"),
        "CP03": esri_row(h21_p, "暦年", "３．被服"),
        "CP04": esri_row(h21_p, "暦年", "４．住居"),
        "CP06": esri_row(h21_p, "暦年", "６．保健"),
        "CP042": esri_row(h21_p, "暦年", "（再掲）持ち家の帰属家賃"),
    }
    new = {
        "JP": {
            "B6G": g("JPN", "S14", "D", "B6G"), "D5": g("JPN", "S14", "D", "D5"), "D61": g("JPN", "S14", "D", "D61"),
            "B2G": g("JPN", "S14", "C", "B2G"), "CP01": cp("JPN", "CP01"), "CP03": cp("JPN", "CP03"),
            "CP04": cp("JPN", "CP04"), "CP06": cp("JPN", "CP06"), "CP042": cp("JPN", "CP042"),
        },
        "US": {
            "B6G": g("USA", "S14", "D", "B6G"), "D5": g("USA", "S14", "D", "D5"), "D61": g("USA", "S14", "D", "D61"),
            "B2G": g("USA", "S14", "C", "B2G"), "CP01": cp("USA", "CP01"), "CP03": cp("USA", "CP03"),
            "CP04": cp("USA", "CP04"), "CP06": cp("USA", "CP06"), "CP042": cp("USA", "CP042"),
        },
    }
    splice_jp = {k: new["JP"][k][1994] / old[k][1994] for k in old}
    info["jp_splice_1994"] = {k: round(v, 4) for k, v in splice_jp.items()}
    # 米国: 家計 S14 の B6G は 1992 年から。1970〜1991 年は S1M（家計＋NPISH）の B6G を 1992 年の S14/S1M 比でつなぐ
    s1m = g("USA", "S1M", "D", "B6G")
    k_us = new["US"]["B6G"][1992] / s1m[1992]
    info["us_s14_s1m_1992"] = round(k_us, 4)

    def val(c, k, y):
        if c == "JP":
            if y >= 1994:
                return new["JP"][k].get(y, np.nan), "official"
            if y >= 1980:
                return old[k].get(y, np.nan) * splice_jp[k], "spliced"
            return np.nan, ""
        if k == "B6G" and y < 1992:
            return s1m.get(y, np.nan) * k_us, "spliced"
        return new["US"][k].get(y, np.nan), "official"

    nm = pd.read_csv(SNA / "bea_medicare_medicaid.csv").pivot(index="year", columns="series", values="value_millions") * 1e6
    us_cur = s_current[s_current.country == "US"].set_index("year")
    oop_total = us_cur.medical_oop * us_cur["pop"]  # NHE の自己負担（総額）
    out = []
    for c in ["JP", "US"]:
        for y in YEARS:
            p = pop[c].get(y, np.nan)
            v = {}
            qs = set()
            for k in ["B6G", "D5", "D61", "B2G", "CP01", "CP03", "CP04", "CP06", "CP042"]:
                v[k], q = val(c, k, y)
                qs.add(q)
            if all(pd.isna(v[k]) for k in v):
                continue
            q = "spliced" if "spliced" in qs else "official"
            base = dict(gross_income=(v["B6G"] + v["D5"] + v["D61"]) / p, dpi=v["B6G"] / p, food=v["CP01"] / p,
                        clothing=v["CP03"] / p, housing=v["CP04"] / p, medical=v["CP06"] / p,
                        dpi_xir=(v["B6G"] - v["B2G"]) / p, housing_xir=(v["CP04"] - v["CP042"]) / p,
                        tax=v["D5"] / p, social_ins=v["D61"] / p)
            note = ("ESRI 2000年基準を1994年比でつなぐ" if (c == "JP" and q == "spliced")
                    else "B6G は S1M を1992年の S14/S1M 比でつなぐ" if (c == "US" and q == "spliced") else "")
            out.append(rec("sna", c, y, q, note, **base))
            # Medicare・Medicaid を除く（米国のみ。日本は sna と同じ）
            b2 = dict(base)
            if c == "US":
                mm = (nm.loc[y, "W824RC"] + nm.loc[y, "W729RC"]) / p if y in nm.index else np.nan
                for kk in ["gross_income", "dpi", "medical", "dpi_xir"]:
                    b2[kk] = base[kk] - mm
            out.append(rec("sna_no_inkind", c, y, q, note, **b2))
            # 医療＝自己負担のみ（米国は NHE の自己負担。保健 06 との差を所得からも除く）
            b3 = dict(base)
            if c == "US":
                oop = oop_total.get(y, np.nan) / p
                third = base["medical"] - oop
                for kk in ["gross_income", "dpi", "dpi_xir"]:
                    b3[kk] = base[kk] - third
                b3["medical"] = oop
            # NHE の自己負担は 1960〜2024 年が公表値（2025 年は延長推計だが、SNA の所得は 2024 年まで）
            out.append(rec("sna_oop", c, y, "estimated" if (c == "US" and y >= 2025) else q, note, **b3))
    return out, info


# ------------------------------------------------------------------ 家計調査
def build_survey(s_current) -> tuple[list[dict], dict]:
    info = {}
    # 日本
    j = pd.read_csv(RAW / "japan" / "kakei_quintile_kinrou.csv", dtype={"hh": str, "quintile": str})
    j = j.pivot_table(index=["hh", "quintile", "year"], columns="item", values="value")
    out = []
    for q, qname in [("00", "mean"), ("03", "q3")]:
        for y in YEARS:
            hh = "02" if y < 2000 else "04"
            try:
                r = j.loc[(hh, q, y)]
            except KeyError:
                continue
            k = 12.0 / r["世帯人員"]
            food = (r["食料"] - r["酒類"] - r["一般外食"]) * k
            base = dict(gross_income=r["実収入"] * k, dpi=r["可処分所得"] * k, food=food, clothing=r["被服及び履物"] * k,
                        housing=(r["住居"] + r["光熱・水道"]) * k, medical=r["保健医療"] * k,
                        tax=r["直接税"] * k, social_ins=r["社会保険料"] * k, persons=r["世帯人員"])
            note = "農林漁家世帯を除く" if hh == "02" else "農林漁家世帯を含む"
            out.append(rec(f"survey_{qname}", "JP", y, "official", note, **base))
            m = dict(base)
            m["housing"] = base["housing"] + r["土地家屋借金返済"] * k
            out.append(rec(f"survey_{qname}_mortgage", "JP", y, "official", note, **m))
    # 2000 年の継ぎ目（農林漁家世帯を除く→含む）
    for q in ["00", "03"]:
        a, b = j.loc[("02", q, 2000)], j.loc[("04", q, 2000)]
        info[f"jp_seam_2000_q{q}"] = round((b["可処分所得"] / b["世帯人員"]) / (a["可処分所得"] / a["世帯人員"]) - 1, 4)
    # 1984 年（平均のみ）は既存の家計調査（表20-2-c、農林漁家世帯を除く、同じ定義）で補う
    jc = s_current[s_current.country == "JP"].set_index("year")
    r = jc.loc[1984]
    out.append(rec("survey_mean", "JP", 1984, "official", "表20-2-c（既存系列、農林漁家世帯を除く）",
                   gross_income=r.gross_income, dpi=r.dpi, food=r.food, clothing=r.clothing, housing=r.housing,
                   medical=r.medical, tax=r.tax, social_ins=r.social_ins))
    chk = [o for o in out if o["basis"] == "survey_mean" and o["year"] == 1985][0]
    info["jp_1985_db_vs_t20_2c_dpi"] = round(chk["dpi"] / jc.loc[1985, "dpi"] - 1, 4)

    # 米国（CEX）
    d = pd.read_csv(RAW / "us" / "cex_lb01.csv", dtype={"item": str, "char": str})
    p = d.pivot_table(index=["char", "year"], columns="item", values="value")
    for ch, qname in [("01", "mean"), ("04", "q3")]:
        pc = p.loc[ch]
        # 公的な社会保険料（Social Security〔Medicare の HI を含む FICA〕・政府職員年金・鉄道退職年金）の比率。
        # 2009 年以前は内訳がないので「Retirement, pensions, and Social Security」に 2010〜2012 年の平均比率を掛ける（推計）
        pub = pc[["800940", "800910", "800920"]].sum(axis=1, min_count=1)
        share = (pub / pc["PENSIONS"]).loc[2010:2012].mean()
        info[f"us_public_si_share_2010_12_{qname}"] = round(float(share), 4)
        for y in YEARS:
            if y not in pc.index:
                continue
            r = pc.loc[y]
            n = r["980010"]
            if pd.notna(r.get("800940")):
                si, qual, note = pub[y], "official", ""
            else:
                si, qual, note = r["PENSIONS"] * share, "estimated", "社会保険料は2010〜12年の比率で推計"
            if y < 2004:
                note = (note + "; " if note else "") + "所得は完全回答者のみ（2004年から所得を補完）"
            if 2004 <= y < 2013:
                note = (note + "; " if note else "") + "税は回答値（2013年から TAXSIM で推計）"
            dpi = (r["INCAFTTX"] - si) / n if pd.notna(r.get("INCAFTTX")) else np.nan
            base = dict(gross_income=r["INCBEFTX"] / n, dpi=dpi, food=r["FOODHOME"] / n, clothing=r["APPAREL"] / n,
                        housing=(r["RNTDWELL"] + r["UTILS"]) / n, medical=r["HEALTH"] / n,
                        tax=r["PERSTAX"] / n if pd.notna(r.get("PERSTAX")) else np.nan, social_ins=si / n, persons=n)
            out.append(rec(f"survey_{qname}", "US", y, qual, note, **base))
            m = dict(base)
            m["housing"] = (r["RNTDWELL"] + r["UTILS"] + r["OWNDWELL"] + abs(r["MRTPRINP"])) / n
            out.append(rec(f"survey_{qname}_mortgage", "US", y, qual, note, **m))
    return out, info


# ------------------------------------------------------------------ 派生・倍率・分解
def derive(df: pd.DataFrame, cpi, ppp) -> pd.DataFrame:
    df = df.copy()
    df["disc"] = df.dpi - (df.food + df.clothing + df.housing + df.medical)
    if "dpi_xir" in df:
        df["disc_xir"] = df.dpi_xir - (df.food + df.clothing + df.housing_xir + df.medical)
    df["cpi"] = [cpi[c].get(y, np.nan) for c, y in zip(df.country, df.year)]
    df["ppp"] = df.country.map(ppp)
    for k in ITEMS + ["dpi_xir", "housing_xir", "disc_xir", "tax", "social_ins"]:
        if k in df:
            df["p_" + k] = df[k] * 100 / df.cpi / df.ppp
    return df


def ratios(df: pd.DataFrame, gdppc) -> pd.DataFrame:
    rows = []
    for b, d in df.groupby("basis"):
        jp = d[d.country == "JP"].set_index("year")
        us = d[d.country == "US"].set_index("year")
        for y in sorted(set(jp.index) & set(us.index)):
            r = dict(basis=b, year=y, quality="official")
            if "official" not in (jp.loc[y, "quality"], us.loc[y, "quality"]) or jp.loc[y, "quality"] != "official" \
                    or us.loc[y, "quality"] != "official":
                r["quality"] = "estimated" if "estimated" in (jp.loc[y, "quality"], us.loc[y, "quality"]) else "spliced"
            for k in ITEMS + ["disc_xir"]:
                if "p_" + k in us and pd.notna(us.loc[y, "p_" + k]) and pd.notna(jp.loc[y, "p_" + k]):
                    r["ratio_" + k] = us.loc[y, "p_" + k] / jp.loc[y, "p_" + k]
            rows.append(r)
    out = pd.DataFrame(rows)
    g = pd.DataFrame({"year": YEARS})
    g["ratio_gdppc"] = [gdppc["US"].get(y, np.nan) / gdppc["JP"].get(y, np.nan) for y in YEARS]
    return out, g


def decompose(df: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    """真水の倍率＝可処分所得の倍率 ×（1−米国の必須比率）÷（1−日本の必須比率）。
    各支出項目について「米国の可処分所得に対する比率を日本と同じにしたら真水の倍率がどうなるか」を出す。"""
    rows = []
    for (b, y), d in df[df.year.isin(years)].groupby(["basis", "year"]):
        if set(d.country) != {"JP", "US"}:
            continue
        jp, us = d[d.country == "JP"].iloc[0], d[d.country == "US"].iloc[0]
        if pd.isna(us.p_disc) or pd.isna(jp.p_disc):
            continue
        sh = {c: {k: r["p_" + k] / r.p_dpi for k in ["food", "clothing", "housing", "medical"]} for c, r in
              [("JP", jp), ("US", us)]}
        base = us.p_disc / jp.p_disc
        r = dict(basis=b, year=y, ratio_gross=us.p_gross_income / jp.p_gross_income, ratio_dpi=us.p_dpi / jp.p_dpi,
                 ratio_disc=base, disc_share_jp=jp.p_disc / jp.p_dpi, disc_share_us=us.p_disc / us.p_dpi)
        for k in ["food", "clothing", "housing", "medical"]:
            r[f"share_{k}_jp"] = sh["JP"][k]
            r[f"share_{k}_us"] = sh["US"][k]
            e_us = sum(sh["US"].values()) - sh["US"][k] + sh["JP"][k]
            r[f"ratio_disc_if_us_{k}_eq_jp"] = (us.p_dpi * (1 - e_us)) / jp.p_disc
            r[f"ratio_{k}"] = us["p_" + k] / jp["p_" + k]
        rows.append(r)
    return pd.DataFrame(rows)


def main() -> None:
    s, cpi, ppp, pop, gdppc = load_common()
    recs = build_current(s)
    sna, info1 = build_sna(pop, s)
    sv, info2 = build_survey(s)
    df = pd.DataFrame(recs + sna + sv)
    df = derive(df, cpi, ppp).sort_values(["basis", "country", "year"]).reset_index(drop=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(PROCESSED / "harmonized.csv", index=False, float_format="%.6g")
    rt, g = ratios(df, gdppc)
    rt.to_csv(PROCESSED / "harmonized_ratio.csv", index=False, float_format="%.5g")
    latest = {b: int(d.dropna(subset=["ratio_disc"]).year.max()) for b, d in rt.groupby("basis")
              if d.ratio_disc.notna().any()}
    dec_years = sorted(set(KEY_YEARS) | set(latest.values()))
    dc = decompose(df, dec_years)
    dc.to_csv(PROCESSED / "harmonized_decomp.csv", index=False, float_format="%.4g")

    def clean(v):
        if isinstance(v, (float, np.floating)):
            return None if (math.isnan(v) or math.isinf(v)) else round(float(v), 4)
        if isinstance(v, np.integer):
            return int(v)
        return v

    # 感度: 家計消費の PPP ではなく GDP の PPP で換算した場合、米国/日本の倍率は一律に k で割った値になる
    wb = pd.read_csv(RAW / "sna" / "worldbank_pop_gdppc.csv")
    pg = wb[(wb.indicator == "PA.NUS.PPP") & (wb.year == 2020)].set_index("iso3")["value"]
    info = {**info1, **info2, "ppp_hfce_over_gdp_jp_2020": round(ppp["JP"] / float(pg["JPN"]), 4)}

    # 1人当たり GDP の倍率から SNA の可処分所得の倍率への橋渡し（恒等式）:
    #   可処分所得の倍率 = (B6G/GDP の米日比) × (この推計の換算での1人当たり GDP の倍率)
    #   この推計の換算での GDP の倍率 = PPP の違い（家計消費 PPP ÷ GDP PPP）× その他（CPI と GDP デフレーター、PPP の年）× 世界銀行の倍率
    gdp = {c: wb[(wb.iso3 == i) & (wb.indicator == "NY.GDP.MKTP.CN")].set_index("year")["value"].astype(float)
           for c, i in [("JP", "JPN"), ("US", "USA")]}
    bridge = []
    sna_df = df[df.basis == "sna"].set_index(["country", "year"])
    for y in sorted(set(KEY_YEARS + [latest.get("sna", 2024)])):
        try:
            v = {c: sna_df.loc[(c, y)] for c in ["JP", "US"]}
        except KeyError:
            continue
        if any(pd.isna(gdp[c].get(y)) for c in ["JP", "US"]) or pd.isna(gdppc["JP"].get(y, np.nan)):
            continue
        hh_share = {c: v[c].dpi * pop[c][y] / gdp[c][y] for c in ["JP", "US"]}
        gpc_ours = {c: gdp[c][y] / pop[c][y] * 100 / cpi[c][y] / ppp[c] for c in ["JP", "US"]}
        r_ours = gpc_ours["US"] / gpc_ours["JP"]
        r_wb = gdppc["US"][y] / gdppc["JP"][y]
        f_ppp = info["ppp_hfce_over_gdp_jp_2020"]
        bridge.append(dict(
            year=y, ratio_gdppc_wb=r_wb, factor_ppp=f_ppp, factor_other=r_ours / r_wb / f_ppp,
            ratio_gdppc_ours=r_ours, hh_share_jp=hh_share["JP"], hh_share_us=hh_share["US"],
            factor_hh_share=hh_share["US"] / hh_share["JP"], ratio_dpi_sna=v["US"].p_dpi / v["JP"].p_dpi,
        ))
    bridge = pd.DataFrame(bridge)
    bridge.to_csv(PROCESSED / "harmonized_bridge.csv", index=False, float_format="%.4g")
    print("GDP→可処分所得（SNA）の橋渡し:")
    print(bridge.round(3).to_string(index=False))

    keep = ["basis", "country", "year", "quality", "note"] + [c for c in df.columns if c.startswith("p_")]
    payload = dict(
        rows=[{k: clean(r[k]) for k in keep if k in r} for r in df.to_dict(orient="records")],
        ratios=[{k: clean(v) for k, v in r.items()} for r in rt.to_dict(orient="records")],
        gdppc=[{k: clean(v) for k, v in r.items()} for r in g.to_dict(orient="records")],
        decomp=[{k: clean(v) for k, v in r.items()} for r in dc.to_dict(orient="records")],
        latest=latest, info=info,
    )
    (PROCESSED / "harmonized.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print("info:", json.dumps(info, ensure_ascii=False))
    print("latest year by basis:", latest)
    # 主要年の倍率
    show = rt[rt.year.isin(dec_years)].copy()
    show = show.merge(g, on="year", how="left")
    pd.set_option("display.width", 200)
    for b in ["current", "sna", "sna_no_inkind", "sna_oop", "survey_mean", "survey_q3", "survey_mean_mortgage",
              "survey_q3_mortgage"]:
        d = show[show.basis == b][["year", "quality", "ratio_gross_income", "ratio_dpi", "ratio_disc", "ratio_gdppc"]]
        print(f"--- {b}")
        print(d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
