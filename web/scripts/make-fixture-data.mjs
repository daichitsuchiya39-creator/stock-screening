// 開発・テスト用の架空データを web/public/data に書き出す(docs/phase3-spec.md §1 準拠)。
// 使い方: node scripts/make-fixture-data.mjs [件数=400]
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const out = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "data");
const COUNT = Number(process.argv[2]) || 400;
const DATE = "2026-11-27";
const BARS = 250;

let seed = 12345;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
const pick = (a) => a[Math.floor(rnd() * a.length)];
const r2 = (x) => Math.round(x * 100) / 100;

const MARKETS = ["プライム", "スタンダード", "グロース"];
const SECTORS = ["食料品", "化学", "医薬品", "機械", "電気機器", "情報・通信業", "小売業", "サービス業", "不動産業", "卸売業"];
const NAMES = ["アルファ", "ベータ", "ガンマ", "デルタ", "イプシロン", "ゼータ", "シグマ", "オメガ", "ラムダ", "カッパ"];

// 営業日(土日除く)の経過日数を BARS 本ぶん、DATE から遡って作る
const end = Date.parse(DATE + "T00:00:00Z") / 864e5;
const days = [];
for (let d = end; days.length < BARS; d--) {
  const w = new Date(d * 864e5).getUTCDay();
  if (w !== 0 && w !== 6) days.unshift(d);
}

const sma = (a, n) => {
  const s = a.slice(-n);
  return s.length < n ? null : s.reduce((x, y) => x + y, 0) / n;
};

const items = [];
const seriesByCode = {};
for (let i = 0; i < COUNT; i++) {
  const code = String(1301 + i * 7);
  const base = pick([80, 150, 250, 400, 550, 700, 1200, 3000]) * (0.7 + rnd() * 0.6);
  const drift = (rnd() - 0.45) * 0.002;
  const t = [], o = [], h = [], l = [], c = [], v = [];
  let p = base;
  for (let k = 0; k < BARS; k++) {
    const op = p;
    p = Math.max(5, p * (1 + drift + (rnd() - 0.5) * 0.04));
    const hi = Math.max(op, p) * (1 + rnd() * 0.012);
    const lo = Math.min(op, p) * (1 - rnd() * 0.012);
    t.push(days[k]);
    o.push(r2(op)); h.push(r2(hi)); l.push(r2(lo)); c.push(r2(p));
    v.push(Math.round((20000 + rnd() * 400000) * (k > BARS - 6 && i % 5 === 0 ? 2.2 : 1)));
  }
  // 一部の銘柄は四本値が null のバーを含む
  if (i % 40 === 3) {
    for (const k of [100, 180, BARS - 30]) { o[k] = h[k] = l[k] = c[k] = null; v[k] = 0; }
  }
  seriesByCode[code] = { t, o, h, l, c, v };

  const cl = c.filter((x) => x != null);
  const last = cl[cl.length - 1];
  const back = (n) => cl[cl.length - 1 - n];
  const m25 = sma(cl, 25), m75 = sma(cl, 75);
  const w = cl.slice(-250);
  const hi52 = Math.max(...w), lo52 = Math.min(...w);
  const vv = v.filter((x) => x > 0);
  const avg = (a, n) => a.slice(-n).reduce((x, y) => x + y, 0) / n;
  const item = {
    code,
    name: pick(NAMES) + pick(["工業", "食品", "電機", "HD", "テック", "産業"]) + i,
    market: i % 17 === 0 ? MARKETS[2] : pick(MARKETS),
    sector: pick(SECTORS),
    price: r2(last),
    cost100: Math.round(last * 100),
    chg1d: r2((last / back(1) - 1) * 100),
    ret1m: r2((last / back(20) - 1) * 100),
    ret3m: r2((last / back(60) - 1) * 100),
    pos52: hi52 === lo52 ? null : r2(((last - lo52) / (hi52 - lo52)) * 100),
    dev25: r2((last / m25 - 1) * 100),
    volratio: r2(avg(vv, 5) / avg(vv, 20)),
    turnover: Math.round(avg(cl.slice(-20).map((x, k) => x * vv[vv.length - 20 + k]), 20)),
    uptrend: last > m25 && m25 > m75,
    date: DATE,
  };
  // 一部の指標を null にする
  if (i % 23 === 5) { item.ret3m = null; item.pos52 = null; }
  if (i % 31 === 7) { item.volratio = null; item.dev25 = null; }
  if (i % 97 === 11) { item.price = null; item.cost100 = null; }
  if (i % 53 === 9) item.turnover = null;
  items.push(item);
}

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, DATE, "series"), { recursive: true });
const J = (x) => JSON.stringify(x);
writeFileSync(join(out, DATE, "metrics.json"), J({ data_date: DATE, items }));
for (const [code, s] of Object.entries(seriesByCode)) {
  writeFileSync(join(out, DATE, "series", `${code}.json`), J(s));
}
writeFileSync(
  join(out, "latest.json"),
  J({
    data_date: DATE,
    generated_at: `${DATE}T16:30:00+09:00`,
    attribution: "デモデータ(架空)",
    count: items.length,
    metrics: `${DATE}/metrics.json`,
    series_base: `${DATE}/series/`,
  }),
);
console.log(`wrote ${items.length} items to ${out}`);
