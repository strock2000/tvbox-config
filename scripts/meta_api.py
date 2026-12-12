#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总首页：把多个 CMS 站点合并成一个苹果CMS 兼容接口。

影视仓/TVBox 把它当成普通站点加载，按「电影/连续剧/综艺/动漫/纪录片」浏览时，
服务端会并发查询所有站点、合并去重后返回，不用再手动切换站点。

用法：
    python scripts/meta_api.py --port 8090
    # 客户端配置地址（同一个局域网）：
    # http://<这台电脑的IP>:8090/api.php/provide/vod/

说明：
  * 只聚合 CMS 接口类站点（type 0/1，api 是 http 地址），爬虫站点无法直接调用
  * vod_id 采用「站点序号:上游ID」编码，取详情时按站点分组回源
  * 需要这台电脑在客户端访问期间保持运行
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"

# 通用分类 → 上游分类名的匹配关键词（按优先级）
CATEGORY_KEYWORDS = [
    ("电影", ["电影", "片", "影院"]),
    ("连续剧", ["连续剧", "电视剧", "剧集", "剧"]),
    ("综艺", ["综艺", "秀"]),
    ("动漫", ["动漫", "动画", "番剧"]),
    ("纪录片", ["纪录", "记录"]),
]

CATEGORY_ORDER = [name for name, _ in CATEGORY_KEYWORDS]

_lock = threading.Lock()
_sites: list[dict] = []
_class_cache: dict[str, tuple[float, list[dict]]] = {}


def load_sites(path: Path, limit: int = 0) -> list[dict]:
    config = json.loads(path.read_text(encoding="utf-8"))
    sites = []
    for site in config.get("sites") or []:
        api = str(site.get("api") or "").strip()
        if site.get("type") in (0, 1, 2) and api.lower().startswith(("http://", "https://")):
            sites.append({"key": site.get("key"), "name": site.get("name"), "api": api.rstrip("/")})
    return sites[:limit] if limit else sites


def http_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(600_000)
    return json.loads(raw.decode("utf-8", errors="replace"))


def site_classes(site: dict) -> list[dict]:
    key = site["key"]
    now = time.time()
    with _lock:
        cached = _class_cache.get(key)
        if cached and now - cached[0] < 600:
            return cached[1]
    try:
        data = http_json(site["api"] + "?ac=list")
        classes = data.get("class") or data.get("classes") or []
        classes = [c for c in classes if isinstance(c, dict) and c.get("type_name")]
    except (HTTPError, URLError, ValueError, OSError, json.JSONDecodeError):
        classes = []
    with _lock:
        _class_cache[key] = (now, classes)
    return classes


def match_type_id(classes: list[dict], category: str) -> str | None:
    """优先精确同名，其次关键词匹配（名字越短越可能是主分类）。"""
    exact = [c for c in classes if str(c.get("type_name", "")).strip() == category]
    if exact:
        return str(exact[0].get("type_id"))

    keywords = next((kw for name, kw in CATEGORY_KEYWORDS if name == category), [])
    candidates = []
    for item in classes:
        name = str(item.get("type_name", "")).strip()
        if any(keyword in name for keyword in keywords):
            candidates.append((len(name), name, item))
    if candidates:
        candidates.sort(key=lambda row: (row[0], row[1]))
        return str(candidates[0][2].get("type_id"))
    return None


def fetch_page(site: dict, type_id: str, page: int) -> dict:
    url = f"{site['api']}?ac=detail&t={type_id}&pg={page}"
    try:
        data = http_json(url)
        items = data.get("list") or []
        return {"ok": True, "list": items, "total": int(data.get("total") or 0), "pagecount": int(data.get("pagecount") or 0)}
    except (HTTPError, URLError, ValueError, OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "list": [], "total": 0, "pagecount": 0, "error": type(exc).__name__}


def encode_id(index: int, vod_id) -> str:
    return f"{index}:{vod_id}"


def decode_id(value: str) -> tuple[int, str]:
    index, _, vid = str(value).partition(":")
    try:
        return int(index), vid
    except ValueError:
        return -1, str(value)


