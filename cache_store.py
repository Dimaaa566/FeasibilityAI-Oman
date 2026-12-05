import os,json,hashlib,sqlite3,base64
from pathlib import Path
import requests
DB=Path(os.getenv('FEASIBILITY_CACHE_PATH','assessment_cache.sqlite3'))
def fingerprint(value):
 return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def remote(k,value=None):
 token=os.getenv('ASSESSMENT_GITHUB_TOKEN'); repo=os.getenv('ASSESSMENT_GITHUB_REPO')
 if not token or not repo:return None
 url=f'https://api.github.com/repos/{repo}/contents/snapshots/{k}.json'
 headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'}
 r=requests.get(url,headers=headers,timeout=10)
 if r.status_code==200:return json.loads(base64.b64decode(r.json()['content']))
 if r.status_code!=404:raise RuntimeError(f'Persistent storage read failed ({r.status_code})')
 if value is None:return None
 r=requests.put(url,headers=headers,json={'message':'Save assessment snapshot','content':base64.b64encode(json.dumps(value,allow_nan=False).encode()).decode()},timeout=15)
 if r.status_code not in (200,201):
  if r.status_code in (409,422):
   existing=remote(k)
   if existing is not None:return existing
  raise RuntimeError(f'Persistent storage write failed ({r.status_code})')
 return value
def cached(namespace,key,fn):
 k=fingerprint(['v44-schema',namespace,key]);DB.parent.mkdir(parents=True,exist_ok=True)
 durable=namespace in ('capacity_snapshot','stage') and bool(os.getenv('ASSESSMENT_GITHUB_TOKEN') and os.getenv('ASSESSMENT_GITHUB_REPO'))
 with sqlite3.connect(DB,timeout=30) as db:
  db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
  row=db.execute('SELECT value FROM cache WHERE key=?',(k,)).fetchone()
  if row:return json.loads(row[0])
 value=remote(k) if durable else None
 if value is None:
  value=fn()
  if durable:value=remote(k,value)
 if namespace == "research" and (not value or not value[0]):return value
 with sqlite3.connect(DB,timeout=30) as db:
  db.execute('INSERT OR IGNORE INTO cache VALUES (?,?)',(k,json.dumps(value,allow_nan=False)))
  return json.loads(db.execute('SELECT value FROM cache WHERE key=?',(k,)).fetchone()[0])
