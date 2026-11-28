"use client";

import { useEffect, useRef, useState } from "react";
import { drawChart } from "@/lib/chart";
import { loadSeries, type Latest } from "@/lib/data";
import type { Series } from "@/lib/types";

/** 画面に近づいたとき(rootMargin 300px)に初めて系列を取得して描画するミニチャート */
export default function MiniChart({
  latest,
  code,
  refPrice,
}: {
  latest: Latest;
  code: string;
  refPrice: number;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [near, setNear] = useState(false);
  const [series, setSeries] = useState<Series | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (es) => {
        if (es.some((e) => e.isIntersecting)) {
          setNear(true);
          io.disconnect();
        }
      },
      { rootMargin: "300px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!near) return;
    let alive = true;
    loadSeries(latest, code).then(
      (s) => alive && setSeries(s),
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
    };
  }, [near, latest, code]);

  useEffect(() => {
    const el = ref.current;
    if (!el || !series) return;
    const draw = () => drawChart(el, series, { bars: 120, axis: false, refPrice });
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
  }, [series, refPrice]);

  return (
    <div className="relative">
      <canvas ref={ref} className="block h-[120px] w-full" aria-label={`${code} の日足チャート`} />
      {failed && (
        <p className="absolute inset-0 flex items-center justify-center text-xs text-zinc-400">
          チャートを取得できませんでした
        </p>
      )}
    </div>
  );
}
