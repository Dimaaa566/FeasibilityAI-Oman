"""Calculate screening estimates from cited or explicitly assumed engineering inputs."""
from collections import Counter
import math
import re

from evidence_costs import USD_PER_OMR, canonical, normalize_observation


ATOMIC_WEIGHTS = dict(H=1.008, C=12.011, N=14.007, O=15.999, S=32.06, Cl=35.45,
                      Na=22.99, K=39.098, Ca=40.078, Mg=24.305, Si=28.085,
                      Al=26.982, Fe=55.845, P=30.974, F=18.998)


def stoichiometric_ratio(reaction, feed, product):
    """Return kg of feed per kg of product for a balanced, simple molecular reaction."""
    sides = re.sub(r'[→⟶⇒]', '->', reaction.translate(str.maketrans('₀₁₂₃₄₅₆₇₈₉','0123456789'))).split('->')
    if len(sides) != 2:
        raise ValueError('Expected reactants -> products')
    balances, masses = [], []
    for side in sides:
        counts, species = Counter(), {}
        for term in side.split('+'):
            match = re.fullmatch(r'\s*(\d*)\s*([A-Z][A-Za-z0-9]*)\s*', term)
            if not match:
                raise ValueError('Unsupported chemical formula')
            count, formula = match.groups()
            coefficient = int(count or 1)
            tokens = re.findall(r'([A-Z][a-z]?)(\d*)', formula)
            if (not coefficient or formula in species or not tokens or
                ''.join(a+b for a,b in tokens) != formula or any(a not in ATOMIC_WEIGHTS for a,b in tokens)):
                raise ValueError('Unsupported reaction term')
            for element, amount in tokens:
                counts[element] += coefficient * int(amount or 1)
            species[formula] = coefficient * sum(ATOMIC_WEIGHTS[a]*int(b or 1) for a,b in tokens)
        balances.append(counts)
        masses.append(species)
    if balances[0] != balances[1] or feed not in masses[0] or product not in masses[1]:
        raise ValueError('Unbalanced reaction or incompatible species')
    return masses[0][feed] / masses[1][product]


def unit_spec(unit, product_unit):
    """Map a compound unit to dimensions and a conversion to the internal basis."""
    unit = canonical(unit)
    base = {
        'omr': ('currency', 1), 'usd': ('currency', 1/USD_PER_OMR), 'baisa': ('currency', .001),
        'kg': ('mass', .001), 't': ('mass', 1), 'tonne': ('mass', 1),
        'l': ('volume', .001), 'm3': ('volume', 1),
        'kwh': ('energy', 1), 'mwh': ('energy', 1000), 'gj': ('energy', 1000/3.6),
        'mj': ('energy', 1/3.6), 'year': ('time', 8760), 'years': ('time', 8760),
        'h': ('time', 1), 'hour': ('time', 1), 'hours': ('time', 1),
        'km': ('distance', 1), 'fte': ('staff', 1),
        'kw': ('power', 1), 'mw': ('power', 1000),
    }
    base.setdefault(canonical(product_unit), ('product', 1))
    dims, factor = Counter(), 1.
    for i, token in enumerate(unit.split('/')):
        power = 1 if i == 0 else -1
        if token in {'fraction','1','%','percent'}:
            factor *= (.01 if token in {'%','percent'} else 1.) ** power
        elif token in base:
            name, scale = base[token]
            if name == 'power':
                dims['energy'] += power
                dims['time'] -= power
            else:
                dims[name] += power
            factor *= scale ** power
        else:
            raise ValueError(f'Unsupported unit {token}')
    return {k:v for k,v in dims.items() if v}, factor


def recipe_map(payload, keys):
    if not isinstance(payload,dict):
        return {}
    for wrapper in ('calculations','recipes','parameters'):
        if isinstance(payload.get(wrapper),dict):
            nested = recipe_map(payload[wrapper],keys)
            if nested:
                return nested
    return {key:payload[key] for key in keys if key in payload}


