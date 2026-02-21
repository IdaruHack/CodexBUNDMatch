"""
德甲比赛优秀球员分析程序

功能：
1. 获取当天所有德甲比赛及双方阵容
2. 通过 Understat 获取 xG 前五、KP90 前五球员
3. 通过 Sofascore API 获取当赛季评分前十球员
4. 对比找出未在阵容中的优秀球员
"""

from datetime import datetime
from typing import Optional

import requests

try:
    from zoneinfo import ZoneInfo
    BUNDESLIGA_TZ = ZoneInfo("Europe/Berlin")
except ImportError:
    BUNDESLIGA_TZ = None  # Python < 3.9 回退用本地时间


def _today_berlin() -> str:
    """获取柏林时区当前日期 YYYY-MM-DD"""
    if BUNDESLIGA_TZ:
        return datetime.now(BUNDESLIGA_TZ).strftime("%Y-%m-%d")
    return datetime.now().strftime("%Y-%m-%d")


def _get_proxies() -> Optional[dict]:
    """获取代理配置（环境变量 PROXY/HTTP_PROXY/HTTPS_PROXY 或 config.PROXY）"""
    import os
    proxy = os.environ.get("PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY")
    if not proxy:
        try:
            from config import PROXY  # type: ignore
            proxy = PROXY or ""
        except (ImportError, AttributeError):
            pass
    if proxy and str(proxy).strip():
        p = str(proxy).strip()
        return {"http": p, "https": p}
    return None


def _request_kwargs() -> dict:
    """requests 额外参数（代理等），可 ** 展开到 requests.get"""
    p = _get_proxies()
    return {"proxies": p} if p else {}


from understatapi import UnderstatClient


# ============ 配置 ============
BUNDESLIGA_LEAGUE_ID = 78  # API-Football 德甲联赛 ID
SOFASCORE_BUNDESLIGA_ID = 35  # Sofascore 德甲 unique tournament ID
SOFASCORE_BUNDESLIGA_TOURNAMENT_ID = 42  # tournament API 用（参考 victorstdev/sofascore-api-stats）
UNDERSTAT_BUNDESLIGA = "Bundesliga"


def normalize_name(name: str) -> str:
    """标准化球员姓名用于模糊匹配（去除重音、多余空格等）"""
    if not name:
        return ""
    # 转小写、去除多余空格
    name = " ".join(name.lower().strip().split())
    # 常见变体统一
    replacements = {
        "ä": "a", "ö": "o", "ü": "u", "ß": "ss",
        "é": "e", "è": "e", "ê": "e", "á": "a", "à": "a",
        "ñ": "n", "ç": "c", "ć": "c", "č": "c", "š": "s", "ž": "z",
    }
    for old, new in replacements.items():
        name = name.replace(old, new)
    return name


def names_match(name1: str, name2: str) -> bool:
    """判断两个球员名是否可能为同一人。
    - 支持缩写与全名：A. Kalimuendo <-> Arnaud Kalimuendo Muinga（短名末词在长名中出现且首字母一致）
    - 避免同姓不同人：Jonathan Burkardt 与 Max Burkardt 不匹配（要求首字母一致）
    """
    n1, n2 = normalize_name(name1), normalize_name(name2)
    if n1 == n2:
        return True
    words1 = n1.replace(".", " ").split()
    words2 = n2.replace(".", " ").split()
    if not words1 or not words2:
        return False
    parts1 = set(words1)
    parts2 = set(words2)
    overlap = parts1 & parts2
    last1, last2 = words1[-1], words2[-1]

    # 同姓且首字母一致：J. Burkardt <-> Jonathan Burkardt，且排除 Jonathan vs Max Burkardt
    if last1 == last2 and overlap:
        first1 = words1[0][:1]
        first2 = words2[0][:1]
        if first1 == first2:
            return True
        return False  # 同姓但首字母不同，视为不同人

    # 缩写/复姓：A. Kalimuendo 与 Arnaud Kalimuendo Muinga（短名末词在长名中且首字母一致）
    short_words, long_words = (words2, words1) if len(words2) <= len(words1) else (words1, words2)
    short_last = short_words[-1]
    if short_last in set(long_words) and overlap:
        if short_words[0][:1] == long_words[0][:1]:
            return True

    # 阵容仅写姓氏/中间名：如 "Kalimuendo" 与 "Arnaud Kalimuendo Muinga"
    # 仅当该词在长名中且不是长名的最后一个词时才匹配（避免 "Burkardt" 单词误匹配 "Jonathan Burkardt"）
    if len(short_words) == 1 and len(long_words) > 1:
        w = short_words[0]
        if len(w) >= 4 and w in set(long_words) and long_words[-1] != w:
            return True
    return False


