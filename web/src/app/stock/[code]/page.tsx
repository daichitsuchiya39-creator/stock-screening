import { Suspense } from "react";
import StockDetail from "@/components/StockDetail";

async function Loader({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  return <StockDetail code={code} />;
}

export default function Page({ params }: PageProps<"/stock/[code]">) {
  return (
    <Suspense
      fallback={<p className="flex-1 py-10 text-center text-sm text-[#6b7280]">読み込み中…</p>}
    >
      <Loader params={params} />
    </Suspense>
  );
}
