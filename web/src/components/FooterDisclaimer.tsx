"use client";

import { useAsync } from "@/lib/hooks";
import { loadLatest } from "@/lib/data";
import Disclaimer from "./Disclaimer";

/** latest.json の出典を読み込んで免責フッターに渡す(取得できない間・失敗時は既定文言) */
export default function FooterDisclaimer() {
  const { data } = useAsync(loadLatest);
  if (!data) return <Disclaimer />;
  return (
    <Disclaimer
      source={`データ出典: ${data.attribution}`}
      delay="データは営業日の引け後に更新しており、リアルタイムの株価ではありません"
    />
  );
}
