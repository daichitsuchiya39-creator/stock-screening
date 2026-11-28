import type { Series, StockItem } from "./types";

export interface Latest {
  data_date: string;
  generated_at: string;
  attribution: string;
  count: number;
  /** latest.json からの相対パス */
  metrics: string;
  series_base: string;
}

export interface MetricsFile {
  data_date: string;
  items: StockItem[];
}

/** データ配信元のベース(末尾 / つき)。CDN 配置時は NEXT_PUBLIC_DATA_BASE で差し替える */
export const DATA_BASE = (() => {
  const b = process.env.NEXT_PUBLIC_DATA_BASE || "/data/";
  return b.endsWith("/") ? b : b + "/";
})();

/** ベースと相対パスを連結 */
export function joinPath(base: string, rel: string): string {
  return base + rel.replace(/^\/+/, "");
}

/** 同時実行数を max までに制限する関数を返す */
export function createLimiter(max: number) {
  let active = 0;
  const queue: (() => void)[] = [];
  const next = () => {
    if (active >= max) return;
    const run = queue.shift();
    if (run) run();
  };
  return function limit<T>(task: () => Promise<T>): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      queue.push(() => {
        active++;
        task()
          .then(resolve, reject)
          .finally(() => {
            active--;
            next();
          });
      });
      next();
    });
  };
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
  return (await res.json()) as T;
}

// 失敗した場合は次回再試行できるよう、キャッシュから外す
let latestP: Promise<Latest> | null = null;
export function loadLatest(): Promise<Latest> {
  if (!latestP) {
    latestP = getJson<Latest>(joinPath(DATA_BASE, "latest.json"));
    latestP.catch(() => (latestP = null));
  }
  return latestP;
}

const metricsP = new Map<string, Promise<MetricsFile>>();
/** latest.json → metrics.json の順に取得(各1回だけ) */
export async function loadMetrics(): Promise<{ latest: Latest; items: StockItem[] }> {
  const latest = await loadLatest();
  const url = joinPath(DATA_BASE, latest.metrics);
  let p = metricsP.get(url);
  if (!p) {
    p = getJson<MetricsFile>(url);
    metricsP.set(url, p);
    p.catch(() => metricsP.delete(url));
  }
  const m = await p;
  return { latest, items: m.items };
}

const seriesLimit = createLimiter(6);
const seriesCache = new Map<string, Promise<Series>>();
/** 日足系列。メモリにキャッシュし、同時取得は6件まで */
export function loadSeries(latest: Latest, code: string): Promise<Series> {
  const url = joinPath(DATA_BASE, latest.series_base) + encodeURIComponent(code) + ".json";
  let p = seriesCache.get(url);
  if (!p) {
    p = seriesLimit(() => getJson<Series>(url));
    seriesCache.set(url, p);
    p.catch(() => seriesCache.delete(url));
  }
  return p;
}
