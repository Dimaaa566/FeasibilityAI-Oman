"""Free public-source retrieval with bounded requests and per-query caching."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from functools import partial
from html import unescape
import re
import time
import requests
from cache_store import cached

TIMEOUT = (4, 12)

def _get(url, **kwargs):
    last = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=TIMEOUT, **kwargs)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 2:
                    time.sleep(min(2 ** attempt, 4))
                    continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last = exc
            if attempt < 2:
                time.sleep(min(2 ** attempt, 4))
    raise RuntimeError(f"Public source request failed: {last or 'retry limit reached'}")

def web(q):
    """Use free DDGS providers; preserve partial success and avoid long serial fallbacks."""
    from ddgs import DDGS
    errors = []
    for backend in ('auto', 'bing', 'duckduckgo'):
        try:
            rows = list(DDGS(timeout=6).text(q, max_results=8, backend=backend))
            good = [{'title': x.get('title', ''), 'url': x.get('href', ''),
                     'text': x.get('body', ''), 'kind': 'Search excerpt'} for x in rows
                    if x.get('href') and x.get('body')]
            if good:
                return good
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError('; '.join(errors) or 'No search results returned')

def scholarly(q):
    response = _get('https://api.openalex.org/works', params={
        'search': q, 'per-page': 8, 'filter': 'is_oa:true'})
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

def crossref(q):
    response = _get('https://api.crossref.org/works', params={
        'query.bibliographic': q, 'rows': 8, 'filter': 'has-abstract:true'})
    return [{'title': (item.get('title') or [''])[0], 'url': item.get('URL', ''),
             'text': unescape(re.sub(r'<[^>]+>', ' ', item.get('abstract', ''))),
             'kind': 'Crossref abstract'} for item in response.json()['message']['items']]

def _queries(project, extra):
    q = f'{project} {extra}'.strip()
    if 'industrial zones' in extra.lower() or 'industrial estates' in extra.lower():
        return [q, 'Oman industrial cities free zones special economic zones OPAZ Madayn',
                f'{project} Oman industrial project location utilities logistics']
    if 'capacity' in extra.lower():
        return [q, f'{project} commercial plant production capacity annual',
                f'{project} techno economic assessment plant capacity']
    # Split broad requests into targeted searches to increase relevance.
    return [q, f'{project} Oman {extra} official', f'{project} {extra} technical study']

def _collect(project, extra='', deep=False):
    queries = _queries(project, extra)
    jobs = [(web, query) for query in queries] + [(scholarly, f'{project} {extra}'),
                                                    (crossref, f'{project} {extra}')]
    out, errors = [], []
    # One bounded worker per source job. Consume completed results; timeouts don't discard successes.
    with ThreadPoolExecutor(max_workers=min(6, len(jobs))) as pool:
        futures = {pool.submit(fn, query): (fn.__name__, query) for fn, query in jobs}
        for future in as_completed(futures, timeout=24):
            name, query = futures[future]
            try:
                for record in future.result():
                    url, text = record.get('url', ''), record.get('text', '').strip()
                    if url.startswith(('https://', 'http://')) and text:
                        out.append({**record, 'text': text, 'topic': 'question',
                                    'accessed': datetime.now(timezone.utc).isoformat()})
            except Exception as exc:
                errors.append(f'{name} ({query}): {exc}')
    # Deduplicate exact excerpts only. A second excerpt from one page may carry distinct facts.
    seen = set(); unique = []
    for record in out:
        key = (record['url'], ' '.join(record['text'].casefold().split()))
        if key not in seen:
            seen.add(key); unique.append(record)
    for idx, record in enumerate(unique, 1):
        record['id'] = idx
    return unique, errors

def context(sources, topics=None):
    return '\n'.join(f"[{s['id']}] {s['title']}: {s['text'][:2500]}"
                     for s in sources if topics is None or s.get('topic') in topics)

def collect(project, extra='', deep=False):
    """Retrieve live evidence; successful query results are cached to avoid repeated free API use."""
    key = [str(project).strip().casefold(), str(extra).strip().casefold(), bool(deep)]
    return cached('research', key, lambda: _collect(project, extra, deep))
