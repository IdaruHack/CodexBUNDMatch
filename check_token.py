"""检测 FOOTBALL_DATA_ORG_TOKEN 是否可用"""
import os
import sys

token = os.environ.get("FOOTBALL_DATA_ORG_TOKEN", "")
if not token:
    try:
        from config import FOOTBALL_DATA_ORG_TOKEN
        token = FOOTBALL_DATA_ORG_TOKEN or ""
    except ImportError:
        print("ERROR: config.py 不存在，请复制 config.example.py 为 config.py 并填入 Token")
        sys.exit(1)
if not token or "your_" in token:
    print("ERROR: FOOTBALL_DATA_ORG_TOKEN 未配置或仍为示例值")
    sys.exit(1)

import requests

# 代理（与主程序一致）
def _proxies():
    import os
    p = os.environ.get("PROXY")
    if not p:
        try:
            from config import PROXY
            p = PROXY or ""
        except (ImportError, AttributeError):
            p = ""
    if p and str(p).strip():
        x = str(p).strip()
        return {"http": x, "https": x}
    return None

r = requests.get(
    "https://api.football-data.org/v4/competitions/BL1/matches",
    headers={"X-Auth-Token": token},
    params={"dateFrom": "2025-02-14", "dateTo": "2025-02-16"},
    timeout=10,
    proxies=_proxies() or {},
)
if r.status_code == 200:
    data = r.json()
    n = len(data.get("matches", []))
    print("OK: Token 有效")
    print(f"  2025-02-15 德甲赛程: {n} 场")
elif r.status_code == 401:
    print("ERROR: Token 无效或已过期")
elif r.status_code == 403:
    print("ERROR: 无权限访问 (403)")
else:
    print(f"ERROR: HTTP {r.status_code} - {r.text[:200]}")
