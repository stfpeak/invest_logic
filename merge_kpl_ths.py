"""
利用 KPL 层级知识补充同花顺概念成分股。

思路:
1. THS 概念有 385 个, 各含一批股票(按代码)
2. KPL 有 31 个大类, 各含一批股票(按名称)
3. 对每个 THS 概念, 通过 KPL 股票分布推断它属于哪个 KPL 大类
4. 把该 KPL 大类下的其他股票也补充进这个 THS 概念
5. 生成 ths_kpl.json, 格式与 ths_concept_stock.json 兼容

用法: python merge_kpl_ths.py
输出: concept/ths_kpl.json
"""

import json
from collections import defaultdict

THS_JSON = "concept/ths_concept_stock.json"
KPL_JSON = "concept/kpl_concept_stock.json"
OUTPUT = "concept/ths_kpl.json"

# 宽泛概念 → 过滤(不处理)
BROAD_CONCEPTS = {
    "国企改革", "央企国企改革", "国资改革", "地方国企改革",
    "ST板块",
    "融资融券", "沪股通", "深股通",
    "新股与次新股", "核准制次新股",
    "创投", "专精特新",
    "一带一路", "西部大开发",
    "人民币贬值受益", "军工", "军工概念",
    "股权转让(并购重组)", "跨境电商", "粤港澳大湾区",
}

# KPL 大类 → 合并后的短名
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

# 手动概念合并映射(与 classify_concepts.py 保持一致)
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
    "DeepSeek概念": "AI应用", "人工智能": "AI应用",
    "AIGC概念": "AI应用", "AI语料": "AI应用", "AI医疗": "AI应用",
    "AI眼镜": "AI应用", "AI手机": "AI应用", "AI PC": "AI应用",
    "AI智能体": "AI应用",
    "5G": "5G/6G", "6G概念": "5G/6G",
    "商业航天": "商业航天", "卫星导航": "商业航天", "大飞机": "商业航天",
    "军工": "商业航天",
    "华为概念": "华为概念", "消费电子概念": "消费电子",
    "创新药": "医药", "医疗器械概念": "医药", "中药概念": "医药",
    "生物医药": "医药", "化学制药": "医药",
    "煤炭概念": "煤炭",
    "白酒概念": "大消费", "猪肉": "大消费", "食品饮料": "大消费",
    "预制菜": "大消费", "旅游概念": "大消费", "免税概念": "大消费",
    "跨境电商": "大消费",
    "国企改革": "国企改革",
    "网络游戏": "网络游戏", "云游戏": "网络游戏", "手机游戏": "网络游戏",
}


def build_stock_code_map(ths_raw):
    """从同花顺数据构建 股票名称 → 股票代码 映射"""
    name_to_code = {}
    for cname, stocks in ths_raw.items():
        for s in stocks:
            name = s["name"]
            code = s["code"]
            if name not in name_to_code:
                name_to_code[name] = code
    return name_to_code


def build_kpl_subcat_stocks(kpl_data):
    """
    构建 (KPL大类合并名, 细分) → {股票名集合}
    保留细分层级, 这样补充时更精确
    """
    subcat_stocks = defaultdict(set)  # (merged_cat, subcat_name) → {stock_name}
    for cat_raw, subs in kpl_data.items():
        if cat_raw not in KPL_CAT_MAP:
            continue
        cat_clean = KPL_CAT_MAP[cat_raw]
        for sub, concepts in subs.items():
            key = (cat_clean, sub)
            for c in concepts:
                for sn in c["标的"]:
                    subcat_stocks[key].add(sn)
    return subcat_stocks


def infer_ths_concept_categories(ths_raw, kpl_data):
    """
    对每个 THS 概念, 推断其对应的 KPL 大类(合并后短名)。
    与 classify_concepts.py 中的 build_kpl_merge 逻辑一致。

    返回: {ths_concept_name: merged_category_name}
    """
    # 股票名称 → 所属 KPL 大类
    sname_to_cats = defaultdict(set)
    for cat_raw, subs in kpl_data.items():
        if cat_raw not in KPL_CAT_MAP:
            continue
        cat_clean = KPL_CAT_MAP[cat_raw]
        for sub, concepts in subs.items():
            for c in concepts:
                for sn in c["标的"]:
                    sname_to_cats[sn].add(cat_clean)

    result = {}
    for cname, stocks in ths_raw.items():
        if cname in BROAD_CONCEPTS:
            continue
        # 优先使用手动映射
        if cname in CONCEPT_MERGE:
            target = CONCEPT_MERGE[cname]
            if target != cname:  # 不是自己映射自己
                result[cname] = target
            continue

        # 自动推断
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
        if top_count >= 3 and top_count / total >= 0.25 and top_cat != cname:
            result[cname] = top_cat

    return result


