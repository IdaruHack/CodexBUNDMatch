# PyInstaller spec: 德甲分析 GUI 单文件 exe
# 用法: pyinstaller bundesliga_gui.spec

# 若需打包 Playwright 的 Chromium，体积会很大，通常建议用户单独执行 playwright install chromium

a = Analysis(
    ['bundesliga_gui.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'bundesliga_analysis',
        'requests',
        'understatapi',
        'bs4',
        'zoneinfo',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='BundesligaAnalysis',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,   # 不显示黑色控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements=None,
    icon=None,  # 可设置 icon='icon.ico'
)
