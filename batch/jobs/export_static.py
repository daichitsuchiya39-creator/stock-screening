"""PostgreSQL のスナップショットを静的 JSON として公開する。"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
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


def _dumps(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _write_file(path: Path, data: bytes) -> None:
    path.write_bytes(data)


_GEN_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.[0-9a-f]{12}$")


def _generations(out: Path) -> list[Path]:
    """公開世代ディレクトリ(<data_date>.<hash>)を新しい順に返す。"""
    gens = []
    for path in out.iterdir():
        m = _GEN_RE.match(path.name)
        if not m or not path.is_dir() or path.is_symlink():
            continue
        try:
            dt.date.fromisoformat(m.group(1))
        except ValueError:
            continue
        gens.append(path)
    return sorted(gens, key=lambda p: (p.name[:10], p.stat().st_mtime), reverse=True)


def _prune(out: Path, keep: int, current: str) -> None:
    """公開中の世代は必ず残し、それ以外は新しい順に keep-1 世代まで残す。"""
    others = [p for p in _generations(out) if p.name != current]
    for path in others[keep - 1:]:
        shutil.rmtree(path)


def export_static(out: Path = DEFAULT_OUT, keep: int = 3,
                  database_url: str | None = None) -> dict:
    """世代ディレクトリ <data_date>.<内容ハッシュ> を作ってから latest.json を切り替える。

    公開済みの世代ディレクトリは書き換えないため、切り替え中も参照先が消えない。
    内容が同じなら同じ世代名になり、再実行は latest.json の generated_at 以外変わらない。
    """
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

        # 内容を先にメモリ上で作り、ハッシュで世代名を決める
        files: dict[str, bytes] = {
            "metrics.json": _dumps({"data_date": data_date, "items": [_item(r) for r in rows]})}
        for row in rows:
            code = row["code"]
            if not re.fullmatch(r"[A-Za-z0-9]+", code):
                raise ValueError(f"不正な銘柄コード: {code}")
            files[f"series/{code}.json"] = _dumps(series_payload(frames[code]))
        digest = hashlib.sha256()
        for name in sorted(files):
            digest.update(name.encode() + b"\0" + files[name] + b"\0")
        gen = f"{data_date}.{digest.hexdigest()[:12]}"

        latest = {"data_date": data_date,
                  "generated_at": dt.datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
                  "attribution": attribution, "count": len(rows),
                  "metrics": f"{gen}/metrics.json", "series_base": f"{gen}/series/"}
        target = out / gen
        stage = out / f".tmp-{gen}-{os.getpid()}"
        latest_tmp = out / f".tmp-latest-{os.getpid()}.json"
        created = False
        try:
            if not target.exists():
                (stage / "series").mkdir(parents=True)
                for name, data in files.items():
                    _write_file(stage / name, data)
                stage.rename(target)  # target は存在しないので原子的
                created = True
            _write_file(latest_tmp, _dumps(latest))
            latest_tmp.replace(out / "latest.json")
        except BaseException:
            if created:  # まだ latest.json から参照されていない新世代だけを消す
                shutil.rmtree(target)
            raise
        finally:
            if stage.exists():
                shutil.rmtree(stage)
            latest_tmp.unlink(missing_ok=True)
        _prune(out, keep, gen)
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
