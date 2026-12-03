import requests, re, time
from cache_store import cached
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from html import unescape

def web(q):
 from ddgs import DDGS
 errors=[]
 for backend in ('duckduckgo',):
  try:
   rows=list(DDGS(timeout=6).text(q,max_results=6,backend=backend))
   if rows:return [{'title':x.get('title',''),'url':x.get('href',''),'text':x.get('body',''),'kind':'Search excerpt'} for x in rows]
  except Exception as e:errors.append(str(e))
 raise RuntimeError('; '.join(errors) or 'No search results')

def scholarly(q):
 r=requests.get('https://api.openalex.org/works',params={'search':q,'per-page':5,'filter':'is_oa:true'},timeout=(4,7));r.raise_for_status();out=[]
 for x in r.json().get('results',[]):
  idx=x.get('abstract_inverted_index') or {}; words=sorted((p,w) for w,ps in idx.items() for p in ps)
  out.append({'title':x.get('display_name',''),'url':x.get('doi') or x.get('id'),'text':' '.join(w for p,w in words),'kind':'Open access abstract'})
 return out

def crossref(q):
 r=requests.get('https://api.crossref.org/works',params={'query.bibliographic':q,'rows':5,'filter':'has-abstract:true'},timeout=(4,7));r.raise_for_status()
 return [{'title':(x.get('title') or [''])[0],'url':x.get('URL',''),'text':unescape(re.sub('<[^>]+>',' ',x.get('abstract',''))),'kind':'Crossref abstract'} for x in r.json()['message']['items']]

def _collect(project,extra='',deep=False):
 q=f'{project} {extra}'.strip(); queries=[q]
 if 'industrial zones' in extra.lower():
  queries=['Oman industrial cities free zones special economic zones OPAZ Madayn locations',f'{project} Oman industrial project location renewable resources logistics',f'{project} Oman Duqm Sohar Salalah Sur Khazaen industrial projects', 'Oman Madayn industrial cities Rusayl Nizwa Samail Ibri Buraimi Suhar Sur Raysut Mahas']
 elif 'capacity' in extra.lower():queries=[q,f'{project} commercial plant production capacity tonnes per year Oman',f'{project} annual production capacity techno economic assessment']
 jobs=[(web,x) for x in queries]+[(scholarly,q),(crossref,q)]
 out=[];errors=[];seen=set()
 pool=ThreadPoolExecutor(max_workers=6)
 fs=[pool.submit(fn,x) for fn,x in jobs]
 done,pending=wait(fs,timeout=15)
 for (fn,x),f in zip(jobs,fs):
  if f not in done:
   f.cancel();errors.append(f'{fn.__name__}: search deadline exceeded');continue
  try:
   for s in f.result():
    if not s['url'].startswith(('http://','https://')) or not s['text'] or s['url'] in seen:continue
    seen.add(s['url']);out.append(dict(s,id=len(out)+1,topic='question',accessed=datetime.now(timezone.utc).isoformat()))
  except Exception as e:errors.append(f'{fn.__name__}: {e}')
 pool.shutdown(wait=False,cancel_futures=True)
 return out,errors

def context(sources,topics=None):
 return '\n'.join(f"[{s['id']}] {s['title']}: {s['text'][:1800]}" for s in sources if topics is None or s['topic'] in topics)

def collect(project,extra="",deep=False,attempt=0):
 def run():
  records,errors=_collect(project,extra,deep)
  if not records: raise RuntimeError("No search results available; retry later.")
  return records,errors
 return cached("research",[project.strip().casefold(),extra.strip().casefold(),deep,attempt],run)
