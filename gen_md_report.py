"""
从 daily_concept_ranking.json 生成 Markdown 报告
"""
import json
from datetime import datetime

INPUT = "limit_data/daily_concept_ranking.json"
OUTPUT = "limit_data/涨停概念归类报告.md"

# 过滤掉宽泛无意义的"概念"
BORING_CONCEPTS = {"融资融券", "沪股通", "深股通", "ST板块", "新股与次新股", "核准制次新股"}

# 日期格式转换: 20260422 → 2026-04-22
def fmt_date(s):
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"

def gen_md():
    with open(INPUT, "r", encoding="utf-8") as f:
        data = json.load(f)

    lines = []
    lines.append("# 涨停概念归类日报")
    lines.append("")
    lines.append(f"> 数据范围: {fmt_date(data[0]['date'])} ~ {fmt_date(data[-1]['date'])}，共 {len(data)} 个交易日")
    lines.append(f"> 数据来源: Tushare limit_list_ths(涨停池) + 同花顺概念成分股(385个概念)")
    lines.append(f"> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")

    total_all = sum(
        sum(hc["count"] for hc in day["hot_concepts"]) + day.get("other", {}).get("count", 0)
        for day in data
    )
    lines.append(f"**总计**: 2879条涨停记录，约{total_all}条股票-概念归属")
    lines.append("")

    for day in data:
        date_str = fmt_date(day["date"])
        lines.append(f"---")
        lines.append("")
        lines.append(f"## {date_str}")
        lines.append("")

        # 筛选有意义的概念
        meaningful = [
            hc for hc in day["hot_concepts"]
            if hc["concept"] not in BORING_CONCEPTS
        ]

        if not meaningful:
            lines.append("*无有意义题材*")
            lines.append("")
            continue

        for hc in meaningful:
            concept = hc["concept"]
            count = hc["count"]
            stocks = hc["stocks"]

            lines.append(f"### {concept} ({count}只)")
            lines.append("")

            for s in stocks:
                lu = s["lu_desc"]
                desc = f" — {lu}" if lu else ""
                lines.append(f"- **{s['name']}** `{s['ts_code']}`{desc}")

            lines.append("")

        # 其他概念（按概念分组展示）
        other = day.get("other")
        if other and other["count"]:
            lines.append(f"### 其他 ({other['count']}只)")
            lines.append("")
            for og in other.get("groups", []):
                names = [f"**{s['name']}** `{s['ts_code']}`" for s in og["stocks"]]
                lines.append(f"- **{og['concept']}** ({og['count']}只): {', '.join(names)}")
                lines.append("")
            for s in other.get("unmatched", []):
                lu = s.get("lu_desc", "")
                desc = f" — {lu}" if lu else ""
                lines.append(f"- **{s['name']}** `{s['ts_code']}`{desc} (未匹配)")
                lines.append("")

    # 写入
    md = "\n".join(lines)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"生成完成: {OUTPUT}")
    print(f"总行数: {len(lines)}")

if __name__ == "__main__":
    gen_md()
