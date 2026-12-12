# -*- coding: utf-8 -*-
"""站点动态排序：按实测速度与内容量给站点打分。

能直接探测的是「CMS 接口类」站点（type 0/1，api 为 http）：这类接口一次请求
就能同时拿到总片数（total）与分类数（class）。其余 type 3 爬虫站点需要运行时
才能拿到数据，不参与打分，统一排在已实测站点之后，按已知分类数排序。
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError

UA = "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"


TIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d")


def parse_time(value: str) -> int:
    """把 vod_time 之类的字符串解析成时间戳，失败返回 0。"""
    if not value:
        return 0
    text = str(value).strip()[:19]
    for fmt in TIME_FORMATS:
        try:
            return int(time.mktime(time.strptime(text, fmt)))
        except ValueError:
            continue
    return 0


def fetch_latest(site: dict, timeout: int = 8) -> tuple[int, str]:
    """取该站点最新一页，返回（最新影片时间戳, 原始字符串）。"""
    api = str(site.get("api") or "").strip().rstrip("/")
    try:
        req = urllib.request.Request(api + "?ac=detail&pg=1", headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(400_000).decode("utf-8", errors="replace"))
        items = data.get("list") or []
        best_ts, best_raw = 0, ""
        for item in items:
            ts = parse_time(item.get("vod_time") or "")
            if ts > best_ts:
                best_ts, best_raw = ts, str(item.get("vod_time"))
        return best_ts, best_raw
    except (HTTPError, URLError, ValueError, OSError, json.JSONDecodeError):
        return 0, ""


def is_probeable(site: dict) -> bool:
    api = str(site.get("api") or "").strip()
    return site.get("type") in (0, 1, 2) and api.lower().startswith(("http://", "https://"))


def probe(site: dict, timeout: int = 8) -> dict:
    api = str(site.get("api") or "").strip().rstrip("/")
    url = api + "?ac=list"
    started = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(400_000)
        elapsed_ms = int((time.time() - started) * 1000)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(data, dict):
            raise ValueError("非对象")
        total = int(data.get("total") or 0)
        classes = data.get("class") or data.get("classes") or []
        latest_ts, latest_raw = fetch_latest(site, timeout)
        return {
            "latest_ts": latest_ts,
            "latest": latest_raw,
            "key": site.get("key"),
            "name": site.get("name"),
            "ok": True,
            "ms": elapsed_ms,
            "videos": total,
            "classes": len(classes),
        }
    except (HTTPError, URLError, ValueError, OSError, json.JSONDecodeError) as exc:
        return {
            "key": site.get("key"),
            "name": site.get("name"),
            "ok": False,
            "ms": int((time.time() - started) * 1000),
            "videos": 0,
            "classes": 0,
            "error": type(exc).__name__,
        }


def score(metric: dict) -> float:
    """0-100 分：内容量 50% + 响应速度 30% + 分类丰富度 20%。"""
    if not metric.get("ok"):
        return -1.0
    volume = min(1.0, math.log10(max(metric["videos"], 1) + 1) / 6.0)   # 100 万部封顶
    speed = max(0.0, 1.0 - min(1.0, metric["ms"] / 3000.0))             # 3 秒以上得 0 分
    breadth = min(1.0, metric["classes"] / 40.0)
    return round(50 * volume + 30 * speed + 20 * breadth, 1)


def rank_sites(sites: list[dict], timeout: int = 8, workers: int = 12, verbose: bool = True):
    targets = [s for s in sites if is_probeable(s)]
    if verbose:
        print(f"[rank] 探测 {len(targets)} 个 CMS 站点…", flush=True)
    started = time.time()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        metrics = list(pool.map(lambda s: probe(s, timeout), targets))
    if verbose:
        print(f"[rank] 探测完成，用时 {time.time() - started:.1f}s", flush=True)

    by_key: dict[str, dict] = {}
    for metric in metrics:
        metric["score"] = score(metric)
        by_key[str(metric["key"])] = metric

    probed_ok = [m for m in metrics if m["ok"]]

    def order_key(site: dict):
        metric = by_key.get(str(site.get("key")))
        if metric and metric["ok"]:
            # 最新更新时间优先，同一天再按综合分
            return (0, -int(metric.get("latest_ts") or 0), -metric["score"])
        if is_probeable(site):
            return (2, 0, 0)                     # 探测失败
        # 爬虫类站点：无法实测，按已知分类数排，稳定兜底
        categories = site.get("categories") or []
        return (1, -len(categories), 0)

    ordered = sorted(sites, key=order_key)
    position = {str(site.get("key")): idx for idx, site in enumerate(ordered)}
    if verbose:
        shown = 0
        for site in ordered:
            metric = by_key.get(str(site.get("key")))
            if not metric or not metric["ok"] or shown >= 8:
                continue
            shown += 1
            print(f"   {metric['name']:<22} 更新于 {metric.get('latest') or '-':<20} "
                  f"{metric['score']:>5} 分  {metric['videos']:>7} 部", flush=True)
    report = {
        "probed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "probed": len(targets),
        "reachable": len(probed_ok),
        "ranking": sorted(
            (m for m in metrics if m["ok"]),
            key=lambda m: (-int(m.get("latest_ts") or 0), -m["score"]),
        ),
        "failed": [m for m in metrics if not m["ok"]],
    }
    return ordered, report


def main() -> int:
    from pathlib import Path

    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    src = root / "output" / "aggregate.json"
    if not src.exists():
        print("找不到 output/aggregate.json", file=sys.stderr)
        return 1
    config = json.loads(src.read_text(encoding="utf-8"))
    ordered, report = rank_sites(config.get("sites") or [])
    config["sites"] = ordered
    (root / "output" / "site-ranking.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    src.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"排序完成，可访问 {report['reachable']}/{report['probed']}，已写回 aggregate.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
