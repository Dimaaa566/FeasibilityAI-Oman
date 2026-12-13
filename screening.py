"""Equations and provenance for order-of-magnitude investment screening."""
import math
import re

CAPITAL_RANGE_GUIDE = 'https://www.pubmanitoba.ca/nfat_hearing/NFAT%20Exhibits/PUB-58-6.pdf#page=82'

# Multipliers belong to individual, non-overlapping cost lines.
FACTORS = {
    'installation': ('equipment', 'Installation labour and materials only'),
    'construction': ('equipment', 'Civil works and buildings only'),
    'infrastructure': ('equipment', 'Offsites and connections only'),
    'engineering': ('equipment', 'Design and engineering services only'),
    'maintenance': ('equipment', 'Annual maintenance rate, excluding staffed production labour'),
    'overhead': ('labor', 'Annual administrative overhead, excluding production labour'),
}

# The quantity and price are for the same material, utility, or staffing basis.
PRODUCTS = {
    'raw': ('tonne/{unit}', 'OMR/tonne', 'Feed requirement × delivered feed price'),
    'labor': ('FTE', 'OMR/FTE/year', 'Staffing × annual loaded cost per employee'),
    'logistics': ('km', 'OMR/{unit}/km', 'Outbound haul distance × transport rate'),
    'waste': ('tonne/{unit}', 'OMR/tonne', 'Waste per product unit × disposal fee'),
}

CAPITAL = {'equipment','installation','construction','infrastructure','engineering','land_capital','working_capital'}
STRESS_INPUTS = CAPITAL | {'raw','logistics','other','waste','labor','maintenance','land','overhead',
                           'energy','tariff','water','water_price','gas','gas_price','price','utilization'}


def _basis(item):
    basis = item.get('basis')
    return basis.strip()[:900] if isinstance(basis,str) else ''


def _inapplicable(value, item):
    return value != 0 or (item.get('not_applicable') is True and len(_basis(item)) >= 15)


def portable_estimate(key, spec, expected_unit, normalize_item):
    """Calculate a cited factor or a same-scope quantity × price in matching units."""
    if not isinstance(spec,dict) or spec.get('same_scope') is not True or not _basis(spec):
        return None
    if key in FACTORS:
        base, scope = FACTORS[key]
        if base != 'equipment':
            return None  # Annual overhead needs an approved annual payroll basis.
        target = ('OMR','fraction')
        equation = f'Bare equipment cost × published factor ({scope})'
    elif key in PRODUCTS:
        q_unit, p_unit, equation = PRODUCTS[key]
        product_unit = (expected_unit.removeprefix('OMR/') if key!='labor' else '')
        target = (q_unit.format(unit=product_unit),p_unit.format(unit=product_unit))
    else:
        return None
    items=[normalize_item(spec.get(field),unit) for field,unit in zip(('quantity','rate'),target)]
    if not all(items) or not all(x['value']>0 for x in items):
        return None
    if key in FACTORS:
        from evidence_costs import equipment_only
        cost, rate=items
        scope_words={'installation':r'install|erect|assembly',
                     'construction':r'civil|construction|building',
                     'infrastructure':r'infrastructure|offsite|connection',
                     'engineering':r'engineering|design',
                     'maintenance':r'maintenance'}
        legal_rate=(re.search(scope_words[key],rate['quote'],re.I) and
                    re.search(r'equipment|purchase[d]? cost',rate['quote'],re.I))
        if not equipment_only(cost['quote']) or not legal_rate:
            return None
    lhs,rhs=items
    return {'value':lhs['value']*rhs['value'], 'status':'Engineering estimate — calculated from published inputs',
            'basis':f"{equation}: {lhs['value']:g} {target[0]} × {rhs['value']:g} {target[1]}. {_basis(spec)}",
            'quote':' | '.join(item['quote'] for item in items),
            'links':list(dict.fromkeys(lhs['links']+rhs['links']))}


def _positive(value):
    return type(value) in (float,int) and math.isfinite(value) and value>0


