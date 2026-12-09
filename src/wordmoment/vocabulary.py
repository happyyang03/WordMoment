"""Stable TSV vocabulary files, import inspection and recoverable default edits."""
from dataclasses import dataclass, field
import csv
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import unicodedata
import uuid
import zipfile
import xml.etree.ElementTree as ET

HEADER = ('english', 'pos', 'meaning')
DEFAULT = '默认词库'
MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50000


def key(row):
    return tuple(value.casefold() for value in row)


def merge_rows(existing, incoming):
    """Replace all old senses of an overlapping English word with its latest row."""
    newest = {}
    for row in incoming:
        newest[row[0].casefold()] = tuple(row)
    previous = {}
    for row in existing:
        previous.setdefault(row[0].casefold(), []).append(tuple(row))
    added = sum(word not in previous for word in newest)
    unchanged = sum(previous.get(word) == [row] for word, row in newest.items())
    updated = len(newest) - added - unchanged
    result, emitted = [], set()
    for row in existing:
        word = row[0].casefold()
        if word not in newest:
            result.append(tuple(row))
        elif word not in emitted:
            result.append(newest[word])
            emitted.add(word)
    result.extend(row for word, row in newest.items() if word not in emitted)
    return result, added, updated, unchanged


def tsv_bytes(rows):
    out = io.StringIO(newline='')
    writer = csv.writer(out, delimiter='\t', lineterminator='\n')
    writer.writerow(HEADER)
    writer.writerows(rows)
    return out.getvalue().encode('utf-8')


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.writing-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()


def valid_name(name):
    name = unicodedata.normalize('NFC', name.strip())
    if not name or len(name) > 60 or name.startswith(('.', '_')) or name.endswith(('.', ' ')):
        raise ValueError('词库名称须为 1–60 个字符，不能以下划线或点开头，也不能以点结尾。')
    if any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name):
        raise ValueError('名称不能包含路径分隔符或 <>:"/\\|?* 等字符。')
    if name.casefold() in {'_reports', '_backups'} or re.match(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)', name, re.I):
        raise ValueError('这个名称被系统保留，请使用其他名称。')
    return name


@dataclass
class ImportReport:
    source: str
    name: str
    format: str = ''
    encoding: str = ''
    sha256: str = ''
    rows: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    total: int = 0
    blank: int = 0
    duplicates: int = 0
    cleaned: int = 0
    report_path: str = ''
    mode: str = 'new'
    target_id: str = ''
    target_sha256: str = ''
    added: int = 0
    updated: int = 0
    unchanged: int = 0

    @property
    def ok(self):
        return bool(self.rows) and not self.errors

    def as_dict(self):
        return {'schema_version': 1, 'name': self.name, 'source': self.source,
                'source_sha256': self.sha256, 'format': self.format, 'encoding': self.encoding,
                'total_records': self.total, 'valid_unique_records': len(self.rows),
                'blank_records': self.blank, 'duplicate_records': self.duplicates,
                'cleaned_records': self.cleaned, 'errors': self.errors, 'warnings': self.warnings,
                'can_import': self.ok, 'preview': self.rows[:10], 'mode': self.mode,
                'target_id': self.target_id, 'target_sha256': self.target_sha256,
                'added': self.added, 'updated': self.updated, 'unchanged': self.unchanged}

    def text(self):
        lines = [f'词库名称：{self.name}', f'源文件：{self.source}',
                 f'识别格式：{self.format or "未识别"}  编码：{self.encoding or "—"}',
                 f'检查 {self.total} 条记录；有效去重后 {len(self.rows)} 条；空行 {self.blank}；重复 {self.duplicates}；清洗 {self.cleaned} 条。',
                 '', '检查通过，可以确认导入。' if self.ok else '检查未通过，不能导入。请修正后重新检查。']
        lines += ['提示：' + warning for warning in self.warnings]
        lines += [f'第 {error["line"]} 行／记录：{error["message"]}' for error in self.errors[:100]]
        if len(self.errors) > 100:
            lines.append('更多错误见完整 JSON 检查报告。')
        if self.rows:
            lines += ['', '清洗后预览（最多 10 条）：', '\t'.join(HEADER)]
            lines += ['\t'.join(row) for row in self.rows[:10]]
        if self.report_path:
            lines += ['', f'完整报告：{self.report_path}']
        return '\n'.join(lines)


