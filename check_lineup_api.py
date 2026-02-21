"""
检查 Sofascore 阵容 API 返回的 players 是「赛前大名单」还是「整队名单」。
打印：players 数组长度、substitute 分布、以及每条是否可能有「未入选」标记。
"""
import json
import os
import sys

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bundesliga_analysis import (
    _today_berlin,
    get_sofascore_today_bundesliga,
    get_sofascore_event_lineups,
)

def main():
    date_str = sys.argv[1] if len(sys.argv) > 1 else _today_berlin()
    events = get_sofascore_today_bundesliga(date_str)
    if not events:
        print("无赛程")
        return
    ev = events[0]
    ev_id = ev.get("id")
    home_name = ev.get("homeTeam", {}).get("name", "?")
    away_name = ev.get("awayTeam", {}).get("name", "?")
    lineup_data = get_sofascore_event_lineups(ev_id) if ev_id else {}
    if not lineup_data:
        print("无阵容数据")
        return

    print("=" * 60)
    print(f"场次: {home_name} vs {away_name} (event_id={ev_id})")
    print("=" * 60)

    for side, label in [("home", home_name), ("away", away_name)]:
        block = lineup_data.get(side, {})
        if not isinstance(block, dict):
            continue
        players = block.get("players", [])
        missing = block.get("missingPlayers", [])
        print(f"\n【{label}】")
        print(f"  players 数组长度: {len(players)}  （若为赛前大名单应为 18–23，若为整队名单则可能 30+）")
        print(f"  missingPlayers 数组长度: {len(missing)}")

        if not players:
            continue
        # 统计 substitute 分布
        n_starter = n_sub = n_other = 0
        for item in players:
            if not isinstance(item, dict):
                n_other += 1
                continue
            sub = item.get("substitute")
            if sub is False:
                n_starter += 1
            elif sub is True:
                n_sub += 1
            else:
                n_other += 1
        print(f"  substitute=False (首发): {n_starter} 人")
        print(f"  substitute=True  (替补): {n_sub} 人")
        print(f"  无 substitute 或其它:   {n_other} 人")
        print(f"  合计: {n_starter + n_sub + n_other} 人")

        # 打印第一条和中间一条的完整 key，便于看是否有「是否入选」等字段
        p0 = players[0] if players else {}
        if isinstance(p0, dict):
            print(f"  单条球员对象的所有键: {list(p0.keys())}")
            # 若有 id，可用来区分是否同一人
            if "player" in p0 and isinstance(p0["player"], dict):
                print(f"  player 子对象键: {list(p0['player'].keys())}")

    print("\n" + "=" * 60)
    print("结论: 若 players 长度在 18–23 且 首发≈11、替补≈7–12，则为赛前大名单；")
    print("      若 players 长度 30+，则可能是整队名单，需用其它字段筛出赛前名单。")
    print("=" * 60)

if __name__ == "__main__":
    main()
