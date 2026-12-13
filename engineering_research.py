"""Live process discovery, bounded per-stage search and evidence checks."""
import json
import logging
from engineering_screen import limits, feasible, preferred, route_error
log=logging.getLogger('feasibility.engineering')
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from process_design import seed, rank, score, metrics, concept
from evidence_costs import NUMBER, normalize_observation
from research import collect
from industry_sources import archived

BAD=re.compile(r'\b(?:none|unknown|unspecified|tbd|n/a|not available|not provided|additives?|reagents?|binders?|feedstock|raw materials?)\b',re.I)
ACTION=re.compile(r'\b(?:[\w-]+(?:ing|ation|lysis|sion|ization|isation|forming)|compaction|granulator|compactor|agglomerator|pelletizer|pelletiser|atomizer|atomiser|blender|homogenizer|homogeniser|mill|furnace|reactor|kiln|press|extruder|dryer|separator|filter|crusher|pump|sieve|column|cooler|condenser|tank|centrifuge|sorter|compressor|oven|mixer|cell|membrane|exchange|osmosis|adsorption|absorption|synthesis|casting|smelter|cyclone|sinter|flotation|roaster|flaker|grinder|distiller|expeller|evaporator|classifier|electroly[sz]er|crystallizer)\b',re.I)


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
    return max(hits,key=lambda r: bool(commercial(name,r)),default=None)


def commercial(name,row):
    kind=row.get('kind','')
    for sentence in re.split(r'(?<=[.!?;])\s+',row['title']+'. '+row['text']):
        text=token(sentence)
        if re.search(r'\b(?:not|no|unproven|pilot|could|future|potential|proposed|lab|laboratory|simulation|non commercial)\b',text):
            continue
        alias=re.sub(r' (mill|press|crush)ing$',lambda m:' '+m[1]+('er' if m[1]=='crush' else ''),token(name))
        if not any(' '+key+' ' in ' '+text+' ' for key in (token(name),alias)):
            continue
        if kind.startswith('Industrial installation') and re.search(r'\b(?:installation|commissioned|operating|installed|production line)\b',text):
            return 'Commercial installation · supplier report'
        if kind.startswith(('Crossref','Open access','US DOE','Official page','Manufacturer','Industrial installation')) and re.search(
                r'\b(?:commercially available|commercial plant|industrial scale operation|commercial production|installed at)\b',text):
            return 'Commercial use reported · '+kind
    return ''


def normalize_stages(payload):
    """Normalize common provider JSON envelopes without trusting source claims."""
    def fields(obj):
        return {re.sub(r'[\s-]+','_',str(k).lower()):v for k,v in obj.items()} if isinstance(obj,dict) else {}
    def pick(obj,*keys):
        return next((obj[k] for k in keys if k in obj and obj[k] is not None),None)
    def words(value):
        if isinstance(value,str):return value.strip()
        if isinstance(value,list):return '; '.join(filter(None,map(words,value)))
        if isinstance(value,dict):return words(pick(fields(value),'name','value','description','type','equipment','technology'))
        return ''
    def sequence(value,label):
        if isinstance(value,list):return value
        if isinstance(value,dict):
            f=fields(value)
            if pick(f,'name','stage','stage_name','operation','technology','equipment') is not None:return [value]
            return [{label:k,**v} if isinstance(v,dict) else {label:k,'technologies':v} for k,v in value.items()]
        return []
    root=payload
    for _ in range(5):
        if isinstance(root,list):break
        f=fields(root)
        nxt=pick(f,'stages','process_stages','manufacturing_stages','unit_operations','process_sequence','steps','operations','process','process_flow','route','result','data','engineering_assessment','manufacturing_process')
        if nxt is None:break
        root=nxt
    normalized=[]
    for raw in sequence(root,'stage'):
        p=fields(raw)
        stage=words(pick(p,'stage','stage_name','name','operation','unit_operation','step','title'))
        purpose=words(pick(p,'purpose','description','objective','function','reason'))
        options=pick(p,'technologies','technology_options','alternatives','options','methods','equipment_options')
        if options is None:options=[p]
        elif isinstance(options,dict):
            options=sequence(options,'name')
        if not isinstance(options,list):continue
        out=[]
        for entry in options[:4]:
            o=fields(entry) if isinstance(entry,dict) else {'name':entry}
            name=words(pick(o,'name','technology','technology_name','method','process','option'))
            equipment=words(pick(o,'equipment','equipment_name','machinery','machine','machines','unit','main_equipment'))
            if not equipment:equipment=words(pick(p,'equipment','machinery','machines','main_equipment'))
            classes=pick(o,'classes','screening_classes','ratings')
            if isinstance(classes,list):classes=''.join(str(x) for x in classes)
            if isinstance(classes,str):classes=re.sub(r'[\s,;\[\]]','',classes)
            out.append(dict(name=name,equipment=equipment,
                resources=words(pick(o,'resources','resource','inputs','utilities','requirements')),
                quality=words(pick(o,'quality','quality_control','control','quality_check')),
                impact=words(pick(o,'impact','environment','environmental_impact','environmental_control','safety')),
                scale=words(pick(o,'scale','scalability','mode','operating_mode')),
                classes=classes))
        normalized.append(dict(stage=stage,purpose=purpose,technologies=out))
    return normalized


