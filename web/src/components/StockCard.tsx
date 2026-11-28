"use client";

import Link from "next/link";
import { memo } from "react";
import { man, pct, yen } from "@/lib/format";
import type { Latest } from "@/lib/data";
import type { StockItem } from "@/lib/types";
import MiniChart from "./MiniChart";
import { signClass, stockHref } from "./ui";

function Stat({ label, children, cls = "" }: { label: string; children: React.ReactNode; cls?: string }) {
  return (
    <div>
      {label}
      <br />
      <b className={`font-semibold ${cls || "text-[#1d2330]"}`}>{children}</b>
    </div>
  );
}

function StockCard({
  item,
  latest,
  refPrice,
  listQuery,
}: {
  item: StockItem;
  latest: Latest;
  refPrice: number;
  listQuery: string;
}) {
  return (
    <Link
      href={stockHref(item.code, listQuery)}
      prefetch={false}
      className="block rounded-[10px] border border-[#e3e6eb] bg-white px-2.5 py-2 [contain-intrinsic-size:auto_300px] [content-visibility:auto] hover:border-[#9aa3b2]"
    >
      <div className="flex items-baseline justify-between gap-1.5">
        <div className="min-w-0 truncate text-sm font-semibold">
          {item.name} <span className="text-xs font-normal text-[#6b7280]">{item.code}</span>
        </div>
        <div className="whitespace-nowrap text-[15px] font-bold">{yen(item.price)}円</div>
      </div>
      <div className="mb-1 mt-0.5 truncate text-[11px] text-[#6b7280]">
        100株: {yen(item.cost100)}円 ・ {item.market} ・ {item.sector}
        {item.date !== latest.data_date && (
          <span className="ml-1 rounded bg-[#eef0f3] px-1 text-[10px] text-[#6b7280]">
            {Number(item.date.slice(5, 7))}/{Number(item.date.slice(8, 10))}時点
          </span>
        )}
        {item.uptrend && (
          <span className="ml-1 rounded bg-[#fdecec] px-1 text-[10px] text-[#d9434b]">上昇トレンド</span>
        )}
      </div>
      <MiniChart latest={latest} code={item.code} refPrice={refPrice} />
      <div className="mt-1 grid grid-cols-3 gap-0.5 text-[11px] text-[#6b7280]">
        <Stat label="前日比" cls={signClass(item.chg1d)}>{pct(item.chg1d)}</Stat>
        <Stat label="1ヶ月" cls={signClass(item.ret1m)}>{pct(item.ret1m)}</Stat>
        <Stat label="3ヶ月" cls={signClass(item.ret3m)}>{pct(item.ret3m)}</Stat>
        <Stat label="52週位置">{item.pos52 == null ? "-" : item.pos52.toFixed(0) + "%"}</Stat>
        <Stat label="出来高倍率">{item.volratio == null ? "-" : item.volratio.toFixed(2) + "倍"}</Stat>
        <Stat label="売買代金">{man(item.turnover)}</Stat>
      </div>
    </Link>
  );
}

export default memo(StockCard);
