"""Hard constraints for engineering screening. Missing ratings are not guarantees."""
import re
from design_units import canonical_unit


def limits(option, passage, ctx):
    """Only explicit line limits, never the throughput of a single reference plant."""
    name = option['name'].lower()
    factor = {'kg': .001, 'tonne': 1, 'kt': 1000}.get(canonical_unit(ctx['unit']))
    for line in re.split(r'(?<=[.!?;])\s+', passage.lower()):
        if name not in line or re.search(r'\b(?:pilot|lab|proposed|not|could|or|versus|vs|and)\b', line):
            continue
        rate = re.search(r'\b(?:maximum|max\.?|rated) (?:line |plant )(?:capacity|throughput)\s*(?:is|of|:)?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(kg|t|tonnes?)\s*(?:/|per )\s*(?:h|hr|hour)\b', line)
        if rate and factor:
            option['max_rate'] = float(rate[1].replace(',', '')) * (.001 if rate[2]=='kg' else 1) / factor
        size = re.search(r'(?:minimum|finest achievable) d97\s*(?:is|of|:)?\s*([\d.]+)\s*(?:µm|μm|um|microns?)\b', line)
        if size and size[1].replace('.', '', 1).isdigit():
            option['min_d97'] = float(size[1])


def conflict(o, ctx):
    spec = (ctx['specification']+' '+str(ctx['market'].get('scope',''))).lower()
    tech = ' '.join(o[k] for k in ('name','resource','equipment','scale')).lower()
    rate = ctx['capacity']/ctx['hours']
    # Explicit supplier restrictions in the existing approved specification.
    # Keep limits scoped to the named option, in final-product equivalents.
    supplied={'name':o['name']}
    limits(supplied,spec,ctx)
    o={**o,**supplied}
    if rate > o.get('max_rate', float('inf')):
        return f"Line limit {o['max_rate']:g} below {rate:g} {ctx['unit']}/h"
    size = re.search(r'd97\s*(?:≤|<=|=|:|<|of|max)?\s*([0-9]+(?:\.\d+)?)\s*(?:µm|μm|um|microns?)\b', spec)
    if size and o.get('min_d97', 0) > float(size[1]):
        return 'Cannot meet approved D97'
    if re.search(r'\b(?:single line only|no parallel (?:units|lines))\b',spec) and o.get('rating') and o['rating']<max(rate,o.get('duty',0)):
        return 'Single unit cannot meet design duty'
    if re.search(r'continuous (?:operation )?only|no batch', spec) and re.search(r'\bbatch\b|periodic kiln',tech):
        return 'Batch duty excluded'
    if re.search(r'dry (?:process |route )?only|no wet processing',spec) and re.search(r'\bwet\b|slurry',tech):
        return 'Wet duty excluded'
    for resource in ('water','steam','gas','compressed air','electricity','cooling water','natural gas'):
        if re.search(r'\b(?:(?:no|without|exclude) '+resource+r'\b|'+resource+r' (?:unavailable|prohibited))',spec):
            pattern = r'(?:natural )?gas (?:furnace|burner|fuel|heating)|natural gas|gas.fired' if resource in ('gas','natural gas') else resource
            if re.search(r'\b(?:'+pattern+r')\b',tech):
                return resource.capitalize()+' excluded'
    if 'tight' in spec and 'distribution' in spec and 'wider distribution' in o['quality'].lower():
        return 'Wide cut conflicts with tight distribution'
    return ''


def interface(a,b):
    if (a['name'],b['name']) == ('Kiln-heat recovery dryer','Periodic kiln'):
        return 'Intermittent heat supply requires verified buffering'
    def phase(o,side):
        value=o.get(side)
        if value:
            return value
        text=o['name'].lower()
        if side=='output' and 'plastic feed' in o['quality'].lower():
            return 'plastic'
        if side=='output' and re.search(r'wet (?:milling|grinding)|slurry mixing',text):
            return 'slurry'
        if side=='input' and re.search(r'air classification|dry screening|dry pressing',text):
            return 'dry'
    out,feed=phase(a,'output'),phase(b,'input')
    if out and feed and out!=feed:
        return f'{out} discharge incompatible with {feed} feed'
    return ''


def route_error(selected,ctx):
    previous=None
    for stage,o in selected.items():
        issue=conflict(o,ctx)
        if not issue and previous and stage!='Nitrogen separation':
            issue=interface(previous,o)
        if issue:
            return stage+' · '+issue
        previous=o
    return ''


def feasible(stages,ctx):
    """Prune options without a compatible prefix or suffix in linear stage order."""
    groups={s:[o for o in opts if not conflict(o,ctx)] for s,opts in stages.items()}
    pairs=list(zip(groups,list(groups)[1:]))
    for a,b in pairs:
        if b!='Nitrogen separation':
            groups[b]=[y for y in groups[b] if any(not interface(x,y) for x in groups[a])]
    for a,b in reversed(pairs):
        if b!='Nitrogen separation':
            groups[a]=[x for x in groups[a] if any(not interface(x,y) for y in groups[b])]
    return groups if all(groups.values()) else {}


def preferred(groups,ctx):
    """Best compatible route by commercial maturity count, then total score."""
    from process_design import metrics,score
    paths=[(0,0,{})]
    for stage,options in groups.items():
        current=[]
        for o in options:
            incoming=[p for p in paths if not p[2] or stage=='Nitrogen separation'
                      or not interface(next(reversed(p[2].values())),o)]
            if incoming:
                mature,total,selected=max(incoming,key=lambda p:p[:2])
                current.append((mature+int(metrics(o,ctx)['Maturity']>=9),
                                total+score(o,ctx),{**selected,stage:o}))
        paths=current
    return max(paths,key=lambda p:p[:2])[2] if paths else {}
