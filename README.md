# TVBox / 影视仓 配置聚合仓库

![配置状态](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FYOUR_OWNER%2FYOUR_REPO%2Fmain%2Foutput%2Fshield.json)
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
- **无变更不提交**：内容没变化时不产生 commit，不污染历史
- **全挂可见**：所有源都失败时仍会写下红表，同时让 CI 变红提醒你

---

## 目录结构

```
.
├── .github/workflows/update.yml   # 定时更新工作流
├── config/sources.json            # 上游源列表（你只需要改这个）
├── scripts/update.py              # 更新脚本（抓取 → 校验 → 合并 → 落盘）
├── output/                        # 自动生成的产物
│   ├── 单仓聚合.json              # 所有源 sites 合并成一个
│   ├── 多仓订阅.json              # 多仓订阅，App 内可切换各源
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

把 `YOUR_OWNER/YOUR_REPO` 换成你的仓库：

| 类型 | 地址 | 说明 |
| --- | --- | --- |
| **多仓订阅（推荐）** | `https://raw.githubusercontent.com/YOUR_OWNER/YOUR_REPO/main/output/多仓订阅.json` | App 内可在各源之间切换 |
| **单仓聚合** | `https://raw.githubusercontent.com/YOUR_OWNER/YOUR_REPO/main/output/单仓聚合.json` | 所有源合并成一个，开箱即用 |
| 单源 | `https://raw.githubusercontent.com/YOUR_OWNER/YOUR_REPO/main/output/<源id>.json` | 单独使用某个源 |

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
> 🔄 最近更新：2026-12-12 19:05:55（北京时间） · 成功 **0/2** 个源

| 配置源 | 状态 | 站点数 | 说明 |
| --- | --- | --- | --- |
| 示例源 A（请替换） | ❌ failed | 0 | HTTP 404 |
| 示例源 B（多仓订阅，请替换） | ❌ failed | 0 | HTTP 404 |
<!-- STATUS_END -->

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
python scripts/update.py --repo YOUR_OWNER/YOUR_REPO --branch main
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
