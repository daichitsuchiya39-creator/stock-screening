-- 初期スキーマ(CLAUDE.md §4.3)
-- 冪等性の方針は batch/db/README.md を参照

CREATE TABLE symbols (
    code        text PRIMARY KEY,
    name        text NOT NULL,
    market      text NOT NULL,
    sector      text NOT NULL,
    is_active   boolean NOT NULL DEFAULT true,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- 調整後株価。分割・併合で過去分が変わるため、取得した期間は丸ごと置き換える
CREATE TABLE daily_prices (
    code    text NOT NULL REFERENCES symbols(code),
    date    date NOT NULL,
    open    double precision,
    high    double precision,
    low     double precision,
    close   double precision NOT NULL,
    volume  bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (code, date)
);

-- スクリーナー画面が引くテーブル。株価・売買代金での絞り込みは画面側で行うため、全アクティブ銘柄を持つ
CREATE TABLE metrics_latest (
    code      text PRIMARY KEY REFERENCES symbols(code),
    as_of     date NOT NULL,
    price     double precision NOT NULL,
    cost100   double precision NOT NULL,
    chg1d     double precision,
    ret1m     double precision,
    ret3m     double precision,
    pos52     double precision,
    dev25     double precision,
    volratio  double precision,
    turnover  double precision,
    uptrend   boolean NOT NULL
);
CREATE INDEX metrics_latest_price_idx ON metrics_latest (price);

-- バッチの実行履歴(失敗通知・「データ日付」表示の根拠)
CREATE TABLE batch_runs (
    id             bigserial PRIMARY KEY,
    job            text NOT NULL,
    provider       text NOT NULL,
    status         text NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    data_date      date,
    symbols_count  integer,
    prices_count   integer,
    metrics_count  integer,
    error          text
);
CREATE INDEX batch_runs_job_started_idx ON batch_runs (job, started_at DESC);
