"""Rank and select traceable passages for narrow extraction requests."""
import re

CRITERIA={
    'Feedstock':r'feedstock|raw material|hydrogen supply|input supply',
    'Energy':r'electricity|power supply|renewable|substation|megawatt',
    'Water':r'desalinat|water supply|water consumption|water demand|potable|water network',
    'Infrastructure':r'infrastructure|utility network|pipeline|industrial connections',
    'Logistics':r'port|berth|shipping|terminal|road network|rail',
    'Land':r'usufruct|land use|plot|land lease|industrial land',
    'Incentives':r'tax exemption|incentive|customs exemption',
    'Environment and safety':r'environmental permit|impact assessment|environmental standards|industrial safety',
}
COSTS={
    'equipment':r'equipment cost|electroly[sz]er cost|purchase cost|equipment package|bare equipment|stack cost|equipment purchase',
    'installation':r'installation|installed cost|erection', 'construction':r'civil works|construction|buildings',
    'infrastructure':r'offsites|infrastructure|utility connection', 'raw':r'feedstock|material consumption|raw material',
    'other':r'consumables|catalyst|chemicals|variable cost', 'water':r'water (?:consumption|requirement|demand|use|intake)|process water|water per|desalinat',
    'price':r'price|unit value|sales revenue', 'tariff':r'tariff|energy price|electricity cost',
    'energy':r'energy intensity|electricity demand|kwh|mwh', 'labor':r'payroll|staff|labor|labour',
}

def signals(row, pattern):
    return bool(re.search(pattern, row.get('text','')+' '+row.get('title',''),re.I))

def relevant(rows, patterns, limit=12):
    """Round-robin coverage keeps one recurring page from crowding out a criterion."""
    groups=[]
    for pattern in patterns:
        selected=sorted((r for r in rows if signals(r,pattern)),
            key=lambda r:(not bool(re.search(r'\d',r.get('text',''))),
                          r.get('kind')!='US DOE full-report extract',r['id']))
        groups.append(selected[:2])
    ranked={}
    for i in range(2):
        for group in groups:
            if i<len(group):
                row=group[i];ranked[row['id']]=row
    return (list(ranked.values())+ [r for r in rows if r['id'] not in ranked])[:limit]

def hydrate_passages(payload, rows):
    """Resolve model-selected record IDs to the supplied excerpt text, never generated quotes."""
    index={str(r['id']):r for r in rows}
    def walk(value):
        if isinstance(value,list):
            return [walk(item) for item in value]
        if not isinstance(value,dict):
            return value
        out={key:walk(item) for key,item in value.items()}
        passage=index.get(str(out.pop('passage_id',None)))
        if passage and not out.get('quote'):
            out['quote']=passage['text']
            out['source_ids']=[passage['id']]
        return out
    return walk(payload)