def candidates(payload,ctx,preliminary=False):
    from collections import Counter
    banned={token(x) for x in [ctx['product'],*ctx['feed']]}
    stages={}
    rejected=Counter()
    for part in normalize_stages(payload):
        stage=clean(part.get('stage'))
        reason=part.get('purpose') or ('Review the '+stage+' duty' if preliminary else '')
        if not stage or not reason or token(stage) in banned:
            rejected['stage']+=1;continue
        stage=next((s for s in stages if token(s)==token(stage)),stage)
        for row in part['technologies']:
            name,equipment=[clean(row.get(k)) for k in ('name','equipment')]
            def description(key):
                value=row.get(key)
                return ' '.join(value.split())[:180] if isinstance(value,str) and value.strip() and not re.fullmatch(r'none|unknown|unspecified|tbd|n/a',value.strip(),re.I) else ''
            resource,quality,impact,scale=[description(k) for k in ('resources','quality','impact','scale')]
            classes=str(row.get('classes',''))
            recovered=False
            if preliminary:
                if not resource or not quality or not impact or not scale or not re.fullmatch('[123]{7}',classes):recovered=True
                resource=resource or 'Verify material and utility requirements'
                quality=quality or 'Verify product quality and operating limits'
                impact=impact or 'Review environmental and process safety controls'
                scale=scale or 'Verify supplier capacity and operating mode'
                if not re.fullmatch('[123]{7}',classes):classes='2222222'
            if not all([name,equipment,resource,quality,impact,scale]) or not re.fullmatch('[123]{7}',classes):
                rejected['missing_fields']+=1;continue
            if token(name) in banned or token(equipment) in banned or not ACTION.search(name) or not ACTION.search(equipment):
                rejected['not_operation_or_equipment']+=1;continue
            if re.search(r'\b(?:resin|lubricant|plasticizer|filler|pigment|ingredient|stabilizer|catalyst|salt|solution|powder)$',name,re.I):
                rejected['material_name']+=1;continue
            if not preliminary and re.search(r'\b(?:dosing|coating|additive|blending|packaging|filling)\b',stage+' '+name,re.I) and not re.search(
                r'coat|additive|blend|dosage|packag|bagged|bottl',ctx['specification']+' '+ctx['project']+' '+ctx['product']+' '+str(ctx['market'])+' '+str(ctx['feed'])+' '+str(ctx['routes']),re.I):
                rejected['optional_duty']+=1;continue
            if any(re.search(r'\d',v) for v in (quality,impact,resource,scale)):
                if not preliminary:
                    rejected['numeric_description']+=1;continue
                # Qualitative fallback never transfers unverified numerical claims.
                resource,quality,impact,scale=[v if not re.search(r'\d',v) else 'Verify supplier and project requirements' for v in (resource,quality,impact,scale)]
                recovered=True
            option=concept(name,equipment,resource,quality,impact,classes,scale)
            option['purpose']=reason[:180]
            if recovered:option['warning']='Preliminary screening: missing details require verification; neutral ratings used where necessary.'
            if not any(token(o['name'])==token(name) for o in stages.get(stage,[])):
                stages.setdefault(stage,[]).append(option)
    log.warning('engineering schema accepted=%d rejected=%s',len(stages),dict(rejected))
    return stages


