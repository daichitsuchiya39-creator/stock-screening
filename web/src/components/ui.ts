/** 騰落の色分け(上昇=赤、下落=青) */
export const signClass = (x: number | null | undefined): string =>
  x == null || x === 0 ? "" : x > 0 ? "text-[#d9434b]" : "text-[#2f78c4]";

/** YYYY-MM-DD -> YYYY/MM/DD */
export const slashDate = (d: string): string => d.replaceAll("-", "/");

/** 詳細ページへのリンク。一覧のクエリを from に保持する */
export function stockHref(code: string, listQuery: string): string {
  return `/stock/${encodeURIComponent(code)}` +
    (listQuery ? `?from=${encodeURIComponent(listQuery)}` : "");
}
