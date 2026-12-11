"""Build four default TSV libraries from a pinned ECDICT CSV and license."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.vocabulary import ImportReport, clean_rows, tsv_bytes

BOOKS = [('cet4', '四级英语', 'cet4'), ('cet6', '六级英语', 'cet6'),
         ('postgraduate', '考研英语', 'ky'), ('ielts', '雅思英语', 'ielts')]


def build(source, license_path, output, commit):
    grouped = {ident: {} for ident, _, _ in BOOKS}
    rejected = {ident: [] for ident, _, _ in BOOKS}
    with source.open(encoding='utf-8-sig', newline='') as stream:
        for number, item in enumerate(csv.DictReader(stream), 2):
            tags = set(item['tag'].split())
            matches = [ident for ident, _, tag in BOOKS if tag in tags]
            if not matches:
                continue
            report = ImportReport('', 'ECDICT')
            clean_rows([(number, [item['word'], item['translation']])], report)
            if report.errors or not report.rows:
                for ident in matches:
                    rejected[ident].append({'line': number, 'word': item['word'], 'errors': report.errors})
                continue
            word, meaning = report.rows[0]
            for ident in matches:
                grouped[ident][word.casefold()] = (word, meaning)
    output.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    catalog, reports = [], []
    for ident, name, tag in BOOKS:
        rows = sorted(grouped[ident].values(), key=lambda row: row[0].casefold())
        if not rows:
            raise ValueError(f'Empty category: {tag}')
        (output / f'{ident}.tsv').write_bytes(tsv_bytes(rows))
        catalog.append({'id': ident, 'name': name, 'file': f'{ident}.tsv'})
        reports.append({'id': ident, 'name': name, 'source': 'https://github.com/skywind3000/ECDICT',
                        'commit': commit, 'source_sha256': digest, 'tag': tag,
                        'words': len(rows), 'rejected': rejected[ident]})
        print(ident, len(rows), 'rejected', len(rejected[ident]))
    (output / 'catalog.json').write_text(json.dumps({'schema_version': 2, 'libraries': catalog}, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'conversion-report.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'LICENSE').write_bytes(license_path.read_bytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('license', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args()
    build(args.source, args.license, args.output, args.commit)
