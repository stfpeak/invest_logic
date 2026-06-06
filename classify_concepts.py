"""
涨停池热点板块归类（同花顺概念版）
- 从 lu_desc 提取关键词匹配同花顺概念
- 相似概念合并, 宽泛概念过滤
- 每天最多 10 个热点分类, 其余归入"其他"
"""

import json
import re
import pandas as pd
from collections import defaultdict

LIMIT_UP_CSV = "limit_data/涨停池.csv"
THS_JSON = "concept/ths_kpl.json"  # THS + KPL 补充后
KPL_JSON = "concept/kpl_concept_stock.json"
OUTPUT_JSON = "limit_data/daily_concept_ranking.json"
OUTPUT_MD = "limit_data/涨停概念归类报告.md"

# ============================================================
# 配置
# ============================================================

# 宽泛概念 → 过滤
BROAD_CONCEPTS = {
    "国企改革", "央企国企改革", "国资改革", "地方国企改革",
    "ST板块",
    "融资融券", "沪股通", "深股通",
    "新股与次新股", "核准制次新股",
    "创投", "专精特新",
    "一带一路", "西部大开发",
    "人民币贬值受益", "军工", "军工概念",
    "股权转让(并购重组)", "跨境电商", "粤港澳大湾区",
    "摘帽",
}

# 相似概念合并
CONCEPT_MERGE = {
    "机器人概念": "机器人", "人形机器人": "机器人", "矿山机器人": "机器人",
    "减速器": "机器人", "工业互联网": "机器人",
    "东数西算(算力)": "算力", "算力租赁": "算力", "数据中心": "算力",
    "边缘计算": "算力", "云计算": "算力",
    "芯片概念": "芯片半导体", "存储芯片": "芯片半导体", "先进封装": "芯片半导体",
    "MCU芯片": "芯片半导体", "汽车芯片": "芯片半导体", "半导体": "芯片半导体",
    "光刻机": "芯片半导体",
    "光伏概念": "光伏", "光伏建筑一体化": "光伏", "HJT电池": "光伏",
    "TOPCon电池": "光伏", "光伏": "光伏",
    "绿色电力": "电力", "智能电网": "电力", "特高压": "电力",
    "充电桩": "电力", "风电": "电力", "核电": "电力", "电力改革": "电力",
    "新能源汽车": "汽车", "无人驾驶": "汽车", "比亚迪概念": "汽车",
    "特斯拉概念": "汽车", "车联网(车路协同)": "汽车",
    "锂电池概念": "电池锂电", "钠离子电池": "电池锂电", "钒电池": "电池锂电",
    "固态电池": "电池锂电", "磷酸铁锂": "电池锂电", "盐湖提锂": "电池锂电",
    "锂矿": "电池锂电",
    "氢能源": "氢能", "燃料电池": "氢能",
    "光纤概念": "光纤光缆", "光纤": "光纤光缆",
    "储能": "储能",
    "DeepSeek概念": "AI应用", "人工智能": "AI应用", "AIGC概念": "AI应用",
    "AI语料": "AI应用", "AI医疗": "AI应用", "AI眼镜": "AI应用",
    "AI手机": "AI应用", "AI PC": "AI应用", "AI智能体": "AI应用",
    "5G": "5G/6G", "6G概念": "5G/6G",
    "商业航天": "商业航天", "卫星导航": "商业航天", "大飞机": "商业航天",
    "军工": "商业航天",  # 部分军工其实也是商业航天
    "华为概念": "华为概念",
    "消费电子概念": "消费电子",
    "创新药": "医药", "医疗器械概念": "医药", "中药概念": "医药",
    "生物医药": "医药", "化学制药": "医药",
    "煤炭概念": "煤炭",
    "白酒概念": "大消费", "猪肉": "大消费", "食品饮料": "大消费",
    "预制菜": "大消费", "旅游概念": "大消费", "免税概念": "大消费",
    "跨境电商": "大消费", "无人零售": "大消费", "新零售": "大消费",
    "国企改革": "国企改革",
    "网络游戏": "网络游戏", "云游戏": "网络游戏", "手机游戏": "网络游戏",
}

MAX_CATEGORIES = 10  # 每天最多 10 个分类


# ============================================================
# 加载同花顺数据
# ============================================================

