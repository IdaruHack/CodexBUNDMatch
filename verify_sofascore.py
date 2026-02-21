"""
参考 https://github.com/victorstdev/sofascore-api-stats 验证 Sofascore API 可用性

测试接口：
1. tournament/{id}/seasons - 获取赛季列表
2. tournament/{id}/season/{season}/events - 获取赛季所有比赛
3. sport/football/scheduled-events/{date} - 按日期获取赛程（我们原先用的）
"""

import json
import os
import sys
from datetime import datetime

import requests

# 先试 GitHub 项目的 headers，若 403 则加 Origin/Referer
HEADERS_MINIMAL = {
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
}
HEADERS_FULL = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.sofascore.com",
    "Referer": "https://www.sofascore.com/",
}

# 德甲：GitHub 项目用 tournament id 42
BUNDESLIGA_TOURNAMENT_ID = 42


def get_proxies():
    proxy = os.environ.get("PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY")
    if not proxy:
        try:
            from config import PROXY
            proxy = PROXY or ""
        except (ImportError, AttributeError):
            pass
    if proxy and str(proxy).strip():
        return {"http": proxy.strip(), "https": proxy.strip()}
    return None


def test_api(name: str, url: str, headers=None) -> tuple:
    """测试单个 API，返回 (成功, 数据)。先试 minimal，403 则试 full headers"""
    proxies = get_proxies() or {}
    for hdr_name, hdr in [("minimal", HEADERS_MINIMAL), ("full", HEADERS_FULL)]:
        try:
            r = requests.get(url, headers=hdr, timeout=15, proxies=proxies if proxies else None)
            print(f"  [{name}] {hdr_name} -> status={r.status_code}")
            if r.status_code == 200:
                return True, r.json()
        except Exception as e:
            print(f"  [{name}] {hdr_name} error: {e}")
            break
    return False, None


def main():
    print("=" * 60)
    print("Sofascore API 验证（参考 victorstdev/sofascore-api-stats）")
    print("=" * 60)
    proxies = get_proxies()
    if proxies:
        print("使用代理:", list(proxies.values())[0][:50] + "...")
    else:
        print("无代理")

    # 1. 获取赛季
    url1 = f"https://api.sofascore.com/api/v1/tournament/{BUNDESLIGA_TOURNAMENT_ID}/seasons"
    ok1, data1 = test_api("tournament/seasons", url1)
    seasons = (data1 or {}).get("seasons", [])
    if not ok1 or not seasons:
        if not ok1:
            print("  直接 API 不可用")
        else:
            print("  无赛季数据")
        ok1 = False

    if ok1:
        latest = seasons[0]
        season_id = latest.get("id")
        year = latest.get("year", "?")
        print(f"  最新赛季: id={season_id}, year={year}")

        # 2. 获取赛季所有比赛
        url2 = f"https://api.sofascore.com/api/v1/tournament/{BUNDESLIGA_TOURNAMENT_ID}/season/{season_id}/events"
        ok2, data2 = test_api("tournament/season/events", url2)
        if not ok2:
            print("\n失败：无法获取赛季比赛列表")
        else:
            events = data2.get("events", [])
            print(f"  共 {len(events)} 场比赛")

            # 按日期分组展示
            today = datetime.now().strftime("%Y-%m-%d")
            yesterday_ts = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp() - 86400
            yesterday_str = datetime.fromtimestamp(yesterday_ts).strftime("%Y-%m-%d")
            by_date = {}
            for ev in events:
                ts = ev.get("startTimestamp")
                if ts:
                    d = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                    by_date.setdefault(d, []).append(ev)

            for label, d in [("今天", today), ("昨天", yesterday_str)]:
                evs = by_date.get(d, [])
                print(f"\n  {label} ({d}): {len(evs)} 场")
                for e in evs[:5]:
                    h = e.get("homeTeam", {}).get("name", "?")
                    a = e.get("awayTeam", {}).get("name", "?")
                    code = e.get("status", {}).get("code", "?")
                    print(f"    {h} vs {a} (status={code})")

            # 3. 测试 scheduled-events
            print("\n--- 测试 scheduled-events 接口 ---")
            url3 = f"https://api.sofascore.com/api/v1/sport/football/scheduled-events/{today}"
            ok3, data3 = test_api("scheduled-events/" + today, url3)
            if ok3:
                all_ev = data3.get("events", [])
                bl = [e for e in all_ev if (e.get("tournament", {}).get("uniqueTournament") or e.get("uniqueTournament", {}) or {}).get("id") == 35]
                print(f"  总赛程: {len(all_ev)} 场, 德甲: {len(bl)} 场")

            # 4. 测试 event/lineups
            if events:
                ev_id = events[0].get("id")
                ok4, _ = test_api("event/lineups", f"https://api.sofascore.com/api/v1/event/{ev_id}/lineups")

    # 5. Playwright 方案（当直接 API 403 时）：先加载页面再请求 API
    if not ok1:
        print("\n--- 尝试 Playwright 方案（先加载页面获取 cookie）---")
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent=HEADERS_FULL["User-Agent"],
                    extra_http_headers={"Accept": "application/json"},
                )
                page = context.new_page()
                page.goto(
                    "https://www.sofascore.com/tournament/football/germany/bundesliga/35",
                    wait_until="domcontentloaded",
                    timeout=20000,
                )
                r = page.request.get(url1, headers={"Accept": "application/json"})
                st = r.status
                print(f"  [Playwright tournament/seasons] status={st}")
                pw_ok = False
                if st == 200:
                    data1 = r.json()
                    seasons = data1.get("seasons", [])
                    if seasons:
                        latest = seasons[0]
                        season_id = latest.get("id")
                        print(f"  Playwright 成功！最新赛季 id={season_id}")
                        url2 = f"https://api.sofascore.com/api/v1/tournament/{BUNDESLIGA_TOURNAMENT_ID}/season/{season_id}/events"
                        r2 = page.request.get(url2, headers={"Accept": "application/json"})
                        print(f"  [Playwright season/events] status={r2.status}")
                        if r2.status == 200:
                            pw_ok = True
                            evs = r2.json().get("events", [])
                            print(f"  共 {len(evs)} 场德甲比赛")
                browser.close()
        except ImportError:
            print("  未安装 playwright，运行: pip install playwright && playwright install chromium")
        except Exception as e:
            print(f"  Playwright 失败: {e}")

    print("\n" + "=" * 60)
    if ok1:
        print("结论: 直接 API 可用，可使用 tournament/season/events 按日期筛选")
    else:
        print("结论: 直接 API 返回 403，需使用 Playwright 爬虫获取赛程")
    print("=" * 60)


if __name__ == "__main__":
    main()
