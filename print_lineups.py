"""
调试用：获取指定日期德甲赛程，并打印 Sofascore 返回的阵容名单（供核对）。
用法: python print_lineups.py [YYYY-MM-DD]，不传则用柏林时区今天。
"""
import json
import os
import sys

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 确保可导入主模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bundesliga_analysis import (
    _today_berlin,
    get_sofascore_today_bundesliga,
    get_sofascore_event_lineups,
    _extract_players_from_sofascore_lineup,
    _get_sofascore_matchday_players,
)

def main():
    date_str = sys.argv[1] if len(sys.argv) > 1 else _today_berlin()
    print("=" * 60)
    print(f"Sofascore 阵容名单核对 — 日期: {date_str}")
    print("=" * 60)

    events = get_sofascore_today_bundesliga(date_str)
    if not events:
        print("当日无德甲赛程或获取失败。")
        return

    print(f"\n共 {len(events)} 场\n")

    for ev in events:
        home_name = ev.get("homeTeam", {}).get("name", "?")
        away_name = ev.get("awayTeam", {}).get("name", "?")
        ev_id = ev.get("id")
        print(f"【{home_name} vs {away_name}】 (event_id={ev_id})")

        lineup_data = get_sofascore_event_lineups(ev_id) if ev_id else {}
        if not lineup_data:
            print("  (无阵容数据)\n")
            continue

        # 打印原始结构顶层键，便于确认是否有 startXI / substitutes / injured 等
        for side in ("home", "away"):
            team_label = home_name if side == "home" else away_name
            block = lineup_data.get(side, {})
            if isinstance(block, dict):
                keys = list(block.keys())
                print(f"  [{team_label}] 阵容 JSON 顶层键: {keys}")

        home_raw = lineup_data.get("home", {})
        away_raw = lineup_data.get("away", {})
        if isinstance(home_raw, dict) and "players" in home_raw and "missingPlayers" in home_raw:
            home_players = _get_sofascore_matchday_players(home_raw)
            away_players = _get_sofascore_matchday_players(away_raw)
        else:
            home_players = _extract_players_from_sofascore_lineup(home_raw)
            away_players = _extract_players_from_sofascore_lineup(away_raw)

        print(f"\n  {home_name} — 程序使用的名单 ({len(home_players)} 个名字，仅首发+替补):")
        for p in sorted(home_players):
            print(f"    {p}")
        print(f"\n  {away_name} — 程序使用的名单 ({len(away_players)} 个名字，仅首发+替补):")
        for p in sorted(away_players):
            print(f"    {p}")
        print()

if __name__ == "__main__":
    main()
