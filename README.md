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
- **站点动态排序**：每次运行实测各站点响应速度、总片数、分类数，按综合分排到前面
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
│   ├── desktop.json               # TVBox Desktop v5 专用（类型映射为 0/4）
│   ├── live.m3u                   # 通用播放器用（iPad / Kodi / VLC）
│   ├── live-alive.m3u             # 只含存活频道的 m3u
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
- 每次还会做一次**全量直播存活探测**（约 5–10 分钟），结果写入 `live-alive.json`
  - GitHub 出口 IP 与国内不同，可能把某些国内源误判为失败
  - 因此加了安全阀：存活数跌破上一版 60% 时判定为探测环境异常，**保留旧文件不覆盖**
  - 探测步骤失败不影响聚合结果发布（`continue-on-error`）

<!-- STATUS_START -->
> 🔄 最近更新：2026-12-15 11:31:49（北京时间） · 成功 **13/13** 个源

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
| 肥猫单仓 | ✅ ok | 40 |  |
| 聚合552站点 | ✅ ok | 537 |  |
| 小马 | ✅ ok | 46 |  |
| 老刘备 | ✅ ok | 219 |  |
| Guovin直播日更 | ✅ ok | 1618 频道 |  |

<details><summary>警告 (358)</summary>

- xhztv-4k: 跳过没有地址的频道 None
- spider 冲突：facat 使用 'https://img2.gelonghui.com/library/3f9b9-de4a5d2c-7fea-4d70-8a85-79be6c379621.png;md5;3f9b9cac793a3e9b818131c8a7208800'，已保留 'https://fs-im-kefu.7moor-fs1.com/29397395/4d2c3f00-7d4c-11e5-af15-41bf63ae4ea0/1707044072121/fan.txt;md5;c3e8c08b4cd6f7fd0f868ea48dd42cb2'
- facat: key '豆瓣' 重复，已重命名为 'facat_豆瓣'
- facat: key '荐片' 重复，已重命名为 'facat_荐片'
- facat: key 'push_agent' 重复，已重命名为 'facat_push_agent'
- spider 冲突：ysc-aggregate 使用 'https://img2.gelonghui.com/library/3f9b9-de4a5d2c-7fea-4d70-8a85-79be6c379621.png;md5;3f9b9cac793a3e9b818131c8a7208800'，已保留 'https://fs-im-kefu.7moor-fs1.com/29397395/4d2c3f00-7d4c-11e5-af15-41bf63ae4ea0/1707044072121/fan.txt;md5;c3e8c08b4cd6f7fd0f868ea48dd42cb2'
- ysc-aggregate: key '豆瓣' 重复，已重命名为 'ysc-aggregate_豆瓣'
- ysc-aggregate: key '豆瓣预告' 重复，已重命名为 'ysc-aggregate_豆瓣预告'
- ysc-aggregate: key 'config' 重复，已重命名为 'ysc-aggregate_config'
- ysc-aggregate: key 'PanMarket' 重复，已重命名为 'ysc-aggregate_PanMarket'
- ysc-aggregate: key 'alllive' 重复，已重命名为 'ysc-aggregate_alllive'
- ysc-aggregate: key 'csp_FeiMaoUC' 重复，已重命名为 'ysc-aggregate_csp_FeiMaoUC'
- ysc-aggregate: key 'csp_Duopan' 重复，已重命名为 'ysc-aggregate_csp_Duopan'
- ysc-aggregate: key '潮流' 重复，已重命名为 'ysc-aggregate_潮流'
- ysc-aggregate: key '肥猫' 重复，已重命名为 'ysc-aggregate_肥猫'
- ysc-aggregate: key '干饭' 重复，已重命名为 'ysc-aggregate_干饭'
- ysc-aggregate: key '光盘' 重复，已重命名为 'ysc-aggregate_光盘'
- ysc-aggregate: key '行动' 重复，已重命名为 'ysc-aggregate_行动'
- ysc-aggregate: key '再来' 重复，已重命名为 'ysc-aggregate_再来'
- ysc-aggregate: key '一碗' 重复，已重命名为 'ysc-aggregate_一碗'
- ysc-aggregate: key '韩圈' 重复，已重命名为 'ysc-aggregate_韩圈'
- ysc-aggregate: key '一起' 重复，已重命名为 'ysc-aggregate_一起'
- ysc-aggregate: key '咕噜' 重复，已重命名为 'ysc-aggregate_咕噜'
- ysc-aggregate: key '蔬菜' 重复，已重命名为 'ysc-aggregate_蔬菜'
- ysc-aggregate: key 'csp_Jpys' 重复，已重命名为 'ysc-aggregate_csp_Jpys'
- ysc-aggregate: key '荐片' 重复，已重命名为 'ysc-aggregate_荐片'
- ysc-aggregate: key 'csp_SaoHuo' 重复，已重命名为 'ysc-aggregate_csp_SaoHuo'
- ysc-aggregate: key 'csp_Gz360' 重复，已重命名为 'ysc-aggregate_csp_Gz360'
- ysc-aggregate: key 'csp_SP360' 重复，已重命名为 'ysc-aggregate_csp_SP360'
- ysc-aggregate: key 'csp_Bili' 重复，已重命名为 'ysc-aggregate_csp_Bili'
- ysc-aggregate: key 'csp_Dm84' 重复，已重命名为 'ysc-aggregate_csp_Dm84'
- ysc-aggregate: key '方舟' 重复，已重命名为 'ysc-aggregate_方舟'
- ysc-aggregate: key '番薯' 重复，已重命名为 'ysc-aggregate_番薯'
- ysc-aggregate: key 'csp_FirstAid' 重复，已重命名为 'ysc-aggregate_csp_FirstAid'
- ysc-aggregate: key '酷狗' 重复，已重命名为 'ysc-aggregate_酷狗'
- ysc-aggregate: key 'MTV' 重复，已重命名为 'ysc-aggregate_MTV'
- ysc-aggregate: key '看球' 重复，已重命名为 'ysc-aggregate_看球'
- ysc-aggregate: key '瓜子' 重复，已重命名为 'ysc-aggregate_瓜子'
- ysc-aggregate: key '米搜' 重复，已重命名为 'ysc-aggregate_米搜'
- ysc-aggregate: key 'csp_PanSearch' 重复，已重命名为 'ysc-aggregate_csp_PanSearch'
- ysc-aggregate: key '儿童' 重复，已重命名为 'ysc-aggregate_儿童'
- ysc-aggregate: key 'csp_少儿' 重复，已重命名为 'ysc-aggregate_csp_少儿'
- ysc-aggregate: key 'csp_小学' 重复，已重命名为 'ysc-aggregate_csp_小学'
- ysc-aggregate: key 'csp_初中' 重复，已重命名为 'ysc-aggregate_csp_初中'
- ysc-aggregate: key 'csp_高中' 重复，已重命名为 'ysc-aggregate_csp_高中'
- ysc-aggregate: key 'push_agent' 重复，已重命名为 'ysc-aggregate_push_agent'
- ysc-aggregate: key '萌米' 重复，已重命名为 'ysc-aggregate_萌米'
- ysc-aggregate: key '南瓜' 重复，已重命名为 'ysc-aggregate_南瓜'
- ysc-aggregate: key 'PanSou' 重复，已重命名为 'ysc-aggregate_PanSou'
- ysc-aggregate: key 'UpYun' 重复，已重命名为 'ysc-aggregate_UpYun'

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
>
> 工作流里也会跑一次（带 `--guard` 安全阀）：如果 GitHub 出口 IP 被源站判为境外导致存活数暴跌，
> 脚本会放弃写盘、保留上一版 `live-alive.json`，不会把好文件覆盖成坏文件。

