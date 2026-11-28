# Phase 3 仕様: 静的JSON配信と画面

## 1. 静的JSON(バッチが生成 → CDN配信)

DB は画面表示時には使わない。`batch/jobs/export_static.py` が DB(`metrics_latest` / `symbols` / `daily_prices`)から次のファイルを書き出す。

```
<out>/latest.json                        # 短いキャッシュ(例: max-age=300)。更新のたびに差し替える
<out>/<gen>/metrics.json                 # 不変。長期キャッシュ可
<out>/<gen>/series/<code>.json           # 不変。長期キャッシュ可
# <gen> = <data_date>.<内容の sha256 先頭12桁>(例: 2026-11-27.3fa1c09b2d4e)
```
- `<out>` の既定は `web/public/data`(開発用。git 管理外)。本番では CDN/オブジェクトストレージにアップロードする(Phase 5)。
- `latest.json`:
  ```json
  {"data_date":"2026-11-27","generated_at":"2026-11-27T16:30:00+09:00",
   "attribution":"デモデータ(架空)","count":300,
   "metrics":"2026-11-27.3fa1c09b2d4e/metrics.json","series_base":"2026-11-27.3fa1c09b2d4e/series/"}
  ```
  パスは `latest.json` があるディレクトリからの相対パス。
- `metrics.json`: `{"data_date": "...", "items": [StockItem, ...]}`
  - StockItem = `code,name,market,sector,price,cost100,chg1d,ret1m,ret3m,pos52,dev25,volratio,turnover,uptrend,date`(`date` = as_of の ISO 日付)
  - アクティブ銘柄をすべて入れる(株価で絞らない)。並びは code 順。
  - 小数は2桁に丸める(`turnover` と `cost100` は整数に丸める)。NaN は null。
  - JSON は区切りの空白なし(`separators=(",", ":")`)、`ensure_ascii=False`。
- `series/<code>.json`: `metrics.series_payload` と同じ形式 `{t,o,h,l,c,v}`。DB の直近250本。`metrics.json` にある銘柄だけ出力する。
- 書き出しは原子的に行う。公開済みの世代ディレクトリは書き換えない。内容を先にメモリ上で作ってハッシュから `<gen>` を決め、まだなければ `<out>/.tmp-<gen>-<pid>/` に書いてから `<out>/<gen>/` へ rename する。最後に `latest.json` を一時ファイルに書いてから rename して切り替える。同じ日に内容が変わった場合は別の世代になるので、切り替えの途中で参照先が消えない。
- 古い世代は、公開中の世代を必ず残したうえで、新しい順に合計 `--keep` 世代(既定3)まで残し、それより古いものは削除する。日付が後退した出力でも、公開中の世代は削除しない。
- 冪等: 同じ DB の状態から2回実行すると、`generated_at` 以外はバイト単位で同じになる(世代名も同じになる)。
- CLI: `python -m jobs.export_static [--out PATH] [--keep 3]`。`daily_update` に `--export-static [PATH]` を付けると、成功後に続けて実行する。

## 2. 画面

### ルート
- `/`: スクリーナー(フィルタ + カードグリッド)
- `/stock/[code]`: 銘柄詳細(クライアントで `latest.json` → `series/<code>.json` を取得)
- `/terms`, `/privacy`, `/disclaimer`: Phase 4(この Phase では作らない)

### URL クエリ(条件の共有。既定値のときはクエリに出さない)
| キー | 意味 | 既定 |
|---|---|---|
| `q` | コード・銘柄名の部分一致 | 空 |
| `mkt` | 市場。カンマ区切りで複数指定可(`プライム,グロース`) | 全市場 |
| `sec` | 33業種(1つ) | 全業種 |
| `pmin` / `pmax` | 株価の下限・上限(円) | 0 / 600 |
| `tmin` | 20日平均売買代金の下限(円) | 5000000 |
| `trend` | `1` で上昇トレンドのみ | なし |
| `volup` | `1` で出来高倍率 > 1.5 のみ | なし |
| `sort` | `ret1m` `ret3m` `pos52` `volratio` `turnover` `price` `dev25` | `ret1m` |
| `dir` | `desc` / `asc` | `desc` |

- 不正な値は既定値として扱う(エラーにしない)。
- 状態を変えたら `history.replaceState` で URL を更新する(履歴を積まない)。ページを再読み込みしたら同じ結果になること。
- 並び替えで値が null のものは、向きによらず末尾に置く。

### 一覧
- `latest.json` → `metrics.json` を1回だけ取得し、フィルタとソートはクライアントで行う(1,000件で100ms以内)。
- カード: 銘柄名・コード・株価・100株の金額・市場・業種・上昇トレンドのバッジ・前日比/1ヶ月/3ヶ月/52週位置/出来高倍率/売買代金、ミニチャート(直近120本、`refPrice` = pmax)。
- ミニチャートは IntersectionObserver(rootMargin 300px)で画面に近づいたときに `series/<code>.json` を取得して描画する。取得結果はメモリにキャッシュし、同時に取得するのは6件までにする。
- カードには `content-visibility: auto` を指定する。
- 「データ日付: YYYY/MM/DD」と出典を、ヘッダーかフッターに常に表示する。
- グリッド: スマホは1列、PCは `minmax(270px, 1fr)` で自動的に列数が決まる。

### 詳細
- 250本の拡大チャート(軸あり)。マウスオーバーまたはタップで日付と四本値・出来高を表示する。
- 指標の一覧、外部リンク(株探 `https://kabutan.jp/stock/?code=<code>`、Yahoo!ファイナンス `https://finance.yahoo.co.jp/quote/<code>.T`)。リンクは `target=_blank rel="noopener noreferrer"` の普通のリンクにする。
- 一覧へ戻るリンクは、元のクエリを保持する。

### 文言(CLAUDE.md §2.2)
- 「おすすめ」「買い時」「注目」「狙い目」などの表現は使わない。件数は「条件に一致した銘柄: N件」と表示する。
- 並び替えの表記は、事実を述べる言い方にする(例:「1ヶ月騰落率 高い順」「52週安値に近い順」)。

### チャート描画の修正
- 四本値に null のバーは描画せず、高値・安値の計算からも除く(Phase 1 から持ち越した課題)。
