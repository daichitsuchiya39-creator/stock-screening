"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { drawChart, indexFromX, isValidBar, type ChartLayout } from "@/lib/chart";
import { loadMetrics, loadSeries, type Latest } from "@/lib/data";
import { dstr, man, pct, yen } from "@/lib/format";
import { useAsync, useSearch } from "@/lib/hooks";
import { parseQuery, serializeQuery } from "@/lib/query";
import type { Series, StockItem } from "@/lib/types";
import { signClass, slashDate } from "./ui";

/** 戻り先: ?from=<一覧のクエリ> を検証し直して /?... にする */
function useBackHref(): string {
  const search = useSearch();
  return useMemo(() => {
    const from = new URLSearchParams(search).get("from") ?? "";
    const qs = serializeQuery(parseQuery(from));
    return qs ? `/?${qs}` : "/";
  }, [search]);
}

function BigChart({ series }: { series: Series }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const layout = useRef<ChartLayout | null>(null);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const draw = () => {
      layout.current = drawChart(el, series, { bars: 250, axis: true, hoverIndex: hover ?? undefined });
    };
    draw();
    let w = el.clientWidth;
    const ro = new ResizeObserver(() => {
      if (el.clientWidth !== w) {
        w = el.clientWidth;
        draw();
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [series, hover]);

  const onMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const l = layout.current;
    if (!l) return;
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setHover(indexFromX(l, x));
  };

  const i = hover ?? series.c.length - 1;
  const ok = i >= 0 && isValidBar(series, i);
  return (
    <div>
      <canvas
        ref={ref}
        className="block h-[320px] w-full touch-pan-y sm:h-[440px]"
        aria-label="日足チャート(直近250営業日)"
        onPointerMove={onMove}
        onPointerDown={onMove}
        onPointerLeave={(e) => e.pointerType === "mouse" && setHover(null)}
      />
      <p className="mt-1 min-h-[18px] text-xs text-[#6b7280]" aria-live="off">
        {i < 0
          ? ""
          : ok
            ? `${dstr(series.t[i])}  始値 ${yen(series.o[i])}  高値 ${yen(series.h[i])}  安値 ${yen(series.l[i])}  終値 ${yen(series.c[i])}  出来高 ${series.v[i].toLocaleString("ja-JP")}`
            : `${dstr(series.t[i])}  データなし`}
      </p>
      <p className="mt-1 text-xs text-[#6b7280]">
        <i className="mr-1 inline-block h-[3px] w-3.5 align-middle bg-[#e8962e]" />25日線
        <i className="mx-1 ml-2.5 inline-block h-[3px] w-3.5 align-middle bg-[#7c5cc4]" />75日線
      </p>
    </div>
  );
}

function Row({ k, children, cls = "" }: { k: string; children: React.ReactNode; cls?: string }) {
  return (
    <div className="flex justify-between gap-4 border-b border-[#eef0f3] py-1.5 text-sm">
      <dt className="text-[#6b7280]">{k}</dt>
      <dd className={`font-semibold ${cls}`}>{children}</dd>
    </div>
  );
}

function Metrics({ it }: { it: StockItem }) {
  return (
    <dl className="grid gap-x-8 sm:grid-cols-2">
      <Row k="株価(終値)">{yen(it.price)}円</Row>
      <Row k="100株の金額">{yen(it.cost100)}円</Row>
      <Row k="前日比" cls={signClass(it.chg1d)}>{pct(it.chg1d)}</Row>
      <Row k="1ヶ月騰落率" cls={signClass(it.ret1m)}>{pct(it.ret1m)}</Row>
      <Row k="3ヶ月騰落率" cls={signClass(it.ret3m)}>{pct(it.ret3m)}</Row>
      <Row k="52週レンジ位置">{it.pos52 == null ? "-" : it.pos52.toFixed(1) + "%"}</Row>
      <Row k="25日線乖離" cls={signClass(it.dev25)}>{pct(it.dev25)}</Row>
      <Row k="出来高倍率(5日/20日)">{it.volratio == null ? "-" : it.volratio.toFixed(2) + "倍"}</Row>
      <Row k="売買代金(20日平均)">{man(it.turnover)}円</Row>
      <Row k="上昇トレンド">{it.uptrend ? "該当" : "非該当"}</Row>
      <Row k="市場">{it.market}</Row>
      <Row k="業種">{it.sector}</Row>
    </dl>
  );
}

function SeriesPanel({ latest, code }: { latest: Latest; code: string }) {
  const [series, setSeries] = useState<Series | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    loadSeries(latest, code).then(
      (s) => alive && setSeries(s),
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
    };
  }, [latest, code]);
  if (failed)
    return <p role="alert" className="py-10 text-center text-sm text-[#6b7280]">チャートを取得できませんでした。</p>;
  if (!series) return <p className="py-10 text-center text-sm text-[#6b7280]">チャートを読み込み中…</p>;
  return <BigChart series={series} />;
}

export default function StockDetail({ code }: { code: string }) {
  const back = useBackHref();
  const { data, error } = useAsync(loadMetrics);
  const item = data?.items.find((i) => i.code === code);
  const linkCls = "text-[13px] text-[#2f78c4] underline";

  return (
    <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-4">
      <Link href={back} prefetch={false} className={linkCls}>
        ← 一覧に戻る
      </Link>
      {error && (
        <p role="alert" className="py-10 text-center text-sm text-[#6b7280]">
          データを取得できませんでした。時間をおいて再読み込みしてください。
        </p>
      )}
      {!data && !error && <p className="py-10 text-center text-sm text-[#6b7280]">読み込み中…</p>}
      {data && !item && (
        <p className="py-10 text-center text-sm text-[#6b7280]">この銘柄コードのデータはありません: {code}</p>
      )}
      {data && item && (
        <>
          <div className="mt-2 flex flex-wrap items-baseline justify-between gap-2">
            <h1 className="text-lg font-bold">
              {item.name} <span className="text-sm font-normal text-[#6b7280]">{item.code}</span>
            </h1>
            <span className="text-xs text-[#6b7280]">
              データ日付: {slashDate(item.date)} ・ 出典: {data.latest.attribution}
            </span>
          </div>
          {item.date !== data.latest.data_date && (
            <p className="mt-1 text-xs text-[#6b7280]">この銘柄のデータは {slashDate(item.date)} 時点です</p>
          )}
          <div className="mt-1 flex gap-4">
            <a
              className={linkCls}
              href={`https://kabutan.jp/stock/?code=${encodeURIComponent(item.code)}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              株探
            </a>
            <a
              className={linkCls}
              href={`https://finance.yahoo.co.jp/quote/${encodeURIComponent(item.code)}.T`}
              target="_blank"
              rel="noopener noreferrer"
            >
              Yahoo!ファイナンス
            </a>
          </div>
          <div className="mt-3 rounded-xl border border-[#e3e6eb] bg-white p-3">
            <SeriesPanel latest={data.latest} code={item.code} />
          </div>
          <section className="mt-4 rounded-xl border border-[#e3e6eb] bg-white p-3">
            <h2 className="mb-1 text-sm font-bold">主要指標</h2>
            <Metrics it={item} />
          </section>
        </>
      )}
    </main>
  );
}