def load_ths(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    data = raw.get("forward", {})

    code_to_concepts = defaultdict(list)
    for cname, stocks in data.items():
        for s in stocks:
            code_to_concepts[s["code"]].append(cname)
    return code_to_concepts, list(data.keys()), data


def ts_code_to_ccode(ts_code):
    code_part, market = ts_code.split(".")
    if market.lower() == "sz":
        num = code_part.lstrip("0") or "0"
    else:
        num = code_part
    return f"{market.lower()}{num}"


def build_ths_matcher(concept_names):
    """构建关键词→概念名映射"""
    # 常见后缀, 用于生成更短的关键词别名
    COMMON_SUFFIXES = ["概念", "板块", "材料", "行业", "产业", "业务", "产品", "技术", "服务"]
    kw_map = defaultdict(list)
    for name in concept_names:
        kw_map[name].append(name)
        # 剥离常见后缀(最少保留2个字符)
        for sfx in COMMON_SUFFIXES:
            if name.endswith(sfx):
                stem = name[:-len(sfx)]
                if stem and len(stem) >= 2:
                    kw_map[stem].append(name)
        # 括号内容
        parens = re.findall(r'[（(].*?[）)]', name)
        for p in parens:
            inner = p[1:-1]
            if inner:
                kw_map[inner].append(name)
    return kw_map


# ============================================================
# KPL 层级知识 → 概念合并映射
# ============================================================

# KPL 大类 → 合并后的短名（与 CONCEPT_MERGE 风格一致）
KPL_CAT_MAP = {
    "一、锂电池材料": "电池锂电",
    "二、商业航天": "商业航天",
    "三、国产芯片概念": "芯片半导体",
    "四、AI 硬件": "算力",
    "五、固态电池概念": "固态电池",
    "六、锂矿": "电池锂电",
    "七、电力": "电力",
    "八、人形机器人": "机器人",
    "九、半导体设备": "芯片半导体",
    "十、光通信设备": "光纤光缆",
    "十一、储能概念": "储能",
    "十二、半导体材料": "芯片半导体",
    "十三、大厂算力梳理": "算力",
    "十四、光刻机概念": "光刻机概念",
    "十五、液冷服务器": "液冷服务器",
    "十六、可控核聚变": "可控核聚变",
    "十七、半导体存储器": "芯片半导体",
    "十八、玻璃基板": "玻璃基板",
    "十九、光纤": "光纤光缆",
    "二十、光伏": "光伏",
    "二十一、卫星互联网": "商业航天",
    "二十二、军工": "军工",
    "二十三、小金属": "小金属",
    "二十四、稀土永磁": "稀土永磁",
    "二十五、脑机接口": "脑机接口",
    "二十六、消费概念": "大消费",
    "二十七、创新药": "医药",
    "二十八、地产链": "地产链",
    "二十九、物理 AI": "AI应用",
    "三十、一体化电感": "一体化电感",
    "三十一、工业母机": "工业母机",
}


def build_kpl_merge(kpl_path, ths_raw, merge_overrides):
    """
    利用 KPL 层级知识，自动推断 THS 概念应合并到哪个大类。

    原理: 对每个 THS 概念，看其成分股在 KPL 中分布在哪个大类，
    如果高度集中在某个大类，则认为该概念属于该大类的子概念。

    返回: {ths_concept_name: merged_category_name}
    merge_overrides 中的映射优先级更高，不会被覆盖。
    """
    with open(kpl_path, "r", encoding="utf-8") as f:
        kpl_data = json.load(f)

    # 股票名称 → 所属 KPL 大类(合并后短名)
    sname_to_cats = defaultdict(set)
    for cat_raw, subs in kpl_data.items():
        if cat_raw not in KPL_CAT_MAP:
            continue
        cat_clean = KPL_CAT_MAP[cat_raw]
        for sub, concepts in subs.items():
            for c in concepts:
                for sn in c["标的"]:
                    sname_to_cats[sn].add(cat_clean)

    # 对每个 THS 概念，分析成分股的 KPL 大类分布
    kpl_merge = {}
    for cname, stocks in ths_raw.items():
        # 跳过宽泛概念
        if cname in BROAD_CONCEPTS:
            continue
        # 已被手动覆盖的，不自动推断
        if cname in merge_overrides:
            continue

        cat_counts = defaultdict(int)
        for s in stocks:
            name = s["name"]
            if name in sname_to_cats:
                for cat in sname_to_cats[name]:
                    cat_counts[cat] += 1

        if not cat_counts:
            continue

        total = len(stocks)
        sorted_cats = sorted(cat_counts.items(), key=lambda x: -x[1])
        top_cat, top_count = sorted_cats[0]

        # 阈值: 至少 25% 的股票集中在同一 KPL 大类, 且至少有 3 只
        if top_count >= 3 and top_count / total >= 0.25:
            # 避免 "自己合并到自己"（概念名 == 大类名）
            if top_cat != cname:
                kpl_merge[cname] = top_cat

    print(f"  KPL 自动推断: {len(kpl_merge)} 个概念映射")
    return kpl_merge


# ============================================================
# 主逻辑
# ============================================================

def main():
    print("加载同花顺概念数据...")
    ths_code_to_concepts, ths_names, ths_raw = load_ths(THS_JSON)
    ths_kw_map = build_ths_matcher(ths_names)
    # 概念→股票列表
    concept_stocks = defaultdict(set)
    for cname, stocks in ths_raw.items():
        for s in stocks:
            code = s["code"]
            concept_stocks[cname].add(code)
    print(f"  概念: {len(ths_names)} 个")

    print("加载 KPL 概念层级（用于推断概念归属）...")
    kpl_merge = build_kpl_merge(KPL_JSON, ths_raw, CONCEPT_MERGE)
    # 合并: 手动 CONCEPT_MERGE 优先级 > KPL 自动推断
    combined_merge = {**kpl_merge, **CONCEPT_MERGE}
    print(f"  合并后共 {len(combined_merge)} 个概念映射")

    print("加载涨停池数据...")
    df = pd.read_csv(LIMIT_UP_CSV)
    df["trade_date"] = df["trade_date"].astype(str)
    print(f"  记录: {len(df)} 条, {df['trade_date'].nunique()} 天")

    output = []

    for date in sorted(df["trade_date"].unique()):
        day_df = df[df["trade_date"] == date]

        # ---- 第一步: 匹配概念 ----
        stock_concepts = []  # [{ts_code, name, lu_desc, concepts}]

        for _, row in day_df.iterrows():
            ts_code = row["ts_code"]
            stock_name = row["name"]
            lu_desc = row["lu_desc"] if pd.notna(row["lu_desc"]) else ""

            # 股票所属的所有同花顺概念
            ccode = ts_code_to_ccode(ts_code)
            stock_concept_set = set(ths_code_to_concepts.get(ccode, []))

            keywords = [k.strip() for k in lu_desc.split("+") if k.strip()] if lu_desc else []
            matched = set()

            for kw in keywords:
                if len(kw) <= 1:
                    continue
                for alias, real_names in ths_kw_map.items():
                    if kw == alias or kw in alias or alias in kw:
                        for rn in real_names:
                            if rn in stock_concept_set:
                                matched.add(rn)

            # 宽松兜底: 严格匹配未命中时, 允许关键词→别名匹配(不检查股票是否在概念中)
            # 处理"参股PEEK"(股票不在PEEK材料概念中但关键词明显指向它) 等情形
            if not matched:
                for kw in keywords:
                    if len(kw) <= 1:
                        continue
                    for alias, real_names in ths_kw_map.items():
                        if kw == alias or kw in alias or alias in kw:
                            for rn in real_names:
                                if rn not in BROAD_CONCEPTS:
                                    matched.add(rn)

            stock_concepts.append({
                "ts_code": ts_code,
                "name": stock_name,
                "lu_desc": lu_desc,
                "concepts": list(matched),
            })

        # ---- 第二步: 过滤+合并 ----
        # 每只股票 → 候选合并概念列表
        stock_merged = []  # [{info, candidates: [合并后概念]}]
        for sc in stock_concepts:
            cand = set()
            for rc in sc["concepts"]:
                if rc in BROAD_CONCEPTS:
                    continue
                cand.add(combined_merge.get(rc, rc))
            stock_merged.append({
                "info": sc,
                "candidates": list(cand),
            })

        # 统计每个合并概念今天的候选热度
        merged_heat = defaultdict(int)
        for sm in stock_merged:
            for c in sm["candidates"]:
                merged_heat[c] += 1

        # 每股选一个最佳概念（热度最高的）
        merged_concept_stocks = defaultdict(list)
        unassigned = []
        for sm in stock_merged:
            if sm["candidates"]:
                best = max(sm["candidates"], key=lambda c: (merged_heat[c], c))
                merged_concept_stocks[best].append({
                    "ts_code": sm["info"]["ts_code"],
                    "name": sm["info"]["name"],
                    "lu_desc": sm["info"]["lu_desc"],
                })
            else:
                unassigned.append(sm["info"])

        # ---- 第三步: 尝试为未匹配的股票找归属 ----
        # 检查它们是否属于某个已有热点的 THS 概念
        # 先收集目前已有的热点概念
        hot_concepts = set(merged_concept_stocks.keys())

        # 对未匹配的股票, 检查其所属的 THS 概念中哪个在已有热点中
        still_unassigned = []
        for sc in unassigned:
            ts_code = sc["ts_code"]
            ccode = ts_code_to_ccode(ts_code)
            stock_concept_set = set(ths_code_to_concepts.get(ccode, []))

            # 找该股票所属概念中, 哪些是今天的热点
            found = False
            for hc in sorted(hot_concepts, key=lambda c: -len(merged_concept_stocks.get(c, []))):
                # 检查该股票是否属于这个合并后的概念
                # 需要查原始 THS 概念名
                for ths_c in stock_concept_set:
                    merged_c = combined_merge.get(ths_c, ths_c)
                    if merged_c == hc and ths_c not in BROAD_CONCEPTS:
                        merged_concept_stocks[hc].append({
                            "ts_code": sc["ts_code"],
                            "name": sc["name"],
                            "lu_desc": sc["lu_desc"],
                        })
                        found = True
                        break
                if found:
                    break
            if not found:
                still_unassigned.append(sc)

        # ---- 第四步: 取 Top 10, 其余归入"其他" ----
        sorted_concepts = sorted(
            merged_concept_stocks.items(),
            key=lambda x: (-len(x[1]), x[0])
        )

        main_groups = []
        other_groups = []
        for i, (concept, stocks) in enumerate(sorted_concepts):
            group = {
                "concept": concept,
                "count": len(stocks),
                "stocks": stocks,
            }
            if i < MAX_CATEGORIES:
                main_groups.append(group)
            else:
                other_groups.append(group)

        # 完全未匹配的股票
        unmatched_stocks = []
        for sc in still_unassigned:
            unmatched_stocks.append({
                "ts_code": sc["ts_code"],
                "name": sc["name"],
                "lu_desc": sc["lu_desc"],
            })

        day_output = {
            "date": date,
            "hot_concepts": main_groups,
        }
        if other_groups or unmatched_stocks:
            other = {"count": 0}
            if other_groups:
                other["groups"] = other_groups
                other["count"] += sum(g["count"] for g in other_groups)
            if unmatched_stocks:
                other["unmatched"] = unmatched_stocks
                other["count"] += len(unmatched_stocks)
            day_output["other"] = other

        output.append(day_output)

        # 打印
        desc = ", ".join(f"{g['concept']}({g['count']})" for g in main_groups[:8])
        o = day_output.get("other", {})
        extra = f" | 其他({o['count']})" if o else ""
        print(f"  {date}: {desc}{extra}")

    # ---- 保存 ----
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\nJSON: {OUTPUT_JSON}")

    gen_markdown(output, OUTPUT_MD)
    print(f"Markdown: {OUTPUT_MD}")
    print("完成!")


# ============================================================
# Markdown 生成
# ============================================================

def gen_markdown(data, path):
    lines = []
    lines.append("# A股涨停热点板块日报")
    lines.append("")
    s = data[0]['date']; e = data[-1]['date']
    lines.append(f"> 数据范围: {s[:4]}-{s[4:6]}-{s[6:]} ~ {e[:4]}-{e[4:6]}-{e[6:]} | 共 {len(data)} 个交易日")
    lines.append(f"> 分类: 同花顺概念(KPL补充), 相似概念合并, 每天展示 Top {MAX_CATEGORIES} 热点板块")
    lines.append("")
    lines.append("## 目录")
    lines.append("")
    for day in data:
        d = day["date"]
        label = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        top = ", ".join(g['concept'] for g in day['hot_concepts'][:5])
        other = day.get("other", {})
        o = f" + 其他({other['count']})" if other else ""
        lines.append(f"- [{label}](#{label}) — {top}{o}")
    lines.append("")

    for day in data:
        d = day["date"]
        label = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        lines.append("---")
        lines.append("")
        lines.append(f"## {label}")
        lines.append("")

        for g in day["hot_concepts"]:
            lines.append(f"### {g['concept']} ({g['count']}只)")
            lines.append("")
            for s in g["stocks"]:
                lu = s["lu_desc"]
                desc = f" — {lu}" if lu else ""
                lines.append(f"- **{s['name']}** `{s['ts_code']}`{desc}")
            lines.append("")

        other = day.get("other")
        if other and other["count"]:
            lines.append(f"### 其他 ({other['count']}只)")
            lines.append("")
            for og in other.get("groups", []):
                names = [f"**{s['name']}** `{s['ts_code']}`" for s in og["stocks"]]
                lines.append(f"- **{og['concept']}** ({og['count']}只): {', '.join(names)}")
                lines.append("")
            for s in other.get("unmatched", []):
                lu = s["lu_desc"]
                desc = f" — {lu}" if lu else ""
                lines.append(f"- **{s['name']}** `{s['ts_code']}`{desc} (未匹配)")
                lines.append("")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
