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

/** 単純移動平均。n 本に満たない区間は null */
export function sma(a: readonly number[], n: number): (number | null)[] {
  const o: (number | null)[] = new Array(a.length).fill(null);
  let s = 0;
  for (let i = 0; i < a.length; i++) {
    s += a[i];
    if (i >= n) s -= a[i - n];
    if (i >= n - 1) o[i] = s / n;
  }
  return o;
}

// Series を書き換えずにSMAをメモ化する
const smaCache = new WeakMap<Series, { m25: (number | null)[]; m75: (number | null)[] }>();
function getSma(S: Series) {
  let e = smaCache.get(S);
  if (!e) {
    const c = S.c as number[];
    e = { m25: sma(c, 25), m75: sma(c, 75) };
    smaCache.set(S, e);
  }
  return e;
}

/** x(canvas左端からのCSSピクセル)に対応するバーの添字。範囲外は端に丸める */
export function indexFromX(layout: ChartLayout, x: number): number {
  return Math.min(
    layout.N - 1,
    Math.max(layout.st, layout.st + Math.floor((x - layout.L) / layout.cw)),
  );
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
  cv.width = W * dpr;
  cv.height = H * dpr;
  g.scale(dpr, dpr);
  g.clearRect(0, 0, W, H);

  const N = S.c.length;
  const st = Math.max(0, N - bars);
  const { m25, m75 } = getSma(S);
  const o = S.o as number[], h = S.h as number[], l = S.l as number[], c = S.c as number[];

  let hi = -Infinity, lo = Infinity, vmax = 0;
  for (let i = st; i < N; i++) {
    hi = Math.max(hi, h[i]);
    lo = Math.min(lo, l[i]);
    vmax = Math.max(vmax, S.v[i]);
    for (const m of [m25[i], m75[i]]) {
      if (m != null) {
        hi = Math.max(hi, m);
        lo = Math.min(lo, m);
      }
    }
  }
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
    const up = c[i] >= o[i];
    g.fillStyle = g.strokeStyle = up ? "#d9434b" : "#2f78c4";
    const xx = x(i);
    g.beginPath();
    g.moveTo(xx, y(h[i]));
    g.lineTo(xx, y(l[i]));
    g.lineWidth = 1;
    g.stroke();
    const y1 = y(Math.max(o[i], c[i]));
    const y2 = y(Math.min(o[i], c[i]));
    g.fillRect(xx - bw / 2, y1, bw, Math.max(1, y2 - y1));
    if (vmax > 0) {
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
      if (mv == null) continue;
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