**关于内容**：本仓库不提供频道地址。直播源请使用你有权使用的来源——运营商 IPTV 机顶盒导出的 m3u、电视台官网/官方的公开直播地址、自己搭建的转码服务等。第三方公开源清单的版权状态各不相同，请自行判断并遵守当地法规。

---

## 在 iPad / 手机 / Kodi 上看直播

iOS 上没有能装 TVBox 点播配置的 App（App Store 不允许，侧载需要签名），
但**直播可以**：本项目同时导出标准 M3U，任何 IPTV 播放器都能直接用。

| 文件 | 内容 | 用途 |
| --- | --- | --- |
| `output/live.m3u` | 全部频道 | 想自己验源 |
| `output/live-alive.m3u` | 只含存活频道 | 推荐给播放器 |

地址：

```
https://raw.githubusercontent.com/strock2000/tvbox-config/main/output/live-alive.m3u
```

iPad 上 App Store 搜这些（免费，都支持「添加 M3U 链接」）：

- **XPlayer**（iPhone / iPad / Mac，支持分组、EPG、收藏）
- **IPTV Player: xtream & M3U live**（支持 URL 或文件导入）
- **Zenith: IPTV Player & Live TV**（支持多画面，同时看 4 个台）

Kodi 用「PVR IPTV Simple Client」插件填同一个地址。

> 点播（影视站点）在 iOS 上需要 TVBox 客户端，只能走签名侧载（如 tBox、TVBox-Swift），
> 且多数 JAR 爬虫在 iOS 上仍不可用。想看点播，Windows / Android 仍是更现实的选择。

---

## 站点排序（动态）

排序以**最近更新时间**为主：站点最新一部影片的上架时间越近越靠前（同一天再比综合分）。
更新时间取自接口返回的 `vod_time`，顺带还统计：

| 指标 | 来源 | 权重 |
| --- | --- | --- |
| 总片数 | 接口返回的 `total` | 50% |
| 响应速度 | `?ac=list` 的首字节耗时（3 秒记 0 分） | 30% |
| 分类数 | 接口返回的 `class` 长度 | 20% |

站点顺序写进 `output/aggregate.json` 等配置，客户端默认打开第一个站点，
`output/site-ranking.json` 里有每个站点的更新时间、片数、分类数、响应耗时。

> 局限：`type: 3` 的爬虫站点需要运行时才能拿到数据，无法这样实测，
> 统一排在已实测站点之后，按配置里已有的分类数排序。

想手动固定顺序，就不加 `--rank` 运行（退回静态优先：光速/红牛/量子…）。

## 汇总首页（可选，需要电脑常开）

把多个 CMS 站点合并成一个虚拟站点：浏览「电影 / 连续剧 / 综艺 / 动漫 / 纪录片」时，
服务端并发查询所有站点、合并去重后返回，客户端不用再切换站点。

```bash
python scripts/meta_api.py --port 8090      # 启动聚合服务（保持窗口开着）
python scripts/make_meta_config.py          # 生成 output/meta.json（自动填本机局域网 IP）
```

然后让客户端加载这个 `meta.json`，站点里会出现一个「🎬┃汇总首页」。

| 优点 | 局限 |
| --- | --- |
| 一个页面看所有站点的电影/剧集 | 只聚合 CMS 接口站点（type 0/1），爬虫站点无法聚合 |
| 自动按通用分类归并、按片名去重 | 电脑必须保持开机，客户端和电脑要在同一局域网 |
| vod_id 里带站点前缀，取详情自动回源 | 首屏要并发查 30+ 站点，约 5-7 秒 |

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
