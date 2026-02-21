# 德甲比赛优秀球员分析

获取当天德甲比赛对阵与阵容，结合 Understat（xG/KP90）和 Sofascore（评分）数据，找出**未在阵容中的优秀球员**。

## 功能

1. **赛程与阵容**：获取当天所有德甲比赛及双方阵容
   - 优先使用 Sofascore API（无需 API Key）
   - 备选：API-Football（需 RapidAPI Key）

2. **Understat**：各队 xG 前五、KP90 前五球员（`understatapi` 库）

3. **Sofascore**：各队当赛季评分前十球员（直接调用其 API，无需 Key）

4. **对比**：列出在 xG/KP90/评分前列但未出现在阵容中的球员

## 安装

```bash
pip install -r requirements.txt
```

## 配置（可选）

Sofascore 可能返回 403，建议配置以下任一数据源获取赛程：

1. **football-data.org**（推荐，免费）：[注册](https://www.football-data.org/client/register)后获取 Token，填入 `config.py` 的 `FOOTBALL_DATA_ORG_TOKEN`
2. **API-Football**：在 [RapidAPI](https://rapidapi.com/api-sports/api/api-football) 注册，将 Key 填入 `API_FOOTBALL_KEY`
3. **openfootball**：无需配置，程序会自动从开源数据解析当日赛程（仅赛程，无阵容）

## 运行

```bash
python bundesliga_analysis.py
```

### 演示模式（无需赛程 API）

当 Sofascore 返回 403 或未配置 API-Football 时，可用演示模式验证 Understat 数据：

```bash
python bundesliga_analysis.py --demo
```

### 命令行指定日期

```bash
python bundesliga_analysis.py -d 2026-02-16
# 或
python bundesliga_analysis.py --date 2026-02-16
```

### 环境变量

- `API_FOOTBALL_KEY`：API-Football Key，用于赛程/阵容备选
- `BUNDESLIGA_DATE`：指定日期，格式 `YYYY-MM-DD`，用于测试

## GUI 界面

带图形界面运行（可选）：

```bash
python bundesliga_gui.py
```

- **查询日期**：输入 `YYYY-MM-DD`，或点「今天」使用柏林时区当天
- **开始分析**：在后台拉取赛程与数据，结果在下方文本框实时输出

## 打包为 exe

1. 安装打包依赖：
   ```bash
   pip install -r requirements-build.txt
   ```
2. 执行打包（Windows）：
   ```bash
   build_exe.bat
   ```
   或手动：
   ```bash
   pyinstaller --clean bundesliga_gui.spec
   ```
3. 生成的可执行文件在 `dist/BundesligaAnalysis.exe`，无控制台窗口。
4. **Playwright / 比赛数据**：
   - exe 不包含 Chromium。若运行后提示「今日无德甲比赛」或出现「Playwright 获取赛程失败」：
     - **方式 A**：在本机先安装 Chromium（需已安装 Python）：  
       `pip install playwright` 后执行 `playwright install chromium`
     - **方式 B（便携）**：将 exe 与 `安装浏览器.bat` 放在同一目录，先运行 `安装浏览器.bat`（需本机有 Python 和 playwright），会生成 `playwright-browsers` 文件夹，再将此文件夹与 exe 一起拷贝到目标电脑使用。
   - 打包后 exe 会从**当前工作目录**加载同目录下的 `config.py`（可选）；若找不到比赛数据，请查看 GUI 输出区中的具体错误信息。

## 数据源说明

- **Sofascore**：公开 API（`api.sofascore.com`），无需认证，用于今日赛程、阵容、当赛季球员评分
- **Understat**：通过 `understatapi` 库抓取 understat.com 数据
- **API-Football**：需 RapidAPI Key，免费 100 次/天，用作赛程/阵容备选

## 注意事项

- 未开球的比赛可能暂无阵容数据，届时“未在阵容中的优秀球员”会包含更多人选
- 球队/球员名在不同数据源间可能存在拼写差异，程序会做模糊匹配
- Sofascore 与 Understat 均为非官方接口，可能随网站变更失效