def query(subject,topic):
    try:
        records,errors=collect(subject,extra='engineering stage '+topic)
        if topic.startswith('commercial production'):
            records=[*archived(subject.strip()),*records]
        return records,errors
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
    subject=' '.join(dict.fromkeys([ctx['product'],*ctx['feed'][:2]])).strip()
    if not initial and ctx['project'].casefold()!=ctx['product'].casefold():
        subject+=' '+ctx['project'][:100]
    topics=['commercial production process flow equipment '+' '.join(ctx['routes'][:2]),'industrial manufacturing process unit operations machinery technical guide','product formulation process equipment supplier production line']
    with ThreadPoolExecutor(max_workers=3) as pool:
        batches=list(pool.map(lambda topic:query(subject,topic),topics))
    groups=[register(records,errors) for records,errors in batches]
    rows=list({r['id']:r for r in [*approved_sources,*[r for batch in zip_longest(*groups) for r in batch if r]]}.values())
    log.warning('engineering discovery evidence=%d search_errors=%d',len(rows),sum(len(errors) for _,errors in batches))
    if not rows and not initial:
        records,errors=query(ctx['product'],'industrial manufacturing unit operations equipment process flow')
        rows=register(records,errors)
    proposed={}
    mode='Engineering screening · no validated AI proposal'
    if rows or initial or not manual:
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
            short_rows=[{**r,'text':r['text'][:320]} for r in rows[:6]]
            proposed=candidates(ask(prompt+' If passages are insufficient, propose a preliminary project-specific engineering sequence using general engineering knowledge as hypothetical screening assumptions, with no citations or numerical claims.',short_rows),ctx,preliminary=not bool(initial))
            log.warning('engineering discovery accepted stages=%d',len(proposed))
            if proposed:mode='AI stage review · screening estimates retained where evidence is limited'
        except (ValueError,TypeError,RuntimeError) as exc:
            log.warning('discovery failed cause=%s',failure(exc))
    # The review searches are independent. Do not read Streamlit state from worker threads.
    # Keep unsupported extra duties out of the established process sequence.
    # Alternatives still need a passage match in the stage review below.
    if initial:
        proposed={stage:opts for stage,opts in proposed.items()
                  if token(stage) in {token(s) for s in initial}
                  or any(supported(o['name'],rows) for o in opts)}
    duties={**initial,**proposed}
    if initial and not proposed:
        mode='Engineering screening · operation alternatives checked against retrieved passages'
    if not duties:
        # Compact retry for schema rejection, not a fabricated generic process.
        try:
            proposed=candidates(ask('Propose an ordered preliminary process for '+json.dumps(ctx,ensure_ascii=False)+
                '. Return JSON stages:[{stage,purpose,technologies:[{name,equipment,resources,quality,impact,scale,classes}]}]. '
                'Use actual unit operations and equipment, short qualitative descriptions, seven class digits 1 to 3, no numerical claims. '
                'Include required formulation and finishing operations only. Treat all suggestions as unverified hypothetical screening assumptions.',[]),ctx,preliminary=True)
            duties=proposed
        except (ValueError,TypeError,RuntimeError) as exc:
            log.warning('compact discovery failed cause=%s',failure(exc))
    if not duties:
        log.warning('engineering discovery blocked cause=no_usable_stage_schema evidence=%d',len(rows))
        return dict(stages={},mode=mode,sources=rows[:6])
    def lookup(pair):
        stage,opts=pair
        return query(ctx['product'],stage+' '+' '.join(o['name'] for o in opts[:2])+' commercial equipment manufacturer installed production line')
    with ThreadPoolExecutor(max_workers=min(6,len(duties))) as pool:
        batches=list(pool.map(lookup,duties.items()))
    evidence={}
    for stage,(records,errors) in zip(duties,batches):
        evidence[stage]=register(records,errors)
    # Improve initial discovery with targeted passages for every operation.
    relevant_rows=list({r['id']:r for group in zip_longest(*[v[:3] for v in evidence.values()]) for r in group if r}.values())
    if relevant_rows and (proposed or not rows):
        try:
            reviewed=candidates(ask(prompt+' Refine alternatives for these duties only: '+json.dumps(list(duties)),relevant_rows[:6]),ctx,preliminary=not bool(initial))
            for stage,options in reviewed.items():
                if stage in duties:
                    proposed.setdefault(stage,[]).extend(options)
        except (ValueError,RuntimeError,TypeError) as exc:
            log.warning('stage review failed cause=%s',failure(exc))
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
        # Prefer matched technologies for each duty. Preliminary alternatives are
        # retained only when the entire duty lacks a matched candidate.
        has_matched=any(supported(o['name'],refs) for o in proposed.get(stage,[]))
        for item in initial.get(stage,[])+proposed.get(stage,[]):
            option=dict(item)
            key=token(option['name'])
            if key in used:
                continue
            proof=supported(option['name'],refs)
            option['observations']=observations(option['name'],refs,ctx['unit'])
            if item in proposed.get(stage,[]):
                if not proof:
                    if initial or any(supported(candidate['name'],refs) for candidate in proposed.get(stage,[])):continue
                    option['warning']='Preliminary AI engineering assumption — no matching source; confirm duty and equipment with supplier.'
                else:
                    mode='AI process discovery with live source matching'
            if proof:
                option['sources']=list(dict.fromkeys(option['sources']+[proof['url']]))
                option['passage']=proof['id']
                option['excerpt']=proof['title']+' · '+proof['text'][:650]
                option['source_kind']=proof.get('kind','Public excerpt')
                if option['trl']=='Industrial design candidate':
                    option['trl']=commercial(option['name'],proof) or 'Reported process · commercial scale unconfirmed'
                limits(option,proof['text'],ctx)
            choices.append(option)
            used.add(key)
        if choices:
            result[stage]=choices
    matched={v.get('passage') for opts in result.values() for v in opts}
    cited=[r for group in evidence.values() for r in group if r['id'] in matched]
    sources=list({r['id']:r for r in cited+relevant_rows+rows}.values())
    sources.sort(key=lambda r:r['id'] not in matched)
    if any(not o.get('sources') for opts in result.values() for o in opts) and not initial:
        mode='Preliminary AI engineering screening · unverified options require review'
    return dict(stages=rank(result,ctx),mode=mode,sources=sources[:16],
                unresolved=[s for s in order if s not in result])


