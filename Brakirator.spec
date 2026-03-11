# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['s7_plc_monitor.py'],
    pathex=[],
    binaries=[('snap7.dll', '.')],
    datas=[('plc_config.json', '.'), ('brakirator.ico', '.')],
    hiddenimports=[
        'snap7',
        'snap7.client',
        'snap7.util',
        'snap7.common',
        'matplotlib',
        'matplotlib.backends.backend_tkagg',
        'matplotlib.backends.backend_pdf',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [('O', None, 'OPTION'), ('O', None, 'OPTION')],
    name='Brakirator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='brakirator.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
