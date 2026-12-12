"""Live process discovery, bounded per-stage search and evidence checks."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from process_design import seed, rank, score, metrics, concept
from evidence_costs import NUMBER, normalize_observation
from research import collect

BAD=re.compile(r'\b(?:none|unknown|unspecified|tbd|n/a|not available|not provided|additives?|reagents?|binders?|feedstock|raw materials?)\b',re.I)
ACTION=re.compile(r'\b(?:[\w-]+(?:ing|ation|lysis|sion|ization|isation|forming)|mill|furnace|reactor|kiln|press|extruder|dryer|separator|filter|crusher|pump|sieve|column|cooler|condenser|tank|centrifuge|sorter|compressor|oven|mixer|cell|membrane|exchange|osmosis|adsorption|absorption|synthesis|casting|smelter|cyclone|sinter|flotation|roaster|flaker|grinder|distiller|expeller|evaporator|classifier|electroly[sz]er|crystallizer)\b',re.I)


def clean(x):
    if not isinstance(x,str) or BAD.search(x) or len(x.strip())<3:
        return ''
    return ' '.join(x.split())[:180]


def token(s):
    return ' '.join(re.findall(r'\w+',s.casefold().replace('aluminum','aluminium')))


def supported(name,rows):
    """A mention establishes the technology name only, never numerical performance."""
    key=token(name)
    aliases={key}
    for suffix,replacement in [('milling','mill'),('pressing','press'),('crushing','crusher'),('filtration','filter')]:
        if key.endswith(' '+suffix):
            aliases.add(key[:-len(suffix)]+replacement)
    hits=[]
    for r in rows:
        text=token(r['title']+' '+r['text'])
        if any(' '+alias+' ' in ' '+text+' ' or ' '+alias+'s ' in ' '+text+' ' for alias in aliases):
            hits.append(r)
    installed=next((r for r in hits if r.get('kind','').startswith('Industrial installation')),None)
    return installed or next((r for r in hits if 'commercial' in r['text'].lower()),hits[0] if hits else None)


def candidates(payload,ctx):
    banned={token(x) for x in [ctx['product'],*ctx['feed']]}
    if not isinstance(payload,dict):
        return {}
    stages={}
    for part in payload.get('stages',[]) if isinstance(payload.get('stages'),list) else []:
        if not isinstance(part,dict):
            continue
        stage=clean(part.get('stage'))
        reason=clean(part.get('purpose'))
        options=part.get('technologies')
        if stage and token(stage) in {token(s) for s in stages}:continue
        if not stage or not reason or not isinstance(options,list) or token(stage) in banned:
            continue
        for row in options[:4]:
            if not isinstance(row,dict):
                continue
            name,equipment,resource,quality,impact,scale=[clean(row.get(k)) for k in ('name','equipment','resources','quality','impact','scale')]
            classes=str(row.get('classes',''))
            if not all([name,equipment,resource,quality,impact,scale]) or not re.fullmatch('[123]{7}',classes):
                continue
            if token(name) in banned or token(equipment) in banned or not ACTION.search(name) or not ACTION.search(equipment):
                continue
            if re.search(r'\b(?:resin|lubricant|plasticizer|filler|pigment|ingredient|stabilizer|catalyst|salt|solution|powder)$',name,re.I):
                continue
            if re.search(r'\b(?:dosing|coating|additive|blending|packaging|filling)\b',stage+' '+name,re.I) and not re.search(
                r'coat|additive|blend|dosage|packag|bagged|bottl',ctx['specification']+' '+ctx['project']+' '+str(ctx['market']),re.I):
                continue
            if any(re.search(r'\d',s) for s in (quality,impact,resource,scale)):
                continue
            option=concept(name,equipment,resource,quality,impact,classes,scale)
            option['purpose']=reason
            stages.setdefault(stage,[]).append(option)
    return stages


def query(subject,topic):
    try:
        return collect(subject,extra='engineering stage '+topic)
    except Exception as exc:
        return [],[type(exc).__name__]


def observations(name,rows,unit):
    """Keep comparator values scoped to the named operation, never auto-book as whole-line totals."""
    fields={
        'Energy efficiency':(r'electricity|energy consumption|specific energy',r'kWh|MWh','kWh/'+unit),
        'Capital cost':(r'equipment cost|purchase price|bare equipment',r'USD|OMR','OMR'),
        'Operating cost':(r'operating cost|opex',r'USD|OMR','OMR/'+unit)
    }
    found={}
    for row in rows:
        for sentence in re.split(r'(?<=[.!?;])\s+',row['text']):
            if ' '+token(name)+' ' not in ' '+token(sentence)+' ' or re.search(
                    r'\b(?:project|plant total|combined|annual sales|savings|reduction|saving|avoided)\b',sentence,re.I):
                continue
            for field,(scope,numerator,target) in fields.items():
                if field in found or not re.search(scope,sentence,re.I):
                    continue
                denominator=r'\s*(?:/|per\s+)\s*(?:tonnes?|t|kg|m3|m³|pieces?|units?)' if '/' in target else ''
                if field=='Capital cost' and re.search(r'(?:USD|OMR)\s*(?:/|per\b)',sentence,re.I):
                    continue
                matches=re.findall(rf'(?<![\w.,–-])({NUMBER})\s*((?:{numerator}){denominator})\b',sentence,re.I)
                if len(matches)!=1 or re.search(r'\d\s*(?:–|-|to)\s*\d',sentence):
                    continue
                value,source=matches[0]
                raw=dict(quote=sentence,value=float(value.replace(',','')),unit=source,basis='Published stage comparator. Check year, scale and boundary.')
                verified=normalize_observation(raw,target,[row])
                if verified and verified['value']>0:
                    found[field]=dict(verified,unit=target)
    return found


def discover(ctx,ask,register,manual=False,approved_sources=()):
    initial=seed(ctx)
    if manual:
        return dict(stages=rank(initial,ctx),mode='Manual screening',sources=[])
    subject=ctx['product']+' '+' '.join(ctx['feed'][:2])
    records,errors=query(subject,'commercial production process flow equipment '+' '.join(ctx['routes'][:2]))
    rows=list({r['id']:r for r in [*approved_sources,*register(records,errors)]}.values())
    proposed={}
    mode='Engineering screening · no validated AI proposal'
    if rows or initial:
        prompt=('Plan the necessary unit operations in material-flow order for this approved design: '+json.dumps(ctx,ensure_ascii=False)+
                '. Consider these candidate duties: '+json.dumps(list(initial))+
                '. Return stages:[{stage,purpose,technologies:[{name,equipment,resources,quality,impact,scale,classes}]}]. '
                'Use concise English operational names from the excerpts. Give competing commercial mechanisms for the SAME duty. '
                'Name actual equipment, not feed, consumables, additives, brands or ingredients. Avoid optional finishing, additives '
                'or storage unless required. Respect the product, approved route, market, grade and capacity. Include all essential duties. '
                'Use short qualitative tradeoffs only, no figures. classes is a seven digit screening judgment in this order: '
                'energy demand, installed complexity, maintenance burden, scalability, quality control, resource burden, environmental burden. '
                'Use 1 low, 2 medium or 3 high. Preserve established duty labels when relevant. No source claims or invented prices.')
        try:
            proposed=candidates(ask(prompt,rows[:16]),ctx) if rows else {}
            if proposed:mode='AI stage review · screening estimates retained where evidence is limited'
        except (ValueError,TypeError,RuntimeError):
            pass
    # The review searches are independent. Do not read Streamlit state from worker threads.
    duties={**initial,**proposed}
    if not duties:
        return dict(stages={},mode=mode,sources=rows[:6])
    def lookup(pair):
        stage,opts=pair
        return query(ctx['product'],stage+' '+' '.join(o['name'] for o in opts[:2])+' commercial equipment energy cost')
    with ThreadPoolExecutor(max_workers=min(6,len(duties))) as pool:
        batches=list(pool.map(lookup,duties.items()))
    evidence={}
    for stage,(records,errors) in zip(duties,batches):
        evidence[stage]=register(records,errors)
    # Improve initial discovery with targeted passages for every operation.
    relevant_rows=list({r['id']:r for group in zip_longest(*[v[:3] for v in evidence.values()]) for r in group if r}.values())
    if relevant_rows and (proposed or not rows):
        try:
            reviewed=candidates(ask(prompt+' Refine alternatives for these duties only: '+json.dumps(list(duties)),relevant_rows[:16]),ctx)
            for stage,options in reviewed.items():
                if stage in duties:
                    proposed.setdefault(stage,[]).extend(options)
        except (ValueError,RuntimeError,TypeError):
            pass
    result={}
    order=list(initial) if initial else list(proposed)
    if initial:
        for i,stage in enumerate(list(proposed)):
            if stage in order:
                continue
            duplicate=next((k for k in initial if token(k)==token(stage)),None)
            if duplicate:
                proposed.setdefault(duplicate,[]).extend(proposed[stage])
                evidence[duplicate].extend(evidence[stage])
                continue
            following=next((k for k in list(proposed)[i+1:] if k in order),None)
            order.insert(order.index(following) if following else len(order),stage)
    used=set()
    for stage in order:
        refs=evidence[stage]+rows
        choices=[]
        for item in initial.get(stage,[])+proposed.get(stage,[]):
            option=dict(item)
            key=token(option['name'])
            if key in used:
                continue
            proof=supported(option['name'],refs)
            option['observations']=observations(option['name'],refs,ctx['unit'])
            if item in proposed.get(stage,[]):
                if not proof:
                    continue
                mode='AI process discovery with live source matching'
            if proof:
                option['sources']=list(dict.fromkeys(option['sources']+[proof['url']]))
                option['passage']=proof['id']
                option['excerpt']=proof['title']+' · '+proof['text'][:650]
                option['source_kind']=proof.get('kind','Public excerpt')
                if option['trl']=='Industrial design candidate':
                    option['trl']='Reported process · commercial scale unconfirmed'
                    if proof.get('kind','').startswith('Industrial installation'):
                        option['trl']='Commercial installation · supplier report'
                    for sentence in re.split(r'(?<=[.!?])\s+',proof['text']):
                        if token(option['name']) in token(sentence) and re.search(
                            r'\b(?:commercially available|commercial plant|industrial scale|commercial production)\b',sentence,re.I
                        ) and not re.search(r'\b(?:not|unproven|pilot|could|future|potential)\b',sentence,re.I):
                            option['trl']='Commercial use reported'
                            option['excerpt']=sentence
                            break
            choices.append(option)
            used.add(key)
        if choices:
            result[stage]=choices
    matched={v.get('passage') for opts in result.values() for v in opts}
    cited=[r for group in evidence.values() for r in group if r['id'] in matched]
    sources=list({r['id']:r for r in cited+relevant_rows+rows[:6]}.values())
    sources.sort(key=lambda r:r['id'] not in matched)
    return dict(stages=rank(result,ctx),mode=mode,sources=sources[:16],
                unresolved=[s for s in order if s not in result])


def paths(stages,ctx):
    """Compare whole routes, changing one operation at a time to isolate effects."""
    if not stages:
        return []
    baseline={k:v[0] for k,v in stages.items()}
    routes=[('Preferred combination',baseline)]
    for stage,options in stages.items():
        for other in options[1:]:
            routes.append((stage+' · '+other['name'],{**baseline,stage:other}))
    return [{'Route':name,'Score / 10':round(mean_score(selected,ctx),2),
             'Technologies':' → '.join(x['name'] for x in selected.values())}
            for name,selected in routes]


def mean_score(selected,ctx):
    return sum(score(x,ctx) for x in selected.values())/len(selected)


def suggest(ctx,study,ask):
    stages=study['stages']
    result={k:v[0]['name'] for k,v in stages.items()}
    reason='Weighted engineering ranking. '+ ' '.join(
        f"{k}: {v[0]['quality']}." for k,v in stages.items())
    if not study['sources']:
        return result,reason,False
    choices={k:[{'name':o['name'],'quality':o['quality'],'scale':o['scale'],'score':score(o,ctx),
                 'status':o['trl']} for o in opts] for k,opts in stages.items()}
    prompt=('Select one coherent commercial process route for '+json.dumps(ctx,ensure_ascii=False)+
            ' using only these stage options: '+json.dumps(choices,ensure_ascii=False)+
            '. Return {selections:{stage:exact technology name},reason:two concise sentences}. '
            'Match product quality, nameplate rate, stage compatibility and market. Prioritize proven operation. '
            'Explain the decisive engineering tradeoff. No new quantities or unsupported claims.')
    try:
        response=ask(prompt,study['sources'])
        selection=response.get('selections')
        why=clean(response.get('reason'))
        if not isinstance(selection,dict) or not why or re.search(r'\d+\s*(?:%|kwh|omr|usd|tonnes?)',why,re.I):
            return result,reason,False
        for k,opts in stages.items():
            option=next((o for o in opts if o['name']==selection.get(k)),None)
            if not option or metrics(opts[0],ctx)['Maturity']>=9>metrics(option,ctx)['Maturity']:
                return result,reason,False
        return {k:selection[k] for k in stages},why,True
    except (RuntimeError,TypeError,ValueError):
        return result,reason,False
