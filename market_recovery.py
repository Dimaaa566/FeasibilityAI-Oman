"""Product-neutral commercial screening, retaining uncertainty and real source IDs."""
import logging
import re

log=logging.getLogger('feasibility.market')
CHANNELS=('Domestic','Export','Mixed domestic and export','Other')

def normalize_market(payload,rows=()):
    def fields(obj):
        return {re.sub(r'[\s-]+','_',str(k).casefold()):v for k,v in obj.items()} if isinstance(obj,dict) else {}
    def pick(obj,*keys):
        return next((obj[k] for k in keys if obj.get(k) is not None),None)
    def clean(v):
        return v.strip() if isinstance(v,str) else '; '.join(str(x) for x in v) if isinstance(v,list) else ''
    root=fields(payload)
    for _ in range(4):
        child=pick(root,'data','result','market_screening','market_assessment')
        if not isinstance(child,dict):break
        root={**root,**fields(child)}
    raw=pick(root,'options','market_options','market_routes','routes','alternatives','markets','candidates')
    if isinstance(raw,dict):
        raw=[{'name':k,**v} for k,v in raw.items() if isinstance(v,dict)]
    ids={str(r['id']) for r in rows}
    def sources(o):
        v=pick(o,'source_ids','source_id','passage_ids')
        return [x for x in (v if isinstance(v,list) else [v]) if str(x) in ids]
    options=[]
    for item in raw if isinstance(raw,list) else []:
        o=fields(item)
        name=clean(pick(o,'name','route_name','route','market','customer_segment','title'))
        c=clean(pick(o,'channel','sales_channel','market_type','type','market_channel')).casefold()
        if ('domestic' in c or 'local' in c or 'oman' in c) and ('export' in c or 'international' in c) or 'mixed' in c or 'both' in c:channel=CHANNELS[2]
        elif 'export' in c or 'international' in c or 'foreign' in c:channel=CHANNELS[1]
        elif 'domestic' in c or 'local' in c or c=='oman':channel=CHANNELS[0]
        elif c=='other':channel=CHANNELS[3]
        else:continue
        if not name or any(x['name'].casefold()==name.casefold() for x in options):continue
        option={'name':name,'channel':channel,'source_ids':sources(o),'quote':clean(pick(o,'quote','exact_quote'))}
        for key,aliases in {'destination':('destination','target_market','customers'),'infrastructure':('infrastructure','requirements'),'delivery_terms':('delivery_terms','delivery'),'advantages':('advantages','pros'),'disadvantages':('disadvantages','cons'),'basis':('basis','reason','justification','rationale','description')}.items():
            option[key]=clean(pick(o,*aliases))
        options.append(option)
    rec=fields(pick(root,'recommendation','recommended_route','preferred_route'))
    recommendation={'name':clean(pick(rec,'name','route','route_name')),'basis':clean(pick(rec,'basis','reason','justification','rationale')),'quote':clean(pick(rec,'quote','exact_quote')),'source_ids':sources(rec)}
    if rec.get('candidate_id') is not None:recommendation['candidate_id']=rec['candidate_id']
    return {'options':options[:8],'recommendation':recommendation}

def discover_market(product,project,search,ask):
    rows=[]
    for topic in ('Oman industrial customers end uses domestic sales demand','international trade export distributors commercial applications'):
        try:rows.extend(search(topic))
        except Exception as exc:log.warning('market search error=%s',type(exc).__name__)
    rows=list({r['id']:r for r in rows}.values())
    prompt=('For '+product+' in project '+project+', identify distinct commercial routes by end use and sales channel. '
            'Return JSON options:[{name,channel,destination,infrastructure,delivery_terms,advantages,disadvantages,basis,quote,source_ids}], '
            'recommendation:{name,basis,quote,source_ids}. Channels: Domestic, Export, Mixed domestic and export, Other. '
            'Use product-specific applications, not invented buyers or confirmed contracts. Where evidence is missing, provide clearly unverified hypothetical screening assumptions.')
    for attempt in range(2):
        try:
            excerpt=[{**r,'text':r['text'][:400]} for r in rows[:6]]
            result=normalize_market(ask(prompt if not attempt else prompt+' Use the exact options schema, with at least one applicable route.',excerpt),excerpt)
            log.warning('market discovery evidence=%d attempt=%d accepted=%d',len(rows),attempt+1,len(result['options']))
            if result['options']:return result
        except Exception as exc:log.warning('market AI attempt=%d error=%s',attempt+1,type(exc).__name__)
    return {'options':[],'recommendation':{}}
