# 涨停热点推演系统

A股涨停热点题材推演系统 — 基于涨停数据、概念分类和每日复盘，生成交互式热点分析页面。

## 系统架构

```
                                ┌─────────────────┐
                                │   Tushare API    │
                                └────────┬────────┘
                                         │ fetch_limit_data.py
                                         ▼
   ┌──────────┐  ┌──────────┐  ┌──────────────────┐
   │ 涨停/连扳 │  │ KPL 概念  │  │    ztfp 复盘     │
   │ 跌停/炸板 │  │ 3层映射  │  │   每日分类标注    │
   │ 池 CSV   │  │ JSON    │  │   Markdown       │
   └──────────┘  └──────────┘  └──────────────────┘
                                         │
                                         ▼
                               ┌─────────────────┐
                               │ generate_hot_   │
                               │ html.py         │
                               │ → hot_data.js   │
                               │ → hot_analysis  │
                               │   .html         │
                               └────────┬────────┘
                                        │
                          ┌─────────────┴─────────────┐
                          ▼                           ▼
                   ┌──────────┐              ┌──────────────────┐
                   │ 本地服务  │              │ 云服务器          │
                   │ :8899    │              │ :8080            │
                   │ 浏览器直  │◄──── sync ───│ systemd 持久运行  │
                   │ 接访问    │   _to_cloud  │                  │
                   └──────────┘   .sh       └──────────────────┘
```

## 目录结构

```
invest_logic/
├── generate_hot_html.py      # 核心：数据加载 → 分析计算 → HTML 生成 + HTTP 服务
├── fetch_limit_data.py       # Tushare 获取近30日涨跌停榜单
├── merge_kpl_ths.py          # KPL 层级知识补充同花顺概念成分股
├── classify_concepts.py      # 涨停池热点板块归类（同花顺概念版）
├── gen_md_report.py          # 从 ranking JSON 生成 Markdown 报告
├── sync_to_cloud.sh          # 增量同步到云服务器脚本
├── invest.service            # systemd 服务单元（云上持久运行）
├── trade_calendar_2026.json  # 交易日历
│
├── concept/                  # 概念数据（3层: 概念→细分→标的）
│   ├── kpl_concept_stock.json    # 开盘啦概念成分股
│   ├── ths_concept_stock.json    # 同花顺概念成分股
│   └── ths_kpl.json              # 同花顺-KPL 映射
│
├── limit_data/               # 生成数据（gitignore排除，本地/云上生成）
│   ├── hot_analysis.html     # 热点分析页面（模板）
│   ├── hot_data.js           # 独立数据文件（异步加载，提升页面速度）
│   ├── daily_concept_ranking.json  # 每日概念热度排名
│   ├── 涨停池.csv / 涨停池.json
│   ├── 连扳池.json
│   ├── 跌停池.json
│   └── 炸板池.json
│
└── ztfp/                     # 每日复盘分类（人工标注）
    ├── 20260605ztfp.md
    └── ...
```

## 快速开始

### 本地运行

```bash
# 1. 安装依赖
pip install tushare pandas numpy requests

# 2. 生成数据（需要 Tushare token）
python3 fetch_limit_data.py

# 3. 启动 HTTP 服务
python3 generate_hot_html.py --serve

# 4. 浏览器访问
open http://127.0.0.1:8899/
```

### 数据刷新

点击页面右上角「更新数据」按钮，通过 SSE 进度条实时查看生成进度。

### 命令行选项

```bash
# 自定义端口和主机
python3 generate_hot_html.py --serve --port 8080 --host 0.0.0.0

# 仅生成 HTML（不启动服务）
python3 generate_hot_html.py
```

## 云端部署

### 前置条件

- 云服务器（Ubuntu），公网 IP
- SSH 访问（密钥或密码）

### 首次部署

```bash
# 1. 同步文件（自动安装 systemd 服务）
./sync_to_cloud.sh

# 2. 浏览器访问
open http://<服务器IP>:8080/
```

### `sync_to_cloud.sh` 用法

```bash
./sync_to_cloud.sh              # 同步文件 + 重启服务
./sync_to_cloud.sh --dry-run    # 预览变更
./sync_to_cloud.sh --sync-only  # 仅同步文件，不重启服务
```

### 服务管理（云上）

```bash
# 查看状态
systemctl status invest

# 查看日志
journalctl -u invest -f

# 重启
sudo systemctl restart invest
```

## 核心功能

### 涨停热点推演

- **每日热点热图** — 按日期展示各概念涨停数量、生命周期阶段（启动/上升/高潮/退潮/回流）
- **3层概念树** — 概念 → 细分 → 子概念，展示层级结构和成分股
- **个股联动查询** — 点击股票查看历史涨停记录、所属概念、KPL 细分
- **N字战法推荐** — 同细分下未涨停但历史关联的股票推荐
- **连板统计** — 各概念连板高度分布展示

### 数据更新

- **Tushare 接口** — 自动获取近30日涨跌停榜单
- **开盘啦 KPL 数据** — 3层概念结构（概念→细分→标的）
- **ztfp 复盘分类** — 每日手动标注的概念归属复盘

## 命令参考

```bash
# 完整数据更新流程
python3 fetch_limit_data.py       # 拉取涨停/连扳/跌停/炸板数据
python3 merge_kpl_ths.py          # 合并 KPL + 同花顺概念
python3 generate_hot_html.py      # 生成页面

# 同步到云
./sync_to_cloud.sh
```

## 注意事项

- `limit_data/` 中的 `*.csv`, `*.json` 为每日生成的动态数据，不纳入 git 版本管理
- 需要配置 Tushare API token 才能获取数据
- ztfp 复盘数据为人工标注，需每日补充 `ztfp/YYYYMMDDztfp.md`
