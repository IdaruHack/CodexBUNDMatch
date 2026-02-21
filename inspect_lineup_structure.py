"""查看 Sofascore 阵容 API 返回的 players 数组结构（首条/前几条），便于区分首发与替补。"""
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
    lineup_data = get_sofascore_event_lineups(ev_id) if ev_id else {}
    home_block = lineup_data.get("home", {})
    players = home_block.get("players", [])
    print(f"场次: {home_name} vs ... (event_id={ev_id})")
    print(f"players 数组长度: {len(players)}")
    if players:
        print("\n第 1 条球员结构 (keys):", list(players[0].keys()) if isinstance(players[0], dict) else type(players[0]))
        for i, p in enumerate(players[:5]):
            if isinstance(p, dict):
                print(f"\n--- 第 {i+1} 条 ---")
                print(json.dumps(p, indent=2, ensure_ascii=False, default=str))

if __name__ == "__main__":
    main()
