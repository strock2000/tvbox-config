# -*- coding: utf-8 -*-
"""生成「汇总首页」配置：把 meta_api 的聚合接口包成一个普通站点。

用法：
    python scripts/make_meta_config.py                    # 自动探测本机局域网 IP
    python scripts/make_meta_config.py --host 192.168.3.71 --port 8090

输出：output/meta.json（站点 + 全部直播频道）
"""

import argparse
import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"


def detect_lan_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("223.5.5.5", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--aggregate", default=str(OUT / "aggregate.json"))
    parser.add_argument("--output", default=str(OUT / "meta.json"))
    args = parser.parse_args()

    host = args.host or detect_lan_ip()
    aggregate = json.loads(Path(args.aggregate).read_text(encoding="utf-8"))

    config = {
        "sites": [
            {
                "key": "meta-home",
                "name": "🎬┃汇总首页",
                "type": 1,
                "api": f"http://{host}:{args.port}/api.php/provide/vod/",
                "searchable": 1,
                "quickSearch": 1,
                "filterable": 0,
            }
        ],
        "lives": aggregate.get("lives") or [],
    }
    if aggregate.get("parses"):
        config["parses"] = aggregate["parses"]

    target = Path(args.output)
    target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已生成 {target}")
    print(f"  站点地址: {config['sites'][0]['api']}")
    print(f"  直播频道: {len(config['lives'])}")
    print(f"  文件大小: {target.stat().st_size/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
