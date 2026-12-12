"""Free public-source retrieval with bounded requests and per-query caching."""
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit
import re
import os
import time
import requests
from cache_store import cached
from industry_sources import installations, archived

TIMEOUT = (4, 12)

def _get(url, **kwargs):
    last = None
    for attempt in range(2):
        try:
            response = requests.get(url, timeout=TIMEOUT, **kwargs)
            if response.status_code == 429:
                raise RuntimeError('Public source rate limited (429); other providers retained')
            if response.status_code >= 500:
                if attempt < 1:
                    time.sleep(min(2 ** attempt, 4))
                    continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last = exc
            if attempt < 1:
                time.sleep(min(2 ** attempt, 4))
    raise RuntimeError(f"Public source request failed: {last or 'retry limit reached'}")

SEARCH_GENERIC = set((
    'oman new plant industrial manufacturing manufacture production process technology '
    'technologies alternative alternatives comparison commercial project official site review '
    'capacity annual annually year cost costs study benchmark feasibility assessment '
    'the and for with oman gross statistics net production www'
).split())


def search_relevance(query, title, excerpt):
    """Require a subject match before accepting a provider's result set."""
    query = re.sub(r'\bsite:\S+', '', query, flags=re.I)
    terms = set(re.findall(r'[a-z0-9]{3,}', query.casefold())) - SEARCH_GENERIC
    words = set(re.findall(r'[a-z0-9]{3,}', (title + ' ' + excerpt).casefold()))
    if not terms:
        return bool(words & set(re.findall(r'[a-z0-9]{3,}', query.casefold())))
    return bool(terms & words)


def _web(q):
    """Use free DDGS providers; return first usable result set with bounded fallback."""
    from ddgs import DDGS
    def provider(backend):
        rows = list(DDGS(timeout=5).text(q, max_results=8, backend=backend))
        return [{'title': x.get('title', ''), 'url': x.get('href', ''),
                 'text': x.get('body', ''), 'kind': 'Search excerpt'} for x in rows
                if x.get('href') and x.get('body') and
                search_relevance(q, x.get('title') or '', x['body'])]
    errors = []
    pool = ThreadPoolExecutor(max_workers=3)
    futures = [pool.submit(provider, backend) for backend in ('duckduckgo','brave','bing')]
    try:
        for future in as_completed(futures, timeout=8):
            try:
                good = future.result()
                if good:
                    return good
            except Exception as exc:
                errors.append(str(exc))
    except TimeoutError:
        errors.append('Search provider deadline reached')
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    raise RuntimeError('; '.join(errors) or 'No search results returned')

class OfficialPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.blocks=[]
        self.hidden=0

    def handle_starttag(self, tag, attrs):
        if tag in {'script','style','nav'}:self.hidden+=1
        if tag in {'p','li','tr','h2','h3'} and not self.hidden:self.flush()

    def handle_endtag(self, tag):
        if tag in {'script','style','nav'} and self.hidden:self.hidden-=1
        if tag in {'p','li','tr','h2','h3'} and not self.hidden:self.flush()

    def handle_data(self, data):
        if not self.hidden:self.parts.append(data)

    def flush(self):
        text=' '.join(' '.join(self.parts).split())
        if 55<=len(text)<=1000:self.blocks.append(text)
        self.parts=[]


OFFICIAL_HOSTS={'madayn.om','opaz.gov.om','investoman.om','fm.gov.om','apsr.om','cbo.gov.om','data.gov.om','hydrom.om','mem.gov.om'}


def official_url(url):
    try:
        parsed=urlsplit(url)
        return (parsed.scheme=='https' and not parsed.username and not parsed.password and
                parsed.port in (None,443) and (parsed.hostname or '').removeprefix('www.') in OFFICIAL_HOSTS)
    except (TypeError,ValueError):
        return False


