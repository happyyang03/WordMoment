"""Rebuild from downloaded ECDICT CSV; no network access at runtime."""
import csv
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'src' / 'wordmoment' / 'data'
source = ROOT / 'work' / 'ecdict.csv'
selected = []
counts = dict(source_rows=0, ielts_rows=0, selected_ielts_rows=0, core_only_rows=0,
              missing_translation=0, truncated_meanings=0, inferred_pos=0, editorial_pos=0, unknown_pos=0)
editorial = {}
for pos, words in {
    'n.': 'accountants approaches booklist cola countries credit_card crops drop-out flowers grants hiring ice_cream ideas internet mobile_phone movie_theater post_office prime_minister processing recycling reflexion swearing the_web topics trading',
    'adj.': 'higher low-risk mathematic remaining stronger water-proof upsetting well_known hard-working',
    'adv.': 'illegally', 'adj./adv.': 'online', 'v.': 'burnt knitted fund-raising',
    'n. (地名)': 'wollongong', '称谓': 'Mr Mrs',
    'abbr.': 'B.C. C CM CT G GM hats K km MG mm MS ohp p P.M. PETS phd PT TV dvd'
}.items():
    editorial.update({w.replace('_',' ').casefold():pos for w in words.split()})
seen = set()
with source.open(encoding='utf-8-sig', newline='') as f:
    for row in csv.DictReader(f):
        counts['source_rows'] += 1
        ielts = 'ielts' in row['tag'].split()
        core = row['oxford'] == '1' or 'cet4' in row['tag'].split()
        if ielts: counts['ielts_rows'] += 1
        if not (ielts or core): continue
        english = row['word'].strip()
        meaning = row['translation'].replace('\\n', '；').replace('\n', '；').replace('\r', '').replace('\t', ' ').strip()
        if not meaning:
            counts['missing_translation'] += 1
            continue
        pos = '/'.join(dict.fromkeys(re.findall(r'(?:^|/)([a-z]+):', row['pos'])))
        if not pos:
            matches = re.findall(r'(?<![a-z])(?:vt|vi|n|v|adj|a|adv|ad|prep|pron|conj|interj|int|num|art|aux|pl|abbr)\.', meaning)
            pos = '/'.join(dict.fromkeys(matches))
            counts['inferred_pos'] += 1
        if not pos:
            pos = editorial.get(english.casefold(), 'phr.' if ' ' in english else '未标注')
            counts['editorial_pos'] += 1
            if pos == '未标注': counts['unknown_pos'] += 1
        if len(meaning)>300:
            meaning = meaning[:299]+'…'
            counts['truncated_meanings'] += 1
        key = english.casefold()
        if key in seen: continue
        seen.add(key)
        selected.append((english,pos,meaning))
        counts['selected_ielts_rows' if ielts else 'core_only_rows'] += 1
with (DATA / 'default.tsv').open('w', encoding='utf-8', newline='') as f:
    writer=csv.writer(f,delimiter='\t')
    writer.writerow(('english','pos','meaning'))
    writer.writerows(sorted(selected,key=lambda x:x[0].casefold()))
report = {'source':'https://github.com/skywind3000/ECDICT',
          'download_url':'https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv',
          'retrieved_date':'2026-12-08', 'license':'MIT (see ECDICT-LICENSE)',
          'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
          'selection':'All ielts-tagged entries UNION oxford=1 UNION cet4-tagged entries',
          'counts':counts,'default_entries':len(selected),
          'limitations':'Community tags, not an official IELTS syllabus or score guarantee. Meanings normalized to one line; >300 characters shortened. POS inferred from translation prefixes, with editorial labels for remaining entries (phr. means phrase, pl. means plural). Community definitions may contain errors or non-primary senses.'}
(DATA / 'coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
