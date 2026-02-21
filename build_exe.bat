@echo off
chcp 65001 >nul
echo 正在打包「德甲比赛优秀球员分析」GUI 为 exe ...
echo.

if not exist "venv" (
    echo 建议先创建虚拟环境并安装依赖:
    echo   python -m venv venv
    echo   venv\Scripts\activate
    echo   pip install -r requirements.txt
    echo   pip install pyinstaller
    echo.
)

pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo 请先安装 PyInstaller: pip install pyinstaller
    pause
    exit /b 1
)

pyinstaller --clean bundesliga_gui.spec
if errorlevel 1 (
    echo 打包失败
    pause
    exit /b 1
)

echo.
echo 打包完成。可执行文件在: dist\BundesligaAnalysis.exe
echo 注意: 首次使用需在本机执行 playwright install chromium（或使用已安装的 Chromium）。
pause