# ============ 1. 赛程与阵容 ============

# football-data.org - 免费注册即可用，德甲代码 BL1
def get_football_data_org_matches(token: str, date_str: str) -> list[dict]:
    """通过 football-data.org 获取指定日期德甲赛程（免费，需注册获取 Token）"""
    url = "https://api.football-data.org/v4/competitions/BL1/matches"
    headers = {"X-Auth-Token": token}
    params = {"dateFrom": date_str, "dateTo": date_str}
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15, **_request_kwargs())
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException:
        return []
    matches = data.get("matches", [])
    return [
        {
            "home": m.get("homeTeam", {}).get("name", "?"),
            "away": m.get("awayTeam", {}).get("name", "?"),
            "id": m.get("id"),
        }
        for m in matches
    ]


# openfootball 开源赛程（无需 Key，仅赛程无阵容）
OPENFOOTBALL_BUNDESLIGA_URL = (
    "https://raw.githubusercontent.com/openfootball/de-deutschland/master/2024-25/1-bundesliga.txt"
)


def get_openfootball_bundesliga_today(date_str: str) -> list[dict]:
    """从 openfootball 解析当天德甲赛程（无需 Key，仅赛程无阵容）"""
    import re
    try:
        resp = requests.get(OPENFOOTBALL_BUNDESLIGA_URL, timeout=15, **_request_kwargs())
        resp.raise_for_status()
        text = resp.text
    except requests.RequestException:
        return []
    # 解析日期格式: "Sat Feb/15" 或 "Fri Feb/14" 等
    day_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
    month_map = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
    target = datetime.strptime(date_str, "%Y-%m-%d")
    matches = []
    lines = [ln.rstrip("\r\n") for ln in text.split("\n")]
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        # 匹配 "Fri Feb/14" 或 "Sat Feb/15" 格式
        m = re.match(r"^\s*(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+(\w+)/(\d+)(?:\s+(\d{4}))?", line.strip())
        if m:
            _, month_s, day_s, year_s = m.groups()
            month = month_map.get(month_s, 0)
            day = int(day_s)
            year = int(year_s) if year_s else (target.year if month <= 7 else target.year - 1)  # 赛季跨年
            if month and (datetime(year, month, day).date() == target.date()):
                i += 1
                while i < len(lines):
                    nl = lines[i]
                    # 匹配 "15.30 Team A v Team B 1-0 (0-0)" 或 "20.30 Team A v Team B"
                    mm = re.match(r"^\s*[\d.]+\s+(.+?)\s+v\s+(.+?)(?:\s+[\d\-]+.*)?$", nl.strip())
                    if mm:
                        home, away = mm.group(1).strip(), mm.group(2).strip()
                        matches.append({"home": home, "away": away})
                        i += 1
                    elif re.match(r"^\s*$", nl) or nl.strip().startswith("»"):
                        break
                    else:
                        i += 1
            else:
                i += 1
        else:
            i += 1
    return matches


def get_today_bundesliga_matches(api_key: str, date_str: Optional[str] = None) -> list[dict]:
    """获取指定日期德甲所有比赛（默认柏林时区今日）"""
    today = date_str or _today_berlin()
    url = "https://api-football-v1.p.rapidapi.com/v3/fixtures"
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "api-football-v1.p.rapidapi.com",
    }
    params = {"league": BUNDESLIGA_LEAGUE_ID, "date": today}
    resp = requests.get(url, headers=headers, params=params, timeout=15, **_request_kwargs())
    resp.raise_for_status()
    data = resp.json()
    return data.get("response", [])


def get_lineups(api_key: str, fixture_id: int) -> list[dict]:
    """获取某场比赛的阵容"""
    url = "https://api-football-v1.p.rapidapi.com/v3/fixtures/lineups"
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "api-football-v1.p.rapidapi.com",
    }
    params = {"fixture": fixture_id}
    resp = requests.get(url, headers=headers, params=params, timeout=15, **_request_kwargs())
    resp.raise_for_status()
    data = resp.json()
    return data.get("response", [])


def extract_lineup_players(lineup_data: list) -> set[str]:
    """从阵容数据中提取所有上场+替补球员姓名"""
    players = set()
    for team_lineup in lineup_data:
        start = team_lineup.get("startXI", [])
        subs = team_lineup.get("substitutes", [])
        for item in start + subs:
            p = item.get("player", {})
            name = p.get("name")
            if name:
                players.add(name.strip())
    return players


