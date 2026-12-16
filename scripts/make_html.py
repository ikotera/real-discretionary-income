"""data/processed/series.json から自己完結の HTML（CDN なし・データ埋め込み・インライン SVG）を作る。"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from common import OUTPUT, PROCESSED  # noqa: E402

FIELDS = [
    "country", "year", "quality", "medical_quality", "xir_quality",
    "r_gross_income", "r_tax", "r_social_ins", "r_other_noncons", "r_dpi", "r_food", "r_clothing", "r_housing",
    "r_medical_oop", "r_medical_premium", "r_medical_employer", "r_medical", "r_disc_ffh", "r_disc_main",
    "r_dpi_xir", "r_housing_xir", "r_disc_main_xir",
    "p_dpi", "p_disc_ffh", "p_disc_main", "p_dpi_xir", "p_disc_main_xir", "p_medical",
    "i_dpi", "i_disc_ffh", "i_disc_main", "ratio_ffh", "ratio_main", "cpi",
]

SOURCES = [
    ("日本", "総務省統計局 家計調査（二人以上の世帯のうち勤労者世帯）日本の長期統計系列 表20-2-c（1963〜2010年）",
     "https://www.stat.go.jp/data/kakei/longtime/zuhyou/20-02-c.xls"),
    ("日本", "総務省統計局 家計調査 長期時系列 表2 用途分類（勤労者世帯、2000年〜）e-Stat",
     "https://www.e-stat.go.jp/stat-search/file-download?statInfId=000040270658&fileKind=4"),
    ("日本", "総務省統計局 2020年基準消費者物価指数 長期時系列 品目別価格指数 全国 年平均（持家の帰属家賃を除く総合）",
     "https://www.e-stat.go.jp/stat-search/file-download?statInfId=000032103938&fileKind=1"),
    ("米国", "BEA NIPA 年次一括ファイル（Table 2.1, 2.4.5, 3.6, 7.8, 7.9 の系列）",
     "https://apps.bea.gov/national/Release/TXT/NipaDataA.txt"),
    ("米国", "FRED CPI-U（CPIAUCSL）", "https://fred.stlouisfed.org/series/CPIAUCSL"),
    ("米国", "FRED 1人当たり可処分所得（A229RC0、検算用）", "https://fred.stlouisfed.org/series/A229RC0"),
    ("米国", "CMS National Health Expenditure Accounts: NHE Tables（表5-2 家計 sponsor、表5-6）",
     "https://www.cms.gov/files/zip/nhe-tables.zip"),
    ("米国", "CMS NHE: Type of Service and Source of Funds, CY 1960-2024",
     "https://www.cms.gov/files/zip/national-health-expenditures-type-service-source-funds-cy-1960-2024.zip"),
    ("中国", "国家統計局『中国統計年鑑2013』表11-2 城乡居民家庭人均收入及恩格尔系数 ほか",
     "https://www.stats.gov.cn/sj/ndsj/2013/indexch.htm"),
    ("中国", "国家統計局『中国統計年鑑』2005・2008・2010年版 城镇/农村居民家庭基本情况、农村生活消费支出构成",
     "https://www.stats.gov.cn/sj/ndsj/2010/indexch.htm"),
    ("中国", "国家統計局『中国統計年鑑2017』表6-1 全国居民人均收支情况（2013〜2016年、手で転記）",
     "https://www.stats.gov.cn/sj/ndsj/2017/html/CH0601.jpg"),
    ("中国", "国家統計局「2025年居民收入和消费支出情况」（2017〜2025年は各年の同名発表）",
     "https://www.stats.gov.cn/sj/zxfb/202601/t20260119_1962321.html"),
    ("中国", "IMF World Economic Outlook: CPI 上昇率（PCPIPCH、年鑑にない年の補完）",
     "https://www.imf.org/external/datamapper/PCPIPCH@WEO/CHN"),
    ("中国", "世界銀行 WDI: 家計最終消費支出・人口・GDP デフレーター（1970〜77年の推計）",
     "https://data.worldbank.org/indicator/NE.CON.PRVT.CN?locations=CN"),
    ("共通", "世界銀行 WDI: PPP 換算係数（家計最終消費支出、PA.NUS.PRVT.PP、2020年）",
     "https://data.worldbank.org/indicator/PA.NUS.PRVT.PP"),
    ("(f) SNA", "OECD Data Explorer: Annual non-financial accounts by institutional sector（DSD_NASEC10@DF_TABLE14）",
     "https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NASEC10@DF_TABLE14,/A.JPN+USA.S14+S1M.........."),
    ("(f) SNA", "OECD Data Explorer: 家計の目的別最終消費支出（米国 DSD_NAMAIN10@DF_TABLE5_T501、日本 DF_TABLE5A_T501）",
     "https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE5A_T501,/A.JPN.........."),
    ("(f) SNA", "内閣府 2009年度国民経済計算確報（2000年基準、1980〜2009年）家計の所得支出勘定・目的別消費（日本の1980〜93年のつなぎ）",
     "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/h21/h21_kaku_top.html"),
    ("(f) SNA", "内閣府 2024年度国民経済計算年次推計（2020年基準）家計の所得支出勘定（検算）",
     "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/2024/2024_kaku_top.html"),
    ("(f) SNA", "BEA NIPA: Medicare（W824RC）・Medicaid（W729RC）", "https://apps.bea.gov/national/Release/TXT/NipaDataA.txt"),
    ("(f) 調査", "BLS Consumer Expenditure Survey 年次表（税引前所得の五分位、表1101）。値は BLS 公開 API（系列 CXU…LB01…M）で取得",
     "https://www.bls.gov/cex/tables.htm"),
    ("(f) 調査", "総務省 家計調査 用途分類（年間収入五分位階級別）年次（e-Stat データベース 0002070005）",
     "https://www.e-stat.go.jp/dbview?sid=0002070005"),
    ("(f) 参考", "世界銀行 WDI: 1人当たり GDP（PPP、NY.GDP.PCAP.PP.KD）・人口（SP.POP.TOTL）",
     "https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.KD"),
]

TEMPLATE = r"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>日米中の1人当たり実質可処分所得と「真水」の推移（1970〜2025年）</title>
<style>
:root{
  --fg: var(--foreground, #1f2328);
  --bg: var(--background, #ffffff);
  --muted: var(--muted-foreground, #656d76);
  --line: var(--border, #d0d7de);
  --cardbg: var(--card, #ffffff);
  --jp: var(--chart-1, #d1495b);
  --us: var(--chart-2, #2e6fbf);
  --cn: var(--chart-3, #e0a100);
  --l-tax: #8c6d62; --l-si: #b59a8f; --l-onc: #d9c5bc;
  --l-food: #6aa84f; --l-cloth: #93c47d; --l-house: #45818e;
  --l-med: #c27ba0; --l-medp: #d5a6bd; --l-mede: #ead1dc; --l-disc: #3d85c6;
  --est: rgba(127,127,127,.12);
}
@media (prefers-color-scheme: dark){
  :root{ --fg: var(--foreground, #e6edf3); --bg: var(--background, #0d1117); --muted: var(--muted-foreground, #8b949e);
         --line: var(--border, #30363d); --cardbg: var(--card, #161b22); --est: rgba(200,200,200,.10); }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:"Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP",system-ui,sans-serif;line-height:1.6}
main{max-width:1180px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:1.35rem;margin:.2em 0 .3em}
h2{font-size:1.05rem;margin:0 0 .3em}
p.lead{color:var(--muted);margin:.2em 0 1em;font-size:.92rem}
section.card{background:var(--cardbg);border:1px solid var(--line);border-radius:10px;padding:14px 14px 10px;margin:14px 0}
.controls{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 6px}
.controls button{font:inherit;font-size:.82rem;padding:3px 10px;border-radius:999px;border:1px solid var(--line);background:transparent;color:var(--fg);cursor:pointer}
.controls button[aria-pressed="true"]{background:var(--fg);color:var(--bg);border-color:var(--fg)}
.chart{width:100%;height:360px;position:relative}
.chart.tall{height:420px}
svg{display:block;width:100%;height:100%;overflow:visible}
svg text{fill:var(--fg);font-size:11px}
svg .axis line, svg .axis path{stroke:var(--line)}
svg .grid line{stroke:var(--line);stroke-dasharray:2 3;opacity:.7}
svg .muted{fill:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.8rem;color:var(--muted);margin-top:4px}
.legend span{display:inline-flex;align-items:center;gap:5px}
.sw{display:inline-block;width:18px;height:0;border-top:3px solid currentColor}
.sw.box{width:12px;height:12px;border:none;border-radius:2px}
.tip{position:absolute;pointer-events:none;background:var(--cardbg);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font-size:.78rem;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;z-index:5}
table{border-collapse:collapse;width:100%;font-size:.8rem}
th,td{border-bottom:1px solid var(--line);padding:4px 6px;text-align:right;white-space:nowrap}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
.tablewrap{overflow-x:auto}
.note{font-size:.8rem;color:var(--muted)}
.note li{margin:.2em 0}
a{color:var(--us)}
</style>
</head>
<body>
<main>
<h1>日米中の1人当たり実質可処分所得と「真水」の推移（1970〜2025年）</h1>
<p class="lead">真水（主系列）＝可処分所得 − 衣食住（光熱・水道を含む）− 医療（自己負担＋家計が払う医療保険料。米国は雇用主負担の団体医療保険料も含む）。
実質値は各国の CPI 総合で 2020 年価格に換算。点線と網掛け＝低確度の推計区間、破線＝補間・外挿・推計を含む区間、縦の細線＝統計の継ぎ目。最新年は 2025 年（米国の医療のみ 2025 年は延長推計）。</p>

<section class="card" id="sec-a">
<h2>(a) 実質可処分所得と真水の指数（1980年＝100）</h2>
<div class="controls" data-group="a-series">
  <button data-v="both" aria-pressed="true">可処分所得と真水</button>
  <button data-v="dpi" aria-pressed="false">可処分所得のみ</button>
  <button data-v="disc" aria-pressed="false">真水のみ</button>
  <button data-v="ffh" aria-pressed="false">真水（衣食住のみ控除）も表示</button>
</div>
<div class="controls" data-group="a-scale">
  <button data-v="log" aria-pressed="true">対数目盛</button>
  <button data-v="lin" aria-pressed="false">線形目盛</button>
</div>
<div class="chart" id="chart-a"></div>
<div class="legend" id="leg-a"></div>
</section>

<section class="card" id="sec-b">
<h2>(b) 水準比較：2020年 PPP 実質ドル（1人当たり・年額）</h2>
<div class="controls" data-group="b-ir">
  <button data-v="main" aria-pressed="true">各国の公表定義（米・中2013〜は帰属家賃を含む）</button>
  <button data-v="xir" aria-pressed="false">帰属家賃を除く</button>
</div>
<div class="chart" id="chart-b"></div>
<div class="legend" id="leg-b"></div>
</section>

<section class="card" id="sec-c">
<h2>(c) 国別の分解（実質・自国通貨 2020 年価格、1人当たり年額）</h2>
<div class="controls" data-group="c-country">
  <button data-v="JP" aria-pressed="true">日本（円）</button>
  <button data-v="US" aria-pressed="false">米国（ドル）</button>
  <button data-v="CN" aria-pressed="false">中国（元）</button>
</div>
<div class="chart tall" id="chart-c"></div>
<div class="legend" id="leg-c"></div>
<p class="note" id="note-c"></p>
</section>

<section class="card" id="sec-d">
<h2>(d) 必須支出比率（可処分所得に占める衣食住＋医療）</h2>
<div class="controls" data-group="d-ir">
  <button data-v="main" aria-pressed="true">各国の公表定義</button>
  <button data-v="xir" aria-pressed="false">帰属家賃を除く</button>
</div>
<div class="chart" id="chart-d"></div>
<div class="legend" id="leg-d"></div>
</section>

<section class="card" id="sec-e">
<h2>(e) 主要年の値（1人当たり・年額）</h2>
<div class="tablewrap" id="table-e"></div>
<p class="note">実質は 2020 年価格の自国通貨、PPP は 2020 年の世界銀行 PPP（家計最終消費支出）で米ドル換算。医療は自己負担＋家計の医療保険料（米国は雇用主負担分を含む）。* は推計・補間を含む年。</p>
</section>

<section class="card" id="sec-f">
<h2>(f) 物差しをそろえた日米比較：米国/日本の倍率（1人当たり、2020年 PPP 実質ドルの比）</h2>
<p class="note">既存の推計（日本＝家計調査の勤労者世帯、米国＝国民所得統計 NIPA）は統計の範囲が違う。ここでは同じ物差しで測り直した。
<b>SNA</b>＝国民経済計算（OECD、家計部門 S14 の可処分所得 B6G と目的別消費 COICOP）。
<b>SNA・現物除く</b>＝米国の Medicare・Medicaid を所得と医療の両方から除いた版。
<b>SNA・医療は自己負担</b>＝米国の医療を自己負担だけにし、保険が払った分を所得からも除いた版。
<b>調査</b>＝日本の家計調査（二人以上の世帯のうち勤労者世帯）と米国の消費者支出調査 CEX（全消費単位）。平均と第III分位（年収五分位の中央）。「＋ローン」は住居に住宅ローンの返済を含めた版。
灰色の点線＝1人当たり GDP（PPP、世界銀行）の倍率（参考）。破線＝つなぎ・推計を含む区間。</p>
<div class="controls" data-group="f-metric">
  <button data-v="disc" aria-pressed="true">真水の倍率</button>
  <button data-v="dpi" aria-pressed="false">可処分所得の倍率</button>
  <button data-v="gross_income" aria-pressed="false">総所得の倍率</button>
</div>
<div class="controls" data-group="f-set">
  <button data-v="main" aria-pressed="true">主な物差し</button>
  <button data-v="all" aria-pressed="false">すべての物差し</button>
</div>
<div class="chart tall" id="chart-f"></div>
<div class="legend" id="leg-f"></div>
<div class="tablewrap" id="table-f"></div>
<p class="note" id="note-f"></p>
<h2 style="margin-top:12px">可処分所得に占める各支出の割合と、項目ごとの影響（最新年）</h2>
<div class="tablewrap" id="table-f2"></div>
<p class="note">「米国の○○の割合を日本と同じにした場合の真水の倍率」は、米国の可処分所得はそのままで、その支出項目の可処分所得に対する割合だけを日本の値に置き換えて計算した。元の真水の倍率との差が、その項目が倍率に与えている影響の目安になる。</p>
</section>

<section class="card">
<h2>定義・継ぎ目・限界（要点）</h2>
<ul class="note">
<li><b>日本</b>：家計調査「二人以上の世帯のうち勤労者世帯」の世帯平均を世帯人員で割った値（全世帯・全国民の平均ではない）。1999年までは農林漁家世帯を除く、2000年からは含む（2000年の差は −1.4%）。2018年に家計簿の改正あり。食料は外食（一般外食）と酒類を除く。住居は家賃地代と設備修繕で、持家の帰属家賃も住宅ローン返済も含まない。公的医療保険料は社会保険料として控除済み。民間の医療保険料は家計調査では「保険掛金」（消費支出外）で、対象外。CPI は持家の帰属家賃を除く総合。</li>
<li><b>米国</b>：BEA の個人所得勘定（家計＋非営利団体）を人口で割った値。名目所得＝個人所得＋本人負担の社会保険料。食料は家庭内消費用の食品・非アルコール飲料（外食・酒類を除く）。住居・公益事業は持家の帰属家賃を含む（「帰属家賃を除く」では支出から帰属家賃、所得から持家の純帰属家賃所得を除く）。医療＝NHE の自己負担＋家計の民間医療保険料（雇用主保険の本人負担分・個人加入）＋ Medicare Part B/D 等の保険料＋雇用主負担の団体医療保険料（NIPA、賃金への上乗せとして個人所得に含まれるため真水の側で控除）。給与の Medicare 税は社会保険料として控除済みで二重計上しない。家計保険料は1987年より前は1987年の比率による推計、2025年は PCE 医療の伸びによる延長推計。CPI は CPI-U。</li>
<li><b>中国</b>：1978〜2012年は都市（可処分所得）と農村（純収入）の別調査を年末人口で加重。消費の構成は年鑑の基準年（1990年以降）から補間し、1978〜89年は1990年の比率で固定（破線）。食料はエンゲル係数（毎年）を使用。税・社会保険料は都市が「全部年収入−可処分所得」、農村が「税費支出」（いずれも基準年から補間）で、2013年以降は公表値が純額のため分離できない。1970〜77年は1978年値を世界銀行の家計消費/人で遡及した低確度の推計（点線・網掛け）。2013年から全国住民調査に切り替わり、帰属家賃を所得と居住に含む（「帰属家賃を除く」は2013〜16年が年鑑の現金ベース値、2017年以降は2016年の比率による推計）。食品烟酒は外食・酒・たばこを含む。医療は医疗保健（自己負担）で、医療保険の本人負担は可処分所得の算出で控除済み。CPI は NBS 居民消费价格指数（欠けた年は IMF WEO、1979年は都市・農村の暗黙デフレーター、1977年以前は GDP デフレーター）。</li>
<li>PPP は 2020 年の 1 時点の値で各国の実質系列を換算しており、時点ごとの PPP の変化は反映しない。</li>
</ul>
</section>

<section class="card">
<h2>出典</h2>
<ul class="note" id="sources"></ul>
<p class="note">生成: make_html.py（data/processed/series.json を埋め込み）。</p>
</section>
</main>
<div class="tip" id="tip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
"use strict";
const D = JSON.parse(document.getElementById('data').textContent);
const ROWS = D.rows, META = D.meta, SOURCES = D.sources;
const C = ['JP','US','CN'];
const NAME = {JP:'日本', US:'米国', CN:'中国'};
const CUR = {JP:'円', US:'ドル', CN:'元'};
const COLVAR = {JP:'--jp', US:'--us', CN:'--cn'};
const SEAMS = [
  {c:'JP', y:2000, t:'日:農林漁家を含む'}, {c:'JP', y:2018, t:'日:家計簿改正'},
  {c:'CN', y:1978, t:'中:推計→年鑑'}, {c:'CN', y:2013, t:'中:全国住民調査'},
  {c:'US', y:1987, t:'米:NHE sponsor表'}
];
const byC = {}; C.forEach(c => byC[c] = ROWS.filter(r => r.country === c).sort((a,b)=>a.year-b.year));
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#888';
const fmt = (v, d=0) => v == null ? '—' : v.toLocaleString('ja-JP', {maximumFractionDigits:d, minimumFractionDigits:d});
const state = {'a-series':'both','a-scale':'log','b-ir':'main','c-country':'JP','d-ir':'main','f-metric':'disc','f-set':'main'};
const tip = document.getElementById('tip');
const NS = 'http://www.w3.org/2000/svg';
function el(tag, attrs, parent){ const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }

// 品質: 'e'=低確度推計（点線）, 'x'=補間・外挿・推計を含む（破線）, 'o'=公表値（実線）
function qual(r, kind){
  const q = kind === 'dpi' ? (r.quality === 'estimated_low' ? 'estimated_low' : 'official')
          : kind === 'xir' ? r.xir_quality
          : (r.country === 'US' ? r.medical_quality : r.quality);
  if (q === 'estimated_low') return 'e';
  if (q === 'official' || q === 'benchmark') return 'o';
  return 'x';
}

function niceTicks(lo, hi, n){
  const span = hi - lo, step0 = span / Math.max(1,n), mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const err = step0 / mag, step = (err >= 7 ? 10 : err >= 3 ? 5 : err >= 1.5 ? 2 : 1) * mag;
  const out = []; for (let v = Math.ceil(lo/step)*step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10)); return out;
}
function logTicks(lo, hi){
  const out = []; for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) for (const m of [1,2,5]) { const v = m*Math.pow(10,e); if (v >= lo*0.999 && v <= hi*1.001) out.push(v); } return out;
}

// 汎用の折れ線（series: [{key, label, color, dash, pts:[{x,y,q,row}]}]）
function lineChart(host, series, opt){
  host.innerHTML = '';
  const W = host.clientWidth || 800, H = host.clientHeight || 360;
  const m = {l:64, r:16, t:12, b:28};
  const svg = el('svg', {viewBox:`0 0 ${W} ${H}`, role:'img', 'aria-label':opt.title||''}, host);
  const xs = [META.years[0], META.years[1]];
  let ys = []; series.forEach(s => s.pts.forEach(p => { if (p.y != null && isFinite(p.y)) ys.push(p.y); }));
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (opt.zero) lo = Math.min(0, lo);
  if (opt.log) { lo = Math.max(lo, 1e-9); } else { const pad = (hi-lo)*0.05; hi += pad; if (!opt.zero) lo -= pad; }
  const X = x => m.l + (x - xs[0]) / (xs[1]-xs[0]) * (W - m.l - m.r);
  const Y = opt.log ? (y => m.t + (Math.log(hi) - Math.log(y)) / (Math.log(hi) - Math.log(lo)) * (H - m.t - m.b))
                    : (y => m.t + (hi - y) / (hi - lo) * (H - m.t - m.b));
  // 低確度推計の網掛け
  if (opt.shade) opt.shade.forEach(([a,b]) => el('rect', {x:X(a), y:m.t, width:X(b)-X(a), height:H-m.t-m.b, fill:'var(--est)'}, svg));
  const g = el('g', {class:'grid'}, svg);
  const yt = opt.log ? logTicks(lo, hi) : niceTicks(lo, hi, 6);
  yt.forEach(v => { el('line', {x1:m.l, x2:W-m.r, y1:Y(v), y2:Y(v)}, g); const t = el('text', {x:m.l-6, y:Y(v)+4, 'text-anchor':'end', class:'muted'}, svg); t.textContent = opt.yfmt ? opt.yfmt(v) : fmt(v); });
  const ax = el('g', {class:'axis'}, svg);
  el('line', {x1:m.l, x2:W-m.r, y1:H-m.b, y2:H-m.b}, ax);
  for (let x = 1970; x <= 2025; x += 5) { el('line', {x1:X(x), x2:X(x), y1:H-m.b, y2:H-m.b+4}, ax); const t = el('text', {x:X(x), y:H-m.b+16, 'text-anchor':'middle', class:'muted'}, svg); t.textContent = x; }
  // 継ぎ目
  (opt.seams||[]).forEach((s, i) => { el('line', {x1:X(s.y), x2:X(s.y), y1:m.t, y2:H-m.b, stroke:css(COLVAR[s.c]), 'stroke-width':1, 'stroke-dasharray':'1 3', opacity:.8}, svg);
    const t = el('text', {x:X(s.y)+3, y:m.t+10+ (i%3)*11, class:'muted', 'font-size':'9'}, svg); t.textContent = s.t; });
  // 線（品質ごとに線種を変える）
  series.forEach(s => {
    const col = s.color;
    for (let i = 1; i < s.pts.length; i++) {
      const a = s.pts[i-1], b = s.pts[i];
      if (a.y == null || b.y == null || !isFinite(a.y) || !isFinite(b.y)) continue;
      const q = (a.q === 'e' || b.q === 'e') ? 'e' : (a.q === 'x' || b.q === 'x') ? 'x' : 'o';
      const dash = q === 'e' ? '1.5 3' : q === 'x' ? '5 3' : (s.dash || '');
      el('line', {x1:X(a.x), y1:Y(a.y), x2:X(b.x), y2:Y(b.y), stroke:col, 'stroke-width': s.width || 2, 'stroke-dasharray': dash, 'stroke-linecap':'round', opacity: s.opacity || 1}, svg);
    }
  });
  // ホバー
  const hl = el('line', {y1:m.t, y2:H-m.b, stroke:'var(--muted)', 'stroke-width':1, visibility:'hidden'}, svg);
  const ov = el('rect', {x:m.l, y:m.t, width:W-m.l-m.r, height:H-m.t-m.b, fill:'transparent'}, svg);
  ov.addEventListener('mousemove', ev => {
    const r = svg.getBoundingClientRect(); const px = (ev.clientX - r.left) * W / r.width;
    const yr = Math.round(xs[0] + (px - m.l) / (W - m.l - m.r) * (xs[1]-xs[0]));
    hl.setAttribute('x1', X(yr)); hl.setAttribute('x2', X(yr)); hl.setAttribute('visibility','visible');
    let html = `<b>${yr}年</b>`;
    series.forEach(s => { const p = s.pts.find(p => p.x === yr); if (p && p.y != null) html += `<br><span style="color:${s.color}">■</span> ${s.label}: ${opt.tfmt ? opt.tfmt(p.y) : fmt(p.y)}${p.q==='e'?'（低確度推計）':p.q==='x'?'（推計・補間を含む）':''}`; });
    tip.innerHTML = html; tip.style.display = 'block';
    const hr = host.getBoundingClientRect();
    tip.style.left = Math.min(window.innerWidth - tip.offsetWidth - 8, ev.clientX + 14 + window.scrollX) + 'px';
    tip.style.top = (ev.clientY + 14 + window.scrollY) + 'px';
  });
  ov.addEventListener('mouseleave', () => { tip.style.display = 'none'; hl.setAttribute('visibility','hidden'); });
}

function legend(id, items){
  document.getElementById(id).innerHTML = items.map(it => `<span><i class="sw${it.box?' box':''}" style="${it.box?`background:${it.color}`:`color:${it.color};border-top-style:${it.style||'solid'}`}"></i>${it.label}</span>`).join('');
}

function drawA(){
  const mode = state['a-series'], series = [];
  C.forEach(c => {
    const col = css(COLVAR[c]);
    if (mode !== 'disc') series.push({label:`${NAME[c]} 可処分所得`, color:col, width:1.6, opacity:.55,
      pts: byC[c].map(r => ({x:r.year, y:r.i_dpi, q:qual(r,'dpi')}))});
    if (mode !== 'dpi') series.push({label:`${NAME[c]} 真水`, color:col, width:2.8,
      pts: byC[c].map(r => ({x:r.year, y:r.i_disc_main, q:qual(r,'disc')}))});
    if (mode === 'ffh') series.push({label:`${NAME[c]} 真水（衣食住のみ控除）`, color:col, width:1.4, opacity:.8, dash:'6 2 1 2',
      pts: byC[c].map(r => ({x:r.year, y:r.i_disc_ffh, q:qual(r,'disc')}))});
  });
  lineChart(document.getElementById('chart-a'), series, {log: state['a-scale']==='log', seams:SEAMS, shade:[[1970,1978]], yfmt:v=>fmt(v), tfmt:v=>fmt(v,1)});
  const items = C.map(c => ({label:NAME[c], color:css(COLVAR[c]), box:true}));
  items.push({label:'太線＝真水、細線＝可処分所得', color:'var(--muted)'}, {label:'点線＝低確度推計', color:'var(--muted)', style:'dotted'}, {label:'破線＝補間・推計を含む', color:'var(--muted)', style:'dashed'});
  legend('leg-a', items);
}

function drawB(){
  const xir = state['b-ir'] === 'xir', series = [];
  C.forEach(c => {
    const col = css(COLVAR[c]);
    series.push({label:`${NAME[c]} 可処分所得`, color:col, width:1.6, opacity:.55, pts: byC[c].map(r => ({x:r.year, y: xir ? r.p_dpi_xir : r.p_dpi, q: xir ? qual(r,'xir') : qual(r,'dpi')}))});
    series.push({label:`${NAME[c]} 真水`, color:col, width:2.8, pts: byC[c].map(r => ({x:r.year, y: xir ? r.p_disc_main_xir : r.p_disc_main, q: xir ? qual(r,'xir') : qual(r,'disc')}))});
  });
  lineChart(document.getElementById('chart-b'), series, {zero:true, seams:SEAMS, shade:[[1970,1978]], yfmt:v=>'$'+fmt(v), tfmt:v=>'$'+fmt(v)});
  legend('leg-b', [...C.map(c => ({label:NAME[c], color:css(COLVAR[c]), box:true})), {label:'太線＝真水、細線＝可処分所得（2020年 PPP 実質ドル）', color:'var(--muted)'}]);
}

const LAYERS = [  // 上から表示順。積み上げは逆順（下から 食料→…→真水→税）
  {k:'r_tax', label:'直接税（中国は税・社会保険料の合計）', v:'--l-tax'},
  {k:'r_social_ins', label:'社会保険料（本人負担）', v:'--l-si'},
  {k:'r_other_noncons', label:'その他の非消費支出（日本）', v:'--l-onc'},
  {k:'r_disc_main', label:'真水', v:'--l-disc'},
  {k:'r_medical_employer', label:'医療：雇用主負担の医療保険料（米国）', v:'--l-mede'},
  {k:'r_medical_premium', label:'医療：家計の医療保険料', v:'--l-medp'},
  {k:'r_medical_oop', label:'医療：自己負担', v:'--l-med'},
  {k:'r_housing', label:'住居・光熱・水道', v:'--l-house'},
  {k:'r_clothing', label:'被服・履物', v:'--l-cloth'},
  {k:'r_food', label:'食料', v:'--l-food'},
];
function drawC(){
  const c = state['c-country'], host = document.getElementById('chart-c'); host.innerHTML = '';
  const rows = byC[c], W = host.clientWidth || 800, H = host.clientHeight || 420, m = {l:78, r:16, t:12, b:28};
  const svg = el('svg', {viewBox:`0 0 ${W} ${H}`}, host);
  const lay = LAYERS.slice().reverse(); // 下から: 食料 → … → 真水 → 税（真水の上端＝可処分所得）
  const tot = rows.map(r => lay.reduce((s,L) => s + Math.max(0, r[L.k] || 0), 0));
  const hi = Math.max(...tot) * 1.04;
  const X = x => m.l + (x - 1970) / 55 * (W - m.l - m.r), Y = y => m.t + (hi - y) / hi * (H - m.t - m.b);
  el('rect', {x:X(1970), y:m.t, width:X(1978)-X(1970), height:H-m.t-m.b, fill: c==='CN' ? 'var(--est)' : 'transparent'}, svg);
  const g = el('g', {class:'grid'}, svg);
  niceTicks(0, hi, 6).forEach(v => { el('line', {x1:m.l, x2:W-m.r, y1:Y(v), y2:Y(v)}, g); const t = el('text', {x:m.l-6, y:Y(v)+4, 'text-anchor':'end', class:'muted'}, svg); t.textContent = fmt(v); });
  for (let x = 1970; x <= 2025; x += 5) { const t = el('text', {x:X(x), y:H-m.b+16, 'text-anchor':'middle', class:'muted'}, svg); t.textContent = x; }
  const base = rows.map(() => 0);
  lay.forEach(L => {
    const top = rows.map((r,i) => base[i] + Math.max(0, r[L.k] || 0));
    if (top.every((v,i) => v === base[i])) return;
    let d = rows.map((r,i) => `${i?'L':'M'}${X(r.year)},${Y(top[i])}`).join('');
    d += rows.slice().reverse().map((r,j) => { const i = rows.length-1-j; return `L${X(r.year)},${Y(base[i])}`; }).join('') + 'Z';
    el('path', {d, fill:css(L.v), stroke:'none', opacity:.92}, svg);
    top.forEach((v,i) => base[i] = v);
  });
  // 可処分所得の線
  el('path', {d: rows.map((r,i) => `${i?'L':'M'}${X(r.year)},${Y(r.r_dpi)}`).join(''), fill:'none', stroke:'var(--fg)', 'stroke-width':1.5, 'stroke-dasharray':'4 2'}, svg);
  SEAMS.filter(s => s.c === c).forEach(s => { el('line', {x1:X(s.y), x2:X(s.y), y1:m.t, y2:H-m.b, stroke:'var(--fg)', 'stroke-dasharray':'1 3'}, svg); const t = el('text', {x:X(s.y)+3, y:m.t+10, class:'muted', 'font-size':'9'}, svg); t.textContent = s.t; });
  const ov = el('rect', {x:m.l, y:m.t, width:W-m.l-m.r, height:H-m.t-m.b, fill:'transparent'}, svg);
  ov.addEventListener('mousemove', ev => {
    const rr = svg.getBoundingClientRect(); const px = (ev.clientX - rr.left) * W / rr.width;
    const yr = Math.round(1970 + (px - m.l) / (W - m.l - m.r) * 55); const r = rows.find(r => r.year === yr); if (!r) return;
    let html = `<b>${NAME[c]} ${yr}年</b>（${CUR[c]}、2020年価格）<br>名目所得: ${fmt(r.r_gross_income)}<br>可処分所得: ${fmt(r.r_dpi)}`;
    LAYERS.forEach(L => { if (r[L.k]) html += `<br>${L.label}: ${fmt(r[L.k])}`; });
    tip.innerHTML = html; tip.style.display = 'block';
    tip.style.left = Math.min(window.innerWidth - tip.offsetWidth - 8, ev.clientX + 14 + window.scrollX) + 'px'; tip.style.top = (ev.clientY + 14 + window.scrollY) + 'px';
  });
  ov.addEventListener('mouseleave', () => tip.style.display = 'none');
  legend('leg-c', [...LAYERS.filter(L => rows.some(r => r[L.k])).map(L => ({label:L.label, color:css(L.v), box:true})), {label:'可処分所得（破線）', color:'var(--fg)', style:'dashed'}]);
  document.getElementById('note-c').textContent = {
    JP:'積み上げの合計＝実収入（名目所得）。家計調査（勤労者世帯）の世帯平均を世帯人員で割った値。',
    US:'積み上げの合計＝個人所得＋本人負担の社会保険料。雇用主負担の団体医療保険料は個人所得に含まれるため、医療の一部として控除している。',
    CN:'1978〜2012年の税・社会保険料は年鑑の基準年から補間した推計。2013年以降は公表値が純額のため税・社会保険料の層がない（合計＝可処分所得）。1970〜77年（網掛け）は低確度の推計。'
  }[c];
}

function drawD(){
  const xir = state['d-ir'] === 'xir', series = [];
  C.forEach(c => {
    const col = css(COLVAR[c]);
    series.push({label:`${NAME[c]} 衣食住＋医療`, color:col, width:2.6, pts: byC[c].map(r => ({x:r.year, y: 100*(xir ? (r.r_food + r.r_clothing + r.r_housing_xir + r.r_medical)/r.r_dpi_xir : r.ratio_main), q: xir ? qual(r,'xir') : qual(r,'disc')}))});
    series.push({label:`${NAME[c]} 衣食住のみ`, color:col, width:1.3, opacity:.7, dash:'6 2 1 2', pts: byC[c].map(r => ({x:r.year, y: 100*(xir ? (r.r_food + r.r_clothing + r.r_housing_xir)/r.r_dpi_xir : r.ratio_ffh), q: xir ? qual(r,'xir') : qual(r,'disc')}))});
  });
  lineChart(document.getElementById('chart-d'), series, {zero:true, seams:SEAMS, shade:[[1970,1978]], yfmt:v=>fmt(v)+'%', tfmt:v=>fmt(v,1)+'%'});
  legend('leg-d', [...C.map(c => ({label:NAME[c], color:css(COLVAR[c]), box:true})), {label:'太線＝衣食住＋医療（主系列）、細い一点鎖線＝衣食住のみ', color:'var(--muted)'}]);
}

function drawE(){
  const yrs = [1970,1980,1990,2000,2010,2020,META.years[1]];
  let h = '<table><thead><tr><th>国</th><th>年</th><th>可処分所得（実質）</th><th>医療（実質）</th><th>真水・衣食住のみ（実質）</th><th>真水・主系列（実質）</th><th>可処分所得（PPP$）</th><th>真水・主系列（PPP$）</th><th>必須支出比率（衣食住）</th><th>必須支出比率（＋医療）</th></tr></thead><tbody>';
  C.forEach(c => yrs.forEach(y => { const r = byC[c].find(r => r.year === y); if (!r) return; const star = (qual(r,'disc') !== 'o') ? '*' : '';
    h += `<tr><td>${NAME[c]}</td><td>${y}${star}</td><td>${fmt(r.r_dpi)} ${CUR[c]}</td><td>${fmt(r.r_medical)} ${CUR[c]}</td><td>${fmt(r.r_disc_ffh)} ${CUR[c]}</td><td>${fmt(r.r_disc_main)} ${CUR[c]}</td><td>$${fmt(r.p_dpi)}</td><td>$${fmt(r.p_disc_main)}</td><td>${fmt(100*r.ratio_ffh,1)}%</td><td>${fmt(100*r.ratio_main,1)}%</td></tr>`; }));
  document.getElementById('table-e').innerHTML = h + '</tbody></table>';
}

// ---------------------------------------------------------------- (f) 物差し別の倍率
const H = D.harm;
const BASES = [
  {b:'current', label:'既存（日本＝家計調査・米国＝NIPA）', col:'#57606a', w:2.6, main:true},
  {b:'sna', label:'SNA（OECD、家計 S14）', col:'#2e7d32', w:2.6, main:true},
  {b:'sna_no_inkind', label:'SNA・Medicare/Medicaid を除く', col:'#66bb6a', w:1.6, main:false},
  {b:'sna_oop', label:'SNA・医療は自己負担のみ', col:'#9ccc65', w:1.6, main:false},
  {b:'survey_mean', label:'調査・平均', col:'#7b1fa2', w:2.6, main:true},
  {b:'survey_q3', label:'調査・第III分位', col:'#ef6c00', w:2.6, main:true},
  {b:'survey_mean_mortgage', label:'調査・平均＋ローン返済', col:'#ba68c8', w:1.6, main:false},
  {b:'survey_q3_mortgage', label:'調査・第III分位＋ローン返済', col:'#ffb74d', w:1.6, main:false},
];
const SEAMS_F = [
  {c:'US', y:1992, t:'米SNA: S14開始'}, {c:'JP', y:1994, t:'日SNA: 2020年基準'},
  {c:'JP', y:2000, t:'日調査: 農林漁家含む'}, {c:'US', y:2004, t:'CEX: 所得の補完'},
  {c:'US', y:2010, t:'CEX: 社保の内訳'}, {c:'US', y:2013, t:'CEX: 税推計'}
];
function drawF(){
  if (!H) return;
  const m = state['f-metric'], all = state['f-set'] === 'all', series = [];
  BASES.filter(B => all || B.main).forEach(B => {
    const rs = H.ratios.filter(r => r.basis === B.b).sort((a,b) => a.year-b.year);
    series.push({label:B.label, color:B.col, width:B.w, pts: rs.map(r => ({x:r.year, y:r['ratio_'+m], q: r.quality === 'official' ? 'o' : 'x'}))});
  });
  series.push({label:'1人当たり GDP（PPP）', color:'#9e9e9e', width:1.6, dash:'2 3', pts: H.gdppc.map(r => ({x:r.year, y:r.ratio_gdppc, q:'o'}))});
  lineChart(document.getElementById('chart-f'), series, {zero:true, seams:SEAMS_F, yfmt:v=>fmt(v,1)+'倍', tfmt:v=>fmt(v,2)+'倍'});
  legend('leg-f', [...BASES.filter(B => all || B.main).map(B => ({label:B.label, color:B.col})), {label:'1人当たり GDP（PPP）の倍率', color:'#9e9e9e', style:'dotted'}, {label:'破線＝つなぎ・推計を含む', color:'var(--muted)', style:'dashed'}]);
}
function drawFTable(){
  if (!H) return;
  const g = y => { const r = H.gdppc.find(r => r.year === y); return r ? r.ratio_gdppc : null; };
  const f2 = v => v == null ? '—' : fmt(v,2);
  let h = '<table><thead><tr><th>物差し</th><th>年</th><th>総所得の倍率</th><th>可処分所得の倍率</th><th>真水の倍率</th><th>1人当たり GDP の倍率</th></tr></thead><tbody>';
  BASES.forEach(B => {
    const yrs = [1984,1990,2000,2010,2020]; const lt = H.latest[B.b]; if (lt && !yrs.includes(lt)) yrs.push(lt);
    yrs.forEach(y => { const r = H.ratios.find(r => r.basis === B.b && r.year === y); if (!r) { h += `<tr><td>${B.label}</td><td>${y}</td><td>—</td><td>—</td><td>—</td><td>${f2(g(y))}</td></tr>`; return; }
      const star = r.quality === 'official' ? '' : '*';
      h += `<tr><td>${B.label}</td><td>${y}${star}</td><td>${f2(r.ratio_gross_income)}</td><td>${f2(r.ratio_dpi)}</td><td>${f2(r.ratio_disc)}</td><td>${f2(g(y))}</td></tr>`; });
  });
  document.getElementById('table-f').innerHTML = h + '</tbody></table>';
  const I = H.info;
  document.getElementById('note-f').innerHTML = `* はつなぎ・推計を含む年（日本の SNA の1980〜93年は内閣府2000年基準を1994年の比率でつないだ値、米国の SNA の1970〜91年は家計＋NPISH の値を1992年の比率でつないだ値、CEX の1984〜2009年の社会保険料は2010〜12年の比率による推計）。CEX は2024年から税引後所得を公表していないため、調査の物差しの可処分所得と真水は2023年まで。1人当たり GDP の倍率は世界銀行の PPP 系列が1990年からのため1984年はない。<br>PPP の感度：倍率は家計最終消費支出の PPP（日本 ${fmt(D.meta.ppp_2020.JP,2)} 円/ドル）で換算している。GDP の PPP で換算すると、すべての倍率が ${fmt(I.ppp_hfce_over_gdp_jp_2020,3)} で割った値になる。`;
  // 分解（最新年）
  const SH = [['food','食料'],['clothing','衣服'],['housing','住居'],['medical','医療']];
  let t = '<table><thead><tr><th>物差し</th><th>年</th><th>真水の倍率</th>' + SH.map(([k,l]) => `<th>${l}の割合 日/米</th>`).join('') + '<th>真水の割合 日/米</th>' + SH.map(([k,l]) => `<th>米の${l}を日本並みにした場合</th>`).join('') + '</tr></thead><tbody>';
  BASES.forEach(B => { const lt = H.latest[B.b]; const r = H.decomp.find(r => r.basis === B.b && r.year === lt); if (!r) return;
    const p = v => v == null ? '—' : fmt(100*v,1)+'%';
    t += `<tr><td>${B.label}</td><td>${lt}</td><td>${f2(r.ratio_disc)}</td>` + SH.map(([k]) => `<td>${p(r['share_'+k+'_jp'])} / ${p(r['share_'+k+'_us'])}</td>`).join('') + `<td>${p(r.disc_share_jp)} / ${p(r.disc_share_us)}</td>` + SH.map(([k]) => `<td>${f2(r['ratio_disc_if_us_'+k+'_eq_jp'])}</td>`).join('') + '</tr>'; });
  document.getElementById('table-f2').innerHTML = t + '</tbody></table>';
}

function drawAll(){ drawA(); drawB(); drawC(); drawD(); drawF(); }
document.querySelectorAll('.controls').forEach(ctl => ctl.addEventListener('click', ev => {
  const b = ev.target.closest('button'); if (!b) return; const grp = ctl.dataset.group;
  ctl.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  state[grp] = b.dataset.v; drawAll();
}));
document.getElementById('sources').innerHTML = SOURCES.map(s => `<li>[${s[0]}] ${s[1]}：<a href="${s[2]}">${s[2]}</a></li>`).join('');
let tm; window.addEventListener('resize', () => { clearTimeout(tm); tm = setTimeout(drawAll, 120); });
if (window.matchMedia) window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', drawAll);
drawAll(); drawE(); drawFTable();
})();
</script>
</body>
</html>
"""


def main() -> None:
    data = json.loads((PROCESSED / "series.json").read_text(encoding="utf-8"))
    rows = [{k: r.get(k) for k in FIELDS} for r in data["rows"]]
    harm_path = PROCESSED / "harmonized.json"
    harm = json.loads(harm_path.read_text(encoding="utf-8")) if harm_path.exists() else None
    if harm:  # HTML に必要な列だけ残す
        harm = {k: harm[k] for k in ["ratios", "gdppc", "decomp", "latest", "info"]}
    payload = {"meta": data["meta"], "rows": rows, "sources": SOURCES, "harm": harm}
    js = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    out = OUTPUT / "real_discretionary_income.html"
    out.write_text(TEMPLATE.replace("__DATA__", js), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes, rows={len(rows)})")


if __name__ == "__main__":
    main()
