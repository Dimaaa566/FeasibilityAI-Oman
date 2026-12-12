"""Bounded public supplier and plant lookups. Never follow a model-supplied URL."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import json
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree
import requests
from lxml import html

from benchmarks import product_match
from cache_store import cached

INDEX='https://www.alpapowder.com/wp-sitemap-posts-project-1.xml'
ARCHIVE=json.loads(Path(__file__).with_name('industrial_excerpts.json').read_text())


def archived(project):
    return [dict(row,kind='Industrial installation — archived '+row['accessed'])
            for row in ARCHIVE if product_match(project,row['title'])]


def download(url):
    with requests.get(url,timeout=(2,4),stream=True,allow_redirects=False) as response:
        if response.status_code!=200:
            raise ValueError('Publisher unavailable')
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data)>2_000_000:
                raise ValueError('Publisher response too large')
        return bytes(data)


def catalogue():
    def fetch():
        return [x.text for x in ElementTree.fromstring(download(INDEX)).findall('.//{*}loc')
                if x.text and re.fullmatch(r'https://www\.alpapowder\.com/project/[\w%-]+/',x.text)]
    return cached('manufacturer_index_v711b',INDEX,fetch)


def plant_excerpt(title,url):
    tree=html.fromstring(download(url).decode('utf-8','replace'))
    for tag in tree.xpath('//script|//style|//nav|//footer'):
        tag.drop_tree()
    plain=' '.join(' '.join(tree.itertext()).split())
    if url.startswith('https://www.alpapowder.com/'):
        match=re.search(r'Raw Material[：:].{1,120}?Capacity[：:].{1,150}?(?=Address[：:]|PROJECTS SITES|$)',plain,re.I)
        if not match:
            return []
        passages=[match[0].strip()]
        # Exclude missing or implausible per-line units before any model sees them.
        if not re.search(r'Capacity[：:]\s*\d', passages[0]) or re.search(r'\d{2},\d{3}\s*t/h', passages[0]):
            return []
        title=tree.findtext('.//title') or title
    else:
        passages=[s for s in re.split(r'(?<=[.!?])\s+|(?=Resulting in an aggregate annual capacity)',plain)
                  if len(s)<1000 and re.search(r'\bcapacity\b.{0,45}\d',s,re.I)]
    if url.startswith('https://www.fm.gov.om/'):
        passages=[s for s in passages if len(set(title.lower().split()) & set(s.lower().split()))>=2]
    return [dict(title=title,text=text,url=url,kind='Industrial installation — publisher page') for text in passages]


def installations(project):
    """Search indexed case names before opening at most four individual pages."""
    matches=list(dict.fromkeys((r['title'],r['url']) for r in archived(project)))
    if not matches:
        for url in catalogue():
            title=unquote(url.rstrip('/').split('/')[-1]).replace('-',' ')
            if product_match(project,title) and re.search(r'\b(?:grind\w*|mill\w*|pulveriz\w*)\b',title):
                matches.append((title,url))
        matches.sort(key=lambda x: (not bool(re.search(r'\bgrind(?:ing)?\b|milling',x[0])), len(x[0])))
    rows=[]
    pool=ThreadPoolExecutor(max_workers=4)
    futures=[pool.submit(plant_excerpt,t,u) for t,u in matches[:4]]
    try:
        for future in as_completed(futures,timeout=5):
            try:
                rows.extend(r for r in future.result() if not r['url'].startswith('https://www.fm.gov.om/') or product_match(project,r['text']))
            except (requests.RequestException,ValueError):
                continue
    except TimeoutError:
        pass
    finally:
        pool.shutdown(wait=False,cancel_futures=True)
    return sorted(rows,key=lambda r:r['url'])