def official_excerpt(row,query):
    if not official_url(row['url']):return []
    try:
        with requests.get(row['url'],stream=True,timeout=(3,5),allow_redirects=False) as response:
            if response.status_code!=200 or 'text/html' not in response.headers.get('Content-Type','').lower():
                return []
            content=bytearray()
            for chunk in response.iter_content(8192):
                content.extend(chunk)
                if len(content)>=220000:break
            parser=OfficialPage()
            parser.feed(content.decode(response.encoding or 'utf-8',errors='replace'))
            parser.close()
            parser.flush()
    except (requests.RequestException,UnicodeError,ValueError,LookupError):
        return []
    generic={'oman','industrial','project','plant','capacity','manufacturing','production','official'}
    target=set(re.findall(r'[a-z]{4,}',query.casefold()))-generic
    def rank(block):
        matched=target & set(re.findall(r'[a-z]{4,}',block.casefold()))
        return (-len(matched),not bool(re.search(r'\d',block)),len(block))
    blocks=sorted({block for block in parser.blocks if target & set(re.findall(r'[a-z]{4,}',block.casefold()))},key=rank)
    return [{**row,'text':block,'kind':'Official page excerpt'} for block in blocks[:2]]


def web(q):
    def run():
        rows=_web(q)
        records=next((official_excerpt(row,q) for row in rows if official_url(row['url'])),[])
        return rows+records
    return cached('web_query_v571', ' '.join(q.casefold().split()), run)


def oman_news(project):
    """Search Oman's public news index using the current project terms."""
    common={'oman','omani','project','plant','production','manufacture','manufacturing','industrial','facility','assessment'}
    words=[word for word in re.findall(r'[a-z]{3,}',project.casefold()) if word not in common]
    if not words:return []
    query=' '.join(dict.fromkeys(words[:3]))
    base='https://www.fm.gov.om/wp-json/wp/v2'
    def run():
        response=requests.get(base+'/search',params={'search':query,'per_page':10,'subtype':'post'},
                              timeout=(7,8),allow_redirects=False)
        response.raise_for_status()
        if response.status_code!=200:return []
        hits=[item for item in response.json() if type(item.get('id')) is int and
              item.get('subtype')=='post' and official_url(item.get('url'))]
        def fetch(item):
            try:
                reply=requests.get(f'{base}/posts/{item["id"]}',params={'_fields':'content'},
                                   timeout=(7,8),allow_redirects=False)
                if reply.status_code!=200:return []
                parser=OfficialPage()
                parser.feed(reply.json()['content']['rendered'])
                parser.close()
                parser.flush()
                blocks=[text for text in parser.blocks if any(re.search(r'\b'+re.escape(word)+r'\b',text,re.I) for word in words)]
                return [{'title':unescape(item.get('title','')),'url':item['url'],'text':text,
                         'kind':'Oman Foreign Ministry live publication'} for text in blocks[:5]]
            except (requests.RequestException,ValueError,KeyError,TypeError):
                return []
        pool=ThreadPoolExecutor(max_workers=6)
        futures=[pool.submit(fetch,item) for item in hits[:8]]
        out=[]
        try:
            for future in as_completed(futures,timeout=15):out.extend(future.result())
        except TimeoutError:
            pass
        finally:
            pool.shutdown(wait=False,cancel_futures=True)
        return out
    return cached('oman_public_news_v1',query,run)

def scholarly(q):
    response = _get('https://api.openalex.org/works', params={
        'search': q, 'per-page': 8, 'filter': 'is_oa:true', **({'api_key': os.environ['OPENALEX_API_KEY']} if os.getenv('OPENALEX_API_KEY') else {})})
    out = []
    for work in response.json().get('results', []):
        index = work.get('abstract_inverted_index') or {}
        words = sorted((position, word) for word, positions in index.items() for position in positions)
        abstract = ' '.join(word for _, word in words)
        if abstract:
            out.append({'title': work.get('display_name', ''),
                        'url': work.get('doi') or work.get('id', ''),
                        'text': abstract, 'kind': 'Open access abstract'})
    return out

def industry_news(project):
    """Public news headlines. Retain the publisher and link; never infer a rate from a snippet."""
    from xml.etree import ElementTree
    subject = re.sub(r'\b(?:plant|manufacturing|production|project)\b', '', project, flags=re.I).strip()
    if not subject:
        return []
    response = requests.get('https://news.google.com/rss/search', params={
        'q':f'"{subject}" "capacity" tonnes plant', 'hl':'en-US', 'gl':'US', 'ceid':'US:en'
    }, timeout=(3,5))
    response.raise_for_status()
    rows = []
    for item in ElementTree.fromstring(response.content).iter('item'):
        title = item.findtext('title') or ''
        url = item.findtext('link') or ''
        if url.startswith('https://news.google.com/') and subject.casefold() in title.casefold():
            rows.append(dict(title=title, text=title, url=url, kind='Publisher headline via Google News'))
    return rows


