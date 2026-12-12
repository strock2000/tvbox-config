#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TVBox / 影视仓 配置聚合自动更新脚本（纯标准库，无第三方依赖）

工作方式：
  1. 读取 config/sources.json 里登记的各个上游配置地址（支持主/备用地址回退）
  2. 下载 → 校验 JSON → 区分「单仓配置」与「多仓订阅」
  3. 把单仓配置的 sites / lives / parses / flags / ads 合并去重，产出聚合配置
  4. 产出多仓订阅、每个源的独立文件、状态文件、shields.io 徽章数据
  5. 刷新 README 中的状态表格（仅改写两个标记之间的内容）
  6. 内容无变化时不写文件，交给工作流判断是否需要 commit

用法：
  python scripts/update.py --repo owner/repo --branch main
  python scripts/update.py --check            # 只检查，不落盘
  python scripts/update.py --raw-base http://127.0.0.1:8000   # 本地调试
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import Request, url2pathname, urlopen

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "sources.json"
OUT_DIR = ROOT / "output"
README_PATH = ROOT / "README.md"

STATUS_START = "<!-- STATUS_START -->"
STATUS_END = "<!-- STATUS_END -->"

USER_AGENT = "Mozilla/5.0 (compatible; TVBox-Config-Aggregator/1.0)"
TIMEOUT = 20
RETRIES = 2
MAX_BYTES = 16 * 1024 * 1024
CST = timezone(timedelta(hours=8))


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def log(msg: str) -> None:
    print(msg, flush=True)


def now_str() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def to_ascii_url(url: str) -> str:
    """把中文域名转成 punycode，避免部分环境 DNS 解析失败。"""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if any(ord(c) > 127 for c in host):
            ascii_host = host.encode("idna").decode("ascii")
            netloc = parts.netloc.replace(host, ascii_host, 1)
            parts = parts._replace(netloc=netloc)
        return urlunsplit(parts)
    except (UnicodeError, ValueError):
        return url


