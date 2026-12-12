# TVBox / 影视仓 配置聚合仓库

![配置状态](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fstrock2000%2Ftvbox-config%2Fmain%2Foutput%2Fshield.json)
![更新频率](https://img.shields.io/badge/%E6%9B%B4%E6%96%B0-%E6%AF%8F%E5%A4%A9%202%20%E6%AC%A1-blue)

把多个上游「配置地址」自动抓取、校验、合并去重，并每天定时把结果提交回本仓库。
电视台 / 影视仓 / TVBox / OK影视 等客户端只需要填**一个固定地址**，源由仓库自动维护。

> 本仓库只做**聚合与镜像**，不托管、不转码任何视频内容；配置来自你自己登记的上游地址，版权归各上游作者所有。

---

## 特性

- **纯标准库**：只依赖 Python 3.9+，无需 `pip install`
- **主/备地址回退**：每个源可配置多个地址，按顺序尝试
- **智能重试**：超时/5xx/429 退避重试，4xx 直接跳过
- **中文域名自动转 punycode**：`饭太硬.com` 这类地址不会因 DNS 解析失败
- **容错解析**：自动剥离 JSON 里的 `//`、`/* */` 注释和 BOM
- **失败缓存**：某个源这次抓不到时，沿用上次的产物，不会让聚合结果缺块
- **合并去重**：`sites` 按 `key` 去重（冲突自动改名）、`lives`/`parses`/`flags`/`ads` 去重
- **状态可视化**：README 状态表 + shields.io 徽章，一眼看出哪个源挂了
- **直播源解析**：自动识别 M3U/M3U8 播放列表与常见 TXT 频道表，转成影视仓的 `lives`
- **无变更不提交**：内容没变化时不产生 commit，不污染历史
- **全挂可见**：所有源都失败时仍会写下红表，同时让 CI 变红提醒你

---

## 目录结构

```
.
├── .github/workflows/update.yml   # 定时更新工作流
├── config/sources.json            # 上游源列表（你只需要改这个）
├── assets/live/                   # 本仓库自带的直播列表（m3u），随仓库一起更新
├── scripts/update.py              # 更新脚本（抓取 → 校验 → 合并 → 落盘）
├── output/                        # 自动生成的产物（文件名保持纯英文）
│   ├── aggregate.json             # 所有源 sites/lives 合并成一个
│   ├── subscription.json          # 多仓订阅，App 内可切换各源
│   ├── windows.json               # Windows 客户端专用（剔除 JAR/Python 爬虫）
│   ├── live-alive.json            # 存活检测后的配置（probe_live.py 生成）
│   ├── live-alive-report.json     # 存活检测报告
│   ├── status.json                # 机器可读状态
│   ├── shield.json                # shields.io 徽章数据
│   └── <源id>.json                # 每个源的独立配置
└── README.md                      # 本文件（状态表会被脚本自动刷新）
```

---

## 快速开始

1. **建仓库**：GitHub 新建一个仓库（建议 Public，raw 地址匿名可读），把本目录全部上传。
2. **改源列表**：编辑 `config/sources.json`，把示例地址换成你自己的上游地址：

   ```json
   [
     {
       "id": "my-source",
       "name": "我的源",
       "urls": [
         "https://主地址/config.json",
         "https://备用地址/config.json"
       ]
     }
   ]
   ```

   - `id`：输出文件名，只用英文/数字/`-`/`_`。
   - `urls`：按优先级排列，第一个成功即采用。

3. **开启 Actions**：仓库 `Settings → Actions → General` 允许运行，然后到 `Actions` 页手动点一次 `Run workflow`。
4. **等待产物**：跑完后 `output/` 下出现文件，README 状态表刷新。
5. **填订阅地址**：把下面的 raw 地址填进客户端「设置 → 配置地址」。

---

## 订阅地址

把 `strock2000/tvbox-config` 换成你的仓库：

| 类型 | 地址 | 说明 |
| --- | --- | --- |
| **多仓订阅（推荐）** | `https://raw.githubusercontent.com/strock2000/tvbox-config/main/output/subscription.json` | App 内可在各源之间切换 |
| **单仓聚合** | `https://raw.githubusercontent.com/strock2000/tvbox-config/main/output/aggregate.json` | 所有源合并成一个，开箱即用 |
| 单源 | `https://raw.githubusercontent.com/strock2000/tvbox-config/main/output/<源id>.json` | 单独使用某个源 |

> 国内直连 `raw.githubusercontent.com` 慢的话，可以套一层你信任的加速前缀，例如
> `https://ghproxy.net/https://raw.githubusercontent.com/...`。
> 加速服务能看到你的请求内容，**不要用来源不明的代理**。

TVBox / 影视仓 一般每次启动都会重新拉取配置地址，所以仓库更新后**重启 App 即生效**；
如果你的客户端有「配置自动更新」开关，打开它。

---

## 自动更新机制

- 定时：每天 `02:00`、`14:00` UTC（北京时间 `10:00`、`22:00`）
- 手动：`Actions → Auto Update TVBox Configs → Run workflow`
- 改动 `config/` 或 `scripts/` 也会触发一次
- 提交只涉及 `output/` 与 `README.md`，不会自触发死循环
- 使用内置 `GITHUB_TOKEN`，**无需配置任何密钥**
- 内容没变化时不会产生空提交；`scripts/check_status.py` 会在所有源都失败时让这次运行变红

<!-- STATUS_START -->
> 🔄 最近更新：2026-12-12 20:46:33（北京时间） · 成功 **8/8** 个源

| 配置源 | 状态 | 数量 | 说明 |
| --- | --- | --- | --- |
| 广东IPTV | ✅ ok | 58 频道 |  |
| 国内电视台 | ✅ ok | 1380 频道 |  |
| 国外电视台 | ✅ ok | 703 频道 |  |
| 港澳台 | ✅ ok | 149 频道 |  |
| 移动IPv6源 | ✅ ok | 47 频道 |  |
| 影视多仓(ysc) | ✅ ok | — |  |
| 4K小盒子 | ✅ ok | 53 |  |
| 凤凰卫视 | ✅ ok | 6 频道 |  |

<details><summary>警告 (1)</summary>

- xhztv-4k: 跳过没有地址的频道 None

</details>
<!-- STATUS_END -->

---

## 看电视直播（IPTV）

同一个 `config/sources.json` 里加一条直播源即可，脚本自动识别格式：

```json
[
  { "id": "iptv", "name": "我的直播源", "urls": ["https://你的地址/live.m3u"] }
]
```

支持的输入：

| 格式 | 识别方式 | 举例 |
| --- | --- | --- |
| M3U / M3U8 播放列表 | 读 `#EXTINF` 行 | `tvg-name="CCTV-1" group-title="央视"` |
| TXT 频道表 | 每行 `名称,地址` 或 `名称\|地址` | `CCTV-1 综合,http://xxx/cctv1.m3u8` |
| TXT 带分组 | `分组,#genre#` 分段 | `央视,#genre#` 之后的行归到该组 |
| TVBox JSON | 配置里带 `lives` 数组 | 直接合并 |

源地址除了 `http(s)://`，还支持**仓库内相对路径**（推荐，避免自引用 raw 地址）：

```json
[
  {
    "id": "cn-tv",
    "name": "国内电视台",
    "group": "国内",
    "allow_ipv6": false,
    "urls": ["assets/live/cn-tv.m3u"]
  }
]
```

| 字段 | 作用 |
| --- | --- |
| `group` | 列表里没写分组时，统一补这个分组名 |
| `allow_ipv6` | `false` 会过滤掉 IPv6 字面量地址（如 `http://[2409:...]`）；网络不支持 IPv6 时建议关掉 |

合并规则：

- 频道**按 URL 去重**（同一路流被不同源起不同台名时只保留一条）
- 单个源最多读 3000 个频道，防止文件过大
- 结果写进 `output/aggregate.json` 的 `lives` 字段，影视仓里的「直播」页就能看到
- `output/<源id>.json` 也会生成一份只含 `lives` 的单源文件

### 筛掉失效频道（推荐）

直播清单里通常掺了大量死链，直接塞进客户端会满屏黑屏。跑一次存活检测，只保留能拉的频道：

```bash
python scripts/probe_live.py            # 默认读 aggregate.json，写 live-alive.json
python scripts/probe_live.py --workers 32 --timeout 6
```

产出：

| 文件 | 用途 |
| --- | --- |
| `output/live-alive.json` | 只含可用频道的完整配置，填给客户端 |
| `output/live-alive-report.json` | 各分组总数/可用数、前 50 条失败样本 |

> 建议在**本机**跑而不是 Actions 里跑：探测出口和电视一致，结果更准（很多源限制来源 IP）。
> 探测只发 `Range: bytes=0-2047` 的小请求，不会拉完整流，对源站压力很小。

**关于内容**：本仓库不提供频道地址。直播源请使用你有权使用的来源——运营商 IPTV 机顶盒导出的 m3u、电视台官网/官方的公开直播地址、自己搭建的转码服务等。第三方公开源清单的版权状态各不相同，请自行判断并遵守当地法规。

---

## 自定义

### 加源 / 删源

只改 `config/sources.json`，推送后自动触发更新。

### 改更新频率

编辑 `.github/workflows/update.yml` 里的 cron。注意 GitHub 的定时任务使用 **UTC**，
且高峰期可能延迟几分钟到十几分钟。

```yaml
on:
  schedule:
    - cron: "0 */6 * * *"   # 每 6 小时一次
```

### 本地跑

```bash
python scripts/update.py --repo strock2000/tvbox-config --branch main
python scripts/update.py --check          # 只看结果不写文件
python scripts/update.py --raw-base http://127.0.0.1:8000   # 本地调试
python scripts/check_status.py            # 检查最近一次结果（全挂则退出码 1）
```

> 本地调试时源地址可以直接写 `file:///C:/path/to/config.json`，无需起 HTTP 服务。

### 只想保留聚合、不要单源文件

删掉 `output/<源id>.json` 的写入逻辑即可，或让上游直接提供多仓订阅。

---

## 常见问题

**某个源一直失败？**
很多源做了地区/频率限制，GitHub Actions 的出口 IP 与国内不同，可能国内能开、Actions 打不开。
脚本会按 `urls` 顺序回退，失败源会标 ❌，但不会影响其它源。

**为什么站点数比上游少？**
`key` 重复的站点会被改名而不是丢弃；若数量明显偏少，检查上游是否改成了多仓格式。

**提交历史太吵？**
把 cron 改成每天一次；或在工作流里加一步，仅在站点数变化超过阈值时才提交（可自行扩展）。

**GitHub Actions 免费额度够用吗？**
每次运行约十几秒到一分钟，一天两次，公共仓库完全在免费额度内。

---

## 免责声明

- 本项目仅用于**学习、测试与个人配置管理**。
- 聚合内容全部来自你自行登记的上游地址，本项目不提供、不存储、不分发任何影视内容。
- 请遵守所在地法律法规与版权规定，**不要用于商业用途**；因使用上游配置产生的任何责任由使用者自行承担。