def main():
    print("加载同花顺概念数据...")
    with open(THS_JSON, "r", encoding="utf-8") as f:
        ths_raw = json.load(f)["forward"]
    print(f"  概念: {len(ths_raw)} 个")

    print("加载开盘啦 KPL 数据...")
    with open(KPL_JSON, "r", encoding="utf-8") as f:
        kpl_data = json.load(f)
    print(f"  大类: {len(kpl_data)} 个")

    # 1. 股票名称 → 代码 映射
    print("构建股票名称→代码映射...")
    name_to_code = build_stock_code_map(ths_raw)
    print(f"  覆盖: {len(name_to_code)} 个不同股票")

    # 2. KPL (大类,细分) → 股票名集合
    print("构建 KPL 细分层→股票集合...")
    subcat_stocks = build_kpl_subcat_stocks(kpl_data)
    # 聚合: 每组(大类,细分) 按大类分组
    cat_subcat_groups = defaultdict(list)
    for (cat, sub), stocks in subcat_stocks.items():
        cat_subcat_groups[cat].append((sub, stocks))
    print(f"  细分层数: {len(subcat_stocks)}, 覆盖大类: {len(cat_subcat_groups)}")

    # 3. THS 概念 → KPL 大类
    print("推断 THS 概念对应的 KPL 大类...")
    ths_to_cat = infer_ths_concept_categories(ths_raw, kpl_data)
    print(f"  匹配: {len(ths_to_cat)} 个概念")

    # 4. 补充股票(按细分层匹配)
    #    对每个 THS 概念: 找到其所属大类下重叠度最高的细分
    #    只从这些细分中补充股票
    print("补充成分股(细分层匹配)...")
    output = {}
    added_stats = {}
    for cname, stocks in sorted(ths_raw.items()):
        existing_codes = {s["code"] for s in stocks}
        existing_names = {s["name"] for s in stocks}

        target_cat = ths_to_cat.get(cname)

        # 构建最终股票列表(原始顺序+去重)
        seen = set()
        final_stocks = []
        for s in stocks:
            if s["code"] not in seen:
                seen.add(s["code"])
                final_stocks.append(s)

        # 找匹配的细分, 补充股票
        if target_cat and target_cat in cat_subcat_groups:
            subcat_overlap = []
            for sub, sub_names in cat_subcat_groups[target_cat]:
                overlap = len(existing_names & sub_names)
                if overlap >= 2:
                    subcat_overlap.append((sub, sub_names, overlap))

            subcat_overlap.sort(key=lambda x: -x[2])

            added = 0
            for sub, sub_names, _ in subcat_overlap[:3]:  # 最多取 top 3 细分
                new_names = sub_names - existing_names
                for new_name in sorted(new_names):
                    code = name_to_code.get(new_name)
                    if code and code not in seen:
                        seen.add(code)
                        final_stocks.append({"name": new_name, "code": code})
                        added += 1

            if added:
                added_stats[cname] = added

        output[cname] = final_stocks

    # 5. 统计
    total_added = sum(added_stats.values())
    print(f"\n补充统计: {len(added_stats)} 个概念补充了股票, 共 {total_added} 条")
    print(f"\n补充最多的概念:")
    for cname, cnt in sorted(added_stats.items(), key=lambda x: -x[1])[:20]:
        orig = len(ths_raw[cname])
        new = len(output[cname])
        print(f"  {cname}: {orig} → {new} (+{cnt})")

    # 6. 保存
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"forward": output}, f, ensure_ascii=False, indent=2)
    print(f"\n输出: {OUTPUT}")
    print(f"完成!")


if __name__ == "__main__":
    main()
