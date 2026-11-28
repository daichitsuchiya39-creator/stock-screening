"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

export interface AsyncState<T> {
  data: T | null;
  error: Error | null;
}

/** 安定した関数 loader を1回実行して結果を保持する(モジュール内キャッシュ前提) */
export function useAsync<T>(loader: () => Promise<T>): AsyncState<T> {
  const [state, setState] = useState<AsyncState<T>>({ data: null, error: null });
  useEffect(() => {
    let alive = true;
    loader().then(
      (data) => alive && setState({ data, error: null }),
      (error) => alive && setState({ data: null, error: error as Error }),
    );
    return () => {
      alive = false;
    };
  }, [loader]);
  return state;
}

const EVENT = "app:querychange";

function subscribe(cb: () => void) {
  window.addEventListener("popstate", cb);
  window.addEventListener(EVENT, cb);
  return () => {
    window.removeEventListener("popstate", cb);
    window.removeEventListener(EVENT, cb);
  };
}

/**
 * 現在の location.search("?" なし)。SSR/ハイドレーション時は "" を返し、
 * クライアントで実際の値に切り替わる(useSearchParams を使わないので Suspense 不要)。
 */
export function useSearch(): string {
  return useSyncExternalStore(
    subscribe,
    () => window.location.search.replace(/^\?/, ""),
    () => "",
  );
}

/** 履歴を積まずに URL のクエリを置き換える(同一ページ内) */
export function replaceSearch(qs: string) {
  const url = window.location.pathname + (qs ? "?" + qs : "");
  window.history.replaceState(null, "", url);
  window.dispatchEvent(new Event(EVENT));
}
