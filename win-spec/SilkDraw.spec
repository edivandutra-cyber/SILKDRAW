# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['Z:/home/edivan/silkdraw/main.py'],
    pathex=[],
    binaries=[],
    datas=[('Z:/home/edivan/silkdraw/app/assets', 'app/assets'), ('Z:/home/edivan/silkdraw/packaging/silkdraw.png', 'packaging'), ('Z:/home/edivan/silkdraw/packaging/SilkDraw-Manual.pdf', 'packaging')],
    hiddenimports=['PySide6.QtPdf', 'PySide6.QtPdfWidgets'],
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
    [],
    exclude_binaries=True,
    name='SilkDraw',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['Z:/home/edivan/silkdraw/packaging/silkdraw.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SilkDraw',
)
