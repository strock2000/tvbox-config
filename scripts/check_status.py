#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取 output/status.json，在所有源都失败时让 CI 变红。

由 .github/workflows/update.yml 在提交之后调用。
"""

import json
import sys
from pathlib import Path

STATUS = Path(__file__).resolve().parent.parent / "output" / "status.json"


def main() -> int:
    if not STATUS.exists():
        print("[warn] 找不到 output/status.json，跳过检查")
        return 0
    try:
        data = json.loads(STATUS.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[error] status.json 解析失败：{exc}")
        return 1

    ok = int(data.get("ok", 0))
    total = int(data.get("total", 0))
    print(
        f"{ok}/{total} 个源可用，{data.get('sites', 0)} 个站点，"
        f"{data.get('channels', 0)} 个频道"
    )
    for item in data.get("sources", []):
        if item.get("status") == "failed":
            print(f"  ❌ {item.get('id')}: {item.get('error', '')[:120]}")
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
