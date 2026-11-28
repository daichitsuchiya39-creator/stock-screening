export const yen = (x: number | null | undefined): string =>
  x == null ? "-" : Math.round(x).toLocaleString("ja-JP");

export const pct = (x: number | null | undefined): string =>
  x == null ? "-" : (x > 0 ? "+" : "") + x.toFixed(1) + "%";

export const man = (x: number | null | undefined): string =>
  x == null
    ? "-"
    : x >= 1e8
      ? (x / 1e8).toFixed(1) + "億"
      : (x / 1e4).toFixed(0) + "万";

/** 経過日数(1970-01-01 起点)を YYYY/M/D に変換 */
export const dstr = (d: number): string => {
  const t = new Date(d * 864e5);
  return `${t.getUTCFullYear()}/${t.getUTCMonth() + 1}/${t.getUTCDate()}`;
};