def strip_json_comments(text: str) -> str:
    """移除 JSON 里的 // 行注释与 /* */ 块注释，字符串内的内容保留。"""
    out = []
    i, n = 0, len(text)
    in_str = False
    quote = ""
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                in_str = False
            i += 1
            continue
        if ch in "\"'":
            in_str = True
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def canonical(obj) -> str:
    """用于去重的稳定序列化。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# --------------------------------------------------------------------------- #
# 下载与解析
# --------------------------------------------------------------------------- #
def fetch(url: str) -> tuple[str | None, str | None, int]:
    """返回 (文本, 错误信息, 尝试次数)。4xx 不重试，5xx/网络错误退避重试。

    支持 http(s):// 与 file://（本地调试用）。
    """
    if url.startswith("file://"):
        try:
            local = Path(url2pathname(unquote(urlsplit(url).path)))
            data = local.read_bytes()
        except OSError as exc:
            return None, f"{type(exc).__name__}: {exc}", 1
        if len(data) > MAX_BYTES:
            return None, f"文件过大(>{MAX_BYTES}字节)", 1
        return data.decode("utf-8-sig", errors="replace"), None, 1

    url = to_ascii_url(url)
    last_err = None
    attempts = 0
    for attempt in range(RETRIES + 1):
        attempts = attempt + 1
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            with urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    return None, f"响应过大(>{MAX_BYTES}字节)", attempts
                charset = resp.headers.get_content_charset() or "utf-8"
                text = raw.decode(charset, errors="replace").lstrip("\ufeff")
                return text, None, attempts
        except HTTPError as exc:
            last_err = f"HTTP {exc.code}"
            if exc.code in (408, 425, 429) or 500 <= exc.code < 600:
                time.sleep(1.5 * attempts)
                continue
            return None, last_err, attempts
        except (URLError, TimeoutError, OSError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            time.sleep(1.5 * attempts)
    return None, last_err, attempts


def parse_config(text: str):
    """先按原样解析，失败再去注释解析。返回 (对象, 错误信息)。"""
    candidates = [text, strip_json_comments(text)]
    last_err = "无法解析为 JSON"
    for idx, candidate in enumerate(candidates):
        candidate = candidate.strip()
        if not candidate:
            last_err = "内容为空"
            continue
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_err = f"JSON 解析失败({exc.msg} @ line {exc.lineno})"
            continue
        if isinstance(obj, dict):
            return obj, None
        last_err = "顶层不是 JSON 对象"
    return None, last_err


def classify(cfg: dict) -> str:
    """single = 单仓配置；multi = 多仓订阅；unknown = 不认识。"""
    sites = cfg.get("sites")
    urls = cfg.get("urls")
    if isinstance(sites, list) and sites:
        return "single"
    if isinstance(urls, list) and urls and all(isinstance(u, str) for u in urls):
        return "multi"
    return "unknown"


# --------------------------------------------------------------------------- #
# 合并
# --------------------------------------------------------------------------- #
class Merger:
    def __init__(self) -> None:
        self.sites: list[dict] = []
        self.lives: list[dict] = []
        self.parses: list[dict] = []
        self.flags: list[str] = []
        self.ads: list[str] = []
        self.spider: str | None = None
        self.warnings: list[str] = []
        self._site_keys: set[str] = set()
        self._lives_seen: set[str] = set()
        self._parses_seen: set[str] = set()
        self._flags_seen: set[str] = set()
        self._ads_seen: set[str] = set()
        self._spider_sources: dict[str, str] = {}

    def add(self, src_id: str, cfg: dict) -> int:
        added = 0

        spider = cfg.get("spider")
        if isinstance(spider, str) and spider.strip():
            if self.spider is None:
                self.spider = spider.strip()
            elif self.spider != spider.strip():
                self.warnings.append(
                    f"spider 冲突：{src_id} 使用 {spider!r}，已保留 {self.spider!r}"
                )
            self._spider_sources[src_id] = spider.strip()

        for site in cfg.get("sites") or []:
            if not isinstance(site, dict):
                continue
            key = str(site.get("key") or "").strip()
            if not key:
                self.warnings.append(f"{src_id}: 跳过缺少 key 的站点 {site.get('name', '')!r}")
                continue
            low = key.lower()
            if low in self._site_keys:
                new_key = f"{src_id}_{key}"
                suffix = 2
                while new_key.lower() in self._site_keys:
                    new_key = f"{src_id}_{key}_{suffix}"
                    suffix += 1
                site = dict(site)
                site["key"] = new_key
                low = new_key.lower()
                self.warnings.append(f"{src_id}: key {key!r} 重复，已重命名为 {new_key!r}")
            site = dict(site)
            if not str(site.get("name") or "").strip():
                site["name"] = site["key"]
            self._site_keys.add(low)
            self.sites.append(site)
            added += 1

        for item in cfg.get("lives") or []:
            self._append_unique(item, self.lives, self._lives_seen)
        for item in cfg.get("parses") or []:
            self._append_unique(item, self.parses, self._parses_seen)
        for item in cfg.get("flags") or []:
            if isinstance(item, str) and item not in self._flags_seen:
                self._flags_seen.add(item)
                self.flags.append(item)
        for item in cfg.get("ads") or []:
            if isinstance(item, str) and item not in self._ads_seen:
                self._ads_seen.add(item)
                self.ads.append(item)
        return added

    @staticmethod
    def _append_unique(item, target: list, seen: set) -> None:
        if not isinstance(item, (dict, str)):
            return
        key = canonical(item)
        if key in seen:
            return
        seen.add(key)
        target.append(item)

    def build(self) -> dict:
        result: dict = {}
        if self.spider:
            result["spider"] = self.spider
        result["sites"] = sorted(self.sites, key=lambda s: str(s.get("key", "")).lower())
        if self.lives:
            result["lives"] = self.lives
        if self.parses:
            result["parses"] = self.parses
        if self.flags:
            result["flags"] = self.flags
        if self.ads:
            result["ads"] = self.ads
        return result


# --------------------------------------------------------------------------- #
# 输出
# --------------------------------------------------------------------------- #
def write_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)
    return True


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def existing_status() -> dict | None:
    path = OUT_DIR / "status.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def strip_timestamp(status: dict) -> dict:
    data = dict(status)
    data.pop("updated_at", None)
    return data


def load_sources() -> list[dict]:
    if not CONFIG_PATH.exists():
        raise SystemExit(f"找不到配置文件：{CONFIG_PATH}")
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"配置文件不是合法 JSON：{exc}") from exc
    raw = data.get("sources") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise SystemExit("config/sources.json 顶层应为数组，或 { \"sources\": [...] }")

    sources = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id") or f"source{idx + 1}").strip()
        sid = re.sub(r"[^A-Za-z0-9_.-]", "_", sid) or f"source{idx + 1}"
        urls = item.get("urls")
        if isinstance(urls, str):
            urls = [urls]
        urls = [u.strip() for u in (urls or []) if isinstance(u, str) and u.strip()]
        if not urls:
            log(f"[warn] 源 {sid} 没有有效地址，已跳过")
            continue
        sources.append({"id": sid, "name": str(item.get("name") or sid), "urls": urls})

    if not sources:
        raise SystemExit("没有任何有效源，请检查 config/sources.json")
    return sources


def raw_url(raw_base: str, source_id: str) -> str:
    return f"{raw_base.rstrip('/')}/output/{source_id}.json"


# --------------------------------------------------------------------------- #
# README 状态表
# --------------------------------------------------------------------------- #
STATUS_ICON = {"ok": "✅", "cached": "📦", "failed": "❌"}


def render_status_table(status: dict) -> str:
    rows = [
        f"> 🔄 最近更新：{status['updated_at']}（北京时间） · 成功 **{status['ok']}/{status['total']}** 个源",
        "",
        "| 配置源 | 状态 | 站点数 | 说明 |",
        "| --- | --- | --- | --- |",
    ]
    for item in status["sources"]:
        icon = STATUS_ICON.get(item["status"], "❓")
        detail = item.get("error") or ""
        if item["status"] == "cached":
            detail = "本次未抓到，沿用上次结果"
        detail = detail.replace("|", "\\|").replace("\n", " ")
        if len(detail) > 90:
            detail = detail[:88] + "…"
        sites = item.get("sites", 0)
        sites_cell = "—" if item.get("kind") == "multi" else str(sites)
        rows.append(
            f"| {item['name']} | {icon} {item['status']} | {sites_cell} | {detail} |"
        )
    rows.append("")
    if status.get("warnings"):
        rows.append("<details><summary>警告 ({})</summary>".format(len(status["warnings"])))
        rows.append("")
        rows.extend(f"- {w}" for w in status["warnings"][:50])
        rows.append("")
        rows.append("</details>")
        rows.append("")
    return "\n".join(rows)


def update_readme(table: str) -> bool:
    if not README_PATH.exists():
        return False
    text = README_PATH.read_text(encoding="utf-8")
    if STATUS_START not in text or STATUS_END not in text:
        return False
    pattern = re.compile(
        re.escape(STATUS_START) + r".*?" + re.escape(STATUS_END), re.S
    )
    replacement = f"{STATUS_START}\n{table}{STATUS_END}"
    new_text = pattern.sub(replacement, text)
    return write_if_changed(README_PATH, new_text)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def process_one(source: dict) -> dict:
    result = {
        "id": source["id"],
        "name": source["name"],
        "status": "failed",
        "sites": 0,
        "bytes": 0,
        "error": "",
        "url_used": "",
        "attempts": 0,
        "kind": "",
        "config": None,
    }
    for url in source["urls"]:
        text, err, attempts = fetch(url)
        result["attempts"] += attempts
        result["url_used"] = url
        if text is None:
            result["error"] = err
            continue
        cfg, perr = parse_config(text)
        if cfg is None:
            result["error"] = perr
            continue
        kind = classify(cfg)
        if kind == "unknown":
            result["error"] = "既不是单仓(sites)也不是多仓(urls)配置"
            continue
        result.update(
            status="ok",
            kind=kind,
            config=cfg,
            bytes=len(text.encode("utf-8")),
            sites=len(cfg.get("sites") or []),
            error="",
        )
        return result
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="TVBox / 影视仓 配置聚合更新")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--branch", default=os.environ.get("GITHUB_REF_NAME", "main"))
    parser.add_argument("--raw-base", default="", help="覆盖 raw 地址前缀，便于本地调试")
    parser.add_argument("--check", action="store_true", help="只检查，不写文件")
    parser.add_argument("--jobs", type=int, default=4, help="并发下载数")
    args = parser.parse_args()

    if args.raw_base:
        raw_base = args.raw_base.rstrip("/")
    elif args.repo:
        raw_base = f"https://raw.githubusercontent.com/{args.repo}/{args.branch}"
    else:
        raw_base = ""
        log("[warn] 未提供 --repo，多仓订阅里的地址将保留为相对路径")

    sources = load_sources()
    log(f"共 {len(sources)} 个源，开始下载…")

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(process_one, sources))

    merger = Merger()
    status_sources = []
    multi_urls: list[str] = []
    outputs: dict[Path, str] = {}
    ok_count = 0

    for res in results:
        sid = res["id"]
        # 抓取失败时回退到上一次的产物（缓存），避免一个源挂掉就整体缺块
        if res["status"] != "ok":
            prev = OUT_DIR / f"{sid}.json"
            if prev.exists():
                try:
                    cfg = json.loads(prev.read_text(encoding="utf-8"))
                    res.update(config=cfg, kind=classify(cfg), status="cached")
                except (OSError, json.JSONDecodeError):
                    pass

        if res["config"] is None:
            log(f"[fail] {sid}: {res['error']}")
        else:
            ok_count += 1
            if res["status"] == "ok":
                outputs[OUT_DIR / f"{sid}.json"] = dump_json(res["config"])
            # 多仓订阅指向每个源的独立文件：单仓源和多仓源都能被收录
            if raw_base:
                multi_urls.append(raw_url(raw_base, sid))
            if res["kind"] == "single":
                res["sites"] = merger.add(sid, res["config"])

        status_sources.append(
            {
                "id": sid,
                "name": res["name"],
                "status": res["status"],
                "kind": res.get("kind", ""),
                "sites": res.get("sites", 0),
                "bytes": res.get("bytes", 0),
                "url_used": res.get("url_used", ""),
                "attempts": res.get("attempts", 0),
                "error": res.get("error", ""),
            }
        )

    if ok_count == 0:
        status = {
            "updated_at": now_str(),
            "ok": 0,
            "total": len(sources),
            "sites": 0,
            "sources": status_sources,
            "warnings": merger.warnings,
        }
        if not args.check:
            # 仍然把「全挂」的状态写出去，方便在 README 里看到红表；
            # 是否让 CI 变红由 scripts/check_status.py 决定。
            write_if_changed(OUT_DIR / "status.json", dump_json(status))
            update_readme(render_status_table(status))
        log("[error] 所有源都失败，保留现有聚合产物不覆盖")
        return 0

    merged = merger.build()
    if merged.get("sites"):
        outputs[OUT_DIR / "单仓聚合.json"] = dump_json(merged)
    if multi_urls:
        outputs[OUT_DIR / "多仓订阅.json"] = dump_json({"urls": sorted(set(multi_urls))})

    status = {
        "updated_at": now_str(),
        "ok": ok_count,
        "total": len(sources),
        "sites": len(merged.get("sites", [])),
        "sources": status_sources,
        "warnings": merger.warnings,
    }
    ratio = ok_count / len(sources) if sources else 0
    color = "green" if ratio == 1 else ("yellow" if ratio >= 0.5 else "red")
    shield = {
        "schemaVersion": 1,
        "label": "sources",
        "message": f"{ok_count}/{len(sources)}",
        "color": color,
    }

    table = render_status_table(status)

    if args.check:
        log("[check] 仅检查模式，未写入任何文件")
        log(table)
        log(
            f"完成：{ok_count}/{len(sources)} 个源可用，"
            f"合并站点 {len(merged.get('sites', []))} 个，"
            f"多仓订阅 {len(set(multi_urls))} 个"
        )
        return 0

    changed: list[Path] = []
    for path, text in outputs.items():
        if write_if_changed(path, text):
            changed.append(path)
    if write_if_changed(OUT_DIR / "shield.json", dump_json(shield)):
        changed.append(OUT_DIR / "shield.json")

    # 只有产物或源状态真的变化时才刷新 status.json / README，
    # 避免上游没更新时每天产生「只有时间戳变了」的空提交。
    prev_status = existing_status()
    state_changed = prev_status is None or strip_timestamp(prev_status) != strip_timestamp(status)
    if changed or state_changed:
        if write_if_changed(OUT_DIR / "status.json", dump_json(status)):
            changed.append(OUT_DIR / "status.json")
        if update_readme(table):
            changed.append(README_PATH)

    log(
        "写入 {} 个变更文件：{}".format(
            len(changed),
            ", ".join(str(p.relative_to(ROOT)) for p in changed) or "无（内容未变化，跳过提交）",
        )
    )
    log(
        f"完成：{ok_count}/{len(sources)} 个源可用，"
        f"合并站点 {len(merged.get('sites', []))} 个，"
        f"多仓订阅 {len(set(multi_urls))} 个"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
