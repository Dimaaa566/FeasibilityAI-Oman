"""Bounded, local-only cache for source and model responses."""
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

DB = Path(os.getenv('FEASIBILITY_CACHE_PATH', 'assessment_cache.sqlite3'))
LIFETIME = 24 * 60 * 60


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def cached(namespace, key, fn):
    cache_key = fingerprint(['v5.1', namespace, key])
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB, timeout=10) as db:
        db.execute('CREATE TABLE IF NOT EXISTS response_cache (key TEXT PRIMARY KEY, value TEXT, created REAL)')
        row = db.execute(
            'SELECT value FROM response_cache WHERE key=? AND created>?',
            (cache_key, time.time() - LIFETIME),
        ).fetchone()
    if row:
        return json.loads(row[0])

    value = fn()
    if value is None:
        return None
    if namespace == 'research' and (not value or not value[0]):
        return value
    now = time.time()
    with sqlite3.connect(DB, timeout=10) as db:
        db.execute('DELETE FROM response_cache WHERE created<=?', (now - LIFETIME,))
        db.execute(
            'INSERT OR IGNORE INTO response_cache VALUES (?, ?, ?)',
            (cache_key, json.dumps(value, allow_nan=False), now),
        )
        return json.loads(db.execute(
            'SELECT value FROM response_cache WHERE key=?', (cache_key,)
        ).fetchone()[0])