def bing_feed(query):
    """Read the free public search feed without following result links."""
    from xml.etree import ElementTree
    response = _get('https://www.bing.com/search', params={'format':'rss','q':query})
    rows = []
    for item in ElementTree.fromstring(response.content).iter('item'):
        title = item.findtext('title') or ''
        text = item.findtext('description') or ''
        url = item.findtext('link') or ''
        if text and search_relevance(query, title, text):
            rows.append(dict(title=title, text=text, url=url, kind='Bing search excerpt'))
    return rows


def crossref(q):
    response = _get('https://api.crossref.org/works', params={
        'query.bibliographic': q, 'rows': 8, 'filter': 'has-abstract:true'})
    return [{'title': (item.get('title') or [''])[0], 'url': item.get('URL', ''),
             'text': unescape(re.sub(r'<[^>]+>', ' ', item.get('abstract', ''))),
             'kind': 'Crossref abstract'} for item in response.json()['message']['items']]

def technical_pages(identifier, title, subject):
    """Extract bounded, numeric passages from a public report using its page link."""
    from io import BytesIO
    from pypdf import PdfReader

    url = f'https://www.osti.gov/servlets/purl/{identifier}'
    limit = 5 * 1024 * 1024
    with requests.get(url, stream=True, timeout=(6, 10), allow_redirects=False) as response:
        if response.status_code != 200:
            return []
        data = bytearray()
        deadline = time.monotonic() + 12
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data) > limit or time.monotonic() > deadline:
                return []
    if not data.startswith(b'%PDF'):
        return []
    amounts = re.compile(r'\$\s*\d|\b(?:USD|OMR|EUR)\s*\d|\d[\d,.]*\s*(?:kWh|MWh|GJ|tonnes?|kg|m[³3]|litres?)', re.I)
    drivers = re.compile(r'capital cost|equipment cost|operating cost|installation|civil works|water (?:consumption|use|demand)|feedstock|electricity consumption', re.I)
    excerpts = []
    pdf = PdfReader(BytesIO(data))
    for index, page in enumerate(pdf.pages[:60], 1):
        if time.monotonic() > deadline + 5:
            break
        text = ' '.join((page.extract_text() or '').split())
        for match in drivers.finditer(text):
            block = text[max(0, match.start()-140):match.end()+560]
            hits = len(amounts.findall(block))
            if hits and search_relevance(subject, title, block):
                excerpts.append((hits, index, block))
    best = {}
    for hits, index, block in sorted(excerpts, key=lambda row: (-row[0], row[1])):
        best.setdefault(index, {'url':f'{url}#page={index}','title':f'{title} · page {index}',
                                'text':block,'kind':'US DOE full-report extract'})
    return list(best.values())[:5]


def osti(query, subject):
    """Retrieve research abstracts independently of commercial search snippets."""
    def run():
        response = _get('https://www.osti.gov/api/v1/records',
                        params={'q':query,'rows':12,'language':'English'},
                        headers={'Accept':'application/json'})
        rows = []
        reports = []
        for item in response.json():
            identifier = str(item.get('osti_id') or '')
            title = item.get('title') or ''
            description = item.get('description') or ''
            if identifier.isdecimal() and description and search_relevance(subject, title, description):
                rows.append({'url':f'https://www.osti.gov/biblio/{identifier}',
                             'title':title,'text':unescape(description),
                             'kind':'US DOE technical research abstract'})
                if (search_relevance(subject, '', title) and
                    any(link.get('rel') == 'fulltext' for link in item.get('links', []))):
                    reports.append((identifier, title))
        if reports and re.search(r'capital cost|operating cost',query,re.I):
            from pypdf.errors import PyPdfError
            for report in sorted(reports, key=lambda entry: not bool(
                    re.search(r'techno.economic|cost analysis|plant design', entry[1], re.I)))[:2]:
                try:
                    pages = technical_pages(*report, subject)
                except (ValueError, OSError, PyPdfError, requests.RequestException):
                    continue
                if pages:
                    rows.extend(pages)
                    break
        return rows
    return cached('osti-full-report-v1', [query,subject], run)


