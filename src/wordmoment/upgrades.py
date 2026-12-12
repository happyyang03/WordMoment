"""Import legacy project libraries into the stable user data directory once."""
import json
from pathlib import Path
import shutil
import uuid

from .vocabulary import atomic_write, valid_name


def migrate_library_location(source, destination):
    source, destination = Path(source), Path(destination)
    if not source.is_dir() or source.resolve() == destination.resolve():
        return []
    destination.mkdir(parents=True, exist_ok=True)
    ledger = destination/'.legacy-location.json'
    try:
        recorded = json.loads(ledger.read_text(encoding='utf-8')) if ledger.exists() else []
        if not isinstance(recorded, list) or not all(isinstance(identifier, str) for identifier in recorded):
            raise ValueError('迁移记录格式无效')
        migrated = set(recorded)
    except (OSError, ValueError, TypeError) as exc:
        return [f'无法读取词库迁移记录：{exc}']
    issues = []
    existing = {}
    for meta in destination.glob('*/meta.json'):
        try:
            info = json.loads(meta.read_text(encoding='utf-8'))
            if isinstance(info, dict) and isinstance(info.get('id'), str):
                existing[info['id']] = meta.parent
        except (OSError, ValueError):
            continue
    for directory in source.iterdir():
        if not directory.is_dir() or directory.name.startswith(('.', '_')):
            continue
        temporary = None
        try:
            valid_name(directory.name)
            paths = (directory, directory/'meta.json', directory/'words.tsv')
            if any(p.is_symlink() or getattr(p.lstat(), 'st_file_attributes', 0) & 0x400 for p in paths):
                raise ValueError('链接目录或文件不自动迁移')
            meta = paths[1].read_bytes()
            words = paths[2].read_bytes()
            info = json.loads(meta.decode('utf-8'))
            if not isinstance(info, dict) or info.get('schema_version') != 2 or not isinstance(info.get('id'), str) or not info['id']:
                raise ValueError('词库身份信息无效')
            if info['id'] in migrated:
                continue  # Never replace newer user data with an old source copy.
            if info['id'] in existing:
                migrated.add(info['id'])
                atomic_write(ledger, json.dumps(sorted(migrated)).encode('utf-8'))
                continue
            target = destination/directory.name
            if target.exists():
                raise ValueError('目标存在同名词库，已保留双方内容')
            temporary = destination/('.upgrade-'+uuid.uuid4().hex)
            temporary.mkdir()
            atomic_write(temporary/'meta.json', meta)
            atomic_write(temporary/'words.tsv', words)
            if paths[1].read_bytes() != meta or paths[2].read_bytes() != words:
                raise ValueError('原词库正在修改，请保存后重新启动')
            temporary.rename(target)
            existing[info['id']] = target
            migrated.add(info['id'])
            atomic_write(ledger, json.dumps(sorted(migrated)).encode('utf-8'))
        except (OSError, ValueError) as exc:
            issues.append(f'{directory.name}：{exc}')
        finally:
            if temporary is not None and temporary.exists():
                shutil.rmtree(temporary)
    return issues
