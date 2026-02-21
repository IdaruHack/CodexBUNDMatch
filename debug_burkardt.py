"""
Debug: 检查 2026-02-14 法兰克福 vs 门兴 为何 Jonathan Burkardt 未出现在「未进阵容」列表
"""
import json
import os
import sys
if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 与主程序一致的工作目录（打包时）
if getattr(sys, "frozen", False):
    exe_dir = os.path.dirname(sys.executable)
    os.chdir(exe_dir)
    sys.path.insert(0, exe_dir)

def main():
    from bundesliga_analysis import (
        get_sofascore_today_bundesliga,
        get_sofascore_event_lineups,
        _extract_players_from_sofascore_lineup,
        get_understat_top_players,
        _find_understat_team,
        names_match,
        _today_berlin,
    )
    from datetime import datetime

    date_str = "2026-02-14"
    print("=== 1. Understat 法兰克福 xG 前五 ===\n")
    now = datetime.now()
    season = str(now.year - 1) if now.month < 8 else str(now.year)
    understat_top = get_understat_top_players(season=season)
    # 找法兰克福
    frankfurt_key = _find_understat_team("Eintracht Frankfurt", understat_top)
    if not frankfurt_key:
        print("未找到 Understat 法兰克福球队键。现有键:", list(understat_top.keys())[:15])
    else:
        print(f"法兰克福 Understat 键: {frankfurt_key!r}")
        ud = understat_top[frankfurt_key]
        print("xG 前五:")
        for i, p in enumerate(ud["xg_top5"], 1):
            name = p.get("name", "?")
            xg = p.get("xG")
            print(f"  {i}. {name}  xG={xg}")
            if "burkardt" in name.lower() or "Burkardt" in name:
                print("     ^^^ 找到 Burkardt")
        print("\nKP90 前五:")
        for i, p in enumerate(ud["kp90_top5"], 1):
            print(f"  {i}. {p.get('name', '?')!a}  KP90={p.get('KP90')}")

    print("\n=== 2. 赛程 2026-02-14 法兰克福场次 ===\n")
    events = get_sofascore_today_bundesliga(date_str=date_str)
    frankfurt_ev = None
    for ev in events:
        home = (ev.get("homeTeam") or {}).get("name", "")
        away = (ev.get("awayTeam") or {}).get("name", "")
        if "Frankfurt" in home or "Frankfurt" in away:
            frankfurt_ev = ev
            print(f"  {home} vs {away}  event_id={ev.get('id')}")
            break
    if not frankfurt_ev:
        print("  未找到法兰克福相关场次。本日场次:")
        for ev in events[:6]:
            print(f"    {(ev.get('homeTeam') or {}).get('name')} vs {(ev.get('awayTeam') or {}).get('name')}")
        return

    print("\n=== 3. 该场阵容原始结构（顶层键） ===\n")
    ev_id = frankfurt_ev.get("id")
    lineup_data = get_sofascore_event_lineups(ev_id) if ev_id else {}
    for side in ("home", "away"):
        team_obj = lineup_data.get(side, {})
        if not team_obj:
            print(f"  {side}: (空)")
            continue
        print(f"  {side} 顶层键: {list(team_obj.keys())}")
        # 是否包含 startXI / substitutes / injured 等
        if "startXI" in team_obj:
            print(f"    startXI 条数: {len(team_obj.get('startXI', []))}")
        if "substitutes" in team_obj:
            print(f"    substitutes 条数: {len(team_obj.get('substitutes', []))}")
        for skip in ("injured", "absent", "notAvailable", "suspended"):
            if skip in team_obj:
                print(f"    存在键 {skip!r} 条数: {len(team_obj.get(skip, []))}")

    print("\n=== 4. 提取后的阵容球员（含 Burkardt 的条目） ===\n")
    home_players = _extract_players_from_sofascore_lineup(lineup_data.get("home", {}))
    away_players = _extract_players_from_sofascore_lineup(lineup_data.get("away", {}))
    all_lineup = home_players | away_players
    # 法兰克福是主还是客
    home_name = (frankfurt_ev.get("homeTeam") or {}).get("name", "")
    frankfurt_lineup = home_players if "Frankfurt" in home_name else away_players
    print(f"  主队阵容人数: {len(home_players)}  客队: {len(away_players)}")
    burkardt_in_lineup = [p for p in all_lineup if "burkardt" in p.lower()]
    print(f"  阵容中含 'burkardt' 的姓名: {burkardt_in_lineup or '(无)'}")

    print("\n=== 5. 用 names_match 检查 Burkardt 是否被匹配到阵容 ===\n")
    if frankfurt_key and ud:
        for p in ud["xg_top5"]:
            name = p.get("name", "")
            if not name:
                continue
            in_l = any(names_match(name, lp) for lp in frankfurt_lineup)
            print(f"  Understat 姓名: {name!r}  -> in_lineup(法兰克福阵容) = {in_l}")
            if "burkardt" in name.lower():
                for lp in frankfurt_lineup:
                    if names_match(name, lp):
                        print(f"    被匹配到阵容中的: {lp!r}")

    print("\n=== 6. 若存在 injured/absent，列出其中姓名（前 20） ===\n")
    for side in ("home", "away"):
        team_obj = lineup_data.get(side, {})
        for key in ("injured", "absent", "notAvailable"):
            arr = team_obj.get(key, [])
            if not arr:
                continue
            names = []
            for item in arr:
                if isinstance(item, dict) and "player" in item:
                    p = item["player"]
                    if isinstance(p, dict):
                        names.append(p.get("name") or p.get("shortName") or "?")
            if names:
                print(f"  {side}.{key}: {names[:20]}")

if __name__ == "__main__":
    main()
