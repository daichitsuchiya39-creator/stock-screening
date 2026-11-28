"use client";

import { useEffect, useMemo, useState } from "react";
import { loadMetrics } from "@/lib/data";
import { replaceSearch, useAsync, useSearch } from "@/lib/hooks";
import {
  filterAndSort,
  parseQuery,
  sanitizeQuery,
  serializeQuery,
  SORT_KEYS,
  SORT_KEY_LABELS,
  SORT_LABELS,
  type QueryState,
  type SortDir,
  type SortKey,
} from "@/lib/query";
import StockCard from "./StockCard";
import { slashDate } from "./ui";

const MARKET_ORDER = ["プライム", "スタンダード", "グロース"];
const inputCls = "rounded-md border border-[#e3e6eb] bg-white px-1.5 py-1 text-[13px]";

/** 数値入力。入力中は文字列を保持し、有効な数値(または空=既定値)をそのまま反映する */
function NumInput({
  value,
  def,
  scale = 1,
  label,
  onCommit,
}: {
  value: number;
  def: number;
  scale?: number;
  label: string;
  onCommit: (v: number) => void;
}) {
  const [text, setText] = useState<string | null>(null);
  const shown = text ?? String(Math.round((value / scale) * 1e6) / 1e6);
  return (
    <input
      type="number"
      min={0}
      inputMode="numeric"
      aria-label={label}
      className={`${inputCls} w-24`}
      value={shown}
      onChange={(e) => {
        const t = e.target.value;
        setText(t);
        const n = Number(t);
        onCommit(t.trim() === "" ? def : Number.isFinite(n) && n >= 0 ? Math.round(n * scale) : def);
      }}
      onBlur={() => setText(null)}
    />
  );
}

export default function Screener() {
  const search = useSearch();
  const parsed = useMemo(() => parseQuery(search), [search]);
  const { data, error } = useAsync(loadMetrics);

  const items = data?.items;
  const markets = useMemo(() => {
    const s = new Set(items?.map((i) => i.market) ?? []);
    const known = MARKET_ORDER.filter((m) => s.has(m));
    const other = [...s].filter((m) => !MARKET_ORDER.includes(m)).sort();
    return [...known, ...other];
  }, [items]);
  const sectors = useMemo(
    () => [...new Set(items?.map((i) => i.sector) ?? [])].sort((a, b) => a.localeCompare(b, "ja")),
    [items],
  );
  // データに無い市場・業種は無効化し、URL も正規化する
  const state = useMemo(
    () => (items ? sanitizeQuery(parsed, { markets, sectors }) : parsed),
    [items, parsed, markets, sectors],
  );
  useEffect(() => {
    if (items && serializeQuery(state) !== serializeQuery(parsed)) replaceSearch(serializeQuery(state));
  }, [items, state, parsed]);
  const result = useMemo(() => (items ? filterAndSort(items, state) : []), [items, state]);
  const set = (patch: Partial<QueryState>) => replaceSearch(serializeQuery({ ...state, ...patch }));
  const listQuery = serializeQuery(state);

  const toggleMarket = (m: string) =>
    set({ mkt: state.mkt.includes(m) ? state.mkt.filter((x) => x !== m) : [...state.mkt, m] });

  return (
    <>
      <header className="border-b border-[#e3e6eb] bg-white px-4 py-2.5 md:sticky md:top-0 md:z-10">
        <h1 className="text-base font-bold">低位株スクリーナー</h1>
        <p className="mt-0.5 text-xs text-[#6b7280]">
          {data
            ? `データ日付: ${slashDate(data.latest.data_date)} ・ 出典: ${data.latest.attribution}`
            : error
              ? "データ日付: 取得できませんでした"
              : "データ日付: 読み込み中…"}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px]">
          <input
            type="search"
            aria-label="コード・銘柄名で検索"
            placeholder="コード・銘柄名で検索"
            className={`${inputCls} w-44`}
            value={state.q}
            onChange={(e) => set({ q: e.target.value })}
          />
          <fieldset className="flex items-center gap-2">
            <legend className="sr-only">市場</legend>
            {markets.map((m) => (
              <label key={m} className="flex items-center gap-1">
                <input type="checkbox" checked={state.mkt.includes(m)} onChange={() => toggleMarket(m)} />
                {m}
              </label>
            ))}
          </fieldset>
          <select
            aria-label="業種"
            className={inputCls}
            value={state.sec}
            onChange={(e) => set({ sec: e.target.value })}
          >
            <option value="">全業種</option>
            {sectors.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <span className="flex items-center gap-1">
            株価
            <NumInput label="株価の下限(円)" value={state.pmin} def={0} onCommit={(v) => set({ pmin: v })} />
            〜
            <NumInput label="株価の上限(円)" value={state.pmax} def={600} onCommit={(v) => set({ pmax: v })} />
            円
          </span>
          <span className="flex items-center gap-1">
            売買代金(20日平均) 下限
            <NumInput label="売買代金の下限(万円)" value={state.tmin} def={5_000_000} scale={10_000} onCommit={(v) => set({ tmin: v })} />
            万円
          </span>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={state.trend} onChange={(e) => set({ trend: e.target.checked })} />
            上昇トレンドのみ
          </label>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={state.volup} onChange={(e) => set({ volup: e.target.checked })} />
            出来高倍率 1.5倍超
          </label>
          <span className="flex items-center gap-1">
            <select
              aria-label="並び替え項目"
              className={inputCls}
              value={state.sort}
              onChange={(e) => set({ sort: e.target.value as SortKey })}
            >
              {SORT_KEYS.map((k) => (
                <option key={k} value={k}>{SORT_KEY_LABELS[k]}</option>
              ))}
            </select>
            <select
              aria-label="並び替えの向き"
              className={inputCls}
              value={state.dir}
              onChange={(e) => set({ dir: e.target.value as SortDir })}
            >
              <option value="desc">{SORT_LABELS[state.sort].desc}</option>
              <option value="asc">{SORT_LABELS[state.sort].asc}</option>
            </select>
          </span>
          <button
            type="button"
            className="text-xs text-[#6b7280] underline"
            onClick={() => replaceSearch("")}
          >
            条件をリセット
          </button>
          <span className="ml-auto text-xs text-[#6b7280]">
            <i className="mr-1 inline-block h-[3px] w-3.5 align-middle bg-[#e8962e]" />25日線
            <i className="mx-1 ml-2.5 inline-block h-[3px] w-3.5 align-middle bg-[#7c5cc4]" />75日線
          </span>
        </div>
        <p className="mt-2 text-sm font-semibold" aria-live="polite">
          {data ? `条件に一致した銘柄: ${result.length}件` : ""}
        </p>
      </header>

      <main className="flex-1 bg-[#f6f7f9] px-4 py-3">
        {error && (
          <p role="alert" className="py-8 text-center text-sm text-[#6b7280]">
            データを取得できませんでした。時間をおいて再読み込みしてください。
          </p>
        )}
        {!data && !error && <p className="py-8 text-center text-sm text-[#6b7280]">読み込み中…</p>}
        {data && result.length === 0 && (
          <p className="py-8 text-center text-sm text-[#6b7280]">条件に一致する銘柄はありません。</p>
        )}
        {data && result.length > 0 && (
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-[repeat(auto-fill,minmax(270px,1fr))]">
            {result.map((it) => (
              <StockCard key={it.code} item={it} latest={data.latest} refPrice={state.pmax} listQuery={listQuery} />
            ))}
          </div>
        )}
      </main>
    </>
  );
}
