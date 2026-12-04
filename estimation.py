"""Bounded arithmetic for traceable preliminary estimates. No executable AI formulas."""
import math,re

def derive(item, records, unit):
    if not isinstance(item,dict): return None
    inputs=item.get('inputs',[]); op=item.get('operation','direct')
    if not isinstance(inputs,list) or not 1<=len(inputs)<=5:return None
    vals=[]; urls=[]; quotes=[]
    for x in inputs:
        if not isinstance(x,dict):return None
        v=x.get('value'); q=x.get('quote',''); r=next((r for r in records if str(r['id'])==str(x.get('source_id'))),None)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 or not r or not isinstance(q,str) or len(q)<12 or ' '.join(q.casefold().split()) not in ' '.join(r['text'].casefold().split()):return None
        tokens=[float(t.replace(',','')) for t in re.findall(r'\d[\d,]*(?:\.\d+)?',q)]
        if not any(math.isclose(v,t,rel_tol=1e-9) for t in tokens):return None
        vals.append(v);urls.append(r['url']);quotes.append(q)
    try:
        if op=='direct' and len(vals)==1:v=vals[0]
        elif op=='percent' and len(vals)==1:v=vals[0]/100
        elif op=='product':v=math.prod(vals)
        elif op=='ratio' and len(vals)==2:v=vals[0]/vals[1]
        elif op=='sum':v=sum(vals)
        else:return None
    except (ValueError,ZeroDivisionError,OverflowError):return None
    if not math.isfinite(v):return None
    return {'value':v,'status':'Source-derived estimate — review units and scope','basis':f'{op} {vals}; {item.get("basis", "")}; target unit {unit}','links':list(dict.fromkeys(urls)),'quote':' | '.join(quotes)}
