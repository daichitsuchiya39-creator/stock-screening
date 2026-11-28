import { dstr } from "./format";
import type { Series } from "./types";

export interface ChartOptions {
  bars: number;
  axis: boolean;
  hoverIndex?: number;
  /** 上限価格の破線(省略可) */
  refPrice?: number;
}

/** ホバー判定用のレイアウト情報(CSSピクセル) */
export interface ChartLayout {
  st: number;
  N: number;
  cw: number;
  L: number;
  R: number;
  W: number;
}

const fin = (x: number | null | undefined): x is number =>
  typeof x === "number" && Number.isFinite(x);

/** 単純移動平均。n 本に満たない区間、および欠損(null/NaN/undefined)を含む窓は null */
export function sma(a: readonly (number | null | undefined)[], n: number): (number | null)[] {
  const o: (number | null)[] = new Array(a.length).fill(null);
  if (!(n >= 1)) return o;
  let s = 0;
  let missing = 0;
  for (let i = 0; i < a.length; i++) {
    const v = a[i];
    if (fin(v)) s += v;
    else missing++;
    if (i >= n) {
      const old = a[i - n];
      if (fin(old)) s -= old;
      else missing--;
    }
    if (i >= n - 1 && missing === 0) o[i] = s / n;
  }
  return o;
}

/** 四本値がすべて有限の数値であるバーか */
export function isValidBar(S: Series, i: number): boolean {
  return fin(S.o[i]) && fin(S.h[i]) && fin(S.l[i]) && fin(S.c[i]);
}

/** 描画範囲の高値・安値・出来高最大値(null/NaN の四本値を持つバーは除外。移動平均線も含める) */
export function priceRange(
  S: Series,
  st: number,
  N: number,
  m25: readonly (number | null)[],
  m75: readonly (number | null)[],
): { hi: number; lo: number; vmax: number } {
  let hi = -Infinity, lo = Infinity, vmax = 0;
  for (let i = st; i < N; i++) {
    if (!isValidBar(S, i)) continue;
    hi = Math.max(hi, S.h[i] as number);
    lo = Math.min(lo, S.l[i] as number);
    if (fin(S.v[i])) vmax = Math.max(vmax, S.v[i]);
    for (const m of [m25[i], m75[i]]) {
      if (fin(m)) {
        hi = Math.max(hi, m);
        lo = Math.min(lo, m);
      }
    }
  }
  return { hi, lo, vmax };
}

export interface ChartPlan {
  st: number;
  N: number;
  hi: number;
  lo: number;
  vmax: number;
}

/** 描画前の検証と範囲計算。描画できない場合は null */
export function planChart(S: Series, bars: number, W: number, H: number): ChartPlan | null {
  const N = Math.min(S.c.length, S.o.length, S.h.length, S.l.length, S.t.length);
  if (N <= 0 || !(bars >= 1) || !(W > 0) || !(H > 0)) return null;
  const st = Math.max(0, N - Math.floor(bars));
  const m25 = sma(S.c, 25), m75 = sma(S.c, 75);
  const { hi, lo, vmax } = priceRange(S, st, N, m25, m75);
  if (!Number.isFinite(hi) || !Number.isFinite(lo)) return null;
  return { st, N, hi, lo, vmax };
}

// Series を書き換えずにSMAをメモ化する
const smaCache = new WeakMap<Series, { m25: (number | null)[]; m75: (number | null)[] }>();
function getSma(S: Series) {
  let e = smaCache.get(S);
  if (!e) {
    e = { m25: sma(S.c, 25), m75: sma(S.c, 75) };
    smaCache.set(S, e);
  }
  return e;
}

/** x(canvas左端からのCSSピクセル)に対応するバーの添字。範囲外は端に丸める */
export function indexFromX(layout: ChartLayout, x: number): number {
  const last = Math.max(0, layout.N - 1);
  const first = Math.min(Math.max(0, layout.st), last);
  const raw = Math.floor((x - layout.L) / layout.cw);
  if (!Number.isFinite(raw)) return first;
  return Math.min(last, Math.max(first, first + raw));
}

