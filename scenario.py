"""Explicit, unverified scenario proposals. Never substitute for evidence silently."""
import math

def proposals(payload, missing, validate):
    if not isinstance(payload, dict): return {}
    payload=payload.get('parameters',payload)
    if not isinstance(payload,dict): return {}
    out={}
    for k in missing:
        item=payload.get(k)
        if not isinstance(item,dict): continue
        v=validate(item,k); basis=str(item.get('basis','')).strip()
        if v is None or not basis: continue
        out[k]={'value':v,'status':'AI scenario assumption — UNVERIFIED','basis':basis,'links':[]}
    return out