def merge_category(category: str, page: int, per_page: int = 20):
    """并发查询所有站点，合并去重后分页返回。"""
    tasks = []
    for index, site in enumerate(_sites):
        classes = site_classes(site)
        type_id = match_type_id(classes, category)
        if type_id:
            tasks.append((index, site, type_id))
    if not tasks:
        return [], 0

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda t: (t[0], fetch_page(t[1], t[2], page)), tasks))

    merged, seen, total = [], set(), 0
    for index, result in results:
        total += result["total"]
        if not result["ok"]:
            continue
        for item in result["list"]:
            name = str(item.get("vod_name") or "").strip()
            if not name:
                continue
            signature = (name, str(item.get("vod_year") or ""))
            if signature in seen:
                continue
            seen.add(signature)
            merged.append(
                {
                    "vod_id": encode_id(index, item.get("vod_id")),
                    "vod_name": name,
                    "vod_pic": item.get("vod_pic") or "",
                    "vod_year": item.get("vod_year") or "",
                    "vod_area": item.get("vod_area") or "",
                    "vod_remarks": item.get("vod_remarks") or "",
                    "type_name": item.get("type_name") or category,
                }
            )
    start = (page - 1) * per_page
    return merged[start : start + per_page], total


def fetch_details(ids: list[str]) -> list[dict]:
    groups: dict[int, list[str]] = {}
    for value in ids:
        index, vid = decode_id(value)
        if 0 <= index < len(_sites):
            groups.setdefault(index, []).append(vid)

    def worker(pair):
        index, vids = pair
        site = _sites[index]
        url = f"{site['api']}?ac=detail&ids={','.join(vids)}"
        try:
            return index, (http_json(url).get("list") or [])
        except (HTTPError, URLError, ValueError, OSError, json.JSONDecodeError):
            return index, []

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, groups.items()))

    details = []
    for index, items in results:
        for item in items:
            item = dict(item)
            item["vod_id"] = encode_id(index, item.get("vod_id"))
            item["vod_pic"] = item.get("vod_pic") or ""
            item.pop("vod_content", None)
            details.append(item)
    return details


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        sys.stdout.write("[meta] " + (fmt % args) + "\n")
        sys.stdout.flush()

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        action = (query.get("ac") or ["list"])[0]

        if action == "list":
            payload = {
                "code": 1,
                "msg": "数据列表",
                "page": 1,
                "pagecount": 1,
                "limit": "20",
                "total": len(_sites),
                "class": [
                    {"type_id": idx + 1, "type_name": name}
                    for idx, name in enumerate(CATEGORY_ORDER)
                ],
                "list": [],
            }
        elif action == "detail" and query.get("ids"):
            ids = []
            for chunk in query["ids"]:
                ids.extend([v for v in chunk.split(",") if v])
            payload = {"code": 1, "msg": "数据列表", "page": 1, "pagecount": 1, "limit": "20",
                       "total": len(ids), "list": fetch_details(ids)}
        elif action == "detail":
            try:
                type_index = int((query.get("t") or ["1"])[0]) - 1
                page = int((query.get("pg") or ["1"])[0] or 1)
            except ValueError:
                type_index, page = 0, 1
            category = CATEGORY_ORDER[type_index] if 0 <= type_index < len(CATEGORY_ORDER) else CATEGORY_ORDER[0]
            items, total = merge_category(category, max(1, page))
            payload = {"code": 1, "msg": "数据列表", "page": page, "pagecount": 1999,
                       "limit": "20", "total": total, "list": items}
        else:
            payload = {"code": 0, "msg": "不支持的请求", "list": []}

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="把多个 CMS 站点合并成一个接口")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--config", default=str(ROOT / "output" / "aggregate.json"))
    parser.add_argument("--limit-sites", type=int, default=0, help="最多聚合多少个站点（0=全部）")
    args = parser.parse_args()

    global _sites
    _sites = load_sites(Path(args.config), args.limit_sites)
    if not _sites:
        print("没有可聚合的 CMS 站点", file=sys.stderr)
        return 1

    started = time.time()
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(site_classes, _sites))
    ready = sum(1 for s in _sites if _class_cache.get(s["key"], (0, []))[1])
    print(f"聚合 {len(_sites)} 个站点（{ready} 个拉到分类），预热用时 {time.time() - started:.1f}s")
    print("分类：" + " / ".join(CATEGORY_ORDER))
    print(f"接口地址: http://<本机IP>:{args.port}/api.php/provide/vod/")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
