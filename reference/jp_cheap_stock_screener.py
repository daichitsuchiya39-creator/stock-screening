#!/usr/bin/env python3
"""
日本株スクリーナー: 株価600円以下(= 100株で6万円以下)の銘柄を東証全銘柄から抽出し、
チャート一覧HTMLとCSVを出力する。

使い方:
    pip install yfinance pandas requests xlrd
    python jp_cheap_stock_screener.py                 # 600円以下・既定条件
    python jp_cheap_stock_screener.py --max-price 500 --min-turnover 20000000
    python jp_cheap_stock_screener.py --markets プライム スタンダード
    python jp_cheap_stock_screener.py --demo          # ネット不要の動作確認(ダミーデータ)

処理の流れ:
    1. JPX公式「東証上場銘柄一覧」(毎月更新)から内国株式の銘柄コードを取得
    2. yfinanceで直近5日の株価を全銘柄分取得 → 株価が上限以下の銘柄に絞る
    3. 絞った銘柄だけ1年分の日足を取得し、指標を計算
    4. 流動性(日平均売買代金)で足切り → HTML(チャート一覧)とCSVを出力

注意:
    - yfinanceはYahoo!の非公式APIです。仕様変更で動かなくなることがあります。
    - データは前営業日の終値ベース(場中は遅延値)です。
    - 取得データは cache/ に当日分を保存し、同じ日の再実行は高速です。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

JPX_URL = ("https://www.jpx.co.jp/markets/statistics-equities/misc/"
           "tvdivq0000001vg2-att/data_j.xls")
CACHE = Path("cache")


# ---------------------------------------------------------------- 銘柄一覧
def load_universe(markets: list[str] | None) -> pd.DataFrame:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / f"jpx_list_{dt.date.today():%Y%m}.xls"
    if not path.exists():
        import requests
        print("JPXの上場銘柄一覧をダウンロード中...")
        r = requests.get(JPX_URL, timeout=60,
                         headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        path.write_bytes(r.content)
    df = pd.read_excel(path, dtype=str)
    df = df.rename(columns={"コード": "code", "銘柄名": "name",
                            "市場・商品区分": "market", "33業種区分": "sector"})
    df = df[df["market"].str.contains("内国株式", na=False)].copy()
    df["market"] = df["market"].str.replace(r"[（(]内国株式[）)]", "", regex=True).str.strip()
    df["code"] = df["code"].str.strip()
    if markets:
        df = df[df["market"].isin(markets)]
    print(f"対象銘柄数: {len(df)}")
    return df[["code", "name", "market", "sector"]].reset_index(drop=True)


# ---------------------------------------------------------------- 株価取得
def download(tickers: list[str], period: str, chunk: int = 200) -> dict[str, pd.DataFrame]:
    import yfinance as yf
    frames: dict[str, pd.DataFrame] = {}
    for i in range(0, len(tickers), chunk):
        batch = tickers[i:i + chunk]
        print(f"  取得中 {i + 1}-{i + len(batch)} / {len(tickers)} (period={period})")
        data = None
        for attempt in range(3):
            try:
                data = yf.download(batch, period=period, interval="1d",
                                   group_by="ticker", auto_adjust=True,
                                   threads=True, progress=False)
                break
            except Exception as e:  # 一時的な通信エラーはリトライ
                print(f"    エラー({e}) 再試行します")
                time.sleep(5 * (attempt + 1))
        if data is None or data.empty:
            continue
        if isinstance(data.columns, pd.MultiIndex):
            have = set(data.columns.get_level_values(0))
            for t in batch:
                if t in have:
                    d = data[t].dropna(how="all")
                    if not d.empty:
                        frames[t] = d
        else:
            frames[batch[0]] = data.dropna(how="all")
        time.sleep(1.0)  # 連続アクセスを控えめに
    return frames


def cached(name: str, fn):
    CACHE.mkdir(exist_ok=True)
    p = CACHE / f"{name}_{dt.date.today():%Y%m%d}.pkl"
    if p.exists():
        print(f"キャッシュを使用: {p}")
        return pd.read_pickle(p)
    obj = fn()
    pd.to_pickle(obj, p)
    return obj


# ---------------------------------------------------------------- 指標計算
def calc_metrics(d: pd.DataFrame) -> dict | None:
    d = d.dropna(subset=["Close"])
    if len(d) < 30:
        return None
    c, v = d["Close"], d["Volume"].fillna(0)
    last = float(c.iloc[-1])

    def ret(n):
        return (last / float(c.iloc[-n - 1]) - 1) * 100 if len(c) > n else math.nan

    ma25 = float(c.rolling(25).mean().iloc[-1])
    ma75 = float(c.rolling(75).mean().iloc[-1]) if len(c) >= 75 else math.nan
    hi = float(d["High"].tail(250).max())
    lo = float(d["Low"].tail(250).min())
    vol5, vol20 = float(v.tail(5).mean()), float(v.tail(20).mean())
    return {
        "price": last,
        "cost100": last * 100,
        "chg1d": ret(1),
        "ret1m": ret(21),
        "ret3m": ret(63),
        "pos52": (last - lo) / (hi - lo) * 100 if hi > lo else math.nan,
        "dev25": (last / ma25 - 1) * 100 if ma25 else math.nan,
        "volratio": vol5 / vol20 if vol20 > 0 else math.nan,
        "turnover": float((c.tail(20) * v.tail(20)).mean()),
        "uptrend": bool(not math.isnan(ma75) and last > ma25 > ma75),
        "date": d.index[-1].strftime("%Y-%m-%d"),
    }


# ---------------------------------------------------------------- デモデータ
def demo_data(n=300):
    rng = np.random.default_rng(0)
    sectors = ["情報・通信業", "サービス業", "小売業", "卸売業", "電気機器", "化学",
               "不動産業", "建設業", "銀行業", "機械"]
    markets = ["プライム", "スタンダード", "グロース"]
    uni, frames = [], {}
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=250)
    for i in range(n):
        code = str(1300 + i * 7)
        uni.append({"code": code, "name": f"サンプル銘柄{i:03d}", "market": markets[i % 3],
                    "sector": sectors[i % len(sectors)]})
        p0 = rng.uniform(80, 900)
        r = rng.normal(rng.normal(0, 0.001), rng.uniform(0.01, 0.035), len(idx))
        close = p0 * np.exp(np.cumsum(r))
        op = close * (1 + rng.normal(0, 0.006, len(idx)))
        hi = np.maximum(op, close) * (1 + np.abs(rng.normal(0, 0.008, len(idx))))
        lo = np.minimum(op, close) * (1 - np.abs(rng.normal(0, 0.008, len(idx))))
        vol = rng.lognormal(np.log(rng.uniform(2e4, 2e6)), 0.5, len(idx))
        frames[f"{code}.T"] = pd.DataFrame({"Open": op, "High": hi, "Low": lo,
                                            "Close": close, "Volume": vol}, index=idx)
    return pd.DataFrame(uni), frames


# ---------------------------------------------------------------- 出力
def series_payload(d: pd.DataFrame) -> dict:
    d = d.dropna(subset=["Close"]).tail(250)
    epoch = pd.Timestamp("1970-01-01")
    r = lambda s: [round(float(x), 1) if pd.notna(x) else None for x in s]
    idx = d.index.tz_localize(None) if d.index.tz is not None else d.index
    return {"t": [int((ts.normalize() - epoch).days) for ts in idx],
            "o": r(d["Open"]), "h": r(d["High"]), "l": r(d["Low"]), "c": r(d["Close"]),
            "v": [int(x) if pd.notna(x) else 0 for x in d["Volume"]]}


def clean(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return round(x, 2) if isinstance(x, float) else x


def write_outputs(rows: list[dict], frames, args, stamp: str):
    out_dir = Path(args.out_dir)
    out_dir.mkdir(exist_ok=True)
    df = pd.DataFrame(rows).sort_values("ret1m", ascending=False)
    csv_path = out_dir / f"screen_{stamp}.csv"
    df.rename(columns={
        "code": "コード", "name": "銘柄名", "market": "市場", "sector": "業種",
        "price": "株価", "cost100": "100株の金額", "chg1d": "前日比%",
        "ret1m": "1ヶ月騰落%", "ret3m": "3ヶ月騰落%", "pos52": "52週レンジ位置%",
        "dev25": "25日線乖離%", "volratio": "出来高倍率(5日/20日)",
        "turnover": "日平均売買代金", "uptrend": "上昇トレンド", "date": "データ日付",
    }).to_csv(csv_path, index=False, encoding="utf-8-sig")

    items = []
    for r in df.to_dict("records"):
        item = {k: clean(v) for k, v in r.items()}
        item["s"] = series_payload(frames[f"{r['code']}.T"])
        items.append(item)
    meta = {"generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "maxPrice": args.max_price, "minTurnover": args.min_turnover,
            "count": len(items), "demo": args.demo}
    html = (HTML_TEMPLATE
            .replace("/*__DATA__*/", json.dumps(items, ensure_ascii=False, separators=(",", ":")))
            .replace("/*__META__*/", json.dumps(meta, ensure_ascii=False)))
    html_path = out_dir / f"screen_{stamp}.html"
    html_path.write_text(html, encoding="utf-8")
    print(f"\n完了: {len(items)}銘柄")
    print(f"  チャート一覧: {html_path.resolve()}")
    print(f"  CSV        : {csv_path.resolve()}")
    return html_path


# ---------------------------------------------------------------- メイン
def main():
    ap = argparse.ArgumentParser(description="株価◯円以下の日本株スクリーナー")
    ap.add_argument("--max-price", type=float, default=600, help="株価の上限(円) 既定600")
    ap.add_argument("--min-price", type=float, default=0, help="株価の下限(円)")
    ap.add_argument("--min-turnover", type=float, default=5_000_000,
                    help="20日平均売買代金の下限(円) 既定500万円。流動性の低い銘柄を除外")
    ap.add_argument("--markets", nargs="*", default=None,
                    help="市場を限定 例: プライム スタンダード グロース")
    ap.add_argument("--out-dir", default="output")
    ap.add_argument("--demo", action="store_true", help="ダミーデータで動作確認")
    args = ap.parse_args()

    if args.demo:
        uni, frames = demo_data()
        stamp = "demo"
    else:
        uni = load_universe(args.markets)
        tickers = [f"{c}.T" for c in uni["code"]]
        print("ステップ1: 直近株価で一次絞り込み")
        recent = cached("recent", lambda: download(tickers, "5d"))
        cand = [t for t, d in recent.items()
                if not d["Close"].dropna().empty
                and args.min_price <= float(d["Close"].dropna().iloc[-1]) <= args.max_price]
        print(f"  株価{args.max_price:.0f}円以下: {len(cand)}銘柄")
        print("ステップ2: 1年分の日足を取得")
        frames = cached(f"hist_{int(args.max_price)}", lambda: download(cand, "1y"))
        stamp = dt.date.today().strftime("%Y%m%d")

    info = uni.set_index("code").to_dict("index")
    rows = []
    for t, d in frames.items():
        code = t[:-2]
        m = calc_metrics(d)
        if m is None or code not in info:
            continue
        if not (args.min_price <= m["price"] <= args.max_price):
            continue
        if m["turnover"] < args.min_turnover:
            continue
        rows.append({"code": code, **info[code], **m})
    if not rows:
        print("条件に合う銘柄がありませんでした。")
        sys.exit(0)
    write_outputs(rows, frames, args, stamp)


# ---------------------------------------------------------------- HTMLテンプレート
HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>低位株スクリーナー</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--sub:#6b7280;--line:#e3e6eb;--up:#d9434b;--dn:#2f78c4;--ma25:#e8962e;--ma75:#7c5cc4;}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,"Hiragino Sans","Yu Gothic UI","Meiryo",sans-serif;background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line);padding:10px 16px}
h1{font-size:16px;margin:0 0 6px}.meta{font-size:12px;color:var(--sub)}
.ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px;font-size:13px}
.ctl input,.ctl select{font:inherit;padding:4px 6px;border:1px solid var(--line);border-radius:6px;background:#fff}
.ctl input[type=number]{width:72px}.ctl label{display:flex;gap:4px;align-items:center}
#count{font-weight:600}
.legend{font-size:12px;color:var(--sub);display:flex;gap:10px;margin-left:auto}
.legend i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:3px}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px;padding:12px 16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 10px;cursor:pointer}
.card:hover{border-color:#9aa3b2}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:6px}
.nm{font-weight:600;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cd{color:var(--sub);font-size:12px}.px{font-weight:700;font-size:15px;white-space:nowrap}
.tags{font-size:11px;color:var(--sub);margin:2px 0 4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
canvas.mini{width:100%;height:120px;display:block}
.stats{display:grid;grid-template-columns:repeat(3,1fr);font-size:11px;color:var(--sub);margin-top:4px;gap:2px}
.stats b{color:var(--ink);font-weight:600}.pos{color:var(--up)!important}.neg{color:var(--dn)!important}
.badge{background:#fdecec;color:var(--up);border-radius:4px;padding:0 4px;margin-left:4px;font-size:10px}
#modal{position:fixed;inset:0;background:rgba(15,20,30,.55);display:none;align-items:center;justify-content:center;z-index:10}
#modal .box{background:#fff;border-radius:12px;padding:14px 16px;width:min(1000px,96vw)}
#modal canvas{width:100%;height:440px;display:block}
#mhead{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
#mhead a{font-size:13px;margin-left:10px}#hover{font-size:12px;color:var(--sub);min-height:18px;margin-top:4px}
.close{cursor:pointer;font-size:20px;color:var(--sub);border:none;background:none}
.note{font-size:11px;color:var(--sub);padding:0 16px 20px}
</style></head><body>
<header>
  <h1>低位株スクリーナー <span class="meta" id="meta"></span></h1>
  <div class="ctl">
    <input id="q" placeholder="コード・銘柄名で検索" size="16">
    <select id="mkt"><option value="">全市場</option></select>
    <select id="sec"><option value="">全業種</option></select>
    <label>株価 <input id="pmin" type="number" placeholder="下限">〜<input id="pmax" type="number" placeholder="上限">円</label>
    <label><input id="trend" type="checkbox">上昇トレンドのみ</label>
    <label><input id="volup" type="checkbox">出来高急増(1.5倍超)</label>
    <select id="sort">
      <option value="ret1m:-1">1ヶ月騰落率 高い順</option>
      <option value="ret1m:1">1ヶ月騰落率 低い順</option>
      <option value="ret3m:-1">3ヶ月騰落率 高い順</option>
      <option value="pos52:1">52週安値に近い順</option>
      <option value="pos52:-1">52週高値に近い順</option>
      <option value="volratio:-1">出来高倍率 高い順</option>
      <option value="turnover:-1">売買代金 多い順</option>
      <option value="price:1">株価 安い順</option>
      <option value="dev25:1">25日線乖離 マイナス大</option>
    </select>
    <span><span id="count"></span>銘柄</span>
    <span class="legend"><span><i style="background:var(--ma25)"></i>25日線</span><span><i style="background:var(--ma75)"></i>75日線</span><span><i style="border-top:1px dashed #999;height:0"></i>上限価格</span></span>
  </div>
</header>
<main id="grid"></main>
<div class="note">データ: Yahoo!ファイナンス(yfinance経由・非公式)、銘柄一覧: JPX。終値ベース。投資判断はご自身で行ってください。カードをクリックで拡大チャート。</div>
<div id="modal"><div class="box">
  <div id="mhead"><div><b id="mtitle"></b><span id="mlinks"></span></div><button class="close" onclick="closeModal()">×</button></div>
  <canvas id="big"></canvas><div id="hover"></div>
</div></div>
<script>
const DATA=/*__DATA__*/;
const META=/*__META__*/;
const $=s=>document.querySelector(s);
const yen=x=>x==null?'-':Math.round(x).toLocaleString('ja-JP');
const pct=x=>x==null?'-':(x>0?'+':'')+x.toFixed(1)+'%';
const cls=x=>x==null?'':x>0?'pos':x<0?'neg':'';
const man=x=>x==null?'-':x>=1e8?(x/1e8).toFixed(1)+'億':(x/1e4).toFixed(0)+'万';
const dstr=d=>{const t=new Date(d*864e5);return `${t.getUTCFullYear()}/${t.getUTCMonth()+1}/${t.getUTCDate()}`};
function sma(a,n){const o=new Array(a.length).fill(null);let s=0;for(let i=0;i<a.length;i++){s+=a[i];if(i>=n)s-=a[i-n];if(i>=n-1)o[i]=s/n}return o}

function draw(cv,item,bars,axis,hoverIdx){
  const S=item.s,dpr=window.devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
  cv.width=W*dpr;cv.height=H*dpr;const g=cv.getContext('2d');g.scale(dpr,dpr);g.clearRect(0,0,W,H);
  const N=S.c.length,st=Math.max(0,N-bars),m25=S._m25||(S._m25=sma(S.c,25)),m75=S._m75||(S._m75=sma(S.c,75));
  let hi=-Infinity,lo=Infinity,vmax=0;
  for(let i=st;i<N;i++){hi=Math.max(hi,S.h[i]);lo=Math.min(lo,S.l[i]);vmax=Math.max(vmax,S.v[i]);
    for(const m of[m25[i],m75[i]])if(m!=null){hi=Math.max(hi,m);lo=Math.min(lo,m)}}
  const pad=(hi-lo)*0.05||1;hi+=pad;lo-=pad;
  const R=axis?52:2,L=2,top=4,pH=H*(axis?0.76:0.78),vT=pH+4,vH=H-vT-(axis?16:1);
  const n=N-st,cw=(W-L-R)/n,y=p=>top+(hi-p)/(hi-lo)*(pH-top),x=i=>L+(i-st+0.5)*cw;
  cv._layout={st,N,cw,L,R,W};
  if(axis){g.strokeStyle='#eef0f3';g.fillStyle='#6b7280';g.font='11px sans-serif';g.textAlign='left';
    for(let k=0;k<=4;k++){const p=lo+(hi-lo)*k/4,yy=y(p);g.beginPath();g.moveTo(L,yy);g.lineTo(W-R,yy);g.stroke();g.fillText(Math.round(p),W-R+4,yy+4)}
    g.textAlign='center';for(let i=st;i<N;i+=Math.ceil(n/6))g.fillText(dstr(S.t[i]),Math.min(Math.max(x(i),34),W-R-34),H-3)}
  if(META.maxPrice<hi&&META.maxPrice>lo){g.save();g.setLineDash([3,3]);g.strokeStyle='#9aa0a8';g.beginPath();g.moveTo(L,y(META.maxPrice));g.lineTo(W-R,y(META.maxPrice));g.stroke();g.restore()}
  const bw=Math.max(1,cw*0.65);
  for(let i=st;i<N;i++){const up=S.c[i]>=S.o[i];g.fillStyle=g.strokeStyle=up?'#d9434b':'#2f78c4';
    const xx=x(i);g.beginPath();g.moveTo(xx,y(S.h[i]));g.lineTo(xx,y(S.l[i]));g.lineWidth=1;g.stroke();
    const y1=y(Math.max(S.o[i],S.c[i])),y2=y(Math.min(S.o[i],S.c[i]));g.fillRect(xx-bw/2,y1,bw,Math.max(1,y2-y1));
    if(vmax>0){g.globalAlpha=.35;const vh=S.v[i]/vmax*vH;g.fillRect(xx-bw/2,vT+vH-vh,bw,vh);g.globalAlpha=1}}
  for(const[m,col]of[[m25,'#e8962e'],[m75,'#7c5cc4']]){g.strokeStyle=col;g.lineWidth=axis?1.6:1.2;g.beginPath();let s=false;
    for(let i=st;i<N;i++){if(m[i]==null)continue;s?g.lineTo(x(i),y(m[i])):g.moveTo(x(i),y(m[i]));s=true}g.stroke()}
  if(hoverIdx!=null){g.strokeStyle='#888';g.lineWidth=1;g.beginPath();g.moveTo(x(hoverIdx),top);g.lineTo(x(hoverIdx),H-16);g.stroke()}
}

const mk=[...new Set(DATA.map(d=>d.market))].sort(),sc=[...new Set(DATA.map(d=>d.sector))].sort();
mk.forEach(v=>$('#mkt').add(new Option(v,v)));sc.forEach(v=>$('#sec').add(new Option(v,v)));
$('#meta').textContent=`生成 ${META.generated} / 株価${META.maxPrice}円以下・日平均売買代金${man(META.minTurnover)}円以上 / ${META.count}銘柄${META.demo?'(デモデータ)':''}`;

const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){const cv=e.target;draw(cv,DATA[cv.dataset.i],120,false);io.unobserve(cv)}}),{rootMargin:'300px'});
function card(d,i){const el=document.createElement('div');el.className='card';el.onclick=()=>openModal(i);
  el.innerHTML=`<div class="top"><div class="nm" title="${d.name}">${d.name} <span class="cd">${d.code}</span></div><div class="px">${yen(d.price)}<span class="cd">円</span></div></div>
  <div class="tags">${d.market}・${d.sector}${d.uptrend?'<span class="badge">上昇</span>':''} ／ 100株 ${yen(d.cost100)}円</div>
  <canvas class="mini" data-i="${i}"></canvas>
  <div class="stats"><span>前日 <b class="${cls(d.chg1d)}">${pct(d.chg1d)}</b></span><span>1ヶ月 <b class="${cls(d.ret1m)}">${pct(d.ret1m)}</b></span><span>3ヶ月 <b class="${cls(d.ret3m)}">${pct(d.ret3m)}</b></span>
  <span>52週位置 <b>${d.pos52==null?'-':d.pos52.toFixed(0)+'%'}</b></span><span>出来高 <b>${d.volratio==null?'-':d.volratio.toFixed(2)+'倍'}</b></span><span>代金 <b>${man(d.turnover)}</b></span></div>`;
  return el}
function render(){
  const q=$('#q').value.trim(),m=$('#mkt').value,s=$('#sec').value,a=parseFloat($('#pmin').value),b=parseFloat($('#pmax').value);
  const [key,dir]=$('#sort').value.split(':');
  const list=DATA.map((d,i)=>[d,i]).filter(([d])=>(!q||d.code.includes(q)||d.name.includes(q))&&(!m||d.market===m)&&(!s||d.sector===s)
    &&(isNaN(a)||d.price>=a)&&(isNaN(b)||d.price<=b)&&(!$('#trend').checked||d.uptrend)&&(!$('#volup').checked||(d.volratio||0)>1.5));
  list.sort((x,y)=>{const p=x[0][key],r=y[0][key];if(p==null)return 1;if(r==null)return -1;return (p-r)*dir});
  const grid=$('#grid');grid.innerHTML='';io.disconnect();
  list.forEach(([d,i])=>{const el=card(d,i);grid.appendChild(el);io.observe(el.querySelector('canvas'))});
  $('#count').textContent=list.length}
['q','mkt','sec','pmin','pmax','trend','volup','sort'].forEach(id=>$('#'+id).addEventListener('input',render));
render();

let cur=null;const big=$('#big');
function openModal(i){cur=DATA[i];$('#modal').style.display='flex';
  $('#mtitle').textContent=`${cur.name}(${cur.code})${yen(cur.price)}円 ・ ${cur.market} ・ ${cur.sector}`;
  $('#mlinks').innerHTML=`<a href="https://kabutan.jp/stock/?code=${cur.code}" target="_blank">株探</a><a href="https://finance.yahoo.co.jp/quote/${cur.code}.T" target="_blank">Yahoo!ファイナンス</a>`;
  draw(big,cur,250,true);$('#hover').textContent='チャート上にマウスを乗せると日付と四本値を表示'}
function closeModal(){$('#modal').style.display='none';cur=null}
$('#modal').addEventListener('click',e=>{if(e.target.id==='modal')closeModal()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal()});
big.addEventListener('mousemove',e=>{if(!cur)return;const L=big._layout,r=big.getBoundingClientRect();
  const i=Math.min(L.N-1,Math.max(L.st,L.st+Math.floor((e.clientX-r.left-L.L)/L.cw)));const S=cur.s;
  draw(big,cur,250,true,i);
  $('#hover').textContent=`${dstr(S.t[i])}  始値 ${S.o[i]}  高値 ${S.h[i]}  安値 ${S.l[i]}  終値 ${S.c[i]}  出来高 ${S.v[i].toLocaleString()}`});
window.addEventListener('resize',()=>{document.querySelectorAll('canvas.mini').forEach(cv=>{if(cv.width)draw(cv,DATA[cv.dataset.i],120,false)});if(cur)draw(big,cur,250,true)});
</script></body></html>
"""

if __name__ == "__main__":
    main()