# ============ 2. Sofascore ============
# 德甲球队 Sofascore team ID 与 slug 映射（用于爬虫）
SOFASCORE_TEAM_IDS: dict[str, int] = {
    "bayern munich": 2672,
    "borussia dortmund": 2673,
    "bayer leverkusen": 2681,
    "rb leipzig": 36360,
    "vfb stuttgart": 2677,
    "sc freiburg": 2538,
    "vfl wolfsburg": 5556,
    "borussia mönchengladbach": 2687,
    "eintracht frankfurt": 2684,
    "union berlin": 11420,
    "fc union berlin": 11420,
    "werder bremen": 2682,
    "mainz 05": 2685,
    "mainz": 2685,
    "fc augsburg": 2680,
    "bochum": 2686,
    "1. fc heidenheim": 11188,
    "tsg 1899 hoffenheim": 2679,
    "tsg": 2679,
    "fc st. pauli": 2552,
    "holstein kiel": 2550,
}
SOFASCORE_TEAM_SLUGS: dict[int, str] = {
    2672: "fc-bayern-munchen",
    2673: "borussia-dortmund",
    2681: "bayer-04-leverkusen",
    36360: "rb-leipzig",
    2677: "vfb-stuttgart",
    2538: "sc-freiburg",
    5556: "vfl-wolfsburg",
    2687: "borussia-monchengladbach",
    2684: "eintracht-frankfurt",
    11420: "union-berlin",
    2682: "werder-bremen",
    2685: "mainz-05",
    2680: "fc-augsburg",
    2686: "vfl-bochum",
    11188: "fc-heidenheim",
    2679: "tsg-1899-hoffenheim",
    2552: "fc-st-pauli",
    2550: "holstein-kiel",
}

SOFASCORE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.sofascore.com",
    "Referer": "https://www.sofascore.com/",
}


def _is_bundesliga_event(ev: dict) -> bool:
    ut = ev.get("tournament", {}).get("uniqueTournament") or ev.get("uniqueTournament")
    return ut.get("id") == SOFASCORE_BUNDESLIGA_ID if isinstance(ut, dict) else False


