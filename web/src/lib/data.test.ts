import { describe, expect, it } from "vitest";
import { createLimiter, joinPath } from "./data";

describe("createLimiter", () => {
  it("同時実行数が上限を超えない", async () => {
    const limit = createLimiter(6);
    let active = 0, peak = 0;
    const task = async () => {
      active++;
      peak = Math.max(peak, active);
      await new Promise((r) => setTimeout(r, 5));
      active--;
      return 1;
    };
    const res = await Promise.all(Array.from({ length: 40 }, () => limit(task)));
    expect(res.length).toBe(40);
    expect(peak).toBe(6);
  });
  it("失敗しても後続が流れる", async () => {
    const limit = createLimiter(1);
    const a = limit(() => Promise.reject(new Error("x")));
    const b = limit(() => Promise.resolve(2));
    await expect(a).rejects.toThrow("x");
    await expect(b).resolves.toBe(2);
  });
});

describe("joinPath", () => {
  it("連結", () => {
    expect(joinPath("/data/", "2026-11-27/metrics.json")).toBe("/data/2026-11-27/metrics.json");
    expect(joinPath("https://cdn.example/d/", "/x.json")).toBe("https://cdn.example/d/x.json");
  });
});
