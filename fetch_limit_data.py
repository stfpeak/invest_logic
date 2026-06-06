"""
获取近30个交易日 Tushare 涨跌停榜单数据
接口: limit_list_ths
包含: 涨停池、连扳池、冲刺涨停、炸板池、跌停池
"""

import os
import json
import time
import pandas as pd
from datetime import datetime, timedelta

import tushare as ts

# ========== 配置 ==========
TOKEN = "c202ff9b9f4106c0f21ca6c5bd44932e3a23c0d665c091a1791ff89f"
TRADE_CALENDAR_PATH = "trade_calendar_2026.json"
OUTPUT_DIR = "limit_data"
TRADING_DAYS_COUNT = 30  # 近30个交易日

# 五种池子类型
POOL_TYPES = ["涨停池", "连扳池", "冲刺涨停", "炸板池", "跌停池"]

# 全部输出字段（按文档顺序）
ALL_FIELDS = [
    "trade_date", "ts_code", "name", "price", "pct_chg", "open_num",
    "lu_desc", "limit_type", "tag", "status",
    "first_lu_time", "last_lu_time", "first_ld_time", "last_ld_time",
    "limit_order", "limit_amount", "turnover_rate", "free_float",
    "lu_limit_order", "limit_up_suc_rate", "turnover",
    "rise_rate", "sum_float", "market_type"
]

# ========== 初始化 ==========
ts.set_token(TOKEN)
pro = ts.pro_api()

os.makedirs(OUTPUT_DIR, exist_ok=True)


def load_trade_calendar(path: str) -> list:
    """加载交易日历文件，返回交易日列表（已排序）"""
    with open(path, "r", encoding="utf-8") as f:
        dates = json.load(f)
    dates.sort()
    return dates


def get_last_n_trading_days(dates: list, n: int) -> list:
    """获取最近 n 个交易日（按日期排序，从前到后）"""
    today = datetime.now().strftime("%Y-%m-%d")
    # 过滤掉未来日期
    valid_dates = [d for d in dates if d <= today]
    return valid_dates[-n:]


def to_tushare_date(date_str: str) -> str:
    """将 YYYY-MM-DD 格式转为 YYYYMMDD"""
    return date_str.replace("-", "")


def fetch_pool(pro, trade_date: str, pool_type: str) -> pd.DataFrame:
    """获取某日某个池子的数据"""
    try:
        df = pro.limit_list_ths(
            trade_date=trade_date,
            limit_type=pool_type,
            fields=",".join(ALL_FIELDS)
        )
        if df is not None and not df.empty:
            df["pool_type"] = pool_type  # 额外标记池子类型
        return df
    except Exception as e:
        print(f"  [错误] {trade_date} {pool_type}: {e}")
        return pd.DataFrame()


def main():
    print("=" * 60)
    print(f"Tushare 涨跌停榜单数据获取")
    print(f"当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # 1. 加载交易日历
    all_dates = load_trade_calendar(TRADE_CALENDAR_PATH)
    print(f"\n交易日历共 {len(all_dates)} 个交易日")

    # 2. 获取近 N 个交易日
    target_dates = get_last_n_trading_days(all_dates, TRADING_DAYS_COUNT)
    print(f"目标交易日: {len(target_dates)} 个")
    print(f"  起始: {target_dates[0]}")
    print(f"  截止: {target_dates[-1]}")
    print()

    # 3. 按池子类型组织数据
    pool_data: dict[str, list[pd.DataFrame]] = {p: [] for p in POOL_TYPES}
    stats = {p: {"days": 0, "records": 0} for p in POOL_TYPES}

    for i, trade_date in enumerate(target_dates, 1):
        print(f"[{i}/{len(target_dates)}] {trade_date}")
        ts_date = to_tushare_date(trade_date)
        for pool_type in POOL_TYPES:
            df = fetch_pool(pro, ts_date, pool_type)
            if df is not None and not df.empty:
                pool_data[pool_type].append(df)
                stats[pool_type]["days"] += 1
                stats[pool_type]["records"] += len(df)
                print(f"  {pool_type}: {len(df)} 条")
            else:
                print(f"  {pool_type}: 无数据")
            time.sleep(0.3)  # 控制请求频率 ~3次/秒
        print()

    # 4. 合并保存
    print("=" * 60)
    print("保存数据...")

    summary = []

    for pool_type in POOL_TYPES:
        if not pool_data[pool_type]:
            print(f"  {pool_type}: 无数据，跳过")
            continue

        combined = pd.concat(pool_data[pool_type], ignore_index=True)

        # CSV
        csv_path = os.path.join(OUTPUT_DIR, f"{pool_type}.csv")
        combined.to_csv(csv_path, index=False, encoding="utf-8-sig")
        print(f"  {pool_type}: {csv_path} ({len(combined)} 条)")

        # JSON
        json_path = os.path.join(OUTPUT_DIR, f"{pool_type}.json")
        combined.to_json(json_path, orient="records", force_ascii=False)
        print(f"  {pool_type}: {json_path}")

        summary.append({
            "pool_type": pool_type,
            "trading_days": stats[pool_type]["days"],
            "total_records": len(combined),
        })

    # 5. 汇总统计
    print("\n" + "=" * 60)
    print("汇总统计")
    print("-" * 60)
    for s in summary:
        print(f"  {s['pool_type']}: {s['trading_days']} 天, {s['total_records']} 条记录")
    print("-" * 60)
    total = sum(s["total_records"] for s in summary)
    print(f"  合计: {total} 条记录")
    print("=" * 60)

    # 保存汇总
    summary_path = os.path.join(OUTPUT_DIR, "summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump({
            "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "date_range": {"start": target_dates[0], "end": target_dates[-1]},
            "trading_days": len(target_dates),
            "pools": summary,
            "total_records": total,
        }, f, ensure_ascii=False, indent=2)
    print(f"  汇总保存: {summary_path}")

    print("\n完成!")


if __name__ == "__main__":
    main()
