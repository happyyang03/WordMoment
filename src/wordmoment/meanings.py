"""Normalize meanings without inventing missing parts of speech or translations."""
import re
from collections import OrderedDict

POS = re.compile(r'(?<![A-Za-z])(?P<tag>adj|adv|prep|pron|conj|interj|abbr|aux|det|num|art|int|vt|vi|pl|ad|a|n|v)\.',re.I)
ALIASES={'a':'adj','ad':'adv','interj':'int'}

def clean_phonetic(text):
    return re.sub(r"[A-Za-z'əɪʊɔæʌɑɛθðŋʃʒˈˌː:]+(?:\.{2,})?",lambda m:'' if re.search(r'[əɪʊɔæʌɑɛθðŋʃʒˈˌː]',m[0]) else m[0],text).strip()


def normalize_meaning(text):
    text=text.replace('\\n','\n').replace('\r','\n').replace('\u3000',' ')
    # Only remove recognizably phonetic annotations, never Chinese bracketed notes.
    def remove(match):
        value=match.group(0)
        return '' if re.search(r'[əɪʊɔæʌɑɛθðŋʃʒˈˌː]',value) and not re.search(r'[\u3400-\u9fff]',value) else value
    text=re.sub(r'/[^/\n]{1,120}/|\[[^\]\n]{1,120}\]',remove,text)
    text=text.lstrip(']）) ') if text.lstrip().startswith(']') else text
    text=text.replace('．','.')
    text=re.sub(r'\b(n|v|adj|adv|a|ad)/(n|v|adj|adv|a|ad)\.\.?',r'\1./\2.',text)
    text=re.sub(r'^\(名\)', 'n. ',text)
    text=re.sub(r'^\(动\)', 'v. ',text)
    text=re.sub(r'^(n|v|adj|adv|a|ad)(?=[\u3400-\u9fff])',r'\1. ',text)
    tokens=list(POS.finditer(text))
    if not tokens:
        return '\n'.join(clean_phonetic(re.sub(r'[ \t]+',' ',line)) for line in text.splitlines() if line.strip()).strip()
    groups=OrderedDict()
    prefix=text[:tokens[0].start()].strip(' ;；\n')
    if prefix:groups['']= [prefix]
    pending=[]
    for i,token in enumerate(tokens):
        tag=ALIASES.get(token['tag'].lower(),token['tag'].lower())+'.'
        end=tokens[i+1].start() if i+1<len(tokens) else len(text)
        body=clean_phonetic(re.sub(r'\s+',' ',text[token.end():end])).strip(' ;；/\n.…')
        if not body:
            pending.append(tag)
            continue
        for name in [*pending,tag]:
            bucket=groups.setdefault(name,[])
            if body not in bucket:bucket.append(body)
        pending=[]
    return '\n'.join((name+' ' if name else '')+'；'.join(values) for name,values in groups.items()).strip()