def _queries(project, extra):
    q = f'{project} {extra}'.strip()
    if extra.startswith('engineering stage '):
        return [project+' '+extra.removeprefix('engineering stage ')]
    if 'greenfield commercial manufacturing' in extra.lower():
        return [f'{project} production process technologies', f'{project} process flow equipment', f'{project} technology alternatives review']
    if 'industrial zones' in extra.lower() or 'industrial estates' in extra.lower():
        return [q, 'Oman industrial cities free zones special economic zones OPAZ Madayn',
                f'{project} Oman industrial project location utilities logistics']
    if extra.lower().startswith('selling price'):
        return [f'{project} Oman selling price per tonne manufacturer wholesale',
                f'{project} Oman exports quantity value site:wits.worldbank.org',
                f'{project} Oman trade statistics EU GCC product price per tonne']
    if extra.lower().startswith('commercial plant annual production capacity'):
        product=' '.join(re.findall(r'[\w-]+',project)[:8])
        context=extra.partition('|')[2].removeprefix('retry ').strip()
        return [f'{product} Oman annual production capacity',
                f'{product} annual production site:fm.gov.om',
                f'{product} {context} equipment manufacturer rated output per hour',
                f'{product} {context} plant feasibility study design throughput per day']
    if extra.startswith('techno economic scheduled'):
        return [q, f'{project} "plant life" "operating hours" feasibility study',
                f'{project} "project lifetime" production site:gov OR site:edu']
    return [q, f'{project} Oman {extra} site:investoman.om OR site:opaz.gov.om OR site:madayn.om', f'{project} {extra} techno-economic assessment']

def _collect(project, extra='', deep=False):
    academic = f'{project} production process technology' if 'greenfield commercial manufacturing' in extra.lower() else f'{project} {extra}'
    if extra.startswith('engineering stage '):
        academic=project+' '+extra.removeprefix('engineering stage ').split(' commercial equipment')[0][:100]
    jobs = [(web, query) for query in _queries(project, extra)] + [(crossref, academic)]
    technical_topics = ('equipment installed capital','greenfield commercial manufacturing','operating costs')
    if any(topic in extra.lower() for topic in technical_topics):
        subject = re.sub(r'\b(?:in|oman)\b',' ',project,flags=re.I).strip()
        topic = ('manufacturing technology process design' if 'greenfield' in extra.lower() else
                 'material utility consumption operating cost' if 'operating costs' in extra.lower() else
                 'techno economic capital cost equipment')
        jobs.append((lambda q:osti(q,subject), f'{subject} {topic}'))
    if 'annual production capacity' in extra or 'equipment installed capital' in extra:
        jobs.append((oman_news,project))
    design = extra.startswith(('industrial product classification', 'commercial plant annual production capacity',
                               'techno economic scheduled operating hours'))
    if design:
        jobs.append((bing_feed, academic))
        if extra.startswith('commercial plant'):
            jobs.insert(0,(industry_news,project))
            jobs.insert(0,(installations,project))
    if design or extra.startswith('engineering stage ') or os.getenv('OPENALEX_API_KEY'):
        jobs.append((scholarly, academic))
    out, errors = [], []
    pool = ThreadPoolExecutor(max_workers=min(10, len(jobs)))
    futures = {pool.submit(fn, query): (fn.__name__, query) for fn, query in jobs}
    try:
        deadline = 3 if '|retry ' in extra else 8 if extra.startswith('engineering stage ') else 10 if design else 24
        for future in as_completed(futures, timeout=deadline):
            name, query = futures[future]
            try:
                for record in future.result():
                    url, text = record.get('url', ''), record.get('text', '').strip()
                    if url.startswith(('https://', 'http://')) and text:
                        out.append({**record, 'text': text, 'topic': 'question',
                                    'accessed': datetime.now(timezone.utc).isoformat()})
            except Exception as exc:
                errors.append(f'{name} ({query}): {exc}')
    except TimeoutError:
        for future, (name, query) in futures.items():
            if not future.done():
                future.cancel()
                errors.append(f'{name} ({query}): deadline reached; other results retained')
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if extra.startswith('commercial plant annual production capacity'):
        refreshed={r['url'] for r in out if r['kind'].startswith('Industrial installation')}
        out.extend({**r,'topic':'question'} for r in archived(project) if r['url'] not in refreshed)
    # Preserve distinct excerpts from a page; they may contain separate facts.
    seen, unique = set(), []
    terms=set(re.findall(r'[a-z]{3,}',project.casefold()))-{'production','plant','manufacturing','project'}
    def priority(row):
        text = row['title'] + ' ' + row['text']
        words=set(re.findall(r'[a-z]{3,}',text.casefold()))
        host=(urlsplit(row['url']).hostname or '').casefold()
        official=host.endswith('.gov.om') or host in {
            'investoman.om','www.investoman.om','suharinvest.om','www.suharinvest.om','madayn.om','www.madayn.om'}
        capacity_fact=bool(re.search(r'\d[\d,.]*\s*(?:metric\s+)?(?:tonnes?|tons?|k?tpa|t/y)',row['text'],re.I))
        financial_fact=bool(re.search(r'(?:\b(?:OMR|USD|EUR)\b|[$€]|\d\s*(?:kWh|MWh|%))',row['text'],re.I))
        asks_capacity='capacity' in extra.casefold()
        asks_finance=bool(re.search(r'cost|investment|tariff|price|benchmark',extra,re.I))
        return (not row['kind'].startswith('Industrial installation'), -len(terms & words), not official,
                not ((asks_capacity and capacity_fact) or (asks_finance and financial_fact)),
                row['kind']!='Official page excerpt',row['url'],row['text'])
    for record in sorted(out, key=priority):
        key = (record['url'], ' '.join(record['text'].casefold().split()))
        if key not in seen:
            seen.add(key)
            unique.append(record)
    for idx, record in enumerate(unique, 1):
        record['id'] = idx
    return unique, errors

