"""取得・整形スクリプトの共通部品（パス、HTTP 取得）。"""
from __future__ import annotations

import pathlib
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MANUAL = ROOT / "data" / "manual"
PROCESSED = ROOT / "data" / "processed"
OUTPUT = ROOT / "output"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130 Safari/537.36"
)


def get(url: str, *, retries: int = 3, timeout: int = 120, ua: str | None = UA) -> bytes:
    """URL を取得してバイト列を返す。失敗時は数回やり直す。

    FRED・IMF はブラウザ風の User-Agent を拒むことがあるため、ua="curl/8.7.1" 等で呼ぶ。
    """
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers={"User-Agent": ua} if ua else {}, timeout=timeout)
            r.raise_for_status()
            return r.content
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"取得失敗: {url}: {last}")


def save(path: pathlib.Path, data: bytes) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(f"saved {path.relative_to(ROOT)} ({len(data):,} bytes)")
    return path
