import { describe, expect, it } from "vitest";
import { indexFromX, sma, type ChartLayout } from "./chart";
import { dstr, man, pct, yen } from "./format";

describe("sma", () => {
  it("n本未満はnull、以降は平均", () => {
    expect(sma([1, 2, 3, 4, 5], 3)).toEqual([null, null, 2, 3, 4]);
  });
  it("入力が短い場合は全てnull", () => {
    expect(sma([1, 2], 5)).toEqual([null, null]);
  });
  it("空配列", () => {
    expect(sma([], 3)).toEqual([]);
  });
});

describe("format", () => {
  it("yen", () => {
    expect(yen(null)).toBe("-");
    expect(yen(1234.6)).toBe("1,235");
  });
  it("pct", () => {
    expect(pct(null)).toBe("-");
    expect(pct(1.23)).toBe("+1.2%");
    expect(pct(-0.04)).toBe("-0.0%");
    expect(pct(0)).toBe("0.0%");
  });
  it("man", () => {
    expect(man(null)).toBe("-");
    expect(man(25_000_000)).toBe("2500万");
    expect(man(150_000_000)).toBe("1.5億");
  });
  it("dstr (UTC)", () => {
    expect(dstr(0)).toBe("1970/1/1");
    expect(dstr(19723)).toBe("2024/1/1");
  });
});

describe("indexFromX", () => {
  const layout: ChartLayout = { st: 10, N: 20, cw: 5, L: 2, R: 2, W: 54 };
  it("バー位置に対応する添字", () => {
    expect(indexFromX(layout, 2)).toBe(10);
    expect(indexFromX(layout, 6.9)).toBe(10);
    expect(indexFromX(layout, 7)).toBe(11);
  });
  it("範囲外は端に丸める", () => {
    expect(indexFromX(layout, -100)).toBe(10);
    expect(indexFromX(layout, 1000)).toBe(19);
  });
});
