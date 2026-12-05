"""Explicit, unverified scenario proposals. Never substitute for evidence silently."""
import re

def proposals(payload, missing, validate, expected_units=None):
    if not isinstance(payload, dict): return {}
    payload=payload.get('parameters',payload)
    if not isinstance(payload,dict): return {}
    out={}
    for k in missing:
        item=payload.get(k)
        if not isinstance(item,dict): continue
        v=validate(item,k); basis=str(item.get('basis','')).strip()
        if v is None or not basis: continue
        if expected_units is not None:
            required = expected_units[k].strip().casefold()
            supplied = str(item.get('unit', '')).strip().casefold()
            if supplied != required:
                continue
            if required.endswith(('/tonne', '/tonnes', '/metric ton', '/metric tonne')) and re.search(
                r'(?i)(?:/|\bper\s+)(?:kg|kilograms?)\b', basis
            ):
                continue
        out[k]={'value':v,'status':'AI scenario assumption — UNVERIFIED','basis':basis,'links':[]}
    return out
