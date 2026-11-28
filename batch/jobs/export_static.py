"""PostgreSQL のスナップショットを静的 JSON として公開する。"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
from zoneinfo import ZoneInfo

from db import connect, repository
from metrics import series_payload
from providers import get_provider

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "../web/public/data"
DEFAULT_OUT = DEFAULT_OUT.resolve()


def _item(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        if key == "as_of":
            continue
        if isinstance(value, float):
            value = (None if not math.isfinite(value) else
                     round(value) if key in {"cost100", "turnover"} else round(value, 2))
        result[key] = value
    result["date"] = row["as_of"].isoformat()
    return result


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                               allow_nan=False), encoding="utf-8")


def _prune(out: Path, keep: int) -> None:
    dates = []
    for path in out.iterdir():
        if not path.is_dir() or path.is_symlink():
            continue
        try:
            if dt.date.fromisoformat(path.name).isoformat() == path.name:
                dates.append(path)
        except ValueError:
            pass
    for path in sorted(dates, reverse=True)[keep:]:
        shutil.rmtree(path)


def export_static(out: Path = DEFAULT_OUT, keep: int = 3,
                  database_url: str | None = None) -> dict:
    """一時出力を完成させてから公開。失敗時は前回の世代と latest を維持する。"""
    if keep < 1:
        raise ValueError("keep は1以上にしてください")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # 同じ出力先への export / pruning を直列化する。
    with (out / ".export.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with connect(database_url) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = repository.export_metrics(conn)
            if not rows:
                raise RuntimeError("出力できる指標がありません")
            attribution = get_provider(repository.latest_successful_provider(conn)).attribution
            frames = repository.load_export_prices(conn, [r["code"] for r in rows])
        data_date = max(r["as_of"] for r in rows).isoformat()
        latest = {"data_date": data_date,
                  "generated_at": dt.datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
                  "attribution": attribution, "count": len(rows),
                  "metrics": f"{data_date}/metrics.json", "series_base": f"{data_date}/series/"}
        stage = out / f".tmp-{data_date}-{os.getpid()}"
        backup = out / f".backup-{data_date}-{os.getpid()}"
        latest_tmp = out / f".tmp-latest-{os.getpid()}.json"
        target = out / data_date
        stage.mkdir()
        installed = False
        backed_up = False
        try:
            (stage / "series").mkdir()
            _write_json(stage / "metrics.json", {"data_date": data_date,
                                                  "items": [_item(r) for r in rows]})
            for row in rows:
                code = row["code"]
                if not re.fullmatch(r"[A-Za-z0-9]+", code):
                    raise ValueError(f"不正な銘柄コード: {code}")
                _write_json(stage / "series" / f"{code}.json", series_payload(frames[code]))
            _write_json(latest_tmp, latest)
            # 非空ディレクトリは直接置換できないため、旧世代を退避して復元可能にする。
            if target.exists():
                target.rename(backup)
                backed_up = True
            stage.rename(target)
            installed = True
            latest_tmp.replace(out / "latest.json")
        except BaseException:
            if installed:
                shutil.rmtree(target)
            if backed_up:
                backup.rename(target)
            raise
        finally:
            if stage.exists():
                shutil.rmtree(stage)
            latest_tmp.unlink(missing_ok=True)
        if backed_up:
            shutil.rmtree(backup)
        _prune(out, keep)
        return latest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="静的 JSON 書き出し")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--keep", type=int, default=3)
    args = ap.parse_args(argv)
    try:
        latest = export_static(args.out, args.keep)
    except Exception as exc:
        print(f"静的 JSON 出力失敗: {exc}", file=sys.stderr)
        return 1
    print(f"静的 JSON: {latest['count']}銘柄 -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