def draft_inputs(payload, missing, expected, rejected=None):
    """Validate and retain editable, explicitly hypothetical assumption recipes."""
    if not isinstance(payload,dict):
        return {}
    payload=payload.get('parameters',payload)
    if not isinstance(payload,dict):
        return {}
    draft={}
    rejected = {} if rejected is None else rejected
    for key in missing:
        spec=payload.get(key)
        unit=spec.get('unit') if isinstance(spec,dict) else None
        if not isinstance(unit,str) or unit.replace(' ','').casefold()!=expected[key].replace(' ','').casefold() or not _basis(spec):
            rejected[key]=f'Unit {unit!r} differs from {expected[key]} or a rationale was absent'
            continue
        if spec.get('method')=='quantity_rate' and key in PRODUCTS:
            unit_name=expected[key].removeprefix('OMR/')
            quantity_unit,rate_unit,_=PRODUCTS[key]
            if (spec.get('quantity_unit')!=quantity_unit.format(unit=unit_name) or
                    spec.get('rate_unit')!=rate_unit.format(unit=unit_name)):
                rejected[key]='Quantity and rate units do not match the specified cost basis'
                continue
        explicit_na=spec.get('not_applicable') is True and type(spec.get('value')) in (float,int) and spec['value']==0 and len(_basis(spec))>=15
        if spec.get('method') in ('direct', None) and not (explicit_na and key not in {'equipment','price','capacity'}):
            if key in FACTORS:
                driver, _ = FACTORS[key]
                label = r'(?:bare\s+)?equipment(?:\s+cost)?' if driver == 'equipment' else r'labou?r(?:\s+cost)?'
                text = _basis(spec)
                factor = re.search(rf'(?i)\b(0?\.\d+|1(?:\.0+)?)\s*[×*]\s*{label}\b', text)
                percent = re.search(rf'(?i)\b(\d+(?:\.\d+)?)\s*[\s%]*%\s+of\s+{label}\b', text)
                if factor or percent:
                    rate = float(factor[1]) if factor else float(percent[1])/100
                    spec = {**spec, 'method':'factor', 'rate':rate}
                else:
                    rejected[key]='No explicit rate linked to the applicable cost driver'
                    continue
            elif key in {'equipment','raw','water','energy','gas','other','waste','logistics','labor'}:
                # Exact published observations are handled upstream. These fallback
                # quantities need a reproducible typed calculation or a user entry.
                rejected[key]='Physical input was a flat guess without a reproducible calculation'
                continue
        # Preserve the existing guard against tonne/kg confusion in direct assumptions.
        if spec.get('method') in ('direct',None) and expected[key].endswith('/tonne') and re.search(r'(?i)(?:/|\bper\s+)(?:kg|kilograms?)\b', _basis(spec)):
            rejected[key]='The rationale uses a kilogram basis for a per-tonne estimate'
            continue
        draft[key]=spec
    return draft


def calculate_draft(draft, approved, capacity, validate):
    """Recalculate estimates from the current basis, propagating provenance and units."""
    out={}
    priority={'equipment':0,'labor':1}
    for key in sorted(draft,key=lambda key:priority.get(key,2)):
        if key in approved:
            continue
        spec=draft[key]
        basis=_basis(spec)
        method=spec.get('method')
        value=spec.get('value')
        refs=[]
        driver=None
        if method=='factor' and key in FACTORS:
            base, scope=FACTORS[key]
            driver=approved.get(base) or out.get(base)
            rate=spec.get('rate')
            if not driver or not _positive(rate):
                continue
            value=driver['value']*rate
            basis=f"{base} × {rate:g} ({scope}). {basis}"
        elif method=='quantity_rate' and key in PRODUCTS:
            quantity, rate=spec.get('quantity'),spec.get('rate')
            if not all(_positive(x) for x in (quantity,rate)):
                continue
            # Waste intensity is not annual tonnage. Reject a mass balance
            # inconsistent with the feed intensity, rather than silently rescaling it.
            if key=='waste':
                feed=draft.get('raw',{})
                feed_quantity=feed.get('quantity') if feed.get('method')=='quantity_rate' else None
                if _positive(feed_quantity) and quantity>feed_quantity:
                    continue
                # A very large waste/product ratio needs explicit mass-balance review.
                # This guard does not apply to a user-supplied, approved value.
                unit=str(spec.get('quantity_unit','')).casefold()
                if unit in ('tonne/tonne','tonne/t','tonne/tonnes') and quantity>10:
                    continue
                if unit=='tonne/kg' and quantity>.01:
                    continue
            value=quantity*rate
            basis=f"{PRODUCTS[key][2]}: {quantity:g} × {rate:g}. {basis}"
        elif method=='equipment_items' and key=='equipment':
            items=spec.get('items')
            if not isinstance(items,list) or not items or len(items)>60:
                continue
            if any(not isinstance(i,dict) or not _basis(i) or not isinstance(i.get('name'),str)
                   or not i['name'].strip() or not _positive(i.get('count'))
                   or int(i['count'])!=i['count'] or not _positive(i.get('unit_cost_omr')) for i in items):
                continue
            if len({i['name'].strip().casefold() for i in items})!=len(items):
                continue
            value=sum(i['count']*i['unit_cost_omr'] for i in items)
            basis='Hypothetical bare equipment schedule: '+ '; '.join(
                f"{i['name']}: {i['count']:g} × {i['unit_cost_omr']:g} OMR ({_basis(i)})" for i in items)+'. '+basis
        elif method=='scaled_package' and key=='equipment':
            reference_cost, reference_capacity, exponent=(spec.get(k) for k in
                ('reference_cost','reference_capacity','exponent'))
            if not all(_positive(x) for x in (reference_cost,reference_capacity,exponent)):
                continue
            ratio=capacity/reference_capacity
            if not .5<=ratio<=2 or not 0<exponent<=1:
                continue
            value=reference_cost*ratio**exponent
            from assessment_tools import SCALING_METHOD
            refs=[SCALING_METHOD]
            basis=f"Hypothetical bare package cost {reference_cost:g} OMR × ({capacity:g}/{reference_capacity:g})^{exponent:g}. {basis}"
        elif method not in ('direct',None):
            continue
        value=validate({'value':value},key)
        if value is None or not _inapplicable(value,spec):
            continue
        low=validate({'value':spec.get('low')},key)
        high=validate({'value':spec.get('high')},key)
        given=method in ('direct',None) and low is not None and high is not None and low<=value<=high
        row={'value':value,'status':'Hypothetical screening assumption','basis':basis,
             'links':refs,'method':method or 'direct'}
        if driver:
            row['depends_on']=[base]
            row['context_links']=list(dict.fromkeys(driver.get('links',[])+driver.get('context_links',[])))
        if key in STRESS_INPUTS:
            row.update(screening_range(key,value,(low,high) if given else None))
        if value==0:
            row['status']='Hypothetical screening assumption — explicitly not applicable'
        out[key]=row
    # Avoid publishing accidental plant-wide amounts as per-output charges.
    # Explicit user overrides continue through their usual review and approval.
    selling_price=({**out,**approved}.get('price') or {}).get('value')
    if _positive(selling_price):
        for key in ('raw','logistics','other','waste'):
            row=out.get(key)
            if row and row['value']>100*selling_price:
                out.pop(key)
    from assessment_tools import DEPENDENT_TERMS
    scoped={**out,**approved}
    for key,driver in DEPENDENT_TERMS.items():
        row=scoped.get(driver,{})
        if key not in scoped and row.get('value')==0 and 'not applicable' in row.get('status',''):
            out[key]={'value':0.0,'status':'Hypothetical screening assumption — explicitly not applicable',
                      'basis':f'{key} is inactive because {driver} was explicitly set to zero in this scenario.',
                      'links':[],'method':'inactive','depends_on':[driver]}
            if key in STRESS_INPUTS:
                out[key].update(screening_range(key,0.0))
    if 'other' not in approved and 'other' not in out:
        scoped={**out,**approved}
        if all(name in scoped for name in ('raw','logistics')):
            base=sum(scoped[name]['value'] for name in ('raw','logistics'))
            if _positive(base):
                # An explicit supplemental testing allowance, subject to adoption.
                out['other']={'value':base*.02,'status':'Hypothetical screening assumption',
                              'basis':'2% of feed and outbound freight as a preliminary minor consumables allowance. Exclude any consumables already included in other lines and replace with an itemized estimate.',
                              'links':[],'method':'factor','depends_on':['raw','logistics'],
                              **screening_range('other',base*.02)}
    return out