export function drawChart(
  cv: HTMLCanvasElement,
  S: Series,
  opts: ChartOptions,
): ChartLayout | null {
  const { bars, axis, hoverIndex, refPrice } = opts;
  const g = cv.getContext("2d");
  if (!g) return null;
  const dpr = window.devicePixelRatio || 1;
  const W = cv.clientWidth;
  const H = cv.clientHeight;
  if (!(W > 0) || !(H > 0)) return null;
  cv.width = W * dpr;
  cv.height = H * dpr;
  g.scale(dpr, dpr);
  g.clearRect(0, 0, W, H);

  const plan = planChart(S, bars, W, H);
  if (!plan) return null;
  const { st, N, vmax } = plan;
  let { hi, lo } = plan;
  const { m25, m75 } = getSma(S);

  const pad = (hi - lo) * 0.05 || 1;
  hi += pad;
  lo -= pad;

  const R = axis ? 52 : 2;
  const L = 2;
  const top = 4;
  const pH = H * (axis ? 0.76 : 0.78);
  const vT = pH + 4;
  const vH = H - vT - (axis ? 16 : 1);
  const n = N - st;
  const cw = (W - L - R) / n;
  const y = (p: number) => top + ((hi - p) / (hi - lo)) * (pH - top);
  const x = (i: number) => L + (i - st + 0.5) * cw;
  const layout: ChartLayout = { st, N, cw, L, R, W };

  if (axis) {
    g.strokeStyle = "#eef0f3";
    g.fillStyle = "#6b7280";
    g.font = "11px sans-serif";
    g.textAlign = "left";
    for (let k = 0; k <= 4; k++) {
      const p = lo + ((hi - lo) * k) / 4;
      const yy = y(p);
      g.beginPath();
      g.moveTo(L, yy);
      g.lineTo(W - R, yy);
      g.stroke();
      g.fillText(String(Math.round(p)), W - R + 4, yy + 4);
    }
    g.textAlign = "center";
    for (let i = st; i < N; i += Math.ceil(n / 6)) {
      g.fillText(dstr(S.t[i]), Math.min(Math.max(x(i), 34), W - R - 34), H - 3);
    }
  }

  if (refPrice != null && refPrice < hi && refPrice > lo) {
    g.save();
    g.setLineDash([3, 3]);
    g.strokeStyle = "#9aa0a8";
    g.beginPath();
    g.moveTo(L, y(refPrice));
    g.lineTo(W - R, y(refPrice));
    g.stroke();
    g.restore();
  }

  const bw = Math.max(1, cw * 0.65);
  for (let i = st; i < N; i++) {
    if (!isValidBar(S, i)) continue;
    const o = S.o[i] as number, h = S.h[i] as number, l = S.l[i] as number, c = S.c[i] as number;
    const up = c >= o;
    g.fillStyle = g.strokeStyle = up ? "#d9434b" : "#2f78c4";
    const xx = x(i);
    g.beginPath();
    g.moveTo(xx, y(h));
    g.lineTo(xx, y(l));
    g.lineWidth = 1;
    g.stroke();
    const y1 = y(Math.max(o, c));
    const y2 = y(Math.min(o, c));
    g.fillRect(xx - bw / 2, y1, bw, Math.max(1, y2 - y1));
    if (vmax > 0 && fin(S.v[i])) {
      g.globalAlpha = 0.35;
      const vh = (S.v[i] / vmax) * vH;
      g.fillRect(xx - bw / 2, vT + vH - vh, bw, vh);
      g.globalAlpha = 1;
    }
  }

  const lines: [(number | null)[], string][] = [
    [m25, "#e8962e"],
    [m75, "#7c5cc4"],
  ];
  for (const [m, col] of lines) {
    g.strokeStyle = col;
    g.lineWidth = axis ? 1.6 : 1.2;
    g.beginPath();
    let started = false;
    for (let i = st; i < N; i++) {
      const mv = m[i];
      if (mv == null) {
        started = false;
        continue;
      }
      if (started) g.lineTo(x(i), y(mv));
      else g.moveTo(x(i), y(mv));
      started = true;
    }
    g.stroke();
  }

  if (hoverIndex != null) {
    g.strokeStyle = "#888";
    g.lineWidth = 1;
    g.beginPath();
    g.moveTo(x(hoverIndex), top);
    g.lineTo(x(hoverIndex), H - 16);
    g.stroke();
  }
  return layout;
}
