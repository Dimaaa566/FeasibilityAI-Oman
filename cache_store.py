import os,json,hashlib,sqlite3
from pathlib import Path
DB=Path(os.getenv('FEASIBILITY_CACHE_PATH','assessment_cache.sqlite3'))
def fingerprint(value):
 return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def cached(namespace,key,fn):
 k=fingerprint(['v3',namespace,key]);DB.parent.mkdir(parents=True,exist_ok=True)
 with sqlite3.connect(DB,timeout=30) as db:
  db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
  row=db.execute('SELECT value FROM cache WHERE key=?',(k,)).fetchone()
  if row:return json.loads(row[0])
 value=fn()
 with sqlite3.connect(DB,timeout=30) as db:
  db.execute('INSERT OR IGNORE INTO cache VALUES (?,?)',(k,json.dumps(value,allow_nan=False)))
  return json.loads(db.execute('SELECT value FROM cache WHERE key=?',(k,)).fetchone()[0])