def clean_rows(records, report, latest=False, allow_empty=False):
    seen = {}
    first = True
    for number, row in records:
        report.total += 1
        if report.total > MAX_ROWS:
            report.errors.append({'line': number, 'message': f'记录超过 {MAX_ROWS} 条，请拆分文件。'})
            break
        if not isinstance(row, (list, tuple)):
            report.errors.append({'line': number, 'message': '每条记录必须是三列。'})
            continue
        if not row or all(x is None or str(x).strip() == '' for x in row):
            report.blank += 1
            continue
        if len(row) != 3 or any(isinstance(x, (dict, list, tuple, bool)) for x in row):
            report.errors.append({'line': number, 'message': '必须恰好三列，且字段必须是文本或普通数值。'})
            continue
        raw = tuple('' if x is None else str(x) for x in row)
        cleaned = tuple(re.sub(r'\s+', ' ', unicodedata.normalize('NFC', x).replace('\ufeff', '')).strip() for x in raw)
        if first and tuple(x.casefold() for x in cleaned) in {HEADER, ('英文', '词性', '中文释义'), ('单词', '词性', '释义')}:
            first = False
            continue
        first = False
        if any(not x for x in cleaned):
            report.errors.append({'line': number, 'message': '英文、词性、中文释义均不能为空。'})
            continue
        if any(len(x) > 300 for x in cleaned):
            report.errors.append({'line': number, 'message': '每列最多 300 字符；不会自动截断。'})
            continue
        if not re.search(r'[A-Za-z]', cleaned[0]) or re.search(r'[\u3400-\u9fff]', cleaned[0]):
            report.errors.append({'line': number, 'message': '英文列应包含英文字母，且不能含中文。'})
            continue
        if any(any(ord(c) < 32 for c in value) for value in cleaned):
            report.errors.append({'line': number, 'message': '字段包含无法保存的控制字符。'})
            continue
        if raw != cleaned:
            report.cleaned += 1
        fingerprint = cleaned[0].casefold() if latest else key(cleaned)
        if fingerprint in seen:
            report.duplicates += 1
            if latest:
                report.rows[seen[fingerprint]] = cleaned
            continue
        seen[fingerprint] = len(report.rows)
        report.rows.append(cleaned)
    if not report.rows and not report.errors and not allow_empty:
        report.errors.append({'line': 0, 'message': '没有有效词汇。'})


