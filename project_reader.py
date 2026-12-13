"""Bounded document reader. No office automation, URL fetching or formula evaluation."""
import csv, io, json, re, subprocess, sys, zipfile, shutil
from pathlib import Path
from lxml import etree

MAX=8*1024**2

def read(data,ext):
    rows,warnings=[],[]
    if not 0<len(data)<=MAX:raise ValueError('Use a nonempty file up to 8 MiB.')
    def add(where,cells):
        line=' | '.join(' '.join(str(c).split()) for c in cells if c is not None and str(c).strip())
        if len(line)>1000:warnings.append(where+' long row truncated')
        if line and len(rows)<4000:rows.append((where,line[:1000]))
    if ext in ('xlsx','docx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            parts=z.infolist()
            if len(parts)>1200 or sum(p.file_size for p in parts)>32*1024**2 or any(
                p.flag_bits&1 or '..' in p.filename.split('/') or p.filename.lower().endswith(('vbaproject.bin','.exe')) for p in parts):
                raise ValueError('Encrypted, oversized or active Office content rejected.')
            if ext=='docx':
                tree=etree.fromstring(z.read('word/document.xml'),etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
                if tree.getroottree().docinfo.doctype:raise ValueError('Unsafe XML.')
                def content(el):return ''.join(el.itertext()) if el.tag.endswith('}t') else ''.join(x.text or '' for x in el.iterfind('.//{*}t'))
                for i,e in enumerate(tree.find('{*}body'),1):
                    if e.tag.endswith('}p'):add(f'Word block {i}',[content(e)])
                    if e.tag.endswith('}tbl'):
                        for j,r in enumerate(e.findall('{*}tr'),1):
                            add(f'Word table at block {i}, row {j}',[content(c) for c in r.findall('{*}tc')])
                if any(x.startswith('word/media/') for x in z.namelist()):warnings.append('Word images were not read. Export scanned pages as PDF.')
        if ext=='xlsx':
            from openpyxl import load_workbook
            book=load_workbook(io.BytesIO(data),read_only=True,keep_links=False)
            for sheet in book:
                if sheet.sheet_state!='visible':
                    warnings.append('Hidden sheet skipped: '+sheet.title);continue
                if (sheet.max_column or 0)>60 or (sheet.max_row or 0)>4000:warnings.append(sheet.title+' limited to 4,000 rows and 60 columns.')
                for i,row in enumerate(sheet.iter_rows(max_col=min(sheet.max_column or 60,60),max_row=min(sheet.max_row or 4000,4000)),1):
                    cells=[]
                    for c in row:
                        if c.data_type in ('f','e'):
                            warnings.append(sheet.title+' '+c.coordinate+' formula or error skipped');break
                        v=c.value
                        if isinstance(v,(int,float)) and '%' in (c.number_format or ''):v=f'{v*100:g}%'
                        cells.append(v)
                    else:add(f'{sheet.title} · row {i}',cells)
                    if len(rows)>=4000:break
            book.close()
    elif ext=='pdf':
        import pypdfium2 as pdf
        if not data.startswith(b'%PDF-'):raise ValueError('Invalid PDF')
        doc=pdf.PdfDocument(data)
        if len(doc)>40:warnings.append('Only first 40 pages processed.')
        for i in range(min(len(doc),40)):
            where=f'Page {i+1}'
            try:
                page=doc[i]
                body=page.get_textpage().get_text_bounded()
                if len(body.strip())<12:
                    if shutil.which('tesseract') and i<8:
                        image=page.render(scale=min(2,1800/max(page.get_size()))).to_pil()
                        buf=io.BytesIO();image.save(buf,format='PNG')
                        result=subprocess.run(['tesseract','stdin','stdout','-l','eng'],input=buf.getvalue(),capture_output=True,timeout=5)
                        body=result.stdout.decode('utf8','replace') or body
                        where+=' (OCR, verify digits)'
                    if len(body.strip())<12:warnings.append(where+' unreadable or scanned. Supply a searchable copy.')
                for j,line in enumerate(body.splitlines(),1):add(f'{where} · line {j}',[line])
            except Exception:warnings.append(where+' could not be read.')
    elif ext in ('txt','csv'):
        body=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
        if '\0' in body:raise ValueError('Binary content rejected')
        if ext=='csv':
            delim=max(',;\t',key=lambda x:body.splitlines()[0].count(x))
            lines=csv.reader(io.StringIO(body),delimiter=delim)
        else:lines=([l] for l in body.splitlines())
        for i,cells in enumerate(lines,1):
            add(f'Row {i}',cells)
            if len(rows)>=4000:break
    else:raise ValueError('Unsupported format')
    if len(rows)>=4000:warnings.append('Review limited to 4,000 rows.')
    return rows,list(dict.fromkeys(warnings))[:30]

def extract(data,ext):
    if ext not in ('pdf','xlsx','docx','txt','csv') or not 0<len(data)<=MAX:raise ValueError('Invalid file or size above 8 MiB.')
    try:
        result=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),ext],
            input=data,timeout=30,capture_output=True,env={'PATH':'/usr/local/bin:/usr/bin:/bin','OMP_THREAD_LIMIT':'1','OPENBLAS_NUM_THREADS':'1'})
        return json.loads(result.stdout)
    except (ValueError,subprocess.TimeoutExpired):
        raise ValueError('Cannot safely read this document. Check format, encryption, size and text encoding.') from None

if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(20,21))
    resource.setrlimit(resource.RLIMIT_AS,(450*1024**2,)*2)
    print(json.dumps(read(sys.stdin.buffer.read(MAX+1),sys.argv[1])))
