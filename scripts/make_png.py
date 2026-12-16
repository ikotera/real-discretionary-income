"""data/processed/series.csv から静的 PNG（matplotlib）を作る。日本語フォントは macOS の Hiragino を使う。"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from common import OUTPUT, PROCESSED  # noqa: E402

# ヒラギノ角ゴシック（ファイル名は NFD 正規化されていることがあるため glob で探す）
for f in sorted(pathlib.Path("/System/Library/Fonts").glob("*W[36].ttc")):
    font_manager.fontManager.addfont(str(f))
plt.rcParams["font.family"] = ["Hiragino Sans", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

COL = {"JP": "#d1495b", "US": "#2e6fbf", "CN": "#e0a100"}
NAME = {"JP": "日本", "US": "米国", "CN": "中国"}
CUR = {"JP": "円", "US": "ドル", "CN": "元"}
LAYERS = [  # 下から: 衣食住 → 医療 → 真水（ここまでの合計＝可処分所得）→ 税・社会保険料（合計＝名目所得）
    ("r_food", "食料", "#6aa84f"),
    ("r_clothing", "被服・履物", "#93c47d"),
    ("r_housing", "住居・光熱水道", "#45818e"),
    ("r_medical_oop", "医療：自己負担", "#c27ba0"),
    ("r_medical_premium", "医療：家計保険料", "#d5a6bd"),
    ("r_medical_employer", "医療：雇用主負担保険料", "#ead1dc"),
    ("r_disc_main", "真水", "#3d85c6"),
    ("r_other_noncons", "その他非消費", "#d9c5bc"),
    ("r_social_ins", "社会保険料", "#b59a8f"),
    ("r_tax", "直接税", "#8c6d62"),
]


def seg_plot(ax, d: pd.DataFrame, col: str, color: str, lw: float, alpha: float = 1.0, label: str | None = None):
    """品質で線種を変える: 低確度推計=点線、補間・推計を含む=破線、公表値=実線。"""
    q = d["quality"].where(~((d.country == "US") & (col.endswith("disc_main"))), d["medical_quality"])
    style = q.map(lambda v: ":" if v == "estimated_low" else ("-" if v in ("official", "benchmark") else "--"))
    if col.endswith("dpi"):
        style = q.map(lambda v: ":" if v == "estimated_low" else "-")
    ys, xs, st = d[col].values, d["year"].values, style.values
    first = True
    for i in range(1, len(xs)):
        s = ":" if ":" in (st[i - 1], st[i]) else ("--" if "--" in (st[i - 1], st[i]) else "-")
        ax.plot(xs[i - 1 : i + 1], ys[i - 1 : i + 1], s, color=color, lw=lw, alpha=alpha, label=label if first else None)
        first = False


def main() -> None:
    df = pd.read_csv(PROCESSED / "series.csv")
    fig = plt.figure(figsize=(15, 21.5), dpi=110)
    gs = fig.add_gridspec(4, 2, hspace=0.32, wspace=0.18)
    fig.suptitle("日米中の1人当たり実質可処分所得と「真水」（可処分所得 − 衣食住 − 医療）1970〜2025年", fontsize=15, y=0.995)

    ax = fig.add_subplot(gs[0, 0])
    for c in ["JP", "US", "CN"]:
        d = df[df.country == c]
        seg_plot(ax, d, "i_dpi", COL[c], 1.2, 0.55, f"{NAME[c]} 可処分所得")
        seg_plot(ax, d, "i_disc_main", COL[c], 2.4, 1.0, f"{NAME[c]} 真水")
    ax.set_yscale("log")
    ax.axvspan(1970, 1978, color="gray", alpha=0.12, lw=0)
    ax.set_title("(a) 実質指数（1980年＝100、対数目盛）")
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[0, 1])
    for c in ["JP", "US", "CN"]:
        d = df[df.country == c]
        seg_plot(ax, d, "p_dpi", COL[c], 1.2, 0.55, f"{NAME[c]} 可処分所得")
        seg_plot(ax, d, "p_disc_main", COL[c], 2.4, 1.0, f"{NAME[c]} 真水")
    ax.axvspan(1970, 1978, color="gray", alpha=0.12, lw=0)
    ax.set_title("(b) 水準：2020年 PPP 実質ドル（1人当たり・年額）")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[1, 0])
    for c in ["JP", "US", "CN"]:
        d = df[df.country == c].copy()
        d["pct_main"], d["pct_ffh"] = d.ratio_main * 100, d.ratio_ffh * 100
        seg_plot(ax, d, "pct_main", COL[c], 2.4, 1.0, f"{NAME[c]} 衣食住＋医療")
        ax.plot(d.year, d.pct_ffh, "-.", color=COL[c], lw=1.0, alpha=0.7, label=f"{NAME[c]} 衣食住のみ")
    ax.axvspan(1970, 1978, color="gray", alpha=0.12, lw=0)
    ax.set_title("(d) 必須支出比率（可処分所得に占める割合、%）")
    ax.set_ylim(0, None)
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3)

    pos = {"JP": gs[1, 1], "US": gs[2, 0], "CN": gs[2, 1]}
    for c, p in pos.items():
        ax = fig.add_subplot(p)
        d = df[df.country == c].copy()
        num = d.select_dtypes("number").columns
        d[num] = d[num].fillna(0)
        ys = [d[k].clip(lower=0).values for k, _, _ in LAYERS]
        ax.stackplot(d.year, *ys, labels=[lab for _, lab, _ in LAYERS], colors=[col for _, _, col in LAYERS], alpha=0.92)
        ax.plot(d.year, d.r_dpi, "k--", lw=1.2, label="可処分所得")
        if c == "CN":
            ax.axvspan(1970, 1978, color="gray", alpha=0.18, lw=0)
        ax.set_title(f"(c) {NAME[c]}の分解（2020年価格の{CUR[c]}、1人当たり年額）")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="upper left", ncol=2)
    # (f) 物差し別の米国/日本の倍率（真水）
    rp = PROCESSED / "harmonized_ratio.csv"
    if rp.exists():
        rt = pd.read_csv(rp)
        hj = pd.read_json(PROCESSED / "harmonized.json", typ="series")
        g = pd.DataFrame(hj["gdppc"])
        ax = fig.add_subplot(gs[3, :])
        bases = [
            ("current", "既存（日本＝家計調査・米国＝NIPA）", "#57606a", 2.4),
            ("sna", "SNA（OECD、家計 S14）", "#2e7d32", 2.4),
            ("survey_mean", "調査・平均（家計調査・CEX）", "#7b1fa2", 2.4),
            ("survey_q3", "調査・第III分位", "#ef6c00", 2.4),
            ("survey_q3_mortgage", "調査・第III分位＋住宅ローン返済", "#ffb74d", 1.4),
        ]
        for b, lab, col, lw in bases:
            d = rt[rt.basis == b].sort_values("year")
            ys, xs, qs = d.ratio_disc.values, d.year.values, d.quality.values
            first = True
            for i in range(1, len(xs)):
                st = "-" if (qs[i - 1] == "official" and qs[i] == "official") else "--"
                ax.plot(xs[i - 1 : i + 1], ys[i - 1 : i + 1], st, color=col, lw=lw, label=lab if first else None)
                first = False
        ax.plot(g.year, g.ratio_gdppc, ":", color="#777", lw=1.6, label="1人当たり GDP（PPP）の倍率（参考）")
        for y in [1992, 1994, 2000, 2004, 2013]:
            ax.axvline(y, color="#999", lw=0.6, ls=":")
        ax.set_xlim(1970, 2025)
        ax.set_ylim(0, None)
        ax.set_title("(f) 物差しをそろえた米国/日本の真水の倍率（1人当たり、2020年 PPP 実質ドルの比）。破線＝つなぎ・推計を含む。SNA の真水は医療の分類によらず同じ")
        ax.legend(fontsize=8, ncol=2, loc="lower left")
        ax.grid(alpha=0.3)
    fig.text(
        0.01, 0.003,
        "点線と網掛け＝低確度の推計（中国1970〜77年）、破線＝補間・外挿・推計を含む区間。日本＝家計調査（勤労者世帯）、米国＝BEA NIPA＋CMS NHE、"
        "中国＝NBS 統計年鑑・住民調査。実質化は各国 CPI 総合（日本は持家の帰属家賃を除く総合）。PPP は世界銀行2020年（家計消費）。",
        fontsize=8, color="#555",
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    out = OUTPUT / "real_discretionary_income.png"
    fig.savefig(out, bbox_inches="tight")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
