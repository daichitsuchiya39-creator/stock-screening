import { describe, expect, it } from "vitest";
import {
  DEFAULT_STATE,
  filterAndSort,
  parseQuery,
  sanitizeQuery,
  serializeQuery,
  type QueryState,
} from "./query";
import type { StockItem } from "./types";

const item = (o: Partial<StockItem>): StockItem => ({
  code: "1000",
  name: "テスト",
  market: "プライム",
  sector: "食料品",
  price: 300,
  cost100: 30000,
  chg1d: 0,
  ret1m: 0,
  ret3m: 0,
  pos52: 50,
  dev25: 0,
  volratio: 1,
  turnover: 10_000_000,
  uptrend: false,
  date: "2026-11-27",
  ...o,
});

describe("parseQuery / serializeQuery", () => {
  it("空クエリは既定値", () => {
    expect(parseQuery("")).toEqual(DEFAULT_STATE);
    expect(parseQuery("?")).toEqual(DEFAULT_STATE);
  });
  it("既定値はクエリに出さない", () => {
    expect(serializeQuery(DEFAULT_STATE)).toBe("");
  });
  it("往復で同じ状態になる", () => {
    const s: QueryState = {
      q: "ABC 銘柄",
      mkt: ["プライム", "グロース"],
      sec: "情報・通信業",
      pmin: 100,
      pmax: 900,
      tmin: 0,
      trend: true,
      volup: true,
      sort: "pos52",
      dir: "asc",
    };
    const qs = serializeQuery(s);
    expect(parseQuery(qs)).toEqual(s);
    expect(parseQuery("?" + qs)).toEqual(s);
  });
  it("mkt はカンマ区切り", () => {
    expect(parseQuery("mkt=プライム,グロース").mkt).toEqual(["プライム", "グロース"]);
    expect(parseQuery("mkt=,,").mkt).toEqual([]);
  });
  it("不正値は既定値", () => {
    const s = parseQuery("pmin=abc&pmax=-5&tmin=NaN&sort=foo&dir=up&trend=0&volup=yes");
    expect(s).toEqual(DEFAULT_STATE);
  });
  it("既定と同じ値を明示しても出力に出ない", () => {
    expect(serializeQuery(parseQuery("pmax=600&sort=ret1m&dir=desc"))).toBe("");
  });
});

describe("filterAndSort", () => {
  const items = [
    item({ code: "1001", name: "アルファ", price: 100, ret1m: 5 }),
    item({ code: "1002", name: "ベータ", price: 700, ret1m: 9 }),
    item({ code: "1003", name: "ガンマ", price: 500, ret1m: null, market: "グロース" }),
    item({ code: "1004", name: "デルタ", price: 400, ret1m: -3, sector: "化学", uptrend: true }),
    item({ code: "1005", name: "イプシロン", price: null, ret1m: 1 }),
    item({ code: "1006", name: "ゼータ", price: 200, ret1m: 2, turnover: 1000, volratio: 2 }),
  ];
  const codes = (s: Partial<QueryState>) =>
    filterAndSort(items, { ...DEFAULT_STATE, ...s }).map((i) => i.code);

  it("既定: 600円以下・売買代金下限・ret1m 降順・null は末尾", () => {
    expect(codes({})).toEqual(["1001", "1004", "1003"]);
  });
  it("昇順でも null は末尾", () => {
    expect(codes({ dir: "asc" })).toEqual(["1004", "1001", "1003"]);
  });
  it("価格・売買代金条件", () => {
    expect(codes({ pmax: 1000, tmin: 0 })).toEqual(["1002", "1001", "1006", "1004", "1003"]);
  });
  it("検索(コード・名前)", () => {
    expect(codes({ q: "1004" })).toEqual(["1004"]);
    expect(codes({ q: "アルファ" })).toEqual(["1001"]);
  });
  it("市場・業種", () => {
    expect(codes({ mkt: ["グロース"] })).toEqual(["1003"]);
    expect(codes({ sec: "化学" })).toEqual(["1004"]);
  });
  it("トレンド・出来高急増", () => {
    expect(codes({ trend: true })).toEqual(["1004"]);
    expect(codes({ volup: true, tmin: 0 })).toEqual(["1006"]);
  });
});

describe("性能", () => {
  it("1,000件のフィルタ+ソートが100ms未満", () => {
    const items: StockItem[] = Array.from({ length: 1000 }, (_, i) =>
      item({
        code: String(1000 + i),
        name: "銘柄" + i,
        price: (i * 7) % 900,
        ret1m: i % 13 === 0 ? null : ((i * 31) % 200) - 100,
        turnover: 1e6 * (i % 50),
        uptrend: i % 3 === 0,
      }),
    );
    const s: QueryState = { ...DEFAULT_STATE, q: "銘", tmin: 0, pmax: 800 };
    filterAndSort(items, s); // ウォームアップ
    const t0 = performance.now();
    const r = filterAndSort(items, s);
    const ms = performance.now() - t0;
    expect(r.length).toBeGreaterThan(0);
    expect(ms).toBeLessThan(100);
  });
});

describe("sanitizeQuery", () => {
  const valid = { markets: ["プライム", "グロース"], sectors: ["食料品"] };
  const base = DEFAULT_STATE;
  it("不明な市場を除き、残らなければ全市場", () => {
    expect(sanitizeQuery({ ...base, mkt: ["プライム", "xx"] }, valid).mkt).toEqual(["プライム"]);
    expect(sanitizeQuery({ ...base, mkt: ["invalid"] }, valid).mkt).toEqual([]);
  });
  it("不明な業種は全業種、既知はそのまま", () => {
    expect(sanitizeQuery({ ...base, sec: "invalid" }, valid).sec).toBe("");
    expect(sanitizeQuery({ ...base, sec: "食料品" }, valid).sec).toBe("食料品");
  });
  it("他の条件は変えない", () => {
    const s = { ...base, q: "a", pmax: 300 };
    expect(sanitizeQuery(s, valid)).toEqual(s);
  });
});
