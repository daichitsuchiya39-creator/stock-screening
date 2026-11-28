import type { StockItem } from "./types";

export const SORT_KEYS = [
  "ret1m",
  "ret3m",
  "pos52",
  "volratio",
  "turnover",
  "price",
  "dev25",
] as const;
export type SortKey = (typeof SORT_KEYS)[number];
export type SortDir = "desc" | "asc";

/** URL クエリに対応するフィルタ・ソート条件 */
export interface QueryState {
  q: string;
  /** 空配列 = 全市場 */
  mkt: string[];
  /** 空文字 = 全業種 */
  sec: string;
  pmin: number;
  pmax: number;
  tmin: number;
  trend: boolean;
  volup: boolean;
  sort: SortKey;
  dir: SortDir;
}

export const DEFAULT_STATE: QueryState = {
  q: "",
  mkt: [],
  sec: "",
  pmin: 0,
  pmax: 600,
  tmin: 5_000_000,
  trend: false,
  volup: false,
  sort: "ret1m",
  dir: "desc",
};

/** 出来高急増とみなす出来高倍率のしきい値(超) */
export const VOLUP_THRESHOLD = 1.5;

function num(v: string | null, def: number): number {
  if (v == null || v.trim() === "") return def;
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? n : def;
}

/** クエリ文字列(先頭の ? は有無どちらでも可)を条件に変換。不正な値は既定値にする */
export function parseQuery(input: string | URLSearchParams): QueryState {
  const p =
    typeof input === "string"
      ? new URLSearchParams(input.startsWith("?") ? input.slice(1) : input)
      : input;
  const sort = p.get("sort");
  const dir = p.get("dir");
  const mkt = (p.get("mkt") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter((s) => s !== "");
  return {
    q: p.get("q") ?? DEFAULT_STATE.q,
    mkt: [...new Set(mkt)],
    sec: p.get("sec") ?? DEFAULT_STATE.sec,
    pmin: num(p.get("pmin"), DEFAULT_STATE.pmin),
    pmax: num(p.get("pmax"), DEFAULT_STATE.pmax),
    tmin: num(p.get("tmin"), DEFAULT_STATE.tmin),
    trend: p.get("trend") === "1",
    volup: p.get("volup") === "1",
    sort: (SORT_KEYS as readonly string[]).includes(sort ?? "")
      ? (sort as SortKey)
      : DEFAULT_STATE.sort,
    dir: dir === "asc" || dir === "desc" ? dir : DEFAULT_STATE.dir,
  };
}

/** データに存在しない市場・業種を除去する(市場が全て不明なら全市場、業種が不明なら全業種) */
export function sanitizeQuery(
  s: QueryState,
  valid: { markets: readonly string[]; sectors: readonly string[] },
): QueryState {
  const mk = new Set(valid.markets);
  const sc = new Set(valid.sectors);
  return {
    ...s,
    mkt: s.mkt.filter((m) => mk.has(m)),
    sec: s.sec === "" || sc.has(s.sec) ? s.sec : "",
  };
}

/** 条件をクエリ文字列に変換(先頭の ? なし)。既定値のキーは出さない */
export function serializeQuery(s: QueryState): string {
  const p = new URLSearchParams();
  const d = DEFAULT_STATE;
  if (s.q !== d.q) p.set("q", s.q);
  if (s.mkt.length > 0) p.set("mkt", s.mkt.join(","));
  if (s.sec !== d.sec) p.set("sec", s.sec);
  if (s.pmin !== d.pmin) p.set("pmin", String(s.pmin));
  if (s.pmax !== d.pmax) p.set("pmax", String(s.pmax));
  if (s.tmin !== d.tmin) p.set("tmin", String(s.tmin));
  if (s.trend) p.set("trend", "1");
  if (s.volup) p.set("volup", "1");
  if (s.sort !== d.sort) p.set("sort", s.sort);
  if (s.dir !== d.dir) p.set("dir", s.dir);
  return p.toString();
}

const SORT_FIELD: Record<SortKey, (it: StockItem) => number | null> = {
  ret1m: (it) => it.ret1m,
  ret3m: (it) => it.ret3m,
  pos52: (it) => it.pos52,
  volratio: (it) => it.volratio,
  turnover: (it) => it.turnover,
  price: (it) => it.price,
  dev25: (it) => it.dev25,
};

/** フィルタ → ソート。値が null の銘柄は並び順の向きによらず末尾 */
export function filterAndSort(
  items: readonly StockItem[],
  s: QueryState,
): StockItem[] {
  const q = s.q.trim().toLowerCase();
  const mkts = s.mkt.length > 0 ? new Set(s.mkt) : null;
  const out = items.filter((it) => {
    if (q && !it.code.toLowerCase().includes(q) && !it.name.toLowerCase().includes(q))
      return false;
    if (mkts && !mkts.has(it.market)) return false;
    if (s.sec && it.sector !== s.sec) return false;
    if (it.price == null || it.price < s.pmin || it.price > s.pmax) return false;
    if (s.tmin > 0 && (it.turnover == null || it.turnover < s.tmin)) return false;
    if (s.trend && !it.uptrend) return false;
    if (s.volup && !(it.volratio != null && it.volratio > VOLUP_THRESHOLD))
      return false;
    return true;
  });
  const f = SORT_FIELD[s.sort];
  const sign = s.dir === "desc" ? -1 : 1;
  // sort は安定。同値は code 順(入力順)を保つ
  return out.sort((a, b) => {
    const x = f(a), y = f(b);
    if (x == null && y == null) return 0;
    if (x == null) return 1;
    if (y == null) return -1;
    return (x - y) * sign;
  });
}

/** 並び替えの表記(事実を述べる言い方) */
export const SORT_LABELS: Record<SortKey, Record<SortDir, string>> = {
  ret1m: { desc: "1ヶ月騰落率 高い順", asc: "1ヶ月騰落率 低い順" },
  ret3m: { desc: "3ヶ月騰落率 高い順", asc: "3ヶ月騰落率 低い順" },
  pos52: { desc: "52週高値に近い順", asc: "52週安値に近い順" },
  volratio: { desc: "出来高倍率 高い順", asc: "出来高倍率 低い順" },
  turnover: { desc: "売買代金 多い順", asc: "売買代金 少ない順" },
  price: { desc: "株価 高い順", asc: "株価 安い順" },
  dev25: { desc: "25日線乖離 プラス大", asc: "25日線乖離 マイナス大" },
};

/** 並び替え項目の名称 */
export const SORT_KEY_LABELS: Record<SortKey, string> = {
  ret1m: "1ヶ月騰落率",
  ret3m: "3ヶ月騰落率",
  pos52: "52週レンジ位置",
  volratio: "出来高倍率",
  turnover: "売買代金",
  price: "株価",
  dev25: "25日線乖離",
};