def _scrape_sofascore_events_by_playwright(date_str: str) -> list[dict]:
    """用 Playwright 获取德甲赛程（参考 victorstdev/sofascore-api-stats）
    先加载页面获取 cookie，再请求 tournament/season/events，按日期筛选。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("注意: 未安装 playwright。请执行: pip install playwright && playwright install chromium")
        return []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=SOFASCORE_HEADERS.get("User-Agent"),
                extra_http_headers={"Accept": "application/json"},
            )
            page = context.new_page()
            page.goto(
                "https://www.sofascore.com/tournament/football/germany/bundesliga/35",
                wait_until="domcontentloaded",
                timeout=20000,
            )
            # 1. 获取最新赛季 ID
            r1 = page.request.get(
                f"https://api.sofascore.com/api/v1/tournament/{SOFASCORE_BUNDESLIGA_TOURNAMENT_ID}/seasons",
                headers={"Accept": "application/json"},
            )
            if r1.status != 200:
                browser.close()
                return []
            seasons = (r1.json() or {}).get("seasons", [])
            if not seasons:
                browser.close()
                return []
            season_id = seasons[0]["id"]
            # 2. 获取赛季所有比赛
            r2 = page.request.get(
                f"https://api.sofascore.com/api/v1/tournament/{SOFASCORE_BUNDESLIGA_TOURNAMENT_ID}/season/{season_id}/events",
                headers={"Accept": "application/json"},
            )
            if r2.status != 200:
                browser.close()
                return []
            all_events = (r2.json() or {}).get("events", [])
            browser.close()
    except Exception as e:
        print(f"注意: Playwright 获取赛程失败 ({e})。请确认已安装 Chromium: 在命令行执行 playwright install chromium")
        return []
    # 3. 按日期筛选（startTimestamp 转为 YYYY-MM-DD 匹配）
    result = []
    for ev in all_events:
        ts = ev.get("startTimestamp")
        if ts:
            ev_date = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
            if ev_date == date_str:
                result.append(ev)
    return result


def get_sofascore_today_bundesliga(date_str: Optional[str] = None) -> list[dict]:
    """通过 Sofascore 获取指定日期德甲赛程（API 失败则用爬虫）"""
    import os
    today = date_str or os.environ.get("BUNDESLIGA_DATE") or _today_berlin()
    url = f"https://api.sofascore.com/api/v1/sport/football/scheduled-events/{today}"
    try:
        resp = requests.get(url, headers=SOFASCORE_HEADERS, timeout=15, **_request_kwargs())
        if resp.status_code == 200:
            data = resp.json()
            events = data.get("events", [])
            bundesliga = [e for e in events if _is_bundesliga_event(e)]
            if bundesliga:
                return bundesliga
    except requests.RequestException:
        pass
    return _scrape_sofascore_events_by_playwright(today)


# 阵容中不参与本场名单的键（伤病、停赛、未入选等），提取时跳过
_LINEUP_SKIP_KEYS = frozenset({
    "injured", "absent", "notAvailable", "suspended", "reserves", "out",
    "missingPlayers",  # Sofascore 实际返回的未出场/伤病名单键
})


def _extract_names_from_sofascore_block(obj, exclude_keys: Optional[set] = None) -> set[str]:
    """从 Sofascore 某一块（如仅 players 或仅 missingPlayers）递归提取球员姓名。"""
    exclude = exclude_keys or set()
    players = set()
    if isinstance(obj, dict):
        if "player" in obj:
            p = obj["player"]
            if isinstance(p, dict):
                for key in ("name", "shortName"):
                    name = p.get(key)
                    if name:
                        players.add(str(name).strip())
        for k, v in obj.items():
            if k in exclude:
                continue
            players |= _extract_names_from_sofascore_block(v, exclude)
    elif isinstance(obj, list):
        for item in obj:
            players |= _extract_names_from_sofascore_block(item, exclude)
    return players


def _get_sofascore_matchday_players(team_block: dict) -> set[str]:
    """只取赛前大名单（本场可能上场的首发+替补）。
    经检查：Sofascore API 的 players 数组即为赛前大名单（约 18–23 人），
    每项有 substitute: true/false；missingPlayers 为未进本场名单的人（伤病等），从结果中排除。"""
    if not team_block:
        return set()
    players_arr = team_block.get("players", [])
    if not isinstance(players_arr, list):
        return set()
    names = set()
    for item in players_arr:
        if not isinstance(item, dict):
            continue
        # 只认有 substitute 的条目（即本场名单中的首发或替补），排除可能混入的其它结构
        if "substitute" not in item:
            continue
        p = item.get("player")
        if isinstance(p, dict):
            for key in ("name", "shortName"):
                name = p.get(key)
                if name:
                    names.add(str(name).strip())
    from_missing = _extract_names_from_sofascore_block(team_block.get("missingPlayers", []))
    if not from_missing:
        return names
    result = set()
    for name in names:
        if not any(names_match(name, m) for m in from_missing):
            result.add(name)
    return result


def _extract_players_from_sofascore_lineup(obj) -> set[str]:
    """从 Sofascore 阵容结构中仅提取「首发 + 替补名单」中的球员（排除伤病/未入选等），便于匹配。"""
    players = set()
    if isinstance(obj, dict):
        if "player" in obj:
            p = obj["player"]
            if isinstance(p, dict):
                for key in ("name", "shortName"):
                    name = p.get(key)
                    if name:
                        players.add(str(name).strip())
        # 优先仅从 startXI 与 substitutes 提取，不把 injured/absent 等算作出赛
        if "startXI" in obj or "substitutes" in obj:
            for key in ("startXI", "substitutes"):
                if key in obj:
                    players |= _extract_players_from_sofascore_lineup(obj[key])
            return players
        for k, v in obj.items():
            if k in _LINEUP_SKIP_KEYS:
                continue
            players |= _extract_players_from_sofascore_lineup(v)
    elif isinstance(obj, list):
        for item in obj:
            players |= _extract_players_from_sofascore_lineup(item)
    return players


def _scrape_sofascore_event_lineups(event_id: int) -> dict:
    """用 Playwright 获取单场阵容（直接 API 403 时回退）"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {}
    url = f"https://api.sofascore.com/api/v1/event/{event_id}/lineups"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=SOFASCORE_HEADERS.get("User-Agent"),
                extra_http_headers={"Accept": "application/json"},
            )
            page = context.new_page()
            page.goto(
                "https://www.sofascore.com/tournament/football/germany/bundesliga/35",
                wait_until="domcontentloaded",
                timeout=20000,
            )
            r = page.request.get(url, headers={"Accept": "application/json"})
            if r.status != 200:
                browser.close()
                return {}
            data = r.json()
            browser.close()
            return data or {}
    except Exception as e:
        print(f"注意: Playwright 获取阵容失败 ({e})")
        return {}


def get_sofascore_event_lineups(event_id: int) -> dict:
    """获取 Sofascore 某场比赛的阵容（API 失败则用 Playwright 回退）"""
    url = f"https://api.sofascore.com/api/v1/event/{event_id}/lineups"
    try:
        resp = requests.get(url, headers=SOFASCORE_HEADERS, timeout=15, **_request_kwargs())
        if resp.status_code == 200:
            data = resp.json()
            if data and (data.get("home") or data.get("away")):
                return data
    except requests.RequestException:
        pass
    return _scrape_sofascore_event_lineups(event_id)


