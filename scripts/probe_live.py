#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""直播频道存活检测：逐个探测 URL，输出只含可用频道的配置。

用法（建议在本地跑，出口网络和电视一致，结果更准）：
    python scripts/probe_live.py
    python scripts/probe_live.py --input output/aggregate.json --output output/live-alive.json
    python scripts/probe_live.py --timeout 8 --workers 16 --max 200

判定：HTTP 2xx/3xx 且能读到至少 1 字节数据算可用。
只做一次 Range 请求（前 2KB），不会拉完整流。
"""

import argparse
import json
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from update import to_ascii_url, to_m3u

ROOT = Path(__file__).resolve().parent.parent
UA = "VLC/3.0.20 LibVLC/3.0.20"


def probe(item: dict, timeout: int) -> dict:
    url = to_ascii_url(str(item.get("url") or "").strip())
    if not url.startswith(("http://", "https://", "rtmp://", "rtsp://", "udp://", "rtp://")):
        item = dict(item)
        item["_probe"] = {"status": 0, "ok": False, "error": "地址为空或协议不支持"}
        return item
    try:
        req = Request(url, headers={"User-Agent": UA, "Range": "bytes=0-2047"})
        with urlopen(req, timeout=timeout) as resp:
            data = resp.read(2048)
            item = dict(item)
            item["_probe"] = {"status": resp.status, "bytes": len(data), "ok": bool(data)}
            return item
    except HTTPError as exc:
        item = dict(item)
        item["_probe"] = {"status": exc.code, "ok": False, "error": f"HTTP {exc.code}"}
        return item
    except (URLError, socket.timeout, TimeoutError, OSError) as exc:
        item = dict(item)
        item["_probe"] = {"status": 0, "ok": False, "error": type(exc).__name__}
        return item


def main() -> int:
    parser = argparse.ArgumentParser(description="直播频道存活检测")
    parser.add_argument("--input", default=str(ROOT / "output" / "aggregate.json"))
    parser.add_argument("--output", default=str(ROOT / "output" / "live-alive.json"))
    parser.add_argument("--report", default=str(ROOT / "output" / "live-alive-report.json"))
    parser.add_argument("--timeout", type=int, default=6)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--max", type=int, default=0, help="最多检测多少条（0 = 全部）")
    parser.add_argument("--guard", action="store_true",
                        help="安全阀：存活数远低于上一版时放弃写盘，保留旧文件")
    parser.add_argument("--guard-ratio", type=float, default=0.6,
                        help="配合 --guard，低于上次存活数的这个比例就不覆盖（默认 0.6）")
    args = parser.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"找不到输入文件：{src}", file=sys.stderr)
        return 1

    config = json.loads(src.read_text(encoding="utf-8"))
    lives = config.get("lives") or []
    if args.max:
        lives = lives[: args.max]
    if not lives:
        print("配置里没有 lives 频道")
        return 1

    print(f"开始检测 {len(lives)} 个频道（并发 {args.workers}，超时 {args.timeout}s）…", flush=True)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(lambda item: probe(item, args.timeout), lives))

    alive = [item for item in results if item["_probe"].get("ok")]
    dead = [item for item in results if not item["_probe"].get("ok")]

    by_group: dict[str, dict] = {}
    for item in results:
        group = item.get("group") or "无分组"
        stat = by_group.setdefault(group, {"total": 0, "alive": 0})
        stat["total"] += 1
        if item["_probe"].get("ok"):
            stat["alive"] += 1

    clean_alive = []
    for item in alive:
        item.pop("_probe", None)
        clean_alive.append(item)

    # 安全阀：CI 的出口 IP 与国内不同，可能被源站判定为境外而大面积失败。
    # 若存活数明显低于上一版，说明多半是环境问题，保留旧文件更安全。
    if args.guard and Path(args.output).exists():
        try:
            previous = json.loads(Path(args.output).read_text(encoding="utf-8"))
            prev_count = len(previous.get("lives") or [])
        except (OSError, json.JSONDecodeError):
            prev_count = 0
        if prev_count and len(alive) < prev_count * args.guard_ratio:
            print(
                f"[guard] 本次存活 {len(alive)}，低于上次 {prev_count} 的 "
                f"{args.guard_ratio:.0%}，判定为探测环境异常，保留旧文件不覆盖"
            )
            return 3

    out_config = dict(config)
    out_config["lives"] = clean_alive
    Path(args.output).write_text(
        json.dumps(out_config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    report = {
        "input": str(src.relative_to(ROOT)),
        "total": len(results),
        "alive": len(alive),
        "dead": len(dead),
        "groups": by_group,
        "dead_sample": [
            {"name": d.get("name"), "group": d.get("group"), "error": d["_probe"].get("error")}
            for d in dead[:50]
        ],
    }
    # 同时导出一份只含存活频道的 M3U，方便 iPad/Kodi/VLC 直接用
    m3u_path = Path(args.output).with_suffix(".m3u")
    m3u_path.write_text(to_m3u(clean_alive), encoding="utf-8")
    print(f"M3U 已导出：{m3u_path.name}")

    Path(args.report).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"可用 {len(alive)} / {len(results)}，结果写入 {args.output}")
    for group, stat in sorted(by_group.items(), key=lambda kv: -kv[1]["total"]):
        print(f"  {group:<8} {stat['alive']:>5} / {stat['total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