def screening_range(key, value, bounds=None):
    """Stress bounds are modeling choices, never statistical confidence intervals."""
    if bounds:
        lo,hi=bounds
        rule='AI-proposed screening bounds; verify with quotes and operating data.'
        links=[]
    elif key in CAPITAL:
        lo,hi=value*.65,value*1.60
        rule='Illustrative −35%/+60% stress points inspired by AACE early-estimate guidance; no formal estimate classification.'
        links=[CAPITAL_RANGE_GUIDE]
    else:
        lo,hi=value*.80,value*1.20
        rule='Illustrative ±20% screening bounds; replace with comparable observations when available.'
        links=[]
    if key=='utilization':
        hi=min(hi,1.)
    return {'low':lo,'high':hi,'range_basis':rule,'range_links':links}


def dependent_screening(approved, capacity, validate):
    """Generic conceptual cost equations; never overwrite supplied inputs."""
    result={}
    def get(k):
        return (approved.get(k) or result.get(k) or {}).get('value')
    def put(k,v,basis,drivers):
        if k in approved or validate({'value':v},k) is None or v<=0:
            return
        result[k]={'value':v,'status':'Engineering estimate — screening assumption',
                   'basis':basis,'links':[],'depends_on':drivers,
                   **screening_range(k,v)}
    equipment=get('equipment')
    if _positive(equipment):
        for key,rate in [('installation',.30),('construction',.25),('infrastructure',.20),
                         ('engineering',.15),('maintenance',.04)]:
            put(key,equipment*rate,f'Conceptual allowance: {rate:.0%} of bare equipment cost; verify scope and vendor quotations.','equipment'.split())
    labor=get('labor')
    if _positive(labor):
        put('overhead',labor*.20,'Administrative allowance of 20% of production payroll; excludes maintenance.',['labor'])
    utilization=get('utilization')
    variable=['raw','logistics','other','waste']
    fixed=['labor','maintenance','land','overhead']
    pairs=[('energy','tariff'),('water','water_price'),('gas','gas_price')]
    required=variable+fixed+[k for pair in pairs for k in pair]
    if _positive(utilization) and all(get(k) is not None for k in required):
        annual=capacity*utilization*(sum(get(k) for k in variable)+sum(get(q)*get(p) for q,p in pairs))+sum(get(k) for k in fixed)
        put('working_capital',annual/12,'One month of modeled cash operating costs; replace with inventory and credit-cycle assessment.',required+['utilization','capacity'])
    return result