def get_sofascore_season_id() -> Optional[int]:
    """获取德甲当前赛季 ID（API）"""
    url = f"https://api.sofascore.com/api/v1/unique-tournament/{SOFASCORE_BUNDESLIGA_ID}/seasons"
    resp = requests.get(url, headers=SOFASCORE_HEADERS, timeout=15, **_request_kwargs())
    if resp.status_code != 200:
        return None
    data = resp.json()
    seasons = data.get("seasons", [])
    return seasons[0]["id"] if seasons else None


def _resolve_sofascore_team_id(team_name: str) -> Optional[int]:
    """根据球队名解析 Sofascore team ID"""
    name_lower = team_name.lower().strip()
    for key, tid in SOFASCORE_TEAM_IDS.items():
        if key in name_lower or name_lower in key:
            return tid
    for canonical, aliases in TEAM_ALIASES.items():
        if any(a in name_lower for a in [canonical] + aliases):
            return SOFASCORE_TEAM_IDS.get(canonical)
    return None


def _scrape_sofascore_season_and_teams() -> tuple[Optional[int], dict[str, int]]:
    """爬取德甲当前赛季 ID 和球队 ID 映射"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None, {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=SOFASCORE_HEADERS.get("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
            )
            if _get_proxies():
                context.set_extra_http_headers({})
            page = context.new_page()
            page.goto(
                f"https://www.sofascore.com/tournament/football/germany/bundesliga/{SOFASCORE_BUNDESLIGA_ID}",
                wait_until="networkidle",
                timeout=20000,
            )
            html = page.content()
            page.close()
            browser.close()
    except Exception:
        return None, {}

    from bs4 import BeautifulSoup
    import re
    soup = BeautifulSoup(html, "html.parser")
    season_id = None
    teams: dict[str, int] = dict(SOFASCORE_TEAM_IDS)

    for script in soup.find_all("script"):
        text = script.string or ""
        if "season" in text.lower() and "id" in text:
            m = re.search(r'"seasonId"\s*:\s*(\d+)', text)
            if m:
                season_id = int(m.group(1))
                break
            m = re.search(r'"id"\s*:\s*(\d+)[^}]*"year"\s*:\s*"25/26"', text)
            if m:
                season_id = int(m.group(1))
                break

    for a in soup.find_all("a", href=re.compile(r"/team/football/[^/]+/(\d+)")):
        href = a.get("href", "")
        mat = re.search(r"/team/football/[^/]+/(\d+)", href)
        if mat:
            tid = int(mat.group(1))
            name = (a.get_text() or "").strip()
            if name and len(name) > 2:
                teams[name.lower()] = tid

    return season_id, teams


def _scrape_sofascore_team_top_players(team_id: int, season_id: Optional[int] = None) -> list[dict]:
    """爬取 Sofascore 球队当赛季评分前十球员"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=SOFASCORE_HEADERS.get("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
            )
            page = context.new_page()
            slug = SOFASCORE_TEAM_SLUGS.get(team_id, f"team-{team_id}")
            url = f"https://www.sofascore.com/team/football/{slug}/{team_id}"
            page.goto(url, wait_until="networkidle", timeout=15000)
            html = page.content()
            page.close()
            browser.close()
    except Exception:
        return []

    from bs4 import BeautifulSoup
    import re
    soup = BeautifulSoup(html, "html.parser")
    players: list[tuple[str, float]] = []

    for script in soup.find_all("script"):
        text = script.string or ""
        if not text or "rating" not in text.lower():
            continue
        # 尝试多种 JSON 格式匹配
        for m in re.finditer(r'"name"\s*:\s*"((?:[^"\\]|\\.)*)"[^}]*"rating"\s*:\s*([\d.]+)', text):
            players.append((m.group(1).replace("\\u0026", "&"), float(m.group(2))))
        for m in re.finditer(r'"rating"\s*:\s*([\d.]+)[^}]*"name"\s*:\s*"((?:[^"\\]|\\.)*)"', text):
            players.append((m.group(2).replace("\\u0026", "&"), float(m.group(1))))
        for m in re.finditer(r'"player"[^}]*"name"\s*:\s*"((?:[^"\\]|\\.)*)"[^}]*"statistics"[^}]*"rating"\s*:\s*([\d.]+)', text, re.DOTALL):
            players.append((m.group(1).replace("\\u0026", "&"), float(m.group(2))))
        if players:
            break

    seen = set()
    unique = []
    for n, r in players:
        if n not in seen and len(n) > 2:
            seen.add(n)
            unique.append((n, r))
    unique.sort(key=lambda x: x[1], reverse=True)
    return [{"player": {"name": n}, "statistics": {"rating": r}} for n, r in unique[:10]]