def context(sources, topics=None):
    return '\n'.join(f"[{s['id']}] {s['title']}: {s['text'][:2500]}"
                     for s in sources if topics is None or s.get('topic') in topics)

def collect(project, extra='', deep=False):
    """Cache successful live-search snapshots; failures never enter the cache."""
    key = ['research-v711c', str(project).strip().casefold(), str(extra).strip().casefold(), bool(deep)]
    return cached('research', key, lambda: _collect(project, extra, deep))


def trade_report_excerpts(codes):
    """Fetch World Bank aggregate Oman export excerpts for checked HS inputs."""
    if not isinstance(codes,list):
        return []
    valid=list(dict.fromkeys(x for x in codes if isinstance(x,str) and re.fullmatch(r'\d{6}',x)))[:2]
    if not valid:
        return []
    today=datetime.now(timezone.utc).year

    def fetch(params):
        code,year=params
        url=f'https://wits.worldbank.org/trade/comtrade/en/country/OMN/year/{year}/tradeflow/Exports/partner/ALL/product/{code}'
        def run():
            try:
                with requests.get(url,stream=True,timeout=(3,5),allow_redirects=False) as response:
                    if response.status_code!=200 or 'html' not in response.headers.get('Content-Type','').lower():
                        return []
                    content=bytearray()
                    for block in response.iter_content(8192):
                        content.extend(block)
                        if len(content)>=100000:break
                text=' '.join(unescape(re.sub(r'<[^>]+>',' ',content.decode('utf-8','replace'))).split())
                line=re.search(r'Oman exports of .{10,190}? was \$[\d,.]+K and quantity [\d,.]+\s*Kg\b',text,re.I)
                if line:
                    return [{'url':url,'title':f'World Bank WITS · Oman exports · HS {code} · {year}',
                             'kind':'World Bank trade excerpt','text':line[0]}]
            except requests.RequestException:
                pass
            return []
        return cached('wits_public_export',url,run)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [row for rows in pool.map(fetch,[(code,year) for code in valid for year in (today-1,today-2)]) for row in rows]