def fixed_recipes(operands_by_key, factor_drivers):
    """Turn reported quantities into existing validated equations without asking AI for math."""
    recipes={}
    if not isinstance(operands_by_key,dict):
        return recipes
    for key,item in operands_by_key.items():
        if not isinstance(item,dict):
            continue
        base={'basis':item.get('basis','')}
        if key in factor_drivers and isinstance(item.get('factor'),dict):
            recipes[key]={**base,'method':'product','operands':[{'ref':factor_drivers[key]},item['factor']]}
        elif key=='equipment' and all(isinstance(item.get(k),dict) for k in ('cost','capacity','exponent')):
            recipes[key]={**base,'method':'capacity_scaling','comparable_scope':item.get('comparable_scope'),
                          'operands':[item['cost'],item['capacity'],item['exponent']]}
        elif key in {'raw','other','logistics','waste','labor','land','land_capital','working_capital','equipment'} and all(
              isinstance(item.get(k),dict) for k in ('quantity','rate')):
            recipes[key]={**base,'method':'product','operands':[item['quantity'],item['rate']]}
        elif key in {'energy','water','gas','tariff','water_price','gas_price','price','utilization','hours'} and all(
              isinstance(item.get(k),dict) for k in ('numerator','denominator')):
            recipes[key]={**base,'method':'quotient','operands':[item['numerator'],item['denominator']]}
        elif key=='water' and isinstance(item.get('reaction'),str) and all(isinstance(item.get(k),dict) for k in ('density','yield')):
            # First divide by density and yield, then apply the balanced mass ratio.
            recipes[key]={**base,'method':'stoichiometry','reaction':item['reaction'],'feed':item.get('feed'),
                          'product':item.get('product'),'inverse':True,'operands':[item['density'],item['yield']]}
    return recipes


