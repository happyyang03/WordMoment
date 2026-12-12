from pathlib import Path
import runpy
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct,
    VarFileInfo, VarStruct,
)

root = Path(SPECPATH)
version = runpy.run_path(str(root / 'src/wordmoment/__init__.py'))['__version__']
version_tuple = tuple(map(int, version.split('.'))) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version_tuple, prodvers=version_tuple,
                     mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('FileDescription', '词刻 WordMoment'),
        StringStruct('FileVersion', version),
        StringStruct('ProductName', 'WordMoment'),
        StringStruct('ProductVersion', version),
        StringStruct('OriginalFilename', 'WordMoment.exe'),
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])],
)
a = Analysis(
    [str(root / 'app.py')],
    pathex=[str(root / 'src')],
    binaries=[],
    datas=[
        (str(root / 'src/wordmoment/data/v2'), 'wordmoment/data/v2'),
        (str(root / 'src/wordmoment/assets'), 'wordmoment/assets'),
        (str(root / 'LICENSE'), '.'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='WordMoment',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / 'src/wordmoment/assets/icon.ico'),
    version=version_info,
)