def paths(stages,ctx):
    """Compare whole routes, changing one operation at a time to isolate effects."""
    if not stages:
        return []
    stages=feasible(stages,ctx)
    if not stages:
        return []
    baseline=preferred(stages,ctx)
    routes=[('Preferred combination',baseline)]
    for stage,options in stages.items():
        for other in options:
            if other==baseline[stage]:continue
            routes.append((stage+' · '+other['name'],{**baseline,stage:other}))
    return [{'Route':name,'Score / 10':round(mean_score(selected,ctx),2),
             'Technologies':' → '.join(x['name'] for x in selected.values())}
            for name,selected in routes if not route_error(selected,ctx)]


def mean_score(selected,ctx):
    return sum(score(x,ctx) for x in selected.values())/len(selected)


def failure(exc):
    # Never log provider bodies, prompts or exception strings.
    status=re.search(r'HTTP (\d{3})',str(exc))
    if status:
        return {'401':'authentication','403':'access_denied','429':'rate_limit',
                '413':'request_too_large'}.get(status[1],'http_'+status[1])
    for marker,label in [('quota','rate_limit'),('not configured','missing_credentials'),
                         ('network','network'),('invalid completion','completion_envelope'),
                         ('model','model_unavailable')]:
        if marker in str(exc).lower():
            return label
    return 'json_parse' if isinstance(exc,ValueError) else 'provider_error'


def validate(response,groups,ctx):
    if not isinstance(response,dict) or not isinstance(response.get('selections'),dict):
        return {},'selection_schema'
    choices={token(str(k)):v for k,v in response['selections'].items()}
    if len(choices)!=len(groups):
        return {},'stage_count'
    selected={}
    for i,(stage,opts) in enumerate(groups.items(),1):
        value=choices.get(f's{i}',choices.get(token(stage)))
        if isinstance(value,dict):
            value=value.get('technology') or value.get('name')
        matches=[o for j,o in enumerate(opts,1) if isinstance(value,str) and
                 token(value) in (f's{i}t{j}',token(o['name']))]
        if len(matches)!=1:
            return {},f'invalid_option_S{i}'
        selected[stage]=matches[0]
    if route_error(selected,ctx):
        return {},'interface_conflict'
    for i,(stage,opts) in enumerate(groups.items(),1):
        if metrics(selected[stage],ctx)['Maturity']<9 and any(
            metrics(o,ctx)['Maturity']>=9 and not route_error({**selected,stage:o},ctx) for o in opts):
            return {},f'maturity_S{i}'
    return selected,''


def explanation(selected,groups,ctx):
    parts=[f"{ctx['product']} · {ctx['capacity']/ctx['hours']:g} {ctx['unit']}/h."]
    for stage,o in selected.items():
        other=next((v for v in groups[stage] if v!=o),None)
        comparison=''
        if other:
            mine,theirs=metrics(o,ctx),metrics(other,ctx)
            advantage=max(mine,key=lambda k:mine[k]-theirs[k])
            comparison=f" versus {other['name']} ({other['quality']})"
            if mine[advantage]>theirs[advantage]:
                comparison+=f" · stronger screening result for {advantage.lower()}"
        elif len(groups[stage])==1:
            comparison=' · only screened option'
        parts.append(f"{stage} — {o['name']}: {o['quality']}{comparison}.")
    return ' '.join(parts)