def get_sofascore_team_top_players(team_id: int, season_id: Optional[int] = None) -> list[dict]:
    """获取 Sofascore 球队当赛季评分前十球员（先试 API，失败则爬虫）"""
    if season_id:
        url = (
            f"https://api.sofascore.com/api/v1/team/{team_id}/unique-tournament/"
            f"{SOFASCORE_BUNDESLIGA_ID}/season/{season_id}/players"
        )
        resp = requests.get(url, headers=SOFASCORE_HEADERS, timeout=15, **_request_kwargs())
        if resp.status_code == 200:
            data = resp.json()
            players = data.get("players", [])
            with_rating = [p for p in players if p.get("statistics", {}).get("rating") is not None]
            sorted_players = sorted(with_rating, key=lambda x: float(x["statistics"]["rating"] or 0), reverse=True)
            return sorted_players[:10]
    return _scrape_sofascore_team_top_players(team_id, season_id)


# ============ 3. Understat: xG 前五、KP90 前五 ============
def get_understat_top_players(season: str = "2024") -> dict[str, dict]:
    """
    获取德甲各队 xG 前五、KP90 前五球员
    season: 如 "2024" 表示 2024/25 赛季
    """
    result = {}
    with UnderstatClient() as understat:
        player_data = understat.league(league=UNDERSTAT_BUNDESLIGA).get_player_data(season=season)
    if not player_data:
        # 若当季无数据，尝试上一季
        if season != "2024":
            return get_understat_top_players(season="2024")
        return result
    # 按球队分组
    by_team = {}
    for p in player_data:
        team = p.get("team_title", "").strip()
        if not team:
            continue
        by_team.setdefault(team, []).append(p)
    for team, players in by_team.items():
        # xG 前五
        xg_sorted = sorted(
            [p for p in players if _safe_float(p.get("xG")) is not None],
            key=lambda x: _safe_float(x.get("xG") or 0),
            reverse=True,
        )[:5]
        # KP90 前五：若有 KP90 字段则用，否则用 key_passes 和 time 计算
        kp90_list = []
        for p in players:
            kp90 = _safe_float(p.get("KP90"))
            if kp90 is None:
                kp = _safe_float(p.get("key_passes"))
                time_min = _safe_float(p.get("time"))
                if kp is not None and time_min and time_min > 0:
                    kp90 = kp / (time_min / 90)
            if kp90 is not None and kp90 > 0:
                kp90_list.append({**p, "_kp90": kp90})
        kp90_sorted = sorted(kp90_list, key=lambda x: x["_kp90"], reverse=True)[:5]
        result[team] = {
            "xg_top5": [_clean_understat_player(x) for x in xg_sorted],
            "kp90_top5": [_clean_understat_player(x) for x in kp90_sorted],
        }
    return result


