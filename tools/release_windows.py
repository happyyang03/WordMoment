"""Build a tested Windows portable release from a source checkout."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import runpy
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYINSTALLER_VERSION = '6.22.3'


def runtime_licenses(override=None):
    if override:
        directory = Path(override).resolve()
        result = {name: directory / name for name in
                  ('PYTHON-LICENSE.txt', 'TCL-LICENSE.txt', 'TK-LICENSE.txt')}
    else:
        import tkinter
        prefix = Path(sys.base_prefix)
        tcl = Path(tkinter.Tcl().eval('info library'))
        python = next((p for p in (prefix / 'LICENSE_PYTHON.txt', prefix / 'LICENSE.txt')
                       if p.is_file()), prefix / 'LICENSE.txt')
        tcl_license = tcl / 'license.terms'
        if not tcl_license.is_file():
            # Conda keeps Tcl's notice in the cached package rather than lib/tcl*.
            for meta in sorted((prefix / 'conda-meta').glob('tk-*.json')):
                source = json.loads(meta.read_text(encoding='utf-8')).get('link', {}).get('source')
                if source:
                    candidates = sorted((Path(source) / 'info/licenses').glob('tcl*/license.terms'))
                    if candidates:
                        tcl_license = candidates[0]
                        break
        result = {'PYTHON-LICENSE.txt': python, 'TCL-LICENSE.txt': tcl_license,
                  'TK-LICENSE.txt': tcl.parent / ('tk' + str(tkinter.TkVersion)) / 'license.terms'}
    missing = [str(p) for p in result.values() if not p.is_file()]
    if missing:
        raise ValueError('缺少运行环境许可证：' + ', '.join(missing) +
                         '。可用 --runtime-licenses 指定含 PYTHON-LICENSE.txt、TCL-LICENSE.txt、TK-LICENSE.txt 的目录。')
    return result


def release_files(version, licenses):
    files = {
        'WordMoment.exe': ROOT / 'dist/WordMoment.exe',
        'LICENSE': ROOT / 'LICENSE',
        'CHANGELOG.md': ROOT / 'CHANGELOG.md',
        'docs/guide.md': ROOT / 'docs/guide.md',
        'docs/themes.md': ROOT / 'docs/themes.md',
        'licenses/ECDICT-LICENSE': ROOT / 'src/wordmoment/data/v2/LICENSE',
        **{'licenses/' + name: path for name, path in licenses.items()},
    }
    contents = {name: path.read_bytes() for name, path in files.items()}
    contents['使用说明.txt'] = (
        f'词刻 WordMoment {version}\r\n\r\n'
        '解压整个压缩包后，双击 WordMoment.exe 启动，无需安装 Python。\r\n'
        '首次启动需解压运行资源，请稍候。使用方法见 docs/guide.md。\r\n'
        '版本号显示在主窗口侧栏，更新内容见 CHANGELOG.md。\r\n'
        '设置、学习记录和个人词库默认保存在 %LOCALAPPDATA%\\WordMoment。\r\n'
        '更新时先关闭程序，再替换程序文件；请保留用户数据目录。\r\n'
        '本程序为未签名的 Windows x64 便携版。\r\n'
    ).encode('utf-8')
    contents['SHA256SUMS.txt'] = ''.join(
        hashlib.sha256(raw).hexdigest() + '  ' + name + '\n'
        for name, raw in sorted(contents.items())).encode('utf-8')
    return contents


def clean_old_releases(dist, version):
    """Remove only recognized obsolete build outputs after a successful release."""
    patterns = (
        r'WordMoment-(\d+\.\d+\.\d+)-windows-x64\.(?:zip|sha256)',
        r'wordmoment-(\d+\.\d+\.\d+)-py3-none-any\.whl',
    )
    removed = []
    for path in dist.iterdir():
        if not path.is_file() or path.is_symlink():
            continue
        match = next((m for pattern in patterns if (m := re.fullmatch(pattern, path.name))), None)
        if match and match[1] != version:
            path.unlink()
            removed.append(path.name)
    legacy = dist / 'SHA256SUMS.txt'
    if legacy.is_file() and not legacy.is_symlink():
        lines = legacy.read_text(encoding='utf-8').splitlines()
        if lines and all(re.fullmatch(r'[a-f0-9]{64}  (?:WordMoment\.exe|WordMoment-\d+\.\d+\.\d+-windows-x64\.zip)', line) for line in lines):
            legacy.unlink()
            removed.append(legacy.name)
    return removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-licenses', help='运行环境许可证目录（无法自动查找时使用）')
    args = parser.parse_args()
    if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64') or sys.maxsize <= 2**32:
        raise ValueError('请使用 Windows x64 和 64 位 Python 构建。')
    if importlib.metadata.version('pyinstaller') != PYINSTALLER_VERSION:
        raise ValueError(f'请安装 PyInstaller=={PYINSTALLER_VERSION}。')
    version = runpy.run_path(str(ROOT / 'src/wordmoment/__init__.py'))['__version__']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('版本号必须为三段数字，例如 1.0.0。')
    if f'## {version} — ' not in (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'):
        raise ValueError(f'请先在 CHANGELOG.md 中添加 {version} 的更新说明。')
    licenses = runtime_licenses(args.runtime_licenses)
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', 'WordMoment.spec'], cwd=ROOT, check=True)
    dist = ROOT / 'dist'
    archive = dist / f'WordMoment-{version}-windows-x64.zip'
    contents = release_files(version, licenses)
    fd, temporary = tempfile.mkstemp(suffix='.zip', dir=dist)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for name, raw in contents.items():
                bundle.writestr('WordMoment/' + name, raw)
        with zipfile.ZipFile(temporary) as bundle:
            if bundle.testzip() is not None:
                raise ValueError('发布包校验失败。')
        os.replace(temporary, archive)
    finally:
        Path(temporary).unlink(missing_ok=True)
    checksum = archive.with_suffix('.sha256')
    checksum.write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n', encoding='utf-8')
    removed = clean_old_releases(dist, version)
    if removed:
        print('已清理旧构建产物：' + ', '.join(removed), flush=True)
    print(f'发布包：{archive}\n校验文件：{checksum}', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, importlib.metadata.PackageNotFoundError) as exc:
        print(f'发布失败：{exc}', file=sys.stderr)
        sys.exit(1)