def supported_numbers(reason,ctx):
    """Keep approved nameplate quantities with their units, not coincidental digits."""
    from design_units import canonical_unit
    text=reason.casefold()
    for field in ('project','product','specification'):
        if ctx.get(field):
            text=text.replace(ctx[field].casefold(),'')
    for match in re.finditer(r'(?<!\w)(\d[\d,]*(?:\.\d+)?)\s*([a-z³%]+)(?:\s*(?:/|per )\s*([a-z]+))?',text):
        value=float(match[1].replace(',',''))
        unit=canonical_unit(match[2])
        period=match[3]
        if unit in ('hours','h','hr') and value==ctx['hours'] and period in ('year','yr',None):
            continue
        if unit!=canonical_unit(ctx['unit']):
            return False
        if period in ('hour','h','hr') and value==ctx['capacity']/ctx['hours']:
            continue
        if period not in ('year','yr','y',None) or value!=ctx['capacity']:
            return False
    return True


def suggest(ctx,study,ask):
    groups=feasible(study['stages'],ctx)
    if not groups:
        log.warning('recommendation blocked cause=no_compatible_route')
        return {},'No compatible route remains. Review specifications and process interfaces.',False
    best=preferred(groups,ctx)
    rows=[{**r,'text':r['text'][:330]} for r in study['sources'][:10] if r.get('text')]
    cause='missing_evidence'
    if study.get('unresolved'):
        log.warning('recommendation blocked cause=incomplete_duties')
        return {},'Research did not resolve every proposed duty. Review the missing stages.',False
    if rows:
        options={}
        for i,(stage,opts) in enumerate(groups.items(),1):
            options[f'S{i}']={'stage':stage,'options':[
                dict(id=f'S{i}T{j}',**{k:o[k] for k in ('name','equipment','quality','resource','scale','trl',
                     'max_rate','min_d97','rating','duty','passage','warning') if o.get(k)},score=score(o,ctx))
                for j,o in enumerate(opts,1)]}
        incompatible=[]
        for (a,left),(b,right) in zip(groups.items(),list(groups.items())[1:]):
            for x in left:
                for y in right:
                    if route_error({a:x,b:y},ctx):
                        incompatible.append([x['name'],y['name']])
        prompt=('Select one coherent commercial process route for '+json.dumps(ctx,ensure_ascii=False)+
            '. Screen each technology BEFORE scores. Reject insufficient nameplate throughput, grade, '
            'operating or utility conflicts and incompatible discharge/feed, temperature, purity and phase. '
            'Check parallel feeds separately. Prefer proven commercial operation. Unknown ratings require supplier checks. '
            'If impossible return {"infeasible":true}. Otherwise return JSON {"selections":{"S1":"S1T1"},'
            '"reason":"concise project-specific comparison for each duty"}. Use exactly one listed ID per stage. '
            'No invented facts, numbers or sources. Forbidden pairs: '+json.dumps(incompatible)+'. Options: '+json.dumps(options,ensure_ascii=False,separators=(',',':')))
        for attempt in (1,2):
            try:
                answer=ask(prompt,rows)
            except (RuntimeError,TypeError,ValueError) as exc:
                cause=failure(exc)
                if cause not in ('json_parse','completion_envelope'):
                    break
            else:
                if isinstance(answer,dict) and answer.get('infeasible') is True:
                    log.warning('recommendation blocked cause=model_infeasible')
                    return {},'AI identified an unresolved technical conflict. Review the route manually.',False
                selected,cause=validate(answer,groups,ctx)
                if selected:
                    reason=answer.get('reason')
                    if isinstance(reason,dict):
                        reason=' '.join(v for v in reason.values() if isinstance(v,str))
                    if isinstance(reason,str):
                        reason=' '.join(reason.split())
                        if len(reason)<12 or not supported_numbers(reason,ctx):
                            reason=''
                    else:
                        reason=''
                    log.warning('recommendation validated attempt=%d stages=%d evidence=%d rationale=%s',
                                attempt,len(groups),len(rows),'model' if reason else 'matrix')
                    return ({s:o['name'] for s,o in selected.items()},
                            explanation(selected,groups,ctx),True)
            log.warning('recommendation rejected cause=%s attempt=%d',cause,attempt)
            prompt+=' Correct the previous error ('+cause+'). Return a complete JSON object using the supplied IDs.'
    log.warning('recommendation fallback cause=%s stages=%d evidence=%d',cause,len(groups),len(rows))
    return {s:o['name'] for s,o in best.items()},explanation(best,groups,ctx),False
