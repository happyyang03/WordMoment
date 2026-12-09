"""Convert the four supplied Word vocabularies. Uses stdlib, never changes originals."""
from pathlib import Path
import csv
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.meanings import normalize_meaning
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def doc_text(path):
    data=path.read_bytes()
    if data[:8]!=bytes.fromhex('d0cf11e0a1b11ae1'):raise ValueError('不是 Word 二进制文件')
    size=1<<struct.unpack_from('<H',data,30)[0]
    fat=[]
    # These two supplied files fit their FAT in the header's DIFAT entries.
    if struct.unpack_from('<I',data,72)[0]:raise ValueError('需使用完整 Word 转换器处理扩展 DIFAT')
    for sid in struct.unpack_from('<109I',data,76):
        if sid<0xfffffffa:
            chunk=data[(sid+1)*size:(sid+2)*size]
            fat.extend(struct.unpack('<'+'I'*(len(chunk)//4),chunk))
    def stream(sid):
        out=bytearray();seen=set()
        while sid<0xfffffffa:
            if sid in seen or sid>=len(fat):raise ValueError('损坏的扇区链')
            seen.add(sid);out.extend(data[(sid+1)*size:(sid+2)*size]);sid=fat[sid]
        return bytes(out)
    directory=stream(struct.unpack_from('<I',data,48)[0])
    entries={}
    for offset in range(0,len(directory),128):
        entry=directory[offset:offset+128]
        if len(entry)<128:continue
        length=struct.unpack_from('<H',entry,64)[0]
        if length<2:continue
        name=entry[:length-2].decode('utf-16-le')
        entries[name]=(struct.unpack_from('<I',entry,116)[0],struct.unpack_from('<Q',entry,120)[0])
    def get(name):
        sid,length=entries[name]
        if length<4096:raise ValueError('不支持短流；此转换器仅处理给定词表')
        return stream(sid)[:length]
    word=get('WordDocument')
    flags=struct.unpack_from('<H',word,10)[0]
    if flags&0x100:raise ValueError('加密 Word 无法读取')
    table=get('1Table' if flags&0x200 else '0Table')
    offset=32
    count=struct.unpack_from('<H',word,offset)[0];offset+=2+count*2
    count=struct.unpack_from('<H',word,offset)[0];text_length=struct.unpack_from('<I',word,offset+2+3*4)[0];offset+=2+count*4
    pairs=struct.unpack_from('<H',word,offset)[0];offset+=2
    if pairs<=33:raise ValueError('不支持的 Word FIB')
    start,length=struct.unpack_from('<II',word,offset+33*8)
    clx=table[start:start+length]
    pos=0
    while pos<len(clx) and clx[pos]==1:pos+=3+struct.unpack_from('<H',clx,pos+1)[0]
    if pos>=len(clx) or clx[pos]!=2:raise ValueError('未找到正文分段表')
    length=struct.unpack_from('<I',clx,pos+1)[0];plc=clx[pos+5:pos+5+length]
    pieces=(length-4)//12
    cps=struct.unpack_from('<'+'I'*(pieces+1),plc)
    body=[]
    for i in range(pieces):
        fc=struct.unpack_from('<I',plc,4*(pieces+1)+i*8+2)[0]
        compressed=bool(fc&0x40000000);fc&=0x3fffffff
        chars=cps[i+1]-cps[i]
        if compressed:
            fc//=2;body.append(word[fc:fc+chars].decode('cp1252'))
        else:body.append(word[fc:fc+chars*2].decode('utf-16-le'))
    return ''.join(body)[:text_length]


def docx_rows(path, ielts):
    with zipfile.ZipFile(path) as archive:root=ET.fromstring(archive.read('word/document.xml'))
    records=[]
    for row in root.findall('.//w:tr',NS):
        cells=['\n'.join(''.join(t.text or '' for t in p.findall('.//w:t',NS)) for p in cell.findall('.//w:p',NS)).strip() for cell in row.findall('w:tc',NS)]
        if ielts:
            if len(cells)>=4 and cells[0].strip().isdigit():records.append((int(cells[0]),cells[1],cells[3]))
        elif len(cells)>=3 and cells[0].strip():
            records.append((len(records)+1,cells[0],cells[2]))
    return records


def build(source, output):
    output.mkdir(parents=True,exist_ok=True)
    catalog=[];reports=[]
    for ident,name,filename in [('cet4','四级英语','四级词汇表-乱序.doc'),('cet6','六级英语','六级词汇表-乱序.doc'),('postgraduate','考研英语','考研英语词汇乱序版.docx'),('ielts','雅思英语','雅思英语词汇乱序版.docx')]:
        path=source/filename
        if path.suffix=='.doc':
            text=doc_text(path).replace("\r\n","\n").replace("\r","\n")
            starts=list(re.finditer(r'(?m)^\s*(\d+)\.\s*([^\t\r\n]+)\t[^\r\n]*[\r\n]+',text))
            records=[]
            for i,match in enumerate(starts):
                meaning=text[match.end():starts[i+1].start() if i+1<len(starts) else len(text)]
                records.append((int(match[1]),match[2],meaning.strip('\r\n\x07 ')))
        else:records=docx_rows(path,ident=='ielts')
        if len(records)<1000:raise ValueError(f'{filename} 提取条目异常：{len(records)}')
        words={};issues=[];duplicates=0;corrections=[];incomplete=[]
        for number,english,meaning in records:
            english=re.sub(r'\s+',' ',english).strip()
            if ident=='ielts' and english=='telecommunicati':
                corrections.append({'original_word':english,'corrected_word':'telecommunication','reason':'原文单词截断，释义前含音标残片 en.'})
                english='telecommunication';meaning='n. 电信；远程通信'
            if ident=='ielts' and english in ('commercialize','misappropriate'):
                prefix='Array.' if english=='commercialize' else 'tvt.'
                tag='v.' if english=='commercialize' else 'vt.'
                corrections.append({'word':english,'original_prefix':prefix,'corrected_prefix':tag})
                meaning=meaning.replace(prefix,tag,1)
            if re.search(r'(?:n|v|adj|adv)\.\s*\.\.',meaning):incomplete.append({'word':english,'reason':'原文含省略的释义片段，不猜测补全'})
            meaning=normalize_meaning(meaning)
            if not english or not meaning or not re.search('[A-Za-z]',english) or re.search('[\u3400-\u9fff]',english):
                issues.append({'record':number,'english':english,'meaning':meaning,'reason':'单词或释义异常'});continue
            if english.casefold() in words:
                duplicates+=1
                old=words[english.casefold()]
                meaning=normalize_meaning(old[1]+'\n'+meaning)
            words[english.casefold()]=(english,meaning)
        numbers=[r[0] for r in records]
        gaps=sorted(set(range(1,max(numbers,default=0)+1))-set(numbers))
        if gaps:issues.append({'missing_numbers':gaps})
        with (output/f'{ident}.tsv').open('w',encoding='utf-8',newline='') as f:
            writer=csv.writer(f,delimiter='\t',lineterminator='\n');writer.writerow(('english','meaning'));writer.writerows(words.values())
        report={'id':ident,'name':name,'source':filename,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_records':len(records),'words':len(words),'duplicates_merged':duplicates,'issues':issues,'editorial_corrections':corrections,'incomplete_source':incomplete,'unclassified':[en for en,m in words.values() if not re.match(r'(?:adj|adv|n|v|vt|vi|prep|pron|conj|num|art|aux|int|abbr|det|pl)\.',m)],'no_pos_prefix':sum(not re.match(r'(?:adj|adv|n|v|vt|vi|prep|pron|conj|num|art|aux|int|abbr|det|pl)\.',m) for _,m in words.values())}
        reports.append(report);catalog.append({'id':ident,'name':name,'file':ident+'.tsv'})
        print(json.dumps(report,ensure_ascii=False))
    (output/'catalog.json').write_text(json.dumps({'schema_version':2,'libraries':catalog},ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'conversion-report.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]))