def _safe_float(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _clean_understat_player(p: dict) -> dict:
    return {
        "name": p.get("player_name", "").strip(),
        "xG": _safe_float(p.get("xG")),
        "KP90": _safe_float(p.get("KP90")) or p.get("_kp90"),
        "team": p.get("team_title", "").strip(),
    }


# ============ 4. 球队名映射 ============
# Understat / Sofascore / API-Football 球队名可能不同，建立映射
TEAM_ALIASES = {
    "bayern munich": ["bayern", "fc bayern", "fc bayern münchen", "bayern münchen"],
    "borussia dortmund": ["dortmund", "bvb", "borussia dortmund"],
    "rb leipzig": ["leipzig", "rasenballsport leipzig"],
    "bayer leverkusen": ["leverkusen", "bayer 04 leverkusen"],
    "borussia mönchengladbach": ["mönchengladbach", "gladbach", "borussia mgladbach"],
    "eintracht frankfurt": ["frankfurt", "eintracht"],
    "vfb stuttgart": ["stuttgart", "vfb"],
    "sc freiburg": ["freiburg"],
    "tsg 1899 hoffenheim": ["hoffenheim", "tsg hoffenheim"],
    "hertha berlin": ["hertha", "hertha bsc"],
    "union berlin": ["union berlin", "1. fc union berlin"],
    "vfl wolfsburg": ["wolfsburg", "vfl wolfsburg"],
    "werder bremen": ["bremen", "werder", "sv werder bremen"],
    "mainz 05": ["mainz", "1. fsv mainz 05"],
    "fc augsburg": ["augsburg"],
    "bochum": ["vfl bochum", "vfl bochum 1848"],
    "fc st. pauli": ["st. pauli", "st pauli"],
}


def normalize_team_for_match(team1: str, team2: str) -> str:
    """用 team1 或 team2 去匹配 Understat 的 team_title"""
    t1 = team1.lower().strip()
    t2 = team2.lower().strip()
    for canonical, aliases in TEAM_ALIASES.items():
        if any(a in t1 or a in t2 for a in [canonical] + aliases):
            return canonical.replace(" ", "_")
    # 回退：取较短名称并替换空格
    return (t1 if len(t1) <= len(t2) else t2).replace(" ", "_")


# ============ 5. 主流程 ============
def run(api_football_key: Optional[str] = None, date_str: Optional[str] = None) -> None:
    if not api_football_key:
        api_football_key = _try_load_config()

    print("=" * 60)
    print("德甲比赛优秀球员分析")
    print("=" * 60)
    import os
    today = date_str or os.environ.get("BUNDESLIGA_DATE") or _today_berlin()
    source = "参数" if date_str else ("指定" if os.environ.get("BUNDESLIGA_DATE") else "柏林时区")
    print(f"查询日期: {today} ({source})")

    # 1. 今日赛程与阵容（优先 Sofascore，免 key）
    ss_events = get_sofascore_today_bundesliga(date_str=today)
    matches_with_lineups: list[dict] = []

    if ss_events:
        print(f"\n今日德甲赛程 (Sofascore): 共 {len(ss_events)} 场")
        for ev in ss_events:
            home = ev.get("homeTeam", {}).get("name", "?")
            away = ev.get("awayTeam", {}).get("name", "?")
            ev_id = ev.get("id")
            lineup_data = get_sofascore_event_lineups(ev_id) if ev_id else {}
            home_block = lineup_data.get("home", {})
            away_block = lineup_data.get("away", {})
            if isinstance(home_block, dict) and "players" in home_block and "missingPlayers" in home_block:
                home_players = _get_sofascore_matchday_players(home_block)
                away_players = _get_sofascore_matchday_players(away_block)
            else:
                home_players = _extract_players_from_sofascore_lineup(home_block)
                away_players = _extract_players_from_sofascore_lineup(away_block)
            matches_with_lineups.append({
                "home": home,
                "away": away,
                "home_id": ev.get("homeTeam", {}).get("id"),
                "away_id": ev.get("awayTeam", {}).get("id"),
                "lineup_home": home_players,
                "lineup_away": away_players,
            })
            print(f"  {home} vs {away}")
    else:
        print("\n今日无德甲比赛，或 Sofascore 赛程（含爬虫回退）均不可用。")
        return

    if not matches_with_lineups:
        print("今日无德甲比赛。")
        return

    # 2. Understat 优秀球员（赛季格式：2024 表示 2024/25）
    now = datetime.now()
    understat_season = str(now.year - 1) if now.month < 8 else str(now.year)
    understat_top = get_understat_top_players(season=understat_season)
    print("\n已获取 Understat 各队 xG/KP90 前五球员。")

    # 3. Sofascore 评分前十（API 失败则用爬虫，赛季默认当前）
    season_id = get_sofascore_season_id()
    if not season_id:
        season_id, _ = _scrape_sofascore_season_and_teams()
    sofascore_top: dict[int, list] = {}
    seen_teams: set[int] = set()
    for m in matches_with_lineups:
        for tid, name, key in [
            (m.get("home_id"), m["home"], "home"),
            (m.get("away_id"), m["away"], "away"),
        ]:
            if not tid:
                tid = _resolve_sofascore_team_id(name)
            if tid and tid not in seen_teams:
                seen_teams.add(tid)
                top = get_sofascore_team_top_players(tid, season_id)
                if top:
                    sofascore_top[tid] = top
    if sofascore_top:
        print("已获取 Sofascore 各队评分前十球员。")
    else:
        print("未能获取 Sofascore 评分数据，跳过评分前十。")

    # 4. 对比：未在阵容中的优秀球员
    print("\n" + "=" * 60)
    print("未在阵容中的优秀球员")
    print("=" * 60)

    for m in matches_with_lineups:
        home, away = m["home"], m["away"]
        lineup_home = m.get("lineup_home") or set()
        lineup_away = m.get("lineup_away") or set()
        lineup_all = m.get("lineup_all") or (lineup_home | lineup_away)

        has_lineup = bool(lineup_all)

        def in_lineup(name: str, is_home: bool) -> bool:
            if lineup_all:
                return any(names_match(name, p) for p in lineup_all)
            s = lineup_home if is_home else lineup_away
            return any(names_match(name, p) for p in s)

        missing_home = []
        missing_away = []

        # 无阵容数据时不输出“未进阵容”（避免误报）
        if not has_lineup:
            print(f"\n【{home} vs {away}】")
            print("  （暂无阵容数据，无法对比未出赛球员）")
            continue

        # Understat（去重：同一球员可能在 xG 和 KP90 均上榜）
        seen_understat = {"home": set(), "away": set()}
        for team_display, team_key, lineup_team in [
            (home, "home", lineup_home),
            (away, "away", lineup_away),
        ]:
            understat_key = _find_understat_team(team_display, understat_top)
            if understat_key:
                ud = understat_top[understat_key]
                for p in ud["xg_top5"] + ud["kp90_top5"]:
                    name = p.get("name", "")
                    if name and name not in seen_understat[team_key] and not in_lineup(name, team_key == "home"):
                        seen_understat[team_key].add(name)
                        entry = f"  {name} (xG:{p.get('xG')}, KP90:{p.get('KP90')})"
                        (missing_home if team_key == "home" else missing_away).append((entry, "Understat"))

        # Sofascore
        for tid, team_key, team_name in [
            (m.get("home_id") or _resolve_sofascore_team_id(home), "home", home),
            (m.get("away_id") or _resolve_sofascore_team_id(away), "away", away),
        ]:
            if tid and tid in sofascore_top:
                for p in sofascore_top[tid]:
                    pname = p.get("player", {}).get("name", "")
                    rating = p.get("statistics", {}).get("rating")
                    if pname and not in_lineup(pname, team_key == "home"):
                        entry = f"  {pname} (Sofascore 评分: {rating})"
                        arr = missing_home if team_key == "home" else missing_away
                        if not any(entry.split("(")[0].strip() in x for x in [a[0] for a in arr]):
                            arr.append((entry, "Sofascore"))

        print(f"\n【{home} vs {away}】")
        if missing_home:
            print(f"  {home} 未进阵容的优秀球员:")
            for line, _ in missing_home:
                print(line)
        if missing_away:
            print(f"  {away} 未进阵容的优秀球员:")
            for line, _ in missing_away:
                print(line)
        if not missing_home and not missing_away:
            print("  (阵容已包含统计前列球员，或暂无阵容数据)")


def _find_understat_team(display_name: str, understat_top: dict) -> Optional[str]:
    display_lower = display_name.lower()
    for ut_team in understat_top:
        ut_lower = ut_team.lower()
        if ut_lower in display_lower or display_lower in ut_lower:
            return ut_team
        for _, aliases in TEAM_ALIASES.items():
            if any(a in display_lower for a in aliases) and any(a in ut_lower for a in aliases):
                return ut_team
    return None


def _try_load_config() -> Optional[str]:
    try:
        from config import API_FOOTBALL_KEY  # type: ignore
        return API_FOOTBALL_KEY or None
    except ImportError:
        return None


def _try_load_config_football_data() -> Optional[str]:
    import os
    token = os.environ.get("FOOTBALL_DATA_ORG_TOKEN")
    if token:
        return token
    try:
        from config import FOOTBALL_DATA_ORG_TOKEN  # type: ignore
        return FOOTBALL_DATA_ORG_TOKEN or None
    except (ImportError, AttributeError):
        return None


def run_demo() -> None:
    """演示模式：使用模拟赛程测试 Understat 与对比逻辑（不依赖赛程 API）"""
    print("=" * 60)
    print("德甲分析 - 演示模式（模拟赛程）")
    print("=" * 60)
    print("\n获取 Understat xG/KP90 前五球员...")
    now = datetime.now()
    understat_season = str(now.year - 1) if now.month < 8 else str(now.year)
    understat_top = get_understat_top_players(season=understat_season)
    teams = list(understat_top.keys())
    print(f"已获取 {len(teams)} 支球队数据。")
    if len(teams) >= 2:
        t1, t2 = teams[0], teams[1]
        print(f"\n示例：{t1} vs {t2}")
        print(f"\n{t1} xG 前五:")
        for p in understat_top[t1]["xg_top5"]:
            print(f"  {p['name']} (xG: {p.get('xG')})")
        print(f"\n{t1} KP90 前五:")
        for p in understat_top[t1]["kp90_top5"]:
            print(f"  {p['name']} (KP90: {p.get('KP90')})")
    print("\n演示完成。配置 API_FOOTBALL_KEY 或等 Sofascore 可用后运行 run() 获取完整分析。")


if __name__ == "__main__":
    import argparse
    import os
    import sys
    # 代理：使 understatapi 等库也能走代理
    _p = _get_proxies()
    if _p and "http" in _p:
        os.environ.setdefault("HTTP_PROXY", _p["http"])
        os.environ.setdefault("HTTPS_PROXY", _p["https"])
    # Windows 控制台 UTF-8 支持
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if "--demo" in sys.argv:
        run_demo()
    else:
        parser = argparse.ArgumentParser(description="德甲比赛优秀球员分析")
        parser.add_argument(
            "-d", "--date",
            metavar="YYYY-MM-DD",
            help="指定查询日期，如 2026-02-16（不指定则用环境变量 BUNDESLIGA_DATE，再否则用柏林时区当天）",
        )
        args = parser.parse_args()
        api_key = os.environ.get("API_FOOTBALL_KEY")
        run(api_football_key=api_key, date_str=args.date)
