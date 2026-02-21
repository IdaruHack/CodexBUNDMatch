@echo off
chcp 65001 >nul
echo 正在为「德甲比赛优秀球员分析」安装 Playwright Chromium ...
echo.

set "BROWSERS_DIR=%~dp0playwright-browsers"
set "PLAYWRIGHT_BROWSERS_PATH=%BROWSERS_DIR%"

echo 浏览器将安装到: %BROWSERS_DIR%
echo 请确保已安装: pip install playwright
echo.

python -m playwright install chromium
if errorlevel 1 (
    echo 安装失败
    pause
    exit /b 1
)

echo.
echo 安装完成。可将 playwright-browsers 文件夹与 BundesligaAnalysis.exe 放在同一目录使用。
pause
