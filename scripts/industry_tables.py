"""Refresh the published benchmark subset. Requires pdftotext and Python requests."""
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import requests

QPC = 'https://www2.census.gov/programs-surveys/qpc/tables/2025/2025-qtr-table-final-q{}.xlsx'
IRS = 'https://www.irs.gov/pub/irs-prior/p946--2025.pdf'


def weekly_hours(data):
    with ZipFile(BytesIO(data)) as z:
        strings = [''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        table = ET.fromstring(z.read('xl/worksheets/sheet2.xml'))
        for row in table.findall('.//{*}row'):
            cells = {}
            for c in row:
                v = c.findtext('{*}v', '')
                cells[c.get('r')[0]] = strings[int(v)] if c.get('t') == 's' else v
            if cells.get('A','').startswith(('31','32','33')):
                try:
                    hours = round(float(cells['F']),1)
                except (ValueError,KeyError):
                    continue
                yield cells['A'], cells['B'].strip(), hours


def build(books, pdf):
    sectors = {}
    for quarter, data in enumerate(books,1):
        for code, label, hours in weekly_hours(data):
            sectors.setdefault(code, {'industry':label, 'hours':{}})['hours'][quarter] = hours
    text = subprocess.check_output(['pdftotext','-layout','-','-'], input=pdf).decode()
    classes = {}
    for match in re.finditer(r'^\s*(\d\d\.\d+)\s+(Manufacture of [^\n]+):\s*$', text, re.M):
        values = re.search(r'\s+(\d+(?:\.\d+)?)\s+\d+\s+\d+(?:\.\d+)?\s*$', text[match.end():match.end()+550],re.M)
        if values:
            classes[match[1]] = {'activity':match[2], 'class_life':float(values[1])}
    return dict(quarterly_sources=[QPC.format(q) for q in range(1,5)], class_source=IRS,
                sectors=sectors, classes=classes)


if __name__=='__main__':
    def fetch(url):
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return r.content
    data = build([fetch(QPC.format(q)) for q in range(1,5)], fetch(IRS))
    Path(__file__).resolve().parents[1].joinpath('industry_tables.json').write_text(json.dumps(data,indent=2)+'\n')
