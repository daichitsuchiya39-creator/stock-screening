/** スクリーナー一覧の1銘柄分(metrics_latest + symbols) */
export interface StockItem {
  code: string;
  name: string;
  market: string;
  sector: string;
  price: number | null;
  cost100: number | null;
  chg1d: number | null;
  ret1m: number | null;
  ret3m: number | null;
  pos52: number | null;
  dev25: number | null;
  volratio: number | null;
  turnover: number | null;
  uptrend: boolean;
  /** データ日付(YYYY-MM-DD) */
  date: string;
}

/** 日足系列。t は 1970-01-01 からの経過日数 */
export interface Series {
  t: number[];
  o: (number | null)[];
  h: (number | null)[];
  l: (number | null)[];
  c: (number | null)[];
  v: number[];
}
