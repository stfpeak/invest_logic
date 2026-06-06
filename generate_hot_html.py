"""
生成涨停热点推演 HTML 系统
从已有数据生成交互式分析页面
"""
import json
import csv
import re
import os
from collections import defaultdict, Counter
from datetime import datetime

RANKING_JSON = "limit_data/daily_concept_ranking.json"
POOL_CSV = "limit_data/涨停池.csv"
LIANBAN_JSON = "limit_data/连扳池.json"
DIETING_JSON = "limit_data/跌停池.json"
ZHUABAN_JSON = "limit_data/炸板池.json"
KPL_JSON = "concept/kpl_concept_stock.json"
THS_JSON = "concept/ths_kpl.json"
OUTPUT_HTML = "limit_data/hot_analysis.html"
DAYS_LIMIT = 15

# KPL 大类 → 合并后短名 (与 classify_concepts.py 一致)
KPL_CAT_MAP = {
    "一、锂电池材料": "电池锂电", "二、商业航天": "商业航天",
    "三、国产芯片概念": "芯片半导体", "四、AI 硬件": "算力",
    "五、固态电池概念": "固态电池", "六、锂矿": "电池锂电",
    "七、电力": "电力", "八、人形机器人": "机器人",
    "九、半导体设备": "芯片半导体", "十、光通信设备": "光纤光缆",
    "十一、储能概念": "储能", "十二、半导体材料": "芯片半导体",
    "十三、大厂算力梳理": "算力", "十四、光刻机概念": "光刻机概念",
    "十五、液冷服务器": "液冷服务器", "十六、可控核聚变": "可控核聚变",
    "十七、半导体存储器": "芯片半导体", "十八、玻璃基板": "玻璃基板",
    "十九、光纤": "光纤光缆", "二十、光伏": "光伏",
    "二十一、卫星互联网": "商业航天", "二十二、军工": "军工",
    "二十三、小金属": "小金属", "二十四、稀土永磁": "稀土永磁",
    "二十五、脑机接口": "脑机接口", "二十六、消费概念": "大消费",
    "二十七、创新药": "医药", "二十八、地产链": "地产链",
    "二十九、物理 AI": "AI应用", "三十、一体化电感": "一体化电感",
    "三十一、工业母机": "工业母机",
}


# ============================================================
# 数据加载
# ============================================================