def decode(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16'), 'UTF-16'
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            return data.decode(encoding), encoding.upper()
        except UnicodeError:
            continue
    raise ValueError('无法识别编码，请转换为 UTF-8。')


def xlsx_records(data, report):
    ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(info.file_size for info in archive.infolist()) > 30 * 1024 * 1024:
            raise ValueError('XLSX 解压后超过 30 MB，请拆分。')
        if 'xl/workbook.xml' not in archive.namelist():
            raise ValueError('压缩文件不是 XLSX 工作簿；不支持 DOCX 或普通 ZIP。')
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        sheets = workbook.findall('s:sheets/s:sheet', ns)
        if not sheets:
            raise ValueError('工作簿没有工作表。')
        rid = sheets[0].get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
        rels = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
        relation = next((r for r in rels if r.get('Id') == rid), None)
        if relation is None or relation.get('TargetMode') == 'External':
            raise ValueError('无法读取第一张工作表。')
        target = relation.get('Target', '')
        member = target.lstrip('/') if target.startswith('/') else str(PurePosixPath('xl') / target)
        if '..' in PurePosixPath(member).parts:
            raise ValueError('工作表路径无效。')
        report.warnings.append(f'仅读取第一张工作表“{sheets[0].get("name", "") }”；公式单元格不接受。')
        strings = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            shared = ET.fromstring(archive.read('xl/sharedStrings.xml'))
            strings = [''.join(node.itertext()) for node in shared.findall('s:si', ns)]
        sheet = ET.fromstring(archive.read(member))
        for index, row in enumerate(sheet.findall('s:sheetData/s:row', ns), 1):
            number = int(row.get('r', index))
            cells = {}
            for cell in row.findall('s:c', ns):
                ref = cell.get('r', '')
                match = re.match(r'([A-Z]+)', ref)
                column = 0
                for c in match[1] if match else '':
                    column = column * 26 + ord(c) - 64
                if not column:
                    column = len(cells) + 1
                if cell.find('s:f', ns) is not None:
                    report.errors.append({'line': number, 'message': '含公式，请先粘贴为纯文本值。'})
                    continue
                kind = cell.get('t')
                value = cell.findtext('s:v', '', ns)
                if kind == 's':
                    value = strings[int(value)]
                elif kind == 'inlineStr':
                    node = cell.find('s:is', ns)
                    value = ''.join(node.itertext()) if node is not None else ''
                if value != '':
                    cells[column] = value
            width = max(cells, default=0)
            yield number, [cells.get(i, '') for i in range(1, min(width, 4) + 1)]


def inspect_file(path, name, latest=False, allow_empty=False):
    report = ImportReport(str(path), name)
    try:
        report.name = valid_name(name)
        path = Path(path)
        if not path.is_file():
            raise ValueError('请选择存在的文件。')
        if path.stat().st_size > MAX_BYTES:
            raise ValueError('文件超过 10 MB，请拆分后导入。')
        with path.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('文件超过 10 MB，请拆分后导入。')
        report.sha256 = hashlib.sha256(data).hexdigest()
        if data.startswith(b'PK\x03\x04'):
            report.format, report.encoding = 'XLSX', 'XML / Unicode'
            records = xlsx_records(data, report)
        else:
            if data.startswith((b'%PDF', b'\xd0\xcf\x11\xe0')):
                raise ValueError('不支持 PDF 或旧版 XLS；请先导出为 CSV、TSV 或 XLSX。')
            text, report.encoding = decode(data)
            if '\x00' in text:
                raise ValueError('文件包含二进制数据，无法提取三列词汇。')
            if path.suffix.casefold() == '.json' or text.lstrip().startswith(('[', '{')):
                report.format = 'JSON'
                payload = json.loads(text)
                if isinstance(payload, dict):
                    payload = payload.get('words', payload.get('词汇'))
                if not isinstance(payload, list):
                    raise ValueError('JSON 应为三列数组或包含 english、pos、meaning 的对象数组。')
                records = []
                for i, row in enumerate(payload, 1):
                    if isinstance(row, dict):
                        if set(row) == set(HEADER):
                            row = [row.get(k) for k in HEADER]
                        elif set(row) == {'英文', '词性', '中文释义'}:
                            row = [row.get(k) for k in ('英文','词性','中文释义')]
                        else:
                            row = None
                    records.append((i, row))
            else:
                try:
                    dialect = csv.Sniffer().sniff(text[:16384], delimiters='\t,;|')
                    delimiter = dialect.delimiter
                except csv.Error:
                    delimiter = '\t' if '\t' in text else ','
                report.format = {'\t':'TSV', ',':'CSV', ';':'分号文本', '|':'竖线文本'}[delimiter]
                reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
                records = ((reader.line_num, row) for row in reader)
        clean_rows(records, report, latest=latest, allow_empty=allow_empty)
    except (OSError, UnicodeError, ValueError, KeyError, IndexError, RecursionError, csv.Error, zipfile.BadZipFile, ET.ParseError) as exc:
        report.errors.append({'line': 0, 'message': str(exc)})
    return report


@dataclass(frozen=True)
class Library:
    id: str
    name: str
    directory: Path
    is_default: bool = False

    @property
    def path(self):
        return self.directory / 'words.tsv'


class LibraryManager:
    """Files are authoritative. SQLite stores searchable indexes and progress only."""
    def __init__(self, directory, seed):
        self.root, self.seed = Path(directory), Path(seed)
        self.root.mkdir(parents=True, exist_ok=True)
        self.warnings = []
        self.default = self.root / DEFAULT
        if not self.default.exists():
            seed_report = inspect_file(self.seed, DEFAULT)
            if not seed_report.ok:
                raise ValueError('初始默认词库不合法：' + seed_report.text())
            self._create(DEFAULT, seed_report.rows, library_id='default')

    def _create(self, name, rows, library_id=None):
        name = valid_name(name)
        if any(p.name.casefold() == name.casefold() for p in self.root.iterdir()):
            raise ValueError('词库名称已存在，请换一个名称；不会覆盖已有文件。')
        target = self.root / name
        temporary = self.root / ('.pending-' + uuid.uuid4().hex)
        temporary.mkdir()
        try:
            atomic_write(temporary / 'words.tsv', tsv_bytes(rows))
            info = {'schema_version': 1, 'id': library_id or uuid.uuid4().hex, 'name': name}
            atomic_write(temporary / 'meta.json', json.dumps(info, ensure_ascii=False, indent=2).encode('utf-8'))
            temporary.rename(target)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        return Library(info['id'], name, target, info['id'] == 'default')

    def libraries(self):
        result, warnings, ids = [], [], set()
        for directory in sorted(self.root.iterdir(), key=lambda p: p.name):
            if not directory.is_dir() or directory.name.startswith(('.', '_')):
                continue
            try:
                if directory.is_symlink():
                    raise ValueError('不读取链接目录。')
                info = json.loads((directory / 'meta.json').read_text(encoding='utf-8'))
                if info.get('schema_version') != 1:
                    raise ValueError('未知词库格式版本，不会自动改写文件。')
                ident = info['id']
                if not isinstance(ident, str) or not ident or ident in ids:
                    raise ValueError('词库标识为空或重复。')
                if ident == 'default' and directory != self.default:
                    raise ValueError('默认词库标识只能用于默认目录。')
                ids.add(ident)
                result.append(Library(ident, directory.name, directory, ident == 'default'))
            except (OSError, ValueError, KeyError) as exc:
                warnings.append(f'{directory.name}：{exc}')
        self.warnings = warnings
        return sorted(result, key=lambda lib: (not lib.is_default, lib.name))

    def get(self, ident):
        lib = next((lib for lib in self.libraries() if lib.id == ident), None)
        if lib is None:
            raise ValueError('词库不存在，请重新选择。')
        return lib

    def read(self, library):
        report = inspect_file(library.path, library.name, allow_empty=True)
        if report.errors:
            raise ValueError(report.text())
        return report.rows

    def create_empty(self, name):
        return self._create(name, [])

    def delete_words(self, ident, selected, expected_sha256):
        library = self.get(ident)
        if hashlib.sha256(library.path.read_bytes()).hexdigest() != expected_sha256:
            raise ValueError('词库已变化，请重新选择要删除的单词。')
        rows = self.read(library)
        wanted = {key(row) for row in selected}
        available = {key(row) for row in rows}
        if not wanted or not wanted <= available:
            raise ValueError('选中的单词已变化，请重新读取词库。')
        kept = [row for row in rows if key(row) not in wanted]
        backup = self.backup_library(library)
        atomic_write(library.path, tsv_bytes(kept))
        return len(rows)-len(kept), backup

    def inspect(self, path, name='', mode='new', target_id=None):
        if mode not in ('new', 'existing'):
            raise ValueError('未知导入模式。')
        target = self.get(target_id) if mode == 'existing' else None
        report = inspect_file(path, target.name if target else name, latest=True)
        report.mode = mode
        if target:
            report.target_id = target.id
            report.target_sha256 = hashlib.sha256(target.path.read_bytes()).hexdigest()
            rows = self.read(target)
            _, report.added, report.updated, report.unchanged = merge_rows(rows, report.rows)
        else:
            report.added = len(report.rows)
            if any(lib.name.casefold() == report.name.casefold() for lib in self.libraries()):
                report.errors.append({'line': 0, 'message': '这个名称已有词库，请换个名字。'})
        if report.duplicates:
            report.warnings.append('文件中重复的英文，保留最后一条提交内容。')
        folder = self.root / '_reports'
        folder.mkdir(exist_ok=True)
        report.report_path = str(folder / (datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:8] + '.json'))
        atomic_write(Path(report.report_path), json.dumps(report.as_dict(), ensure_ascii=False, indent=2).encode('utf-8'))
        return report

    def commit(self, report, confirmed=False):
        if not confirmed:
            raise ValueError('请先确认导入。')
        if not report.ok:
            raise ValueError('文件检查未通过，请修改后重试。')
        with Path(report.source).open('rb') as stream:
            current = stream.read(MAX_BYTES + 1)
        if hashlib.sha256(current).hexdigest() != report.sha256:
            raise ValueError('文件已变化，请重新选择文件。')
        if report.mode == 'new':
            return self._create(report.name, report.rows)
        library = self.get(report.target_id)
        if hashlib.sha256(library.path.read_bytes()).hexdigest() != report.target_sha256:
            raise ValueError('词库已变化，请重新选择文件，避免覆盖最近的修改。')
        merged, _, _, _ = merge_rows(self.read(library), report.rows)
        content = tsv_bytes(merged)
        if library.path.read_bytes() != content:
            self.backup_library(library)
            atomic_write(library.path, content)
        return library

    def backup_library(self, library):
        if not library.is_default:
            return None
        folder = library.directory / 'backups'
        folder.mkdir(exist_ok=True)
        data = library.path.read_bytes()
        original = folder / 'original.tsv'
        if not original.exists():
            atomic_write(original, data)
        path = folder / (datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:8] + '.tsv')
        atomic_write(path, data)
        return path

    def add_word(self, ident, row):
        lib = self.get(ident)
        report = ImportReport('', lib.name)
        clean_rows([(1, row)], report)
        if not report.ok:
            raise ValueError(report.text())
        rows = self.read(lib)
        merged, added, updated, _ = merge_rows(rows, report.rows)
        if not added and not updated:
            return 0, None
        backup = self.backup_library(lib)
        atomic_write(lib.path, tsv_bytes(merged))
        return added + updated, backup

    def reset_default(self):
        library = self.get('default')
        original = library.directory / 'backups' / 'original.tsv'
        source = original if original.exists() else self.seed
        report = inspect_file(source, library.name, allow_empty=True)
        if report.errors:
            raise ValueError('备份无法读取，当前词库没有改变。')
        if not original.exists():
            atomic_write(original, tsv_bytes(report.rows))
        backup = self.backup_library(library)
        atomic_write(library.path, tsv_bytes(report.rows))
        return backup

    def synchronize(self, store):
        libraries = self.libraries()
        issues = list(self.warnings)
        valid = []
        for lib in libraries:
            try:
                rows = self.read(lib)
                store.sync_library(lib.id, rows)
                valid.append(lib.id)
            except (OSError, ValueError) as exc:
                # Hide a broken library from display without altering its file or progress.
                issues.append(f'{lib.name}：{exc}')
        store.retain_libraries(valid)
        if not store.get('file_libraries_v1', False):
            original_keys = {key(row) for row in self.read(self.get('default'))}
            assigned_keys = {key(row[1:4]) for ident in valid for row in store.words(ident)}
            extra = [tuple(row[1:4]) for row in store.words() if key(row[1:4]) not in original_keys | assigned_keys]
            if extra:
                name = '历史自定义词库'
                suffix = 1
                names = {lib.name for lib in libraries}
                while name in names:
                    suffix += 1
                    name = f'历史自定义词库 {suffix}'
                lib = self._create(name, extra)
                store.sync_library(lib.id, extra)
            store.set('file_libraries_v1', True)
        self.warnings = issues
        return issues
