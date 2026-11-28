import { describe, expect, it } from "vitest";
import { priceRange, sma } from "./chart";
import type { Series } from "./types";

describe("priceRange (null バーの除外)", () => {
  const S: Series = {
    t: [1, 2, 3, 4],
    o: [10, null, 12, 11],
    h: [12, null, 15, 13],
    l: [9, null, 11, 10],
    c: [11, null, 14, 12],
    v: [100, 0, 300, 200],
  };
  const none = [null, null, null, null];
  it("null バーは高値・安値に影響しない", () => {
    expect(priceRange(S, 0, 4, none, none)).toEqual({ hi: 15, lo: 9, vmax: 300 });
  });
  it("範囲内が全部 null なら無効値", () => {
    const r = priceRange(S, 1, 2, none, none);
    expect(r.hi).toBe(-Infinity);
    expect(r.lo).toBe(Infinity);
  });
  it("移動平均線も範囲に含む", () => {
    expect(priceRange(S, 0, 4, [20, null, null, null], [null, null, null, 1]).hi).toBe(20);
  });
});

describe("sma with null", () => {
  it("null を含む窓は null", () => {
    expect(sma([1, 2, null, 4, 5, 6], 2)).toEqual([null, 1.5, null, null, 4.5, 5.5]);
  });
});

import { indexFromX, isValidBar, planChart } from "./chart";

const mk = (o: (number | null)[], h: (number | null)[], l: (number | null)[], c: (number | null)[]): Series => ({
  t: o.map((_, i) => i),
  o, h, l, c,
  v: o.map(() => 100),
});

describe("planChart", () => {
  const good = mk([10, 11], [12, 13], [9, 10], [11, 12]);
  it("空の系列は null", () => {
    expect(planChart({ t: [], o: [], h: [], l: [], c: [], v: [] }, 120, 300, 100)).toBeNull();
  });
  it("bars<=0・サイズ0以下は null", () => {
    expect(planChart(good, 0, 300, 100)).toBeNull();
    expect(planChart(good, -5, 300, 100)).toBeNull();
    expect(planChart(good, 10, 0, 100)).toBeNull();
    expect(planChart(good, 10, 300, -1)).toBeNull();
    expect(planChart(good, NaN, 300, 100)).toBeNull();
  });
  it("1本だけでも計画できる", () => {
    const p = planChart(mk([10], [12], [9], [11]), 120, 300, 100);
    expect(p).toMatchObject({ st: 0, N: 1, hi: 12, lo: 9 });
  });
  it("null/NaN の四本値は除外される", () => {
    const S = mk([10, null, NaN, 11], [12, null, 999, 13], [9, null, -999, 10], [11, null, 5, 12]);
    expect(isValidBar(S, 1)).toBe(false);
    expect(isValidBar(S, 2)).toBe(false);
    expect(planChart(S, 4, 300, 100)).toMatchObject({ hi: 13, lo: 9 });
  });
  it("窓内に描画可能なバーがなければ null", () => {
    const S = mk([10, null, NaN], [12, null, NaN], [9, null, NaN], [11, null, NaN]);
    expect(planChart(S, 2, 300, 100)).toBeNull();
  });
  it("出来高 NaN は 0 扱い", () => {
    const S = mk([10], [12], [9], [11]);
    S.v = [NaN];
    expect(planChart(S, 1, 300, 100)?.vmax).toBe(0);
  });
});

describe("sma / indexFromX の堅牢性", () => {
  it("欠損(null/NaN/undefined)を含む窓は null で NaN を出さない", () => {
    expect(sma([1, NaN, 3, 4, undefined, 6], 2)).toEqual([null, null, null, 3.5, null, null]);
  });
  it("indexFromX は常に範囲内", () => {
    const l = { st: 0, N: 1, cw: 3, L: 2, R: 2, W: 10 };
    expect(indexFromX(l, 100)).toBe(0);
    expect(indexFromX(l, NaN)).toBe(0);
    expect(indexFromX({ ...l, N: 0 }, 5)).toBe(0);
    expect(indexFromX({ ...l, cw: Infinity, N: 5 }, 5)).toBe(0);
  });
});
