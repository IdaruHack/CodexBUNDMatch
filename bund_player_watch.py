#!/usr/bin/env python3
"""德甲当日比赛优秀球员缺阵分析。

功能：
1. 从 SofaScore 获取指定日期（默认今天）的德甲赛程与双方首发/替补名单。
2. 使用 understatAPI 获取球队当赛季球员数据，提取 xG 前五与 KP90 前五。
3. 从 SofaScore 获取球队当赛季评分前十。
4. 对比上述优秀球员与比赛阵容名单，输出不在阵容名单中的优秀球员。

依赖：
    pip install understatapi
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from difflib import get_close_matches
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import urllib.error
import urllib.request

try:
    from understatapi import UnderstatClient
except Exception as exc:  # pragma: no cover
    UnderstatClient = None  # type: ignore[assignment]
    _UNDERSTAT_IMPORT_ERROR = exc
else:
    _UNDERSTAT_IMPORT_ERROR = None

SOFASCORE_BASE = "https://api.sofascore.com/api/v1"
DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Understat 与 SofaScore 队名映射（可通过 --team-map-file 扩展/覆盖）。
UNDERSTAT_TEAM_NAME_MAP: Dict[str, str] = {
    "Bayern München": "Bayern Munich",
    "Bayer 04 Leverkusen": "Bayer Leverkusen",
    "RB Leipzig": "RB Leipzig",
    "Eintracht Frankfurt": "Eintracht Frankfurt",
    "Borussia Dortmund": "Borussia Dortmund",
    "SC Freiburg": "Freiburg",
    "TSG Hoffenheim": "Hoffenheim",
    "VfL Wolfsburg": "Wolfsburg",
    "1. FC Union Berlin": "Union Berlin",
    "1. FC Heidenheim": "Heidenheim",
    "FC St. Pauli": "St. Pauli",
    "Holstein Kiel": "Holstein Kiel",
    "VfB Stuttgart": "Stuttgart",
    "1. FSV Mainz 05": "Mainz 05",
    "Borussia M'gladbach": "Borussia M.Gladbach",
    "FC Augsburg": "Augsburg",
    "VfL Bochum": "Bochum",
    "Werder Bremen": "Werder Bremen",
}


class ApiError(RuntimeError):
    """通用 API 调用异常。"""


@dataclass
class TeamInsights:
    team_name: str
    understat_top_xg: List[str]
    understat_top_kp90: List[str]
    sofascore_top_rating: List[str]

    @property
    def elite_players(self) -> Set[str]:
        return set(self.understat_top_xg) | set(self.understat_top_kp90) | set(self.sofascore_top_rating)


class SofaScoreClient:
    def __init__(self, timeout: int = 20, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = retries
        self.headers = {
            "accept": "application/json, text/plain, */*",
            "user-agent": DEFAULT_UA,
            "referer": "https://www.sofascore.com/",
        }

    def _get(self, path: str) -> Dict[str, Any]:
        url = f"{SOFASCORE_BASE}{path}"
        last_error: Optional[Exception] = None
        for attempt in range(1, self.retries + 1):
            try:
                req = urllib.request.Request(url, headers=self.headers, method="GET")
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    status = getattr(resp, "status", 200)
                    if status >= 400:
                        raise ApiError(f"HTTP {status} for {url}")
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as exc:  # pragma: no cover - 网络层
                last_error = exc
                if attempt < self.retries:
                    time.sleep(0.7 * attempt)
        raise ApiError(f"SofaScore 请求失败: {url}; 错误: {last_error}")

    def get_bundesliga_events(self, date_text: str) -> List[Dict[str, Any]]:
        data = self._get(f"/sport/football/scheduled-events/{date_text}")
        events = data.get("events", [])
        bundesliga_events: List[Dict[str, Any]] = []

        for event in events:
            tournament = event.get("tournament", {})
            unique_tournament = tournament.get("uniqueTournament", {})
            category = tournament.get("category", {})
            t_name = unique_tournament.get("name", "")
            c_name = category.get("name", "")
            if "Bundesliga" in t_name and c_name == "Germany":
                bundesliga_events.append(event)

        return bundesliga_events

    def get_event_lineup_players(self, event_id: int) -> Tuple[Set[str], Set[str]]:
        data = self._get(f"/event/{event_id}/lineups")

        def extract_side_names(side_key: str) -> Set[str]:
            side = data.get(side_key, {})
            names: Set[str] = set()
            for bucket in ("players", "substitutes", "missingPlayers"):
                for p in side.get(bucket, []) or []:
                    player = p.get("player", {}) if isinstance(p, dict) else {}
                    name = player.get("name")
                    if name:
                        names.add(name)
            return names

        return extract_side_names("home"), extract_side_names("away")

    def get_team_players(self, team_id: int) -> List[Dict[str, Any]]:
        data = self._get(f"/team/{team_id}/players")
        return data.get("players", [])

    def get_player_season_stats(
        self,
        player_id: int,
        unique_tournament_id: int,
        season_id: int,
    ) -> Optional[Dict[str, Any]]:
        path = (
            f"/player/{player_id}/unique-tournament/{unique_tournament_id}"
            f"/season/{season_id}/statistics/overall"
        )
        try:
            data = self._get(path)
        except ApiError:
            return None
        return data.get("statistics")

    def get_team_top_rating_players(
        self,
        team_id: int,
        unique_tournament_id: int,
        season_id: int,
        top_n: int = 10,
    ) -> List[str]:
        players = self.get_team_players(team_id)
        scored: List[Tuple[float, str]] = []
        for p in players:
            player = p.get("player", {})
            player_id = player.get("id")
            name = player.get("name")
            if not player_id or not name:
                continue
            stats = self.get_player_season_stats(player_id, unique_tournament_id, season_id)
            if not stats:
                continue
            rating = stats.get("rating")
            if rating is None:
                continue
            try:
                rating_value = float(rating)
            except (TypeError, ValueError):
                continue
            if math.isnan(rating_value):
                continue
            scored.append((rating_value, name))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [name for _, name in scored[:top_n]]


class UnderstatAnalyzer:
    def __init__(self, team_name_map: Optional[Dict[str, str]] = None) -> None:
        if UnderstatClient is None:
            raise ImportError(f"understatapi 导入失败: {_UNDERSTAT_IMPORT_ERROR}")
        self.team_name_map = team_name_map or {}

    def _normalize_team_name(self, team_name: str, known_names: Sequence[str]) -> str:
        mapped = self.team_name_map.get(team_name, team_name)
        if mapped in known_names:
            return mapped
        # 兜底模糊匹配
        candidate = get_close_matches(mapped, known_names, n=1, cutoff=0.5)
        return candidate[0] if candidate else mapped

    def _extract_understat_players(
        self,
        players: Iterable[Dict[str, Any]],
        top_n: int = 5,
    ) -> Tuple[List[str], List[str]]:
        xg_rank: List[Tuple[float, str]] = []
        kp90_rank: List[Tuple[float, str]] = []

        for p in players:
            name = p.get("player_name") or p.get("player") or p.get("name")
            if not name:
                continue

            try:
                xg = float(p.get("xG", 0) or 0)
            except (TypeError, ValueError):
                xg = 0.0

            # Understat 常见字段：key_passes + time(分钟)
            try:
                key_passes = float(p.get("key_passes", 0) or 0)
                minutes = float(p.get("time", 0) or 0)
                kp90 = (key_passes * 90.0 / minutes) if minutes > 0 else 0.0
            except (TypeError, ValueError):
                kp90 = 0.0

            xg_rank.append((xg, name))
            kp90_rank.append((kp90, name))

        xg_rank.sort(key=lambda x: x[0], reverse=True)
        kp90_rank.sort(key=lambda x: x[0], reverse=True)

        return [n for _, n in xg_rank[:top_n]], [n for _, n in kp90_rank[:top_n]]

    def get_team_top_players(self, team_name: str, season: str, top_n: int = 5) -> Tuple[List[str], List[str]]:
        with UnderstatClient() as understat:
            league = understat.league(league="Bundesliga")
            teams_data = league.get_team_data(season=season)
            known_names = [t.get("title", "") for t in teams_data]
            target_name = self._normalize_team_name(team_name, known_names)

            selected_team: Optional[Dict[str, Any]] = None
            for t in teams_data:
                if t.get("title") == target_name:
                    selected_team = t
                    break
            if selected_team is None:
                raise ApiError(f"Understat 未找到球队: {team_name} (映射后: {target_name})")

            team_obj = understat.team(team=selected_team["title"])
            player_rows = team_obj.get_player_data(season=season)
            return self._extract_understat_players(player_rows, top_n=top_n)




def _is_valid_date(date_text: str) -> bool:
    try:
        dt.datetime.strptime(date_text, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def choose_query_date(date_option: str, date_text: str) -> str:
    if date_option == "1":
        return dt.date.today().isoformat()
    if date_option == "2":
        if date_text:
            if not _is_valid_date(date_text):
                raise ValueError("--date 格式错误，必须是 YYYY-MM-DD")
            return date_text
        while True:
            user_date = input("请输入要查询的日期（格式 YYYY-MM-DD）：").strip()
            if _is_valid_date(user_date):
                return user_date
            print("日期格式无效，请按 YYYY-MM-DD 重新输入。")
    raise ValueError("--date-option 仅支持 1（当天）或 2（自定义日期）")

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="德甲当日比赛优秀球员缺阵分析")
    parser.add_argument(
        "--date-option",
        choices=["1", "2"],
        default="1",
        help="日期输入方式：1=查询当天比赛（默认），2=使用用户提供日期",
    )
    parser.add_argument(
        "--date",
        default="",
        help="当 --date-option=2 时可直接传入日期（YYYY-MM-DD）",
    )
    parser.add_argument("--season", default=str(dt.date.today().year), help="赛季年份（Understat 使用）")
    parser.add_argument(
        "--team-map-file",
        default="",
        help="可选 JSON 文件，用于覆盖/扩展 SofaScore->Understat 队名映射",
    )
    parser.add_argument("--output", default="", help="可选输出 JSON 文件路径")
    return parser.parse_args()


def load_team_name_map(map_file: str) -> Dict[str, str]:
    merged = dict(UNDERSTAT_TEAM_NAME_MAP)
    if not map_file:
        return merged
    with open(map_file, "r", encoding="utf-8") as f:
        extra = json.load(f)
    if not isinstance(extra, dict):
        raise ValueError("--team-map-file 必须是 JSON 对象")
    merged.update({str(k): str(v) for k, v in extra.items()})
    return merged


def build_report(date_text: str, season: str, team_map: Dict[str, str]) -> Dict[str, Any]:
    sofa = SofaScoreClient()
    understat = UnderstatAnalyzer(team_name_map=team_map)

    events = sofa.get_bundesliga_events(date_text)
    matches_report: List[Dict[str, Any]] = []

    for event in events:
        event_id = event.get("id")
        if not event_id:
            continue
        home_team = event.get("homeTeam", {})
        away_team = event.get("awayTeam", {})
        season_obj = event.get("season", {})
        tournament = event.get("tournament", {})
        unique_tournament = tournament.get("uniqueTournament", {})

        home_name = home_team.get("name", "")
        away_name = away_team.get("name", "")
        home_id = home_team.get("id")
        away_id = away_team.get("id")
        season_id = season_obj.get("id")
        unique_tournament_id = unique_tournament.get("id")

        if not all([home_id, away_id, season_id, unique_tournament_id, home_name, away_name]):
            continue

        home_lineup, away_lineup = sofa.get_event_lineup_players(int(event_id))

        home_xg, home_kp90 = understat.get_team_top_players(home_name, season=season)
        away_xg, away_kp90 = understat.get_team_top_players(away_name, season=season)

        home_rating_top10 = sofa.get_team_top_rating_players(
            int(home_id), int(unique_tournament_id), int(season_id), top_n=10
        )
        away_rating_top10 = sofa.get_team_top_rating_players(
            int(away_id), int(unique_tournament_id), int(season_id), top_n=10
        )

        home_insights = TeamInsights(
            team_name=home_name,
            understat_top_xg=home_xg,
            understat_top_kp90=home_kp90,
            sofascore_top_rating=home_rating_top10,
        )
        away_insights = TeamInsights(
            team_name=away_name,
            understat_top_xg=away_xg,
            understat_top_kp90=away_kp90,
            sofascore_top_rating=away_rating_top10,
        )

        home_missing = sorted(home_insights.elite_players - home_lineup)
        away_missing = sorted(away_insights.elite_players - away_lineup)

        matches_report.append(
            {
                "event_id": event_id,
                "kickoff_timestamp": event.get("startTimestamp"),
                "match": f"{home_name} vs {away_name}",
                "lineups": {
                    "home": sorted(home_lineup),
                    "away": sorted(away_lineup),
                },
                "analysis": {
                    "home": {
                        "team": home_name,
                        "understat_top5_xg": home_xg,
                        "understat_top5_kp90": home_kp90,
                        "sofascore_top10_rating": home_rating_top10,
                        "elite_not_in_lineup": home_missing,
                    },
                    "away": {
                        "team": away_name,
                        "understat_top5_xg": away_xg,
                        "understat_top5_kp90": away_kp90,
                        "sofascore_top10_rating": away_rating_top10,
                        "elite_not_in_lineup": away_missing,
                    },
                },
            }
        )

    return {
        "date": date_text,
        "season": season,
        "matches_count": len(matches_report),
        "matches": matches_report,
    }


def print_human_readable(report: Dict[str, Any]) -> None:
    print(f"日期: {report['date']} | 比赛数: {report['matches_count']}")
    for m in report["matches"]:
        print("\n" + "=" * 72)
        print(f"对阵: {m['match']} (event_id={m['event_id']})")
        for side in ("home", "away"):
            block = m["analysis"][side]
            print(f"\n[{block['team']}]")
            print(f"xG前5: {', '.join(block['understat_top5_xg']) or '-'}")
            print(f"KP90前5: {', '.join(block['understat_top5_kp90']) or '-'}")
            print(f"评分前10: {', '.join(block['sofascore_top10_rating']) or '-'}")
            missing = block["elite_not_in_lineup"]
            print(f"未入选本场阵容的优秀球员: {', '.join(missing) if missing else '无'}")


def main() -> int:
    args = parse_args()
    try:
        target_date = choose_query_date(args.date_option, args.date)
        team_map = load_team_name_map(args.team_map_file)
        report = build_report(target_date, args.season, team_map)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"已写入: {args.output}")
    else:
        print_human_readable(report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