def calculate_recipes(payload, targets, approved, capacity, product_unit, sources, validate, rejected=None):
    """Validate evidence at each leaf and dimensional consistency at each result."""
    if not isinstance(payload, dict):
        return {}
    source_by_id = {str(row['id']): row for row in sources}
    resolved = {}

    def operand(spec):
        if not isinstance(spec, dict):
            raise ValueError('Missing operand')
        key = spec.get('ref')
        if isinstance(key, str):
            if key == 'capacity':
                return capacity, product_unit+'/year', [], False, 'approved nameplate capacity'
            row = approved.get(key) or resolved.get(key)
            if row and key in targets:
                return row['value'], targets[key], row.get('links',[]), 'assumption' in row['status'].lower(), key
            raise ValueError('Unknown input reference')
        value, unit = spec.get('value'), spec.get('unit')
        if isinstance(value,str) and re.fullmatch(r'[+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?',value.strip()):
            value=float(value.strip().replace(',',''))
        if type(value) not in (int,float) or not math.isfinite(value) or value <= 0 or not isinstance(unit,str):
            raise ValueError('Operand requires a positive quantity with units')
        ids = spec.get('passage_id',spec.get('source_id',spec.get('source_ids',[])))
        if not isinstance(ids,list):
            ids=[ids]
        for identifier in ids:
            row=source_by_id.get(str(identifier).strip('[] '))
            if not row:
                continue
            provided=spec.get('quote')
            quote=row['text']
            if isinstance(provided,str) and provided.strip():
                normal=lambda text:' '.join(text.casefold().split())
                if normal(provided) not in normal(quote):
                    continue
                quote=provided
            observation=normalize_observation({**spec,'value':value,'quote':quote},unit,[row])
            if observation:
                return value,unit,observation['links'],False,str(spec.get('basis') or row['title'])[:220]
        if spec.get('assumption') is True and isinstance(spec.get('basis'),str) and len(spec['basis'].strip()) >= 16:
            return value,unit,[],True,spec['basis'].strip()[:220]
        if not ids:
            raise ValueError('No passage ID or explicitly justified assumption for this operand')
        raise ValueError(f'Passages {ids} did not establish {value:g} {unit}; check ID, wording and unit')

    def calculation(spec, key):
        method = spec.get('method',spec.get('operation'))
        method = {'ratio':'quotient','multiply':'product','divide':'quotient','scaling':'capacity_scaling'}.get(str(method),method)
        items = spec.get('operands',spec.get('inputs'))
        if not isinstance(items,list) or len(items)>5 or (not items and method!='stoichiometry'):
            raise ValueError('Incorrect operand count')
        args=[]
        for index,item in enumerate(items,1):
            try:
                args.append(operand(item))
            except (ValueError,TypeError,OverflowError) as exc:
                raise ValueError(f'Operand {index}: {exc}') from exc
        target_dims, scale = unit_spec(targets[key],product_unit)
        dimensions = Counter()
        if method == 'capacity_scaling' and len(args)==3:
            cost, reference, exponent = args
            if unit_spec(cost[1],product_unit)[0] != target_dims or unit_spec(reference[1],product_unit)[0] != unit_spec(product_unit+'/year',product_unit)[0] or unit_spec(exponent[1],product_unit)[0]:
                raise ValueError('Incompatible capacity scaling units')
            ratio = capacity*unit_spec(product_unit+'/year',product_unit)[1]/(reference[0]*unit_spec(reference[1],product_unit)[1])
            power = exponent[0]*unit_spec(exponent[1],product_unit)[1]
            if not .5 <= ratio <= 2 or not 0 < power <= 1 or spec.get('comparable_scope') is not True:
                raise ValueError('Scaling outside supported scope')
            result = cost[0]*unit_spec(cost[1],product_unit)[1]/scale*ratio**power
            formula = f'Benchmark × ({ratio:.5g})^{power:.5g}'
        else:
            if method not in ('product','quotient','sum','stoichiometry'):
                raise ValueError('Unsupported equation')
            values=[]
            for i,(value,unit,*_) in enumerate(args):
                dims, multiplier = unit_spec(unit,product_unit)
                sign = -1 if (method == 'quotient' and i) or (method=='stoichiometry' and spec.get('inverse') is True) else 1
                if method=='sum':
                    if dims != target_dims:
                        raise ValueError('Incompatible sum')
                else:
                    for name,power in dims.items():
                        dimensions[name] += power*sign
                values.append((value*multiplier)**sign)
            if method != 'sum' and {k:v for k,v in dimensions.items() if v} != target_dims:
                raise ValueError(f'{method} of {[arg[1] for arg in args]} does not produce {targets[key]}')
            result = (sum(values) if method=='sum' else math.prod(values))/scale
            formula = {'product':'Product of inputs','quotient':'First input divided by the remaining inputs',
                       'sum':'Sum of inputs','stoichiometry':'Balanced reaction feed-to-product mass ratio × process inputs'}[method]
            if method=='stoichiometry':
                if canonical(product_unit) not in {'tonne','kg','t'}:
                    raise ValueError('Stoichiometry requires a mass product basis')
                reaction = spec.get('reaction')
                if not isinstance(reaction,str) or len(reaction)>180:
                    raise ValueError('Missing reaction')
                ratio = stoichiometric_ratio(reaction,spec.get('feed'),spec.get('product'))
                result *= ratio
                formula += f' ({reaction}; mass ratio {ratio:.5g})'
        if not math.isfinite(result) or result <= 0 or validate({'value':result},key) is None:
            raise ValueError('Result outside the allowable range')
        hypothetical = method=='stoichiometry' or any(arg[3] for arg in args)
        links = list(dict.fromkeys(link for arg in args for link in arg[2]))
        desc = '; '.join(f'{arg[0]:.6g} {arg[1]} ({arg[4]})' for arg in args)
        return {'value':result,'method':method,'links':links,
                'status':'Calculated screening assumption — approval required' if hypothetical or not links else 'Engineering estimate — calculated from cited inputs',
                'basis':f'{formula}: {desc}. Result {result:.6g} {targets[key]}. {str(spec.get("basis") or "")[:400]}',
                'depends_on':[item['ref'] for item in items if isinstance(item.get('ref'),str)]}

    pending={key:spec for key,spec in recipe_map(payload,targets).items() if key not in approved}
    failures={}
    for _ in range(len(pending)):
        before=len(resolved)
        for key,spec in pending.items():
            if key in resolved:
                continue
            try:
                if not isinstance(spec,dict):
                    raise ValueError('The AI returned no structured equation')
                resolved[key]=calculation(spec,key)
                failures.pop(key,None)
            except (ValueError,TypeError,OverflowError,ZeroDivisionError) as exc:
                failures[key]=str(exc)
        if before==len(resolved):
            break
    if rejected is not None:
        rejected.update(failures)
    return resolved