def load_ranking(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data[-DAYS_LIMIT:]


def load_pool_csv(path):
    """加载涨停池, 返回 {date: {ts_code: row}} 和全量 list"""
    rows = []
    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    # 按日期索引
    by_date = defaultdict(dict)
    for r in rows:
        by_date[r["trade_date"]][r["ts_code"]] = r
    return rows, by_date


def load_kpl(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_ths(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["forward"]

def load_lianban(path):
    """加载连扳池数据"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def load_dieting(path):
    """加载跌停池数据"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def load_zhaban(path):
    """加载炸板池数据"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# ZTFP 复盘分类加载
# ============================================================

def load_ztfp_classification(ztfp_dir="ztfp"):
    """
    解析 ztfp/ 下的每日涨停复盘文件，构建每日股票→概念映射

    返回: {stock_name: (date, concept_name)} 各股票最新一次的分类
    """
    stock_concept = {}  # stock_name → (date, concept)

    if not os.path.isdir(ztfp_dir):
        return stock_concept

    files = sorted([f for f in os.listdir(ztfp_dir) if f.endswith(".md")])
    # 从文件名提取日期: 20260521ztfp.md
    date_files = []
    for fname in files:
        m = re.match(r"(\d{8})ztfp\.md", fname)
        if m:
            date_files.append((m.group(1), os.path.join(ztfp_dir, fname)))
    date_files.sort()

    for date_str, fpath in date_files:
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()

        lines = content.split("\n")
        cur_concept = None

        for line in lines:
            line = line.strip()
            if not line.startswith("|"):
                continue

            # 检测概念标题行: |**{name}**...| 或 |**{name} * N**...|
            # 格式: |**机器人 * 6**| 或 |**玻璃 / 面板**|板块火热原因|
            cm = re.match(r"\|\*\*(.+?)\*\*(?:\s*\*?\s*\d*\s*\*?)?\|", line)
            if cm:
                cur_concept = cm.group(1).strip()
                # 去除一些特定后缀
                cur_concept = re.sub(r"\s*\*\s*\d+\s*$", "", cur_concept).strip()
                # 不 continue: 有些格式中概念标题行和第一个股票在同一行(如0605格式)
                # 移除 continue 后，下面的股票解析也会处理本行

            # 检测股票行: 有代码和名称的
            if cur_concept:
                cells = [c.strip() for c in line.split("|")]
                # 去掉首尾空cell
                cells = [c for c in cells if c]
                if len(cells) < 3:
                    continue

                # 在不同的格式中找股票代码和名称
                # 格式1 (0521): cells = [板数, 代码, 个股, 时间, ...]
                # 格式2 (0525-): cells = [板块名/空, 板数, 代码, 个股, ...]
                stock_code = None
                stock_name = None

                for ci, cell in enumerate(cells):
                    # 匹配股票代码: 6位数字.SZ/SH/BJ
                    if re.match(r"^\d{6}\.(SZ|SH|BJ)$", cell, re.IGNORECASE):
                        stock_code = cell
                        if ci + 1 < len(cells):
                            stock_name = cells[ci + 1].strip()
                            # 清理多余符号
                            stock_name = re.sub(r"\*\*", "", stock_name).strip()
                            # 跳过板块标题或太长的cell
                            if stock_name.startswith("*") or len(stock_name) > 12:
                                stock_name = None
                                continue
                        break
                    # 另一种格式: 纯6位数字代码
                    if re.match(r"^\d{6}$", cell) and len(cell) == 6:
                        stock_code = cell
                        if ci + 1 < len(cells):
                            stock_name = cells[ci + 1].strip()
                            stock_name = re.sub(r"\*\*", "", stock_name).strip()
                            if stock_name.startswith("*") or len(stock_name) > 12:
                                stock_name = None
                                continue
                        break

                if stock_code and stock_name:
                    # 清理股票名称
                    stock_name = stock_name.replace(" ", "")
                    # 更新映射（后面的日期覆盖前面的）
                    stock_concept[stock_name] = (date_str, cur_concept)

    return stock_concept


# ZTFP 概念名 → 系统概念名 映射
# ztfp 复盘使用不同的命名方式 (如 "机器人 / 物理 AI")，需要映射到系统使用的短名
ZTFP_CONCEPT_MAP = {
    "机器人 / 物理 AI": "机器人",
    "算力 / 半导体产业链": "算力",
    "算力 / 半导体": "算力",
    "AI 硬件": "算力",
    "AI 散热": "算力",
    "AI PC / 消费电子": "消费电子",
    "玻璃 / 玻璃基板相关": "玻璃基板",
    "玻璃 / 面板": "玻璃基板",
    "玻璃基板 / 面板": "玻璃基板",
    "航天": "商业航天",
    "房地产": "地产链",
    "地产产业链": "地产链",
    "消费": "大消费",
    "MLCC / 电容": "超级电容",
    "煤炭 / 天然气": "煤炭",
    "数据中心供电 / 电力": "电力",
    "数据中心供电": "电力",
    "PCB 产业链": "PCB",
    "光通信 / 铜缆": "光通信",
    "大农业": "生态农业",
    "有色金属": "有色金属",
    "并购重组": "其他",
    "并购重组 / 股权转让": "其他",
    "公告": "其他",
    "其他概念": "其他",
    "短剧": "短剧游戏",
    "储能": "储能",
    "先进封装": "先进封装",
    "存储": "存储芯片",
    "半导体": "芯片半导体",
    "锂电池": "电池锂电",
    "被动元件": "被动元件",
    "煤化工": "煤炭",
    "金属": "金属",
    "锡": "有色金属",
    "铜缆": "光通信",
    "AI 应用": "AI应用",
    "字节跳动": "字节跳动",
    "韬（τ）定律": "韬（τ）定律",
}


def reclassify_hot_data(hot_data, ztfp_map):
    """
    使用 ztfp 复盘数据修正 hot_data 中股票的概念归属
    ztfp_map: {stock_name: (date, concept_name)}
    """
    # 获取最近的概念归属（应用 ZTFP_CONCEPT_MAP 归一化）
    stock_latest_concept = {}
    for sn, (dt, cname) in ztfp_map.items():
        mapped = ZTFP_CONCEPT_MAP.get(cname, cname)
        stock_latest_concept[sn] = mapped

    moved_count = 0
    for day in hot_data:
        d = day["date"]
        for g in list(day["hot_concepts"]):
            cname = g["concept"]
            correct_stocks = []
            wrong_stocks = []
            for s in g["stocks"]:
                sn = s["name"]
                correct_concept = stock_latest_concept.get(sn)
                if correct_concept and correct_concept != cname:
                    wrong_stocks.append((sn, s, correct_concept))
                else:
                    correct_stocks.append(s)
            g["stocks"] = correct_stocks
            g["count"] = len(correct_stocks)
            moved_count += len(wrong_stocks)

            # 将错误分类的股票移到正确的概念下
            for sn, s, correct_concept in wrong_stocks:
                # 在同一天找到或创建正确的概念分组
                found = False
                for og in day["hot_concepts"]:
                    if og["concept"] == correct_concept:
                        og["stocks"].append(s)
                        og["count"] = len(og["stocks"])
                        found = True
                        break
                if not found:
                    # 检查 other groups
                    other = day.get("other", {})
                    if other.get("groups"):
                        for og in other["groups"]:
                            if og["concept"] == correct_concept:
                                og["stocks"].append(s)
                                og["count"] = len(og["stocks"])
                                found = True
                                break
                if not found:
                    # 创建新的 other group
                    if "other" not in day:
                        day["other"] = {}
                    if "groups" not in day["other"]:
                        day["other"]["groups"] = []
                    day["other"]["groups"].append({
                        "concept": correct_concept,
                        "count": 1,
                        "stocks": [s],
                    })

        # 移除空组
        day["hot_concepts"] = [g for g in day["hot_concepts"] if g["count"] > 0]
        other = day.get("other", {})
        if other.get("groups"):
            other["groups"] = [g for g in other["groups"] if g["count"] > 0]

    return moved_count


# 宽泛概念关键词列表 — 这些概念中的股票归入"其他"
BROAD_CONCEPT_KEYWORDS = [
    "回购增持", "并购重组", "股权转让", "公告", "其他概念", "养老概念",
]

def reclassify_broad_concepts(hot_data):
    """
    将宽泛/非主题概念（如回购增持再贷款、并购重组等）中的股票归入"其他"
    """
    moved_count = 0
    for day in hot_data:
        for g in list(day["hot_concepts"]):
            cname = g["concept"]
            is_broad = any(kw in cname for kw in BROAD_CONCEPT_KEYWORDS)
            if not is_broad:
                continue
            moved_count += g["count"]
            # 将这些股票移到"其他"组
            other = day.get("other", {})
            if not other:
                day["other"] = {}
                other = day["other"]
            if "groups" not in other:
                other["groups"] = []
            # 找到或创建"其他"分组
            found = False
            for og in other["groups"]:
                if og["concept"] == "其他":
                    og["stocks"].extend(g["stocks"])
                    og["count"] = len(og["stocks"])
                    found = True
                    break
            if not found:
                other["groups"].append({
                    "concept": "其他",
                    "count": g["count"],
                    "stocks": list(g["stocks"]),
                })
        # 移除宽泛概念组
        day["hot_concepts"] = [g for g in day["hot_concepts"]
                               if not any(kw in g["concept"] for kw in BROAD_CONCEPT_KEYWORDS)]
        # 也过滤 other 组中的宽泛概念
        other = day.get("other", {})
        if other.get("groups"):
            for og in list(other["groups"]):
                if any(kw in og["concept"] for kw in BROAD_CONCEPT_KEYWORDS):
                    moved_count += og["count"]
                    found_other = False
                    for existing in other["groups"]:
                        if existing["concept"] == "其他":
                            existing["stocks"].extend(og["stocks"])
                            existing["count"] = len(existing["stocks"])
                            found_other = True
                            break
                    if not found_other:
                        other["groups"].append({
                            "concept": "其他",
                            "count": og["count"],
                            "stocks": list(og["stocks"]),
                        })
                    other["groups"].remove(og)
        # 清理空的other组
        other = day.get("other", {})
        if other.get("groups"):
            other["groups"] = [g for g in other["groups"] if g["count"] > 0]
    return moved_count


def fmt_date(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"


# ============================================================
# ST 过滤
# ============================================================

def is_st_stock(name):
    """判断股票名称是否为 ST / *ST"""
    return name.startswith("ST") or name.startswith("*ST")

def filter_st_from_rows(rows):
    """过滤掉 ST 股票行"""
    return [r for r in rows if not is_st_stock(r["name"])]

def filter_st_from_hot_data(hot_data):
    """从 hot_data 中移除 ST 股票，更新计数"""
    for day in hot_data:
        for g in day["hot_concepts"]:
            g["stocks"] = [s for s in g["stocks"] if not is_st_stock(s["name"])]
            g["count"] = len(g["stocks"])
        # 过滤 other groups
        other = day.get("other", {})
        if other.get("groups"):
            for og in other["groups"]:
                og["stocks"] = [s for s in og["stocks"] if not is_st_stock(s["name"])]
                og["count"] = len(og["stocks"])
            other["groups"] = [og for og in other["groups"] if og["count"] > 0]
    # 移除完全没有概念的天
    hot_data = [day for day in hot_data
                if len(day["hot_concepts"]) > 0
                or (day.get("other", {}).get("groups", []) and len(day["other"]["groups"]) > 0)]
    return hot_data


# ============================================================
# 连板分析
# ============================================================

def compute_stock_stats(pool_rows):
    """统计每只股票的 15 日涨停次数、最高连板"""
    # 按股票分组, 按日期排序
    stock_dates = defaultdict(list)
    stock_info = {}
    for r in pool_rows:
        td = r["trade_date"]
        code = r["ts_code"]
        stock_dates[code].append(td)
        stock_info[code] = {"name": r["name"], "ts_code": code}

    stats = {}
    for code, dates in stock_dates.items():
        dates = sorted(set(dates))
        # 最高连板
        max_chain = 1
        cur = 1
        for i in range(1, len(dates)):
            # 检查是否连续交易日
            d1 = datetime.strptime(dates[i-1], "%Y%m%d")
            d2 = datetime.strptime(dates[i], "%Y%m%d")
            if (d2 - d1).days == 1:
                cur += 1
                max_chain = max(max_chain, cur)
            else:
                cur = 1
        stats[code] = {
            "name": stock_info[code]["name"],
            "count_15d": len(dates),
            "max_chain": max_chain,
            "dates": dates,
        }
    return stats


# ============================================================
# KPL 细分 → 热门概念 映射
# ============================================================

def build_concept_to_subsectors(kpl_data):
    """
    构建 (合并后概念名) → KPL 细分列表 (3层结构)
    概念名 → 细分名 → 子概念名 → {股票名集合}
    """
    # 大类合并名 → {细分名: {子概念名: {股票名集合}}}
    cat_subs = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for cat_raw, subs in kpl_data.items():
        cat_clean = KPL_CAT_MAP.get(cat_raw)
        if not cat_clean:
            continue
        for sub_name, concepts in subs.items():
            for c in concepts:
                sub_concept_name = c.get("概念", "")
                for sn in c["标的"]:
                    cat_subs[cat_clean][sub_name][sub_concept_name].add(sn)
    return cat_subs


def build_stock_subsector_map(cat_subs, hot_data):
    """
    构建 {stock_name: {concept_name: [full_path_strings]}} 反向映射
    full_path 格式: "细分名 > 子概念名"
    """
    stock_concepts = defaultdict(set)
    for day in hot_data:
        for g in day["hot_concepts"]:
            for s in g["stocks"]:
                stock_concepts[s["name"]].add(g["concept"])
        for og in day.get("other", {}).get("groups", []):
            for s in og["stocks"]:
                stock_concepts[s["name"]].add(og["concept"])

    result = {}
    for stock_name, concepts in stock_concepts.items():
        subs_map = {}
        for cname in concepts:
            paths = []
            if cname in cat_subs:
                for sub_name, sub_concepts in cat_subs[cname].items():
                    for sub_concept_name, stock_set in sub_concepts.items():
                        if stock_name in stock_set:
                            paths.append(f"{sub_name} > {sub_concept_name}")
            if paths:
                subs_map[cname] = paths
        if subs_map:
            result[stock_name] = subs_map

    # 补充 KPL 全部股票(含未涨停推荐股)，确保弹框能显示概念细分
    for cname, subs in cat_subs.items():
        for sub_name, sub_concepts in subs.items():
            for sc_name, stock_set in sub_concepts.items():
                for sn in stock_set:
                    if sn not in result:
                        result[sn] = {cname: [f"{sub_name} > {sc_name}"]}
                    elif cname not in result[sn]:
                        result[sn][cname] = [f"{sub_name} > {sc_name}"]
                    else:
                        path = f"{sub_name} > {sc_name}"
                        if path not in result[sn][cname]:
                            result[sn][cname].append(path)
    return result


def compute_subsector_stats(hot_data, cat_subs, stock_stats):
    """
    对每个热门概念, 找到其下 KPL 细分的热度分布

    返回: {概念名: {细分名: {limit_up_count, stocks: [...], recommend: [...]}}}
    """
    # 收集每个概念在所有天中出现的股票及日期
    concept_stock_dates = defaultdict(lambda: defaultdict(list))  # concept → stock_name → [dates]
    concept_stock_codes = defaultdict(dict)  # concept → stock_name → ts_code

    for day in hot_data:
        for g in day["hot_concepts"]:
            cname = g["concept"]
            for s in g["stocks"]:
                concept_stock_dates[cname][s["name"]].append(day["date"])
                concept_stock_codes[cname][s["name"]] = s["ts_code"]
        # also include "other" groups
        other = day.get("other", {})
        for og in other.get("groups", []):
            cname = og["concept"]
            for s in og["stocks"]:
                concept_stock_dates[cname][s["name"]].append(day["date"])
                concept_stock_codes[cname][s["name"]] = s["ts_code"]

    result = {}
    for cname in concept_stock_dates:
        # 找出这个合并概念对应的 KPL 大类
        # 反向查找: 如果 cname 匹配 KPL_CAT_MAP 的某个 value
        kpl_cat = None
        for raw, clean in KPL_CAT_MAP.items():
            if clean == cname:
                kpl_cat = clean
                break

        if kpl_cat and kpl_cat in cat_subs:
            subs = cat_subs[kpl_cat]
            subsector_info = {}
            for sub_name, sub_concepts in subs.items():
                # 展平该细分下的所有股票（跨所有子概念）
                sub_stocks_set = set()
                for sc_stocks in sub_concepts.values():
                    sub_stocks_set.update(sc_stocks)
                # 统计该细分中涨停的股票
                limit_up_stocks = []
                for sn in sub_stocks_set:
                    if sn in concept_stock_dates[cname]:
                        code = concept_stock_codes[cname].get(sn, "")
                        dates = concept_stock_dates[cname][sn]
                        stock_stat = stock_stats.get(code, {})
                        limit_up_stocks.append({
                            "name": sn,
                            "ts_code": code,
                            "count_15d": stock_stat.get("count_15d", 1),
                            "max_chain": stock_stat.get("max_chain", 1),
                        })
                if limit_up_stocks:
                    # 推荐: 同细分下未涨停的股票
                    limit_up_names = {s["name"] for s in limit_up_stocks}
                    recommend = [sn for sn in sub_stocks_set if sn not in limit_up_names]
                    subsector_info[sub_name] = {
                        "limit_up_count": len(limit_up_stocks),
                        "limit_up_stocks": sorted(limit_up_stocks, key=lambda x: -x["count_15d"]),
                        "recommend": recommend[:15],
                    }
            if subsector_info:
                result[cname] = subsector_info

    return result


# ============================================================
# 热点推演指标
# ============================================================

def compute_hot_metrics(hot_data, pool_rows, stock_stats):
    """计算每个热门概念的综合指标"""
    # 构建 {概念: [{date, count, stocks}]}
    concept_days = defaultdict(list)
    concept_daily_count = defaultdict(lambda: defaultdict(int))

    for day in hot_data:
        for g in day["hot_concepts"]:
            cname = g["concept"]
            concept_days[cname].append({
                "date": day["date"],
                "count": g["count"],
                "stocks": g["stocks"],
            })
            concept_daily_count[cname][day["date"]] = g["count"]
        # also other groups
        for og in day.get("other", {}).get("groups", []):
            cname = og["concept"]
            concept_days[cname].append({
                "date": day["date"],
                "count": og["count"],
                "stocks": og["stocks"],
            })
            concept_daily_count[cname][day["date"]] = og["count"]

    metrics = {}
    for cname, days in concept_days.items():
        total_count = sum(d["count"] for d in days)
        days_active = len(days)
        total_days = DAYS_LIMIT if len(hot_data) >= DAYS_LIMIT else len(hot_data)
        active_rate = days_active / total_days if total_days > 0 else 0

        # 趋势: 看最近3天 vs 之前3天
        dates_sorted = sorted(concept_daily_count[cname].keys())
        recent3 = sum(concept_daily_count[cname].get(d, 0) for d in dates_sorted[-3:]) / max(len(dates_sorted[-3:]), 1)
        prev3 = sum(concept_daily_count[cname].get(d, 0) for d in dates_sorted[-6:-3]) / max(len(dates_sorted[-6:-3]), 1) if len(dates_sorted) >= 6 else recent3
        trend = "up" if recent3 > prev3 * 1.15 else ("down" if recent3 < prev3 * 0.85 else "flat")

        # 龙头股 (出现次数最多的股票)
        stock_counter = Counter()
        stock_chain = {}
        for d in days:
            for s in d["stocks"]:
                stock_counter[s["name"]] += 1
                code = s["ts_code"]
                if code in stock_stats:
                    chain = stock_stats[code].get("max_chain", 1)
                    if code not in stock_chain or chain > stock_chain[code]["max_chain"]:
                        stock_chain[code] = {"name": s["name"], "max_chain": chain}

        top_stocks = stock_counter.most_common(5)
        leaders = [{"name": n, "count": c} for n, c in top_stocks]
        max_chain = max((v["max_chain"] for v in stock_chain.values()), default=1)

        metrics[cname] = {
            "total_count": total_count,
            "days_active": days_active,
            "active_rate": round(active_rate, 2),
            "trend": trend,
            "avg_daily": round(total_count / max(days_active, 1), 1),
            "leaders": leaders,
            "max_chain": max_chain,
        }

    return metrics


# ============================================================
# 股票查询索引
# ============================================================

def build_stock_index(hot_data, pool_rows, stock_stats):
    """构建 {股票名: {历史记录, 同概念股票}}"""
    # {日期: {概念名: [stock_dicts]}}
    date_concept_stocks = defaultdict(lambda: defaultdict(list))
    for day in hot_data:
        d = day["date"]
        for g in day["hot_concepts"]:
            for s in g["stocks"]:
                date_concept_stocks[d][g["concept"]].append(s)
        for og in day.get("other", {}).get("groups", []):
            for s in og["stocks"]:
                date_concept_stocks[d][og["concept"]].append(s)

    # 股票 → 所有出现记录
    stock_records = defaultdict(list)
    for day in hot_data:
        d = day["date"]
        for g in day["hot_concepts"] + day.get("other", {}).get("groups", []):
            for s in g["stocks"]:
                # 同概念其他股票
                peers = [p for p in date_concept_stocks[d][g["concept"]] if p["name"] != s["name"]]
                stock_records[s["name"]].append({
                    "date": fmt_date(d),
                    "date_raw": d,
                    "concept": g["concept"],
                    "lu_desc": s.get("lu_desc", ""),
                    "ts_code": s["ts_code"],
                    "peers": [{"name": p["name"], "ts_code": p["ts_code"], "lu_desc": p.get("lu_desc", "")} for p in peers[:10]],
                })

    return {name: sorted(recs, key=lambda x: x["date_raw"], reverse=True) for name, recs in stock_records.items()}


# ============================================================
# 生成 HTML
# ============================================================

def build_stock_name2code(pool_rows, kpl_data, ths_data):
    """
    构建 {股票名: ts_code} 映射，从多个数据源合并
    """
    name2code = {}
    # 1. 从涨停池获取
    for r in pool_rows:
        name2code[r["name"]] = r["ts_code"]
    # 2. 从THS数据补充 (同花顺短码转 ts_code)
    prefix_map = {"sz": ".SZ", "sh": ".SH", "bj": ".BJ"}
    for cname, stocks in ths_data.items():
        if not isinstance(stocks, list):
            continue
        for s in stocks:
            if isinstance(s, dict) and "name" in s and "code" in s:
                n = s["name"]
                if n not in name2code:
                    sc = s["code"]
                    for p, suffix in prefix_map.items():
                        if sc.startswith(p):
                            num = sc[len(p):].zfill(6)
                            name2code[n] = num + suffix
                            break
    # 3. 为所有名称生成去空格变体 (KPL 数据中有些名称含有额外空格)
    for name in list(name2code.keys()):
        cleaned = name.replace(" ", "")
        if cleaned != name and cleaned not in name2code:
            name2code[cleaned] = name2code[name]
    # 4. 为 ST/*ST/XD/DR 等带空格前缀的名称变体补充映射
    #    (KPL 数据中这些前缀后有空格，如 "*ST 三六")
    for name in list(name2code.keys()):
        for prefix in ["*ST", "ST", "XD", "DR"]:
            if name.startswith(prefix) and not name[len(prefix):].startswith(" "):
                name2code[prefix + " " + name[len(prefix):]] = name2code[name]
    return name2code


def build_pool_heatmap(pool_data, hot_data, stock_concept_map):
    """
    构建池数据（炸板/跌停）的概念生命周期热图
    pool_data: list of dicts with keys trade_date, name, ts_code, etc.
    hot_data: list of daily hot concept data
    stock_concept_map: {stock_name: concept_name}
    """
    # 按日期分组
    by_date = defaultdict(list)
    for r in pool_data:
        by_date[r["trade_date"]].append(r)

    all_dates = [day["date"] for day in hot_data]

    # 统计每个概念每天的数量
    concept_daily_counts = defaultdict(lambda: defaultdict(int))
    for day in hot_data:
        d = day["date"]
        stocks = by_date.get(d, [])
        for r in stocks:
            cname = stock_concept_map.get(r["name"], "其他")
            concept_daily_counts[cname][d] += 1

    result = []
    prev_stages = {}
    for day in hot_data:
        d = day["date"]
        day_idx = all_dates.index(d)
        stocks = by_date.get(d, [])
        concept_counts = defaultdict(int)
        for r in stocks:
            cname = stock_concept_map.get(r["name"], "其他")
            concept_counts[cname] += 1
        sorted_items = sorted(concept_counts.items(), key=lambda x: -x[1])
        day_concepts = []
        for cname, count in sorted_items:
            prev_count = concept_daily_counts[cname].get(all_dates[day_idx-1], 0) if day_idx > 0 else 0
            prev_stage = prev_stages.get(cname, "")
            max_c = max(concept_daily_counts[cname].values())
            if prev_count == 0 or max_c == 0:
                stage = "启动"
            elif count > prev_count:
                if count >= max_c:
                    stage = "高潮"
                elif prev_stage == "退潮":
                    stage = "回流"
                else:
                    stage = "上升"
            elif count < prev_count:
                stage = "退潮"
            else:
                stage = prev_stage if prev_stage else "启动"
            # 构建该概念该日下的股票列表
            concept_stocks = [r for r in stocks if stock_concept_map.get(r["name"], "其他") == cname]
            day_concepts.append({
                "name": cname,
                "count": count,
                "stage": stage,
                "stocks": [{
                    "n": r["name"],
                    "c": r["ts_code"],
                    "d": "",
                    "t": "",
                    "o": "",
                    "a": "",
                } for r in concept_stocks],
            })
        prev_stages = {x["name"]: x["stage"] for x in day_concepts}
        result.append({"date": fmt_date(d), "date_raw": d, "concepts": day_concepts[:10]})
    result.reverse()
    return result


def generate_html(hot_metrics, subsector_data, stock_index, hot_data, stock_subsector_map, cat_subs, stock_stats, stock_name2code, pool_by_date, lianban_data=None, dieting_data=None, zhaban_data=None, ztfp_map=None):
    total_stocks = sum(m["total_count"] for m in hot_metrics.values())
    top5 = sorted(hot_metrics.items(), key=lambda x: -x[1]["total_count"])[:5]

    # 构建按日期排序的热点数据(给页面展示)
    timeline_data = []
    for day in hot_data:
        d = day["date"]
        day_entry = {
            "date": fmt_date(d),
            "date_raw": d,
            "concepts": [],
        }
        for g in day["hot_concepts"]:
            day_entry["concepts"].append({
                "name": g["concept"],
                "count": g["count"],
                "stocks": [{"n": s["name"], "c": s["ts_code"], "l": s.get("lu_desc", "")} for s in g["stocks"]],
            })
        other = day.get("other", {})
        if other.get("groups"):
            for og in other["groups"]:
                day_entry["concepts"].append({
                    "name": og["concept"],
                    "count": og["count"],
                    "stocks": [{"n": s["name"], "c": s["ts_code"], "l": s.get("lu_desc", "")} for s in og["stocks"]],
                    "isOther": True,
                })
        timeline_data.append(day_entry)

    # 构建每日垂直布局数据（含细分信息）
    daily_sections = []
    for day in hot_data:
        d = day["date"]
        day_entry = {
            "date": fmt_date(d),
            "date_raw": d,
            "concepts": [],
        }
        all_groups = list(day["hot_concepts"])
        other = day.get("other", {})
        if other.get("groups"):
            all_groups.extend(other["groups"])

        for g in all_groups:
            cname = g["concept"]
            # 构建该概念该日的 stock 列表（含细分标签）
            concept_subs = cat_subs.get(cname, {})
            sub_list = []
            matched_names = set()
            for sub_name, sub_concepts in concept_subs.items():
                # 展平该细分下所有股票
                all_sub_stocks = set()
                for sc_stocks in sub_concepts.values():
                    all_sub_stocks.update(sc_stocks)

                sub_stocks = []
                for s in g["stocks"]:
                    if s["name"] in all_sub_stocks:
                        sn = s["name"]
                        matched_names.add(sn)
                        code = s["ts_code"]
                        stat = stock_stats.get(code, {})
                        # 找出该股票所属的子概念
                        sub_concept_names = []
                        for sc_name, sc_stocks in sub_concepts.items():
                            if sn in sc_stocks:
                                sub_concept_names.append(sc_name)
                        sub_stocks.append({
                            "name": sn,
                            "ts_code": code,
                            "max_chain": stat.get("max_chain", 1),
                            "sub_concepts": sub_concept_names,
                        })
                if sub_stocks:
                    # 推荐: 同细分下当日未涨停的股票
                    limit_up_names_in_sub = {x["name"] for x in sub_stocks}
                    recommend = [sn for sn in all_sub_stocks if sn not in limit_up_names_in_sub]
                    # 子概念分组
                    sub_concept_list = []
                    for sc_name in sorted(sub_concepts.keys()):
                        sc_stocks = [s for s in sub_stocks if sc_name in s["sub_concepts"]]
                        if sc_stocks:
                            sub_concept_list.append({
                                "name": sc_name,
                                "stocks": sc_stocks,
                            })
                    sub_list.append({
                        "name": sub_name,
                        "stocks": sub_stocks,
                        "recommend": recommend[:15],
                        "sub_concepts": sub_concept_list,
                    })
            sub_list.sort(key=lambda x: -len(x["stocks"]))

            # 未匹配KPL细分的股票
            unmatched_stocks = []
            for s in g["stocks"]:
                if s["name"] not in matched_names:
                    unmatched_stocks.append({
                        "n": s["name"],
                        "c": s["ts_code"],
                        "l": s.get("lu_desc", ""),
                    })

            # 为每个 stock 标注所属细分路径
            stocks_with_subs = []
            for s in g["stocks"]:
                sn = s["name"]
                sub_labels = []
                if sn in stock_subsector_map and cname in stock_subsector_map[sn]:
                    sub_labels = stock_subsector_map[sn][cname]
                stocks_with_subs.append({
                    "n": sn,
                    "c": s["ts_code"],
                    "l": s.get("lu_desc", ""),
                    "subs": sub_labels,
                })

            day_entry["concepts"].append({
                "name": cname,
                "count": g["count"],
                "isOther": g.get("isOther", False),
                "stocks": stocks_with_subs,
                "has_subs": len(sub_list) > 0,
                "subs": sub_list,
                "matched_count": len(matched_names),
                "unmatched_count": len(unmatched_stocks),
                "unmatched_stocks": unmatched_stocks,
            })
        daily_sections.append(day_entry)

    # 最新日期排在前面
    daily_sections.reverse()

    # 构建每日热点题材生命周期热图
    # 统计每个概念在15天中的每日涨停数
    concept_daily_counts = defaultdict(lambda: defaultdict(int))
    for day in hot_data:
        d = day["date"]
        for g in day["hot_concepts"]:
            concept_daily_counts[g["concept"]][d] = g["count"]
        for og in day.get("other", {}).get("groups", []):
            concept_daily_counts[og["concept"]][d] = og["count"]

    all_dates = [day["date"] for day in hot_data]
    daily_heatmap = []
    prev_stages = {}  # 缓存每个概念上一日的阶段
    for day in hot_data:
        d = day["date"]
        day_idx = all_dates.index(d)
        day_concepts = []
        all_groups = list(day["hot_concepts"]) + day.get("other", {}).get("groups", [])
        for g in all_groups:
            cname = g["concept"]
            count = g["count"]
            prev_count = concept_daily_counts[cname].get(all_dates[day_idx-1], 0) if day_idx > 0 else 0
            prev_stage = prev_stages.get(cname, "")
            max_c = max(concept_daily_counts[cname].values())
            if prev_count == 0:
                stage = "启动"
            elif count > prev_count:
                if count >= max_c:
                    stage = "高潮"
                elif prev_stage == "退潮":
                    stage = "回流"  # 看似退潮又回来
                else:
                    stage = "上升"
            elif count < prev_count:
                stage = "退潮"
            else:
                stage = prev_stage if prev_stage else "启动"
            day_concepts.append({"name": cname, "count": count, "stage": stage,
                "stocks": [{
                    "n": s["name"],
                    "c": s["ts_code"],
                    "d": s.get("lu_desc", ""),
                    "t": pool_by_date.get(d, {}).get(s["ts_code"], {}).get("first_lu_time", ""),
                    "o": pool_by_date.get(d, {}).get(s["ts_code"], {}).get("limit_order", ""),
                    "a": pool_by_date.get(d, {}).get(s["ts_code"], {}).get("limit_amount", ""),
                    "k": pool_by_date.get(d, {}).get(s["ts_code"], {}).get("tag", ""),
                    "u": pool_by_date.get(d, {}).get(s["ts_code"], {}).get("status", ""),
                } for s in g["stocks"]],
            })
        # 缓存本日 stage 用于下一日判断
        prev_stages = {x["name"]: x["stage"] for x in day_concepts}
        day_concepts.sort(key=lambda x: -x["count"])
        daily_heatmap.append({
            "date": fmt_date(d),
            "date_raw": d,
            "concepts": day_concepts[:12],  # 每至多显示12个概念
        })
    daily_heatmap.reverse()  # 最新日期在前

    # 构建板块-细分数据（聚合视图）
    sector_detail = []
    for cname, subs in subsector_data.items():
        total_lu = sum(v["limit_up_count"] for v in subs.values())
        sub_list = []
        for sub_name, sub_info in sorted(subs.items(), key=lambda x: -x[1]["limit_up_count"]):
            sub_list.append({
                "name": sub_name,
                "count": sub_info["limit_up_count"],
                "stocks": sub_info["limit_up_stocks"],
                "recommend": sub_info["recommend"],
            })
        sector_detail.append({
            "concept": cname,
            "total": total_lu,
            "metrics": hot_metrics.get(cname, {}),
            "subs": sub_list,
        })
    sector_detail.sort(key=lambda x: -x["total"])

    # 构建查询索引(精简版给前端)
    search_index = []
    for name, recs in stock_index.items():
        concepts = list(set(r["concept"] for r in recs))
        search_index.append({
            "name": name,
            "ts_code": recs[0]["ts_code"],
            "concepts": concepts,
            "count": len(recs),
        })

    # 构建概念结构树 (概念→细分→子概念→标的, 3层)
    concept_tree = {}
    for cname, subs in cat_subs.items():
        sub_list = []
        for sub_name, sub_concepts in subs.items():
            sub_concept_list = []
            for sc_name, stock_set in sub_concepts.items():
                stocks = []
                for sn in sorted(stock_set, key=lambda x: x):
                    code = stock_name2code.get(sn, "")
                    if not code:
                        code = stock_name2code.get(sn.replace(" ", ""), "")
                    stocks.append({"n": sn, "c": code})
                if stocks:
                    sub_concept_list.append({"name": sc_name, "stocks": stocks})
            sub_concept_list.sort(key=lambda x: -len(x["stocks"]))
            sub_list.append({"name": sub_name, "sub_concepts": sub_concept_list})
        if sub_list:
            concept_tree[cname] = {"subs": sub_list}

    # 构建每日连板池信息
    daily_chain_info = defaultdict(list)
    if lianban_data:
        # 为每天构建 stock_name→concept 映射
        for day in hot_data:
            d = day["date"]
            stock_to_concept = {}
            stock_to_desc = {}
            for g in day["hot_concepts"]:
                for s in g["stocks"]:
                    stock_to_concept[s["name"]] = g["concept"]
                    stock_to_desc[s["name"]] = s.get("lu_desc", "")
            for og in day.get("other", {}).get("groups", []):
                for s in og["stocks"]:
                    if s["name"] not in stock_to_concept:
                        stock_to_concept[s["name"]] = og["concept"]
                        stock_to_desc[s["name"]] = s.get("lu_desc", "")
            for r in lianban_data:
                if r["trade_date"] == d:
                    sn = r["name"]
                    daily_chain_info[d].append({
                        "n": sn,
                        "c": r["ts_code"],
                        "tag": r.get("tag", ""),
                        "status": r.get("status", ""),
                        "concept": stock_to_concept.get(sn, ""),
                        "lu_desc": stock_to_desc.get(sn, "") or r.get("lu_desc", "") or "",
                    })

    # 构建 stock→concept 全局映射（从所有排名数据）
    stock_concept_map = {}
    for day in hot_data:
        for g in day["hot_concepts"]:
            for s in g["stocks"]:
                if s["name"] not in stock_concept_map:
                    stock_concept_map[s["name"]] = g["concept"]
        for og in day.get("other", {}).get("groups", []):
            for s in og["stocks"]:
                if s["name"] not in stock_concept_map:
                    stock_concept_map[s["name"]] = og["concept"]

    # 使用 ztfp 数据覆盖 stock_concept_map（ztfp 更准确）
    if ztfp_map:
        for sn, (dt, cname) in ztfp_map.items():
            stock_concept_map[sn] = cname

    # 构建每日跌停热图
    daily_dt_concepts = []
    if dieting_data:
        daily_dt_concepts = build_pool_heatmap(dieting_data, hot_data, stock_concept_map)
    # 构建每日炸板热图
    daily_zb_concepts = []
    if zhaban_data:
        daily_zb_concepts = build_pool_heatmap(zhaban_data, hot_data, stock_concept_map)

    # 构建概念搜索索引 (概念/细分/子概念 → 自动补全)
    concept_search_index = []
    concept_names_dedup = set()
    for cname, tree in concept_tree.items():
        if cname not in concept_names_dedup:
            concept_names_dedup.add(cname)
            total_daily = sum(
                1 for ds in daily_sections
                for c in ds["concepts"]
                if c["name"] == cname
            )
            concept_search_index.append({
                "type": "概念",
                "name": cname,
                "path": cname,
                "subs_count": len(tree["subs"]),
                "daily_count": total_daily,
            })
        for sub in tree["subs"]:
            sub_key = f"{cname} > {sub['name']}"
            if sub_key not in concept_names_dedup:
                concept_names_dedup.add(sub_key)
                concept_search_index.append({
                    "type": "细分",
                    "name": sub["name"],
                    "path": f"{cname} > {sub['name']}",
                    "subs_count": len(sub["sub_concepts"]),
                    "daily_count": 0,
                })
            for sc in sub["sub_concepts"]:
                sc_key = f"{cname} > {sub['name']} > {sc['name']}"
                if sc_key not in concept_names_dedup:
                    concept_names_dedup.add(sc_key)
                    concept_search_index.append({
                        "type": "子概念",
                        "name": sc["name"],
                        "path": f"{cname} > {sub['name']} > {sc['name']}",
                        "stock_count": len(sc["stocks"]),
                        "daily_count": 0,
                    })
    type_order = {"概念": 0, "细分": 1, "子概念": 2}
    concept_search_index.sort(key=lambda x: (type_order.get(x["type"], 9), x["name"]))

    data_json = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "date_range": f"{fmt_date(hot_data[0]['date'])} ~ {fmt_date(hot_data[-1]['date'])}",
        "total_stocks": total_stocks,
        "top5": [{"name": n, "total": m["total_count"], "trend": m["trend"],
                   "active_rate": m["active_rate"], "max_chain": m["max_chain"],
                   "leaders": m["leaders"][:3], "avg_daily": m["avg_daily"],
                   "days_active": m["days_active"]}
                  for n, m in top5],
        "timeline": timeline_data,
        "sectors": sector_detail,
        "daily_heatmap": daily_heatmap,
        "search_index": search_index,
        "concept_search_index": concept_search_index,
        "stock_detail": {name: recs for name, recs in list(stock_index.items())},
        "daily_sections": daily_sections,
        "stock_subsector_map": stock_subsector_map,
        "stock_name2code": stock_name2code,
        "concept_tree": concept_tree,
        "daily_chain_info": dict(daily_chain_info),
        "daily_dt_concepts": daily_dt_concepts,
        "daily_zb_concepts": daily_zb_concepts,
    }

    # 数据作为独立JS文件加载（提升页面加载速度）
    import os as _os
    data_js_path = _os.path.join(_os.path.dirname(OUTPUT_HTML), "hot_data.js")
    with open(data_js_path, "w", encoding="utf-8") as f:
        f.write("window.__DATA__ = ")
        json.dump(data_json, f, ensure_ascii=False)
        f.write(";\n")
    print(f"  数据JS: {data_js_path} ({_os.path.getsize(data_js_path) / 1024 / 1024:.1f}MB)")

    html = HTML_TEMPLATE
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  模板HTML: {OUTPUT_HTML} ({len(html) / 1024:.0f}KB)")
    print(f"生成完成")
    print(f"  数据: {len(hot_metrics)} 个概念, {len(subsector_data)} 个有细分, {len(stock_index)} 只股票可查")


# ============================================================
# HTML 模板
# ============================================================

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>涨停热点推演系统</title>
<script src="https://cdn.tailwindcss.com">
</script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:#f0f2f5;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#1a1a2e;padding-left:230px;padding-top:52px}
.banner{position:fixed;top:0;left:220px;right:0;z-index:45;background:linear-gradient(135deg,#1e3a5f,#2563eb);color:#fff;padding:8px 20px;display:flex;align-items:center;justify-content:space-between;box-shadow:0 2px 8px rgba(0,0,0,.15);height:44px}
.banner-title{font-size:14px;font-weight:600;display:flex;align-items:center;gap:8px}
.banner-info{font-size:11px;color:rgba(255,255,255,.65)}
.banner-btn{font-size:11px;padding:4px 14px;background:rgba(255,255,255,.15);border:1px solid rgba(255,255,255,.25);border-radius:6px;color:#fff;cursor:pointer;transition:all .2s;white-space:nowrap}
.banner-btn:hover{background:rgba(255,255,255,.25)}
.banner-btn:disabled{opacity:.5;cursor:not-allowed}
.progress-wrap{display:none;align-items:center;gap:8px}
.progress-bar-bg{width:160px;height:6px;background:rgba(255,255,255,.2);border-radius:3px;overflow:hidden}
.progress-bar-fill{height:100%;background:#facc15;border-radius:3px;transition:width .3s}
.progress-text{font-size:10px;color:rgba(255,255,255,.7);white-space:nowrap}
.card{background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:12px}
.trend-up{color:#22c55e}
.trend-down{color:#ef4444}
.trend-flat{color:#f59e0b}
.sector-header{cursor:pointer;user-select:none}
.sector-header:hover{background:#f8fafc}
.sub-sector{border-left:3px solid #e2e8f0;margin-left:12px;padding-left:12px;margin-bottom:8px}
.stock-chip{display:inline-block;background:#f1f5f9;border-radius:6px;padding:4px 10px;margin:2px;font-size:13px;cursor:pointer}
.stock-chip:hover{background:#dbeafe}
.stock-chip.limit-up{border:1px solid #fecaca;background:#fef2f2}
.stock-chip.limit-up:hover{background:#fecaca}
.recommend-chip{display:inline-block;background:#ecfdf5;border:1px solid #bbf7d0;border-radius:6px;padding:4px 10px;margin:2px;font-size:13px;color:#166534;cursor:pointer}
.recommend-chip:hover{background:#bbf7d0}
#search-box:focus{outline:none;box-shadow:0 0 0 3px rgba(59,130,246,.3)}
.stock-detail-card{background:#f8fafc;border-radius:8px;padding:12px;margin-bottom:8px}
.peer-chip{display:inline-block;background:#dbeafe;border-radius:4px;padding:2px 8px;margin:2px;font-size:12px;color:#1e40af;cursor:pointer}
.peer-chip:hover{background:#93c5fd}
.fade-in{animation:fadeIn .3s ease}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.sub-label{font-size:11px;color:#6b7280;display:block;line-height:1.2}
.concept-card-header{cursor:pointer;user-select:none}
.concept-card-header:hover{background:#f8fafc}
.sidebar{position:fixed;left:0;top:0;width:220px;height:100vh;background:linear-gradient(180deg,#1e293b,#0f172a);color:#e2e8f0;overflow-y:auto;z-index:40;padding:16px 0}
.sidebar::-webkit-scrollbar{width:4px}
.sidebar::-webkit-scrollbar-thumb{background:#475569;border-radius:2px}
.sidebar-title{padding:0 16px 12px;font-size:13px;font-weight:600;color:#94a3b8;border-bottom:1px solid #334155;margin-bottom:8px}
.sidebar-date{padding:6px 12px;cursor:pointer;font-size:13px;border-left:3px solid transparent;transition:all .15s;display:block;color:#cbd5e1;text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sidebar-date:hover{background:#1e293b;color:#fff}
.sidebar-date.active{background:#1e293b;color:#60a5fa;border-left-color:#60a5fa;font-weight:600}
.sidebar-concept{font-size:11px;padding:2px 16px 2px 28px;cursor:pointer;color:#64748b;transition:all .1s;display:block;text-decoration:none}
.sidebar-concept:hover{color:#94a3b8}
.sidebar-concept.active{color:#60a5fa}
.concept-arrow{transition:transform .2s;display:inline-block}
.concept-arrow.open{transform:rotate(90deg)}
.concept-body{overflow:hidden;transition:max-height .3s ease}
.no-subs{color:#9ca3af;font-size:12px;font-style:italic;padding:4px 0}
.aggregate-section{margin-top:32px;padding-top:24px;border-top:2px solid #e2e8f0}
.highlight-stock{box-shadow:0 0 0 3px #f59e0b,0 0 12px rgba(245,158,11,0.5)!important;position:relative;z-index:1;background:#fffbeb!important}
.kpl-kline-thumb{width:60px;height:24px;border-radius:3px;cursor:pointer;border:1px solid #e5e7eb;vertical-align:middle;margin-left:4px}
.kpl-kline-thumb:hover{border-color:#60a5fa;box-shadow:0 0 0 2px rgba(96,165,250,0.3)}
.kpl-concept-body{overflow:hidden;transition:max-height .3s ease}
.kpl-arrow{transition:transform .2s;display:inline-block}
.kpl-arrow.open{transform:rotate(90deg)}
</style>
</head>
<body>

<!-- 顶部Banner -->
<div class="banner">
  <div class="banner-title">
    涨停热点推演系统
    <span class="banner-info" id="banner-info"></span>
  </div>
  <div class="flex items-center gap-3">
    <div class="progress-wrap" id="progress-wrap">
      <div class="progress-bar-bg">
        <div class="progress-bar-fill" id="progress-fill"></div>
      </div>
      <span class="progress-text" id="progress-text">0%</span>
    </div>
    <button class="banner-btn" id="update-btn" onclick="triggerUpdate()">⟳ 更新数据</button>
  </div>
</div>

<!-- 左侧悬浮导航栏 -->
<nav class="sidebar" id="sidebar-nav">
  <div class="sidebar-title">📅 日期导航</div>
  <div style="padding:0 12px 8px;display:flex;gap:6px">
    <button class="text-[10px] px-2 py-0.5 rounded bg-gray-700 text-gray-300 hover:bg-gray-600 hover:text-white" onclick="expandAllSidebarDates()">全部展开</button>
    <button class="text-[10px] px-2 py-0.5 rounded bg-gray-700 text-gray-300 hover:bg-gray-600 hover:text-white" onclick="collapseAllSidebarDates()">全部折叠</button>
  </div>
  <div id="sidebar-dates"></div>
  <div style="margin-top:12px;border-top:1px solid #334155;padding-top:8px">
    <a class="sidebar-date" style="font-size:12px;color:#94a3b8" href="#aggregate-view" onclick="document.getElementById('aggregate-view').scrollIntoView({behavior:'smooth'})">📊 聚合视图</a>
  </div>
</nav>

<!-- 主内容 -->
<div class="max-w-6xl mx-auto px-4 py-6">
  <header class="flex items-center justify-between mb-6">
    <div>
      <p class="text-sm text-gray-500" id="header-info"></p>
    </div>
    <div class="relative w-80">
      <input id="search-box" type="text" placeholder="搜索股票或题材（算力、算力租赁、CPO...）" class="w-full px-4 py-2.5 border border-gray-200 rounded-xl bg-white text-sm shadow-sm" oninput="doSearch(this.value)">
      <div id="search-results" class="absolute top-full left-0 right-0 mt-1 bg-white rounded-xl shadow-lg border border-gray-100 max-h-96 overflow-y-auto hidden z-50"></div>
    </div>
  </header>

  <!-- 开盘啦全量概念（关注题材） -->
  <section class="mb-6">
    <h2 class="text-lg font-semibold text-gray-700 mb-2">
      关注题材
      <span class="text-sm font-normal text-gray-400 ml-1" id="kpl-concept-count"></span>
      <button class="text-sm font-normal text-blue-600 ml-2 hover:underline" onclick="expandAllKpl()">全量打开</button>
      <button class="text-sm font-normal text-blue-600 ml-2 hover:underline" onclick="collapseAllKpl()">全量折叠</button>
    </h2>
    <div id="kpl-concepts"></div>
  </section>

  <!-- 近15日热点题材生命周期 -->
  <section class="mb-6">
    <h2 class="text-lg font-semibold text-gray-700 mb-2">近15日热点题材周期</h2>
    <div class="flex gap-3 mb-3 text-xs flex-wrap">
      <span class="px-2 py-0.5 rounded-full" style="background:#d1fae5;color:#065f46">启动</span>
      <span class="px-2 py-0.5 rounded-full" style="background:#fef3c7;color:#92400e">上升</span>
      <span class="px-2 py-0.5 rounded-full" style="background:#fecaca;color:#991b1b">高潮</span>
      <span class="px-2 py-0.5 rounded-full" style="background:#f1f5f9;color:#64748b">退潮</span>
      <span class="px-2 py-0.5 rounded-full" style="background:#e9d5ff;color:#6b21a8">回流</span>
    </div>
    <div id="hot-cards" class="card !p-3"></div>
  </section>

  <!-- 每日热点（垂直布局） -->
  <section class="mb-6">
    <h2 class="text-lg font-semibold text-gray-700 mb-3">每日热点详情</h2>
    <div id="daily-sections"></div>
  </section>

  <!-- 15日热点板块·细分·股票（聚合） -->
  <section id="aggregate-view" class="aggregate-section">
    <h2 class="text-lg font-semibold text-gray-700 mb-3">
      15日热点板块·细分·股票（聚合）
      <span class="text-sm font-normal text-gray-400 ml-1" id="sector-count"></span>
      <button class="text-sm font-normal text-blue-600 ml-2 hover:underline" onclick="expandAll()">全部展开</button>
      <button class="text-sm font-normal text-blue-600 ml-2 hover:underline" onclick="collapseAll()">全部折叠</button>
    </h2>
    <div id="sector-list"></div>
  </section>
</div>

<!-- 股票详情弹窗 -->
<div id="stock-modal" class="fixed inset-0 bg-black/40 flex items-center justify-center z-[60] hidden" onclick="if(event.target===this)closeModal()">
  <div class="bg-white rounded-2xl w-full max-w-5xl max-h-[90vh] overflow-y-auto mx-4 p-6 fade-in">
    <div class="flex justify-between items-center mb-4">
      <div class="flex items-center gap-2">
        <button id="modal-prev" class="text-gray-400 hover:text-blue-600 text-xl px-2 py-1 rounded hover:bg-gray-100 hidden" onclick="navStock(-1)" title="上一个">◀</button>
        <h3 class="text-xl font-bold" id="modal-title"></h3>
        <button id="modal-next" class="text-gray-400 hover:text-blue-600 text-xl px-2 py-1 rounded hover:bg-gray-100 hidden" onclick="navStock(1)" title="下一个">▶</button>
        <span id="modal-nav-info" class="text-xs text-gray-400 ml-1 hidden"></span>
      </div>
      <button class="text-gray-400 hover:text-gray-600 text-2xl" onclick="closeModal()">&times;</button>
    </div>
    <div id="modal-body"></div>
  </div>
</div>

<!-- 概念结构树弹窗 -->
<div id="concept-modal" class="fixed inset-0 bg-black/40 flex items-center justify-center z-[55] hidden" onclick="if(event.target===this)closeConceptModal()">
  <div class="bg-white rounded-2xl w-full max-w-5xl max-h-[90vh] overflow-y-auto mx-4 p-6 fade-in">
    <div class="flex justify-between items-center mb-4">
      <h3 class="text-xl font-bold" id="concept-modal-title"></h3>
      <button class="text-gray-400 hover:text-gray-600 text-2xl" onclick="closeConceptModal()">&times;</button>
    </div>
    <div id="concept-modal-body"></div>
  </div>
</div>

<!-- 每日概念涨停详情弹窗 -->
<div id="day-concept-modal" class="fixed inset-0 bg-black/40 flex items-center justify-center z-[55] hidden" onclick="if(event.target===this)closeDayConceptModal()">
  <div class="bg-white rounded-2xl w-full max-w-5xl max-h-[85vh] overflow-y-auto mx-4 p-6 fade-in">
    <div class="flex justify-between items-center mb-4">
      <h3 class="text-xl font-bold" id="day-concept-modal-title"></h3>
      <button class="text-gray-400 hover:text-gray-600 text-2xl" onclick="closeDayConceptModal()">&times;</button>
    </div>
    <div id="day-concept-modal-body"></div>
  </div>
</div>

<script src="/limit_data/hot_data.js"></script>
<script>
const DATA = window.__DATA__;
const { top5, sectors, search_index, concept_search_index, stock_detail, stock_subsector_map, daily_sections, concept_tree, stock_name2code, daily_heatmap, date_range, total_stocks, generated_at, daily_chain_info, daily_dt_concepts, daily_zb_concepts } = DATA;

// 渲染头部
document.getElementById('header-info').textContent = `${date_range} · ${total_stocks}次涨停`;
document.getElementById('banner-info').textContent = `生成于 ${generated_at}`;

// 生命周期颜色映射
const stageColors = {
  '启动': { bg: '#d1fae5', text: '#065f46', border: '#6ee7b7', label: '启动' },
  '上升': { bg: '#fef3c7', text: '#92400e', border: '#fcd34d', label: '上升' },
  '高潮': { bg: '#fecaca', text: '#991b1b', border: '#fca5a5', label: '高潮' },
  '退潮': { bg: '#f1f5f9', text: '#64748b', border: '#cbd5e1', label: '退潮' },
  '回流': { bg: '#e9d5ff', text: '#6b21a8', border: '#d8b4fe', label: '回流' },
};

// 渲染每日热点题材热图（替换原top5卡片）
function renderHeatmap() {
  const c = document.getElementById('hot-cards');
  c.innerHTML = daily_heatmap.map(day => {
    const dayDate = new Date(day.date);
    const weekday = ['日','一','二','三','四','五','六'][dayDate.getDay()];
    const zbDay = daily_zb_concepts ? daily_zb_concepts.find(d => d.date_raw === day.date_raw) : null;
    const dtDay = daily_dt_concepts ? daily_dt_concepts.find(d => d.date_raw === day.date_raw) : null;
    return `
      <div class="mb-2 pb-2 border-b border-gray-100 last:border-0">
        <div class="flex items-start gap-2">
          <div class="text-xs text-gray-500 w-20 shrink-0 pt-1">${day.date}<br><span class="text-gray-400">周${weekday}</span></div>
          <div class="flex flex-wrap gap-1.5 flex-1">
            ${day.concepts.map(g => {
              const sc = stageColors[g.stage] || stageColors['持平'];
              return `<span class="inline-block text-xs px-2.5 py-1 rounded-full cursor-pointer hover:opacity-80 transition-opacity"
                style="background:${sc.bg};color:${sc.text};border:1px solid ${sc.border}"
                onclick="showDayConcept('${day.date_raw}','${g.name}')"
                title="${g.stage}: ${g.count}只涨停">
                ${g.name} ${g.count}
                <span style="font-size:10px;opacity:0.7">${sc.label}</span>
              </span>`;
            }).join('')}
          </div>
        </div>
        ${zbDay && zbDay.concepts && zbDay.concepts.length > 0 ? `
        <div class="flex items-start gap-2 mt-1.5">
          <div class="text-xs text-gray-400 w-20 shrink-0 pt-0.5"><span style="color:#d97706">炸板</span></div>
          <div class="flex flex-wrap gap-1.5 flex-1">
            ${zbDay.concepts.map(g => {
              const sc = stageColors[g.stage] || stageColors['持平'];
              return `<span class="inline-block text-xs px-2.5 py-1 rounded-full cursor-pointer hover:opacity-80 transition-opacity"
                style="background:#fffbeb;color:#92400e;border:1px solid #fcd34d"
                onclick="showPoolConcept(daily_zb_concepts,'${day.date_raw}','${g.name}','炸板')"
                title="${g.stage}: ${g.count}只炸板">
                ${g.name} ${g.count}
                <span style="font-size:10px;opacity:0.7">${sc.label}</span>
              </span>`;
            }).join('')}
          </div>
        </div>
        ` : ''}
        ${dtDay && dtDay.concepts && dtDay.concepts.length > 0 ? `
        <div class="flex items-start gap-2 mt-1.5">
          <div class="text-xs text-gray-400 w-20 shrink-0 pt-0.5"><span class="text-red-400">跌停</span></div>
          <div class="flex flex-wrap gap-1.5 flex-1">
            ${dtDay.concepts.map(g => {
              const sc = stageColors[g.stage] || stageColors['持平'];
              return `<span class="inline-block text-xs px-2.5 py-1 rounded-full cursor-pointer hover:opacity-80 transition-opacity"
                style="background:#fef2f2;color:#991b1b;border:1px solid #fecaca"
                onclick="showPoolConcept(daily_dt_concepts,'${day.date_raw}','${g.name}','跌停')"
                title="${g.stage}: ${g.count}只跌停">
                ${g.name} ${g.count}
                <span style="font-size:10px;opacity:0.7">${sc.label}</span>
              </span>`;
            }).join('')}
          </div>
        </div>
        ` : ''}
      </div>
    `;
  }).join('');
}
renderHeatmap();

// ============ 开盘啦全量概念（关注题材） ============
const kplConceptStates = {};
function renderKplConcepts() {
  const c = document.getElementById('kpl-concepts');
  const names = Object.keys(concept_tree).sort();
  document.getElementById('kpl-concept-count').textContent = `(${names.length}个概念)`;
  c.innerHTML = names.map(cname => `
    <div class="mb-3 border border-gray-100 rounded-lg overflow-hidden card !p-0">
      <div class="kpl-concept-header flex items-center justify-between px-3 py-2 bg-gray-50 cursor-pointer" onclick="toggleKplConcept('${cname}')">
        <div class="flex items-center gap-2">
          <span class="kpl-arrow" id="kparrow-${cname}">▶</span>
          <span class="font-semibold text-sm text-gray-700">${cname}</span>
          <span class="text-xs text-gray-400">${concept_tree[cname].subs.length}个细分 · ${concept_tree[cname].subs.reduce((a,s)=>a+s.sub_concepts.reduce((b,sc)=>b+sc.stocks.length,0),0)}只标的</span>
        </div>
      </div>
      <div id="kpbody-${cname}" class="kpl-concept-body" style="max-height:0;padding:0 12px">
        <div class="py-3">
          ${concept_tree[cname].subs.map(sub => `
            <div class="sub-sector">
              <div class="font-medium text-sm text-gray-600 mb-1">${sub.name} <span class="text-gray-400 text-xs">(${sub.sub_concepts.length}个子概念)</span></div>
              ${sub.sub_concepts.map(sc => `
                <div class="ml-3 mb-2">
                  <div class="text-xs font-medium text-gray-500 mb-1">▸ ${sc.name} <span class="text-gray-400">(${sc.stocks.length}只)</span></div>
                  <div class="flex flex-wrap items-center gap-1">
                    ${sc.stocks.map(s => `
                      <span class="stock-chip cursor-pointer hover:bg-blue-100 text-xs" onclick="showStock('${s.n}')" title="${s.c || ''}">
                        ${s.n}
                        ${s.c ? `<img class="kpl-kline-thumb" src="${sinaKlineImg(s.c)}" alt="K" onclick="event.stopPropagation();showStock('${s.n}')" loading="lazy">` : ''}
                      </span>
                    `).join('')}
                  </div>
                </div>
              `).join('')}
            </div>
          `).join('')}
        </div>
      </div>
    </div>
  `).join('');
}
renderKplConcepts();

function toggleKplConcept(cname) {
  const body = document.getElementById('kpbody-' + cname);
  const arrow = document.getElementById('kparrow-' + cname);
  const isOpen = kplConceptStates[cname] || false;
  if (isOpen) {
    body.style.maxHeight = '0';
    arrow.classList.remove('open');
    kplConceptStates[cname] = false;
  } else {
    body.style.maxHeight = 'none';
    const h = body.scrollHeight;
    body.style.maxHeight = h + 50 + 'px';
    arrow.classList.add('open');
    kplConceptStates[cname] = true;
  }
}

function expandAllKpl() {
  Object.keys(concept_tree).forEach(cname => {
    const body = document.getElementById('kpbody-' + cname);
    const arrow = document.getElementById('kparrow-' + cname);
    if (!body || !arrow) return;
    body.style.maxHeight = 'none';
    const h = body.scrollHeight;
    body.style.maxHeight = h + 50 + 'px';
    arrow.classList.add('open');
    kplConceptStates[cname] = true;
  });
}

function collapseAllKpl() {
  Object.keys(concept_tree).forEach(cname => {
    const body = document.getElementById('kpbody-' + cname);
    const arrow = document.getElementById('kparrow-' + cname);
    if (!body || !arrow) return;
    body.style.maxHeight = '0';
    arrow.classList.remove('open');
    kplConceptStates[cname] = false;
  });
}

// ============ 连板天梯渲染 ============
function parseBoardCount(tag) {
  if (!tag) return 1;
  // "3连板" → 3, "7天5板" → 5
  const lbMatch = tag.match(/(\d+)连板/);
  if (lbMatch) return parseInt(lbMatch[1], 10);
  const tbMatch = tag.match(/\d+天(\d+)板/);
  if (tbMatch) return parseInt(tbMatch[1], 10);
  return 1;
}

function renderChainLadder(stocks) {
  // 按连板数分组
  const groups = {};
  stocks.forEach(s => {
    const cnt = parseBoardCount(s.tag);
    if (!groups[cnt]) groups[cnt] = [];
    groups[cnt].push(s);
  });
  const levels = Object.keys(groups).map(Number).sort((a, b) => b - a);
  const maxCnt = levels[0] || 1;

  return levels.map(cnt => {
    const g = groups[cnt];
    const isLeader = cnt === maxCnt && cnt >= 4;
    const label = cnt === 1 ? '首板' : `${cnt}连板`;
    const ladderColor = cnt >= 5 ? '#dc2626' : cnt >= 4 ? '#ea580c' : cnt >= 3 ? '#d97706' : cnt >= 2 ? '#a16207' : '#78716c';
    return `
      <div class="flex items-start gap-2 py-1.5 ${isLeader ? 'bg-red-50/80 -mx-2 px-2 rounded-lg' : ''}">
        <div class="flex items-center gap-1 shrink-0" style="min-width:52px">
          <span class="text-xs font-bold" style="color:${ladderColor}">${label}</span>
          <span class="text-xs text-gray-400">(${g.length})</span>
        </div>
        <div class="flex flex-wrap gap-1 flex-1">
          ${g.map(s => {
            const tagParts = [];
            if (s.tag) tagParts.push(s.tag);
            if (s.status) tagParts.push(s.status);
            const tagStr = tagParts.join(' ');
            const isHighlight = cnt >= 3;
            return `<span class="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs cursor-pointer transition-all hover:shadow-sm ${isHighlight ? 'bg-white border font-medium' : 'bg-white/70 border'} ${isLeader ? 'border-red-200 hover:border-red-400' : 'border-amber-100 hover:border-amber-300'}"
              onclick="showStock('${s.n}')" title="${s.c}">
              ${s.n}
              ${tagStr ? `<span class="${cnt >= 4 ? 'text-red-500' : 'text-orange-500'} text-[10px] font-bold">${tagStr}</span>` : ''}
              ${s.concept ? `<span class="text-gray-400 text-[10px] ml-0.5">${s.concept}</span>` : ''}
            </span>`;
          }).join('')}
        </div>
      </div>
    `;
  }).join('');
}

// ============ 每日垂直布局 ============
const dailyContainer = document.getElementById('daily-sections');
function renderDailySections() {
  dailyContainer.innerHTML = daily_sections.map((day, di) => {
    const dateId = `day-${day.date_raw}`;
    // 收集该日所有概念名用于导航栏
    return `
      <div id="${dateId}" class="card fade-in" data-date-raw="${day.date_raw}">
        <div class="font-semibold text-base text-gray-700 mb-2 pb-2 border-b border-gray-100">📅 ${day.date}</div>
        ${daily_chain_info && daily_chain_info[day.date_raw] && daily_chain_info[day.date_raw].length > 0 ? `
          <div class="mb-3 p-3 bg-gradient-to-br from-amber-50 to-orange-50 rounded-lg border border-amber-200">
            <div class="text-xs font-medium text-amber-700 mb-2">🔥 连板天梯 (${daily_chain_info[day.date_raw].length}只)</div>
            ${renderChainLadder(daily_chain_info[day.date_raw])}
          </div>
        ` : ''}
        ${day.concepts.map((g, gi) => `
          <div class="mb-3 border border-gray-100 rounded-lg overflow-hidden">
            <div class="concept-card-header flex items-center justify-between px-3 py-2 bg-gray-50" onclick="toggleDailyConcept(${di},${gi})">
              <div class="flex items-center gap-2">
                <span class="concept-arrow" id="darrow-${di}-${gi}">▶</span>
                <span class="font-semibold text-sm cursor-pointer hover:text-blue-600" onclick="event.stopPropagation();showConcept('${g.name}')">${g.name}</span>
                <span class="text-xs text-gray-400">${g.count}只涨停</span>
                ${g.has_subs ? `<span class="text-xs ${g.matched_count > 0 ? 'text-green-600' : 'text-gray-400'}">(${g.matched_count}只匹配, ${g.unmatched_count}只其他)</span>` : ''}
                ${g.isOther ? '<span class="text-xs text-gray-300 ml-1">(其他)</span>' : ''}
              </div>
            </div>
            <div id="dbody-${di}-${gi}" class="concept-body" style="max-height:0;padding:0 12px">
              <div class="py-3">
                ${g.has_subs ? g.subs.map(sub => `
                  <div class="sub-sector">
                    <div class="font-medium text-sm text-gray-600 mb-1">${sub.name} <span class="text-gray-400 text-xs">(${sub.stocks.length}只涨停)</span></div>
                    ${sub.sub_concepts.map(sc => `
                      <div class="ml-3 mb-2">
                        <div class="text-xs font-medium text-gray-500 mb-1">▸ ${sc.name} <span class="text-gray-400">(${sc.stocks.length}只)</span></div>
                        <div class="flex flex-wrap items-center">
                          ${sc.stocks.map(s => `
                            <span class="stock-chip limit-up cursor-pointer hover:bg-red-100" onclick="showStock('${s.name}')" title="${s.ts_code}">
                              ${s.name}
                              ${s.max_chain > 1 ? ' <span class="text-red-500 font-bold">' + s.max_chain + '板</span>' : ''}
                              <span class="sub-label">${g.name} &gt; ${sub.name} &gt; ${sc.name}</span>
                            </span>
                          `).join('')}
                        </div>
                      </div>
                    `).join('')}
                    ${sub.recommend.length > 0 ? `
                      <div class="text-xs text-gray-500 mt-1 ml-3">★ 可关注: ${sub.recommend.map(r => `<span class="recommend-chip" onclick="showStock('${r}')">${r}<span class="sub-label">${g.name} &gt; ${sub.name}</span></span>`).join('')}</div>
                    ` : ''}
                  </div>
                `).join('') : '<div class="no-subs">暂无 KPL 细分映射</div>'}
                ${g.has_subs && g.unmatched_count > 0 ? `
                  <div class="mt-3 pt-3 border-t border-dashed border-gray-200">
                    <div class="flex items-center gap-2 mb-2.5">
                      <span class="inline-flex items-center px-2.5 py-0.5 rounded-full bg-gray-100 text-gray-500 text-xs font-medium border border-gray-200">
                        <span class="mr-1">◌</span> 未匹配KPL细分 (${g.unmatched_count}只)
                      </span>
                    </div>
                    <div class="flex flex-wrap gap-2">
                      ${g.unmatched_stocks.map(s => `
                        <span class="inline-flex flex-col px-3 py-1.5 rounded-lg bg-white border border-gray-100 hover:border-blue-200 hover:shadow-sm cursor-pointer transition-all text-xs" onclick="showStock('${s.n}')" title="${s.c}">
                          <span class="font-semibold text-blue-700">${s.n}</span>
                          <span class="text-gray-400 mt-0.5 leading-tight max-w-[220px] truncate">${s.l || '—'}</span>
                        </span>
                      `).join('')}
                    </div>
                  </div>
                ` : ''}
                ${!g.has_subs ? `
                  <div class="flex flex-col gap-1.5">
                    ${g.stocks.map(s => `
                      <div class="flex items-start gap-2 px-2 py-1.5 rounded-lg hover:bg-gray-100 cursor-pointer transition-colors" onclick="showStock('${s.n}')" title="${s.c}">
                        <span class="text-sm font-medium text-blue-700 whitespace-nowrap min-w-[5em]">${s.n}</span>
                        <span class="text-xs text-gray-500 leading-5">${s.l || '无说明'}</span>
                      </div>
                    `).join('')}
                  </div>
                ` : ''}
              </div>
            </div>
          </div>
        `).join('')}
      </div>
    `;
  }).join('');
}

// 每日概念折叠/展开
const dailyConceptStates = {};
function toggleDailyConcept(di, gi) {
  const body = document.getElementById(`dbody-${di}-${gi}`);
  const arrow = document.getElementById(`darrow-${di}-${gi}`);
  const key = `${di}-${gi}`;
  const isOpen = dailyConceptStates[key] || false;
  if (isOpen) {
    body.style.maxHeight = '0';
    body.style.padding = '0 12px';
    arrow.classList.remove('open');
    dailyConceptStates[key] = false;
  } else {
    // Temporarily remove max-height to get actual scrollHeight
    body.style.maxHeight = 'none';
    const h = body.scrollHeight;
    body.style.maxHeight = h + 50 + 'px';
    body.style.padding = '0 12px';
    arrow.classList.add('open');
    dailyConceptStates[key] = true;
  }
}

// ============ Sina K线工具函数 ============
function getSinaCode(ts_code) {
  if (!ts_code) return '';
  // 60xxx / 68xxx -> sh, 00xxx / 30xxx -> sz
  if (ts_code.startsWith('60') || ts_code.startsWith('68')) return 'sh' + ts_code.split('.')[0];
  if (ts_code.startsWith('00') || ts_code.startsWith('30')) return 'sz' + ts_code.split('.')[0];
  return 'sh' + ts_code.split('.')[0];
}
function getSinaTs() {
  return Math.floor(Date.now() / 10000);
}
function sinaKlineImg(ts_code) {
  const sc = getSinaCode(ts_code);
  const ts = getSinaTs();
  return `https://image.sinajs.cn/newchart/daily/n/${sc}.png?${ts}`;
}
function sinaMinImg(ts_code) {
  const sc = getSinaCode(ts_code);
  const ts = getSinaTs();
  return `https://image.sinajs.cn/newchart/min/n/${sc}.png?${ts}`;
}

renderDailySections();

// ============ 左侧导航栏 ============
// Sidebar expand/collapse state
const sidebarStates = {};

function renderSidebar() {
  const container = document.getElementById('sidebar-dates');
  container.innerHTML = daily_sections.map((day) => {
    const dateId = `day-${day.date_raw}`;
    const isOpen = sidebarStates[day.date_raw] !== false;
    // 按涨停数排序，其他放最后
    const sorted = [...day.concepts].sort((a, b) => {
      if (a.name === '其他') return 1;
      if (b.name === '其他') return -1;
      return (b.count || 0) - (a.count || 0);
    });
    return `
      <div class="sidebar-date-group">
        <a class="sidebar-date" href="#${dateId}" data-date-raw="${day.date_raw}"
          onclick="scrollToDay('${dateId}');event.stopPropagation();return false"
          title="点击跳转">
          <span class="text-xs text-gray-500 mr-1 cursor-pointer select-none" onclick="event.stopPropagation();toggleSidebarDate('${day.date_raw}')"
            style="display:inline-block;transition:transform .2s;transform:rotate(${isOpen ? '90' : '0'}deg)">▶</span>
          ${day.date}
          <span class="text-gray-500 text-[10px] ml-0.5">(${day.concepts.length}个)</span>
        </a>
        <div id="sbc-${day.date_raw}" style="${isOpen ? '' : 'display:none'}">
          ${sorted.map(g => `
            <a class="sidebar-concept" href="javascript:void(0)" data-concept="${g.name}" onclick="highlightDayConcept('${day.date_raw}','${g.name}')">
              ${g.name} <span class="text-gray-500 text-[10px]">${g.count || 0}</span>
            </a>
          `).join('')}
        </div>
      </div>
    `;
  }).join('');
}
renderSidebar();

function toggleSidebarDate(dateRaw) {
  sidebarStates[dateRaw] = sidebarStates[dateRaw] !== false ? false : true;
  renderSidebar();
}

function expandAllSidebarDates() {
  daily_sections.forEach(day => { sidebarStates[day.date_raw] = true; });
  renderSidebar();
}

function collapseAllSidebarDates() {
  daily_sections.forEach(day => { sidebarStates[day.date_raw] = false; });
  renderSidebar();
}

function scrollToDay(dateId) {
  const el = document.getElementById(dateId);
  if (el) el.scrollIntoView({behavior:'smooth', block:'start'});
}

// IntersectionObserver for sidebar active highlight
const dayObserver = new IntersectionObserver((entries) => {
  let bestEntry = null;
  entries.forEach(e => {
    if (e.isIntersecting && (!bestEntry || e.intersectionRatio > bestEntry.intersectionRatio)) {
      bestEntry = e;
    }
  });
  if (bestEntry) {
    const raw = bestEntry.target.dataset.dateRaw;
    document.querySelectorAll('.sidebar-date').forEach(el => {
      el.classList.toggle('active', el.dataset.dateRaw === raw);
    });
  }
}, { threshold: [0, 0.25, 0.5, 0.75, 1] });

daily_sections.forEach((day, i) => {
  // wait for DOM
  setTimeout(() => {
    const el = document.getElementById(`day-${day.date_raw}`);
    if (el) dayObserver.observe(el);
  }, 0);
});

// ============ 聚合视图：板块-细分-股票 ============
function renderSectors() {
  const c = document.getElementById('sector-list');
  document.getElementById('sector-count').textContent = `(${sectors.length}个概念)`;
  c.innerHTML = sectors.map((sec, si) => `
    <div id="sector-${sec.concept}" class="card fade-in">
      <div class="sector-header flex items-center justify-between py-1" onclick="toggleSector(${si})">
        <div class="flex items-center gap-3">
          <span class="text-lg transition-transform" id="arrow-${si}">▼</span>
          <span class="font-bold text-base cursor-pointer hover:text-blue-600" onclick="event.stopPropagation();showConcept('${sec.concept}')">${sec.concept}</span>
          <span class="text-sm text-gray-400">15天${sec.total}次涨停</span>
          ${sec.metrics ? `
            <span class="text-xs px-2 py-0.5 rounded-full ${sec.metrics.trend === 'up' ? 'bg-green-50 text-green-700' : sec.metrics.trend === 'down' ? 'bg-red-50 text-red-700' : 'bg-yellow-50 text-yellow-700'}">
              ${sec.metrics.trend === 'up' ? '升温' : sec.metrics.trend === 'down' ? '降温' : '持平'}
            </span>
          ` : ''}
        </div>
        <div class="text-xs text-gray-400">${sec.subs.length}个细分 · 最高${sec.metrics ? sec.metrics.max_chain + '板' : '-'}</div>
      </div>
      <div id="sector-body-${si}" class="mt-3 space-y-3">
        ${sec.subs.map(sub => `
          <div class="sub-sector">
            <div class="font-medium text-sm text-gray-600 mb-1">${sub.name} <span class="text-gray-400">(${sub.count}次)</span></div>
            <div class="flex flex-wrap items-center mb-1">
              ${sub.stocks.map(s => `
                <span class="stock-chip limit-up cursor-pointer hover:bg-red-100" onclick="showStock('${s.name}')" title="${s.name} ${s.ts_code}">
                  ${s.name}
                  ${s.max_chain > 1 ? ' <span class="text-red-500 font-bold">' + s.max_chain + '板</span>' : ''}
                </span>
              `).join('')}
            </div>
            ${sub.recommend.length > 0 ? `
              <div class="text-xs text-gray-500 mt-1">★ 可关注: ${sub.recommend.map(r => `<span class="recommend-chip" onclick="showStock('${r}')">${r}<span class="sub-label">${sec.concept} &gt; ${sub.name}</span></span>`).join('')}</div>
            ` : ''}
          </div>
        `).join('')}
      </div>
    </div>
  `).join('');
}
renderSectors();

function toggleSector(i) {
  const body = document.getElementById(`sector-body-${i}`);
  const arrow = document.getElementById(`arrow-${i}`);
  const isOpen = body.style.display !== 'none';
  body.style.display = isOpen ? 'none' : 'block';
  arrow.textContent = isOpen ? '▶' : '▼';
}

function expandAll() {
  sectors.forEach((_, i) => {
    const body = document.getElementById(`sector-body-${i}`);
    const arrow = document.getElementById(`arrow-${i}`);
    if (body) { body.style.display = 'block'; }
    if (arrow) { arrow.textContent = '▼'; }
  });
}
function collapseAll() {
  sectors.forEach((_, i) => {
    const body = document.getElementById(`sector-body-${i}`);
    const arrow = document.getElementById(`arrow-${i}`);
    if (body) { body.style.display = 'none'; }
    if (arrow) { arrow.textContent = '▶'; }
  });
}

// ============ 搜索 ============
let searchTimeout;
function doSearch(q) {
  clearTimeout(searchTimeout);
  const container = document.getElementById('search-results');
  if (!q || q.length < 1) { container.classList.add('hidden'); return; }
  q = q.toLowerCase();
  // 搜索股票
  const stockResults = search_index.filter(s => s.name.includes(q));
  // 搜索题材（概念/细分/子概念）
  const conceptResults = concept_search_index.filter(s =>
    s.name.toLowerCase().includes(q) || s.path.toLowerCase().includes(q)
  );
  if (stockResults.length === 0 && conceptResults.length === 0) {
    container.classList.add('hidden');
    return;
  }
  container.classList.remove('hidden');
  const showConcepts = conceptResults.slice(0, 8);
  const showStocks = stockResults.slice(0, 12 - showConcepts.length);
  container.innerHTML = '';
  // 题材结果
  if (showConcepts.length > 0) {
    const sec = document.createElement('div');
    sec.innerHTML = '<div class="px-4 py-1.5 text-[10px] font-semibold text-blue-600 bg-blue-50/50 uppercase tracking-wider">题材</div>';
    sec.innerHTML += showConcepts.map(s => {
      const typeLabel = {'概念':'📌','细分':'📂','子概念':'📎'}[s.type] || '📌';
      const info = s.type === '概念' ? `${s.subs_count}个细分` :
                   s.type === '细分' ? `${s.subs_count}个子概念` :
                   `${s.stock_count}只标的`;
      return `
      <div class="px-4 py-2 hover:bg-blue-50 cursor-pointer border-b border-gray-50 last:border-0 flex items-start gap-2"
        onclick="showConcept('${s.path.split(' > ')[0]}');document.getElementById('search-box').value='${s.name}';document.getElementById('search-results').classList.add('hidden')">
        <span class="text-xs mt-0.5">${typeLabel}</span>
        <div class="min-w-0 flex-1">
          <div class="font-medium text-sm">${s.name} <span class="text-[10px] text-gray-400 font-normal">${s.type}</span></div>
          <div class="text-xs text-gray-400 mt-0.5 truncate">${s.path} · ${info}</div>
        </div>
      </div>`;
    }).join('');
    container.appendChild(sec);
  }
  // 股票结果
  if (showStocks.length > 0) {
    const sec = document.createElement('div');
    sec.innerHTML = '<div class="px-4 py-1.5 text-[10px] font-semibold text-green-600 bg-green-50/50 uppercase tracking-wider">股票</div>';
    sec.innerHTML += showStocks.map(s => {
      const subInfo = stock_subsector_map[s.name] || {};
      const subLabels = Object.entries(subInfo).map(([concept, subs]) =>
        concept + ' > ' + subs.join(', ')
      ).join(' | ');
      return `
      <div class="px-4 py-2.5 hover:bg-blue-50 cursor-pointer border-b border-gray-50 last:border-0"
        onclick="showStock('${s.name}');document.getElementById('search-box').value='${s.name}';document.getElementById('search-results').classList.add('hidden')">
        <div class="font-medium text-sm">${s.name} <span class="text-gray-400 font-normal">${s.ts_code}</span></div>
        <div class="text-xs text-gray-400 mt-0.5">${s.concepts.slice(0,3).join(' · ')} · 出现${s.count}次</div>
        ${subLabels ? `<div class="text-xs text-blue-400 mt-0.5 truncate">${subLabels}</div>` : ''}
      </div>`;
    }).join('');
    container.appendChild(sec);
  }
}

// 关闭搜索
document.addEventListener('click', function(e) {
  if (!e.target.closest('#search-box') && !e.target.closest('#search-results')) {
    document.getElementById('search-results').classList.add('hidden');
  }
});

// ============ 股票详情弹窗 (含K线) ============
function showStock(name) {
  const modal = document.getElementById('stock-modal');
  const title = document.getElementById('modal-title');
  const body = document.getElementById('modal-body');
  const records = stock_detail[name];
  const subInfo = stock_subsector_map[name] || {};

  // 获取股票代码（可从 stock_detail 或 stock_name2code 获取）
  let code = '';
  if (records && records.length > 0) {
    code = records[0].ts_code;
  } else if (stock_name2code[name]) {
    code = stock_name2code[name];
  }
  title.textContent = name + (code ? ' ' + code : '');

  // 所有涉及概念
  let concepts = [];
  if (records) {
    concepts = [...new Set(records.map(r => r.concept))];
  }
  // 补充从 stock_subsector_map 获取的概念
  Object.keys(subInfo).forEach(c => {
    if (!concepts.includes(c)) concepts.push(c);
  });

  const subParts = Object.entries(subInfo).map(([cname, subs]) => ({
    concept: cname,
    subs: subs
  }));

  let html = '';
  // 概念 chips
  if (concepts.length > 0) {
    html += `
    <div class="mb-4">
      <span class="text-sm text-gray-500">涉及概念 (${concepts.length}个):</span>
      <div class="flex flex-wrap mt-1">
      ${concepts.map(c => {
        const subsForConcept = subInfo[c] || [];
        const subStr = subsForConcept.length > 0 ? ' (' + subsForConcept.join(' | ') + ')' : '';
        return `<span class="stock-chip hover:bg-blue-100 cursor-pointer" onclick="showConcept('${c}')">${c}${subStr}</span>`;
      }).join('')}
      </div>
    </div>`;
  }

  // 概念细分
  if (subParts.length > 0) {
    html += `
    <div class="mb-4 p-3 bg-blue-50 rounded-lg">
      <span class="text-sm font-medium text-blue-700">概念细分:</span>
      ${subParts.map(sp => sp.subs.map(path => `<div class="text-xs text-blue-600 mt-1" onclick="showConcept('${sp.concept}')" style="cursor:pointer">→ ${sp.concept} > ${path}</div>`).join('')).join('')}
    </div>`;
  }

  // 涨停记录 (仅当有记录时)
  if (records && records.length > 0) {
    html += `<div class="text-sm font-medium text-gray-500 mb-2">涨停记录 (${records.length}次):</div>`;
    html += records.map(r => `
      <div class="stock-detail-card fade-in">
        <div class="flex justify-between items-center">
          <div>
            <span class="font-semibold">${r.date}</span>
            <span class="stock-chip ml-2 cursor-pointer" onclick="showConcept('${r.concept}')">${r.concept}</span>
          </div>
        </div>
        <div class="text-xs text-gray-500 mt-1">${r.lu_desc}</div>
        ${r.peers.length > 0 ? `
          <div class="mt-1.5">
            <span class="text-xs text-gray-400">同板块涨停:</span>
            ${r.peers.map(p => `<span class="peer-chip" onclick="showStock('${p.name}')">${p.name}</span>`).join('')}
          </div>
        ` : ''}
      </div>
    `).join('');
  }

  // K线走势 (只要有代码就显示)
  if (code) {
    html += `
    <div class="mt-6 pt-4 border-t border-gray-200">
      <div class="text-sm font-medium text-gray-600 mb-3">K线走势</div>
      <div class="mb-3">
        <div class="text-xs text-gray-400 mb-1">日K (含MA5/10/20/60均线+成交量)</div>
        <img src="${sinaKlineImg(code)}" alt="日K" class="w-full border border-gray-100 rounded-lg" loading="lazy" onerror="this.style.display='none'" style="max-height:65vh;width:100%;object-fit:contain;background:#fff">
      </div>
      <div>
        <div class="text-xs text-gray-400 mb-1">分时图 (黄线均价)</div>
        <img src="${sinaMinImg(code)}" alt="分时" class="w-full border border-gray-100 rounded-lg" loading="lazy" onerror="this.style.display='none'" style="max-height:45vh;width:100%;object-fit:contain;background:#fff">
      </div>
    </div>`;
  }

  body.innerHTML = html || '<div class="text-gray-400">暂无数据</div>';
  modal.classList.remove('hidden');

  // 更新导航按钮
  updateNavButtons(name);
}
function closeModal() {
  document.getElementById('stock-modal').classList.add('hidden');
}

// ============ 股票弹窗上下翻页导航 ============
const _stockNavNames = [];

function buildStockNavList() {
  const names = [];
  const seen = new Set();
  // 1. 按概念树顺序（关注题材 - 与页面显示顺序一致）
  Object.values(concept_tree).forEach(tree => {
    tree.subs.forEach(sub => {
      sub.sub_concepts.forEach(sc => {
        sc.stocks.forEach(s => {
          if (!seen.has(s.n)) { seen.add(s.n); names.push(s.n); }
        });
      });
    });
  });
  // 2. 按每日顺序补充（每日热点详情中的股票）
  daily_sections.forEach(day => {
    day.concepts.forEach(g => {
      (g.stocks || []).forEach(s => {
        if (!seen.has(s.n)) { seen.add(s.n); names.push(s.n); }
      });
      if (g.has_subs) {
        g.subs.forEach(sub => {
          sub.sub_concepts.forEach(sc => {
            sc.stocks.forEach(s => {
              if (!seen.has(s.name)) { seen.add(s.name); names.push(s.name); }
            });
          });
        });
      }
    });
  });
  // 3. 补充 search_index 中剩余的
  search_index.forEach(s => {
    if (!seen.has(s.name)) { seen.add(s.name); names.push(s.name); }
  });
  _stockNavNames.length = 0;
  _stockNavNames.push(...names);
}
buildStockNavList();

function updateNavButtons(name) {
  const prevBtn = document.getElementById('modal-prev');
  const nextBtn = document.getElementById('modal-next');
  const info = document.getElementById('modal-nav-info');
  const idx = _stockNavNames.indexOf(name);
  if (idx >= 0 && _stockNavNames.length > 1) {
    prevBtn.classList.remove('hidden');
    nextBtn.classList.remove('hidden');
    info.classList.remove('hidden');
    info.textContent = `${idx + 1} / ${_stockNavNames.length}`;
  } else {
    prevBtn.classList.add('hidden');
    nextBtn.classList.add('hidden');
    info.classList.add('hidden');
  }
}

function navStock(dir) {
  const title = document.getElementById('modal-title');
  const currentName = title.textContent.split(' ')[0]; // "中大力德 002896.SZ" -> "中大力德"
  const idx = _stockNavNames.indexOf(currentName);
  if (idx < 0 || _stockNavNames.length === 0) return;
  let newIdx = (idx + dir + _stockNavNames.length) % _stockNavNames.length;
  showStock(_stockNavNames[newIdx]);
}

// ============ 概念结构树弹窗 ============
function showConcept(cname) {
  const modal = document.getElementById('concept-modal');
  const title = document.getElementById('concept-modal-title');
  const body = document.getElementById('concept-modal-body');
  const tree = concept_tree[cname];
  if (!tree) {
    title.textContent = cname;
    body.innerHTML = '<div class="text-gray-400">暂无 KPL 细分映射数据</div>';
    modal.classList.remove('hidden');
    return;
  }
  title.textContent = cname + ' 结构树';
  body.innerHTML = tree.subs.map(sub => `
    <div class="mb-3 border border-gray-100 rounded-lg overflow-hidden">
      <div class="px-3 py-2 bg-gray-50 font-medium text-sm text-gray-600">${sub.name}</div>
      ${sub.sub_concepts.map(sc => `
        <div class="ml-3 pl-3 py-2 border-l-2 border-gray-100">
          <div class="text-xs font-medium text-gray-500 mb-1">▸ ${sc.name} <span class="text-gray-400">(${sc.stocks.length}只)</span></div>
          <div class="flex flex-wrap">
            ${sc.stocks.map(s => `
              <span class="stock-chip cursor-pointer hover:bg-blue-100" onclick="event.stopPropagation();showStock('${s.n}')" title="${s.c}">
                ${s.n}
                <span class="sub-label">${cname} &gt; ${sub.name} &gt; ${sc.name}</span>
              </span>
            `).join('')}
          </div>
        </div>
      `).join('')}
    </div>
  `).join('');
  modal.classList.remove('hidden');
}
function closeConceptModal() {
  document.getElementById('concept-modal').classList.add('hidden');
}

// ============ 热图点击→每日高亮 ============
function highlightDayConcept(dateRaw, conceptName) {
  // 清除之前的高亮
  document.querySelectorAll('.highlight-stock').forEach(el => {
    el.classList.remove('highlight-stock');
  });

  // 滚动到目标日
  const dayEl = document.getElementById('day-' + dateRaw);
  if (!dayEl) return;
  dayEl.scrollIntoView({behavior: 'smooth', block: 'start'});

  // 在 daily_sections 数据中查找 indices
  let di = -1, gi = -1;
  for (let i = 0; i < daily_sections.length; i++) {
    if (daily_sections[i].date_raw === dateRaw) { di = i; break; }
  }
  if (di === -1) return;
  for (let j = 0; j < daily_sections[di].concepts.length; j++) {
    if (daily_sections[di].concepts[j].name === conceptName) { gi = j; break; }
  }
  if (gi === -1) return;

  // 展开概念卡片
  const arrow = document.getElementById('darrow-' + di + '-' + gi);
  const body = document.getElementById('dbody-' + di + '-' + gi);
  if (!arrow || !body) return;

  const key = di + '-' + gi;
  const isOpen = dailyConceptStates[key] || false;
  if (!isOpen) {
    body.style.maxHeight = 'none';
    const h = body.scrollHeight;
    body.style.maxHeight = h + 50 + 'px';
    arrow.classList.add('open');
    dailyConceptStates[key] = true;
  }

  // 高亮该概念下的所有股票 chip
  setTimeout(() => {
    body.querySelectorAll('.stock-chip').forEach(chip => {
      chip.classList.add('highlight-stock');
    });
  }, 350);
}

// ============ 每日概念涨停详情弹窗（热图点击） ============
// ============ 池数据详情弹窗通用状态（用于炸板/跌停内K线翻页） ============
let _poolCtx = { stocks: [], currentIdx: 0, label: '' };

function showDayConcept(dateRaw, conceptName) {
  const modal = document.getElementById('day-concept-modal');
  const title = document.getElementById('day-concept-modal-title');
  const body = document.getElementById('day-concept-modal-body');

  // 在 daily_heatmap 中查找
  let dayData = null, conceptData = null;
  for (const day of daily_heatmap) {
    if (day.date_raw === dateRaw) {
      dayData = day;
      for (const g of day.concepts) {
        if (g.name === conceptName) {
          conceptData = g;
          break;
        }
      }
      break;
    }
  }
  if (!conceptData || !conceptData.stocks) {
    body.innerHTML = '<div class="text-gray-400 py-8 text-center">暂无股票数据</div>';
    modal.classList.remove('hidden');
    return;
  }

  // 阶段标签加到弹框标题
  const stageColor = stageColors[conceptData.stage] || {};
  const stageBadge = stageColor.label ? `<span class="ml-2 text-xs px-2 py-0.5 rounded-full" style="background:${stageColor.bg};color:${stageColor.text};border:1px solid ${stageColor.border}">${stageColor.label}</span>` : '';
  title.innerHTML = `${dayData.date} · ${conceptName} (${conceptData.count}只涨停)${stageBadge}`;

  // 按涨停时间排序（早->晚），无时间的放最后
  const stocks = [...conceptData.stocks].sort((a, b) => {
    if (!a.t && !b.t) return 0;
    if (!a.t) return 1;
    if (!b.t) return -1;
    return a.t.localeCompare(b.t);
  });

  body.innerHTML = `
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead>
          <tr class="bg-gray-50 text-left text-xs text-gray-500 uppercase">
            <th class="px-3 py-2 w-8">#</th>
            <th class="px-3 py-2">股票名称</th>
            <th class="px-3 py-2">代码</th>
            <th class="px-3 py-2">涨停时间</th>
            <th class="px-3 py-2">涨停原因</th>
            <th class="px-3 py-2">标签</th>
            <th class="px-3 py-2 text-right">封单量(手)</th>
            <th class="px-3 py-2 text-right">封单金额(亿)</th>
          </tr>
        </thead>
        <tbody>
          ${stocks.map((s, i) => {
            const orderNum = s.o ? parseFloat(s.o).toLocaleString() : '';
            const amountYi = s.a ? (parseFloat(s.a) / 1e8).toFixed(3) : '';
            const tagParts = [];
            if (s.k) tagParts.push(s.k);
            if (s.u) tagParts.push(s.u);
            const tagStr = tagParts.length > 0 ? tagParts.join(' ') : '-';
            return `
              <tr class="border-t border-gray-50 hover:bg-blue-50/50 ${i % 2 === 0 ? 'bg-white' : 'bg-gray-50/30'}">
                <td class="px-2 py-2 text-gray-400 text-xs whitespace-nowrap">${i + 1}</td>
                <td class="px-2 py-2 whitespace-nowrap">
                  <span class="font-medium text-blue-700 cursor-pointer hover:underline text-sm" onclick="closeDayConceptModal();setTimeout(()=>showStock('${s.n}'),100)">${s.n}</span>
                </td>
                <td class="px-2 py-2 text-gray-500 font-mono text-xs whitespace-nowrap">${s.c}</td>
                <td class="px-2 py-2 font-mono text-xs whitespace-nowrap ${s.t ? 'text-gray-700 font-medium' : 'text-gray-300'}">${s.t || '-'}</td>
                <td class="px-2 py-2 text-gray-600 whitespace-nowrap max-w-[200px] overflow-hidden text-ellipsis" title="${(s.d || '').replace(/"/g,'&quot;')}">${s.d || '-'}</td>
                <td class="px-2 py-2 text-xs whitespace-nowrap ${tagParts.length > 0 ? 'text-orange-600 font-medium' : 'text-gray-300'}">${tagStr}</td>
                <td class="px-2 py-2 text-right font-mono text-xs whitespace-nowrap ${orderNum ? 'text-red-600 font-medium' : 'text-gray-300'}">${orderNum ? orderNum + '手' : '-'}</td>
                <td class="px-2 py-2 text-right font-mono text-xs whitespace-nowrap ${amountYi ? 'text-red-600 font-medium' : 'text-gray-300'}">${amountYi || '-'}</td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
    <div class="mt-3 text-xs text-gray-400 flex items-center gap-4">
      <span>总计 ${stocks.length} 只涨停</span>
      <span>单击股票名可查看详情</span>
    </div>`;

  modal.classList.remove('hidden');
}

// ============ 池数据（炸板/跌停）概念详情弹窗（含K线翻页） ============
function showPoolConcept(dataArr, dateRaw, conceptName, label) {
  const modal = document.getElementById('day-concept-modal');
  const title = document.getElementById('day-concept-modal-title');
  const body = document.getElementById('day-concept-modal-body');

  let dayData = null, conceptData = null;
  for (const day of dataArr) {
    if (day.date_raw === dateRaw) {
      dayData = day;
      for (const g of day.concepts) {
        if (g.name === conceptName) {
          conceptData = g;
          break;
        }
      }
      break;
    }
  }
  if (!conceptData || !conceptData.stocks) {
    body.innerHTML = '<div class="text-gray-400 py-8 text-center">暂无股票数据</div>';
    modal.classList.remove('hidden');
    return;
  }

  // 保存上下文用于翻页
  _poolCtx.stocks = conceptData.stocks;
  _poolCtx.currentIdx = -1;
  _poolCtx.label = label;

  title.innerHTML = `${dayData.date} · ${conceptName} (${conceptData.count}只${label})`;
  renderPoolTable(label);
  modal.classList.remove('hidden');
}

function renderPoolTable(label) {
  const body = document.getElementById('day-concept-modal-body');
  const stocks = _poolCtx.stocks;
  body.innerHTML = `
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead>
          <tr class="bg-gray-50 text-left text-xs text-gray-500 uppercase">
            <th class="px-3 py-2 w-8">#</th>
            <th class="px-3 py-2">股票名称</th>
            <th class="px-3 py-2">代码</th>
            <th class="px-3 py-2">操作</th>
          </tr>
        </thead>
        <tbody>
          ${stocks.map((s, i) => {
            return `
              <tr class="border-t border-gray-50 hover:bg-blue-50/50 ${i % 2 === 0 ? 'bg-white' : 'bg-gray-50/30'}">
                <td class="px-3 py-2.5 text-gray-400 text-xs">${i + 1}</td>
                <td class="px-3 py-2.5">
                  <span class="font-medium text-blue-700 cursor-pointer hover:underline" onclick="showPoolStockDetail(${i})">${s.n}</span>
                </td>
                <td class="px-3 py-2.5 text-gray-500 font-mono text-xs">${s.c}</td>
                <td class="px-3 py-2.5">
                  <button class="text-xs px-2 py-1 bg-blue-50 text-blue-600 rounded hover:bg-blue-100" onclick="showPoolStockDetail(${i})">查看K线</button>
                </td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
    <div class="mt-3 text-xs text-gray-400">
      <span>总计 ${stocks.length} 只${label} · 单击"查看K线"查看走势 · 使用 ◀▶ 翻页</span>
    </div>`;
}

function showPoolStockDetail(idx) {
  const body = document.getElementById('day-concept-modal-body');
  const s = _poolCtx.stocks[idx];
  if (!s) return;
  _poolCtx.currentIdx = idx;

  const code = s.c;
  const prevDisabled = idx === 0;
  const nextDisabled = idx === _poolCtx.stocks.length - 1;

  body.innerHTML = `
    <div class="flex items-center gap-2 mb-4">
      <button class="text-gray-400 hover:text-blue-600 text-xl px-2 py-1 rounded hover:bg-gray-100 ${prevDisabled ? 'opacity-30 pointer-events-none' : ''}"
        onclick="showPoolStockDetail(${idx - 1})" title="上一个">◀</button>
      <span class="font-semibold text-lg">${s.n} <span class="text-gray-400 font-mono text-sm">${code}</span></span>
      <button class="text-gray-400 hover:text-blue-600 text-xl px-2 py-1 rounded hover:bg-gray-100 ${nextDisabled ? 'opacity-30 pointer-events-none' : ''}"
        onclick="showPoolStockDetail(${idx + 1})" title="下一个">▶</button>
      <span class="text-xs text-gray-400">${idx + 1} / ${_poolCtx.stocks.length}</span>
      <button class="ml-auto text-xs px-3 py-1.5 bg-gray-100 text-gray-600 rounded hover:bg-gray-200" onclick="renderPoolTable(_poolCtx.label)">返回列表</button>
    </div>
    ${code ? `
    <div class="mb-3">
      <div class="text-xs text-gray-400 mb-1">日K (含MA5/10/20/60均线+成交量)</div>
      <img src="${sinaKlineImg(code)}" alt="日K" class="w-full border border-gray-100 rounded-lg" loading="lazy" onerror="this.style.display='none'" style="max-height:65vh;width:100%;object-fit:contain;background:#fff">
    </div>
    <div>
      <div class="text-xs text-gray-400 mb-1">分时图 (黄线均价)</div>
      <img src="${sinaMinImg(code)}" alt="分时" class="w-full border border-gray-100 rounded-lg" loading="lazy" onerror="this.style.display='none'" style="max-height:45vh;width:100%;object-fit:contain;background:#fff">
    </div>
    ` : '<div class="text-gray-400">暂无代码</div>'}
  `;
}

function closeDayConceptModal() {
  document.getElementById('day-concept-modal').classList.add('hidden');
}

// ============ 更新数据 ============
let _updateSource = null;
function triggerUpdate() {
  const btn = document.getElementById('update-btn');
  const wrap = document.getElementById('progress-wrap');
  const fill = document.getElementById('progress-fill');
  const ptext = document.getElementById('progress-text');
  if (_updateSource) { _updateSource.close(); _updateSource = null; }
  btn.disabled = true;
  btn.textContent = '⟳ 更新中...';
  wrap.style.display = 'flex';
  fill.style.width = '0%';
  ptext.textContent = '0%';

  _updateSource = new EventSource('/update');
  _updateSource.onmessage = function(e) {
    try {
      const data = JSON.parse(e.data);
      if (data.pct) {
        fill.style.width = data.pct + '%';
        ptext.textContent = data.pct + '%';
      }
      if (data.msg) {
        ptext.textContent = data.msg;
      }
      if (data.done) {
        _updateSource.close();
        _updateSource = null;
        btn.disabled = false;
        btn.textContent = '⟳ 更新数据';
        wrap.style.display = 'none';
        if (data.done === 'reload') {
          location.reload();
        }
      }
      if (data.error) {
        _updateSource.close();
        _updateSource = null;
        btn.disabled = false;
        btn.textContent = '⟳ 更新数据';
        wrap.style.display = 'none';
        ptext.textContent = '失败: ' + data.error;
        setTimeout(() => { ptext.textContent = '0%'; }, 3000);
      }
    } catch(e) {}
  };
  _updateSource.onerror = function() {
    _updateSource.close();
    _updateSource = null;
    btn.disabled = false;
    btn.textContent = '⟳ 更新数据';
    wrap.style.display = 'none';
    ptext.textContent = '连接失败';
    setTimeout(() => { ptext.textContent = '0%'; }, 3000);
  };
}
</script>
</body>
</html>"""


# ============================================================
# HTTP 服务模式 (支持热更新)
# ============================================================

def run_generate_with_progress():
    """执行生成流程，yield (pct, msg) 进度信息"""
    yield (5, "加载数据...")
    hot_data = load_ranking(RANKING_JSON)
    pool_rows, pool_by_date = load_pool_csv(POOL_CSV)
    kpl_data = load_kpl(KPL_JSON)
    ths_data = load_ths(THS_JSON)
    yield (10, f"涨停池: {len(pool_rows)}条")

    st_before = sum(1 for r in pool_rows if is_st_stock(r["name"]))
    pool_rows = filter_st_from_rows(pool_rows)
    hot_data = filter_st_from_hot_data(hot_data)
    yield (15, f"过滤ST: {st_before}条, 剩余{len(pool_rows)}条")

    lianban_data = filter_st_from_rows(load_lianban(LIANBAN_JSON))
    dieting_data = filter_st_from_rows(load_dieting(DIETING_JSON))
    zhaban_data = filter_st_from_rows(load_zhaban(ZHUABAN_JSON))
    yield (20, "加载连扳/跌停/炸板池")

    ztfp_map = load_ztfp_classification("ztfp")
    yield (25, f"ztfp覆盖{len(ztfp_map)}只")
    if ztfp_map:
        moved = reclassify_hot_data(hot_data, ztfp_map)
        yield (30, f"ztfp重新分类{moved}只")

    broad_moved = reclassify_broad_concepts(hot_data)
    yield (35, f"宽泛概念归入其他{broad_moved}只")

    stock_stats = compute_stock_stats(pool_rows)
    yield (40, f"连板统计: {len(stock_stats)}只")

    hot_metrics = compute_hot_metrics(hot_data, pool_rows, stock_stats)
    yield (50, f"热点概念: {len(hot_metrics)}个")

    cat_subs = build_concept_to_subsectors(kpl_data)
    yield (60, f"KPL映射: {len(cat_subs)}个概念")

    stock_subsector_map = build_stock_subsector_map(cat_subs, hot_data)
    yield (70, f"细分标注: {len(stock_subsector_map)}只")

    subsector_data = compute_subsector_stats(hot_data, cat_subs, stock_stats)
    yield (80, f"细分热度: {len(subsector_data)}个")

    stock_index = build_stock_index(hot_data, pool_rows, stock_stats)
    yield (85, f"查询索引: {len(stock_index)}只")

    stock_name2code = build_stock_name2code(pool_rows, kpl_data, ths_data)
    yield (90, f"代码映射: {len(stock_name2code)}只")

    generate_html(hot_metrics, subsector_data, stock_index, hot_data,
                  stock_subsector_map, cat_subs, stock_stats, stock_name2code, pool_by_date,
                  lianban_data=lianban_data, dieting_data=dieting_data, zhaban_data=zhaban_data,
                  ztfp_map=ztfp_map)
    yield (100, "生成完成 ✓")


def serve(port=8899, host="127.0.0.1"):
    """启动 HTTP 服务"""
    import http.server
    import socketserver
    import urllib.parse
    import threading
    import time
    import os

    PORT = port
    HOST = host
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    class UpdateHandler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("", "/"):
                self.send_response(302)
                self.send_header("Location", "/limit_data/hot_analysis.html")
                self.end_headers()
                return
            if parsed.path == "/update":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Connection", "keep-alive")
                self.end_headers()

                def do_update():
                    try:
                        for pct, msg in run_generate_with_progress():
                            data = json.dumps({"pct": pct, "msg": msg})
                            try:
                                self.wfile.write(f"data: {data}\n\n".encode())
                                self.wfile.flush()
                            except BrokenPipeError:
                                return
                            time.sleep(0.1)
                        # 完成
                        try:
                            final = json.dumps({"done": "reload"})
                            self.wfile.write(f"data: {final}\n\n".encode())
                            self.wfile.flush()
                        except BrokenPipeError:
                            pass
                    except Exception as ex:
                        try:
                            err = json.dumps({"error": str(ex)})
                            self.wfile.write(f"data: {err}\n\n".encode())
                            self.wfile.flush()
                        except BrokenPipeError:
                            pass

                t = threading.Thread(target=do_update, daemon=True)
                t.start()
                return
            return super().do_GET()

        def log_message(self, format, *args):
            if "/update" not in str(args):
                super().log_message(format, *args)

    os.chdir(script_dir)
    print(f"\n🌐 服务启动: http://{HOST}:{PORT}")
    print(f"   打开浏览器访问即可查看热点页面")
    print(f"   点击右上角「更新数据」按钮可重新生成数据\n")
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((HOST, PORT), UpdateHandler) as httpd:
        httpd.serve_forever()


# ============================================================
# 主入口
# ============================================================

def main():
    print("加载数据...")
    hot_data = load_ranking(RANKING_JSON)
    pool_rows, pool_by_date = load_pool_csv(POOL_CSV)
    kpl_data = load_kpl(KPL_JSON)
    ths_data = load_ths(THS_JSON)
    print(f"  排名数据: {len(hot_data)} 天 ({hot_data[0]['date']} ~ {hot_data[-1]['date']})")
    print(f"  涨停池: {len(pool_rows)} 条")

    # 过滤 ST 股票
    st_before = sum(1 for r in pool_rows if is_st_stock(r["name"]))
    pool_rows = filter_st_from_rows(pool_rows)
    hot_data = filter_st_from_hot_data(hot_data)
    print(f"  过滤 ST: {st_before} 条, 剩余: {len(pool_rows)} 条, 剩余天数: {len(hot_data)}")

    print("加载连扳池/跌停池/炸板池...")
    lianban_data = filter_st_from_rows(load_lianban(LIANBAN_JSON))
    dieting_data = filter_st_from_rows(load_dieting(DIETING_JSON))
    zhaban_data = filter_st_from_rows(load_zhaban(ZHUABAN_JSON))
    print(f"  连扳池: {len(lianban_data)} 条, 跌停池: {len(dieting_data)} 条, 炸板池: {len(zhaban_data)} 条")

    print("加载 ztfp 复盘分类...")
    ztfp_map = load_ztfp_classification("ztfp")
    print(f"  ztfp 覆盖 {len(ztfp_map)} 只股票的最近概念归属")
    if ztfp_map:
        moved = reclassify_hot_data(hot_data, ztfp_map)
        if moved > 0:
            print(f"  ztfp 重新分类: {moved} 只股票")

    broad_moved = reclassify_broad_concepts(hot_data)
    if broad_moved > 0:
        print(f"  宽泛概念归入其他: {broad_moved} 只股票")

    print("计算连板统计...")
    stock_stats = compute_stock_stats(pool_rows)
    print(f"  覆盖股票: {len(stock_stats)} 只")

    print("计算热点指标...")
    hot_metrics = compute_hot_metrics(hot_data, pool_rows, stock_stats)
    print(f"  热点概念: {len(hot_metrics)} 个")

    print("构建 KPL 概念→细分映射...")
    cat_subs = build_concept_to_subsectors(kpl_data)
    print(f"  覆盖 {len(cat_subs)} 个合并概念, {sum(len(v) for v in cat_subs.values())} 个细分")

    print("构建股票→细分反向映射...")
    stock_subsector_map = build_stock_subsector_map(cat_subs, hot_data)
    print(f"  {len(stock_subsector_map)} 只股票有细分标注")

    print("计算 KPL 细分热度...")
    subsector_data = compute_subsector_stats(hot_data, cat_subs, stock_stats)
    print(f"  有细分映射: {len(subsector_data)} 个概念")

    print("构建股票查询索引...")
    stock_index = build_stock_index(hot_data, pool_rows, stock_stats)
    print(f"  可查询: {len(stock_index)} 只股票")

    print("构建股票名→代码映射...")
    stock_name2code = build_stock_name2code(pool_rows, kpl_data, ths_data)
    print(f"  覆盖 {len(stock_name2code)} 只股票")

    print("生成 HTML...")
    generate_html(hot_metrics, subsector_data, stock_index, hot_data,
                  stock_subsector_map, cat_subs, stock_stats, stock_name2code, pool_by_date,
                  lianban_data=lianban_data, dieting_data=dieting_data, zhaban_data=zhaban_data,
                  ztfp_map=ztfp_map)


if __name__ == "__main__":
    import sys
    if "--serve" in sys.argv:
        # 解析 --port N 和 --host X.X.X.X
        port = 8899
        host = "127.0.0.1"
        args = sys.argv[1:]
        for i, a in enumerate(args):
            if a == "--port" and i + 1 < len(args):
                port = int(args[i + 1])
            elif a == "--host" and i + 1 < len(args):
                host = args[i + 1]
        serve(port=port, host=host)
    else:
        main()
