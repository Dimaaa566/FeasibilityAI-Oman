"""Deterministic scenario targets, not evidence of commercial achievability."""
from economics import calculate
from sensitivity import NPV, DRIVERS, varied

def optimize(base, limits=None):
    limits = limits or {'Selling price':100,'Total capital scope':-30,'Cash OPEX':-30,'Utilization':100}
    baseline=calculate(base)[0][NPV]
    if baseline>=0:return []
    def solve(changes):
        def trial(f):
            a=dict(base)
            for label,pct in changes.items():
                a=varied(a,DRIVERS[label],pct*f)
            return a
        if calculate(trial(1))[0][NPV]<0:return None
        lo,hi=0.,1.
        for _ in range(48):
            mid=(lo+hi)/2
            if calculate(trial(mid))[0][NPV]>=0:hi=mid
            else:lo=mid
        a=trial(hi)
        return {'changes':{k:v*hi for k,v in changes.items()},'inputs':a,'npv':calculate(a)[0][NPV]}
    results=[]
    for label,pct in limits.items():
        if pct:
            row=solve({label:pct})
            if row:results.append({'mode':'Single parameter',**row})
    if base['price']>=0:
        target=calculate(base)[0]['MSP, NPV=0 (OMR/unit)']
        if target is not None and target>base['price']:
            a={**base,'price':target+max(1e-8,target*1e-10)}
            results.append({'mode':'Exact selling price','changes':{'Selling price (absolute)':a['price']-base['price']},'inputs':a,'npv':calculate(a)[0][NPV]})
    combined={k:v for k,v in limits.items() if v and k in ('Selling price','Total capital scope','Cash OPEX','Utilization')}
    if len(combined)>1:
        row=solve(combined)
        if row:results.append({'mode':'Combined bounded scenario',**row})
    return results
