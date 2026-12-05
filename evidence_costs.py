"""Conservative financial evidence normalization and screening calculations."""
import math
import re

from assessment_tools import SCALING_METHOD, scale_cost

NUMBER = r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
ALIASES = {
    'tonne': r'(?:metric\s+ton(?:ne)?s?|tonnes?|t)',
    'kg': r'(?:kilograms?|kg)',
    'kWh': r'kwh',
    'MWh': r'mwh',
    'm3': r'(?:m[³3]|cubic\s+met(?:er|re)s?)',
    'year': r'(?:years?|yr|annum)',
}
MONEY = {'OMR': r'(?:OMR|RO|Omani\s+rials?)', 'baisa': r'(?:baisa|baiza|bz)'}


def canonical(unit):
    return str(unit).strip().replace('³','3').replace(' ','').casefold()


def quote_number(quote, value, unit):
    """Require the number and its stated unit together, in one verbatim excerpt."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return False
    unit = canonical(unit)
    if unit == 'fraction':
        return any(math.isclose(float(n.replace(',', ''))/100,value) for n in
                   re.findall(rf'(?<![\w.-])({NUMBER})\s*(?:%|percent\b|per cent\b)',quote,re.I))
    if unit == 'scalingexponent':
        return any(math.isclose(float(n),value) for n in
                   re.findall(rf'(?i)\b(?:cost scaling exponent|scaling exponent|exponent)\s*(?:of|is|:|=)?\s*({NUMBER})',quote))
    if unit in ('years','hours/year'):
        suffix = r'(?:years?|yrs?)' if unit=='years' else r'(?:hours?|hrs?|h)\s*(?:/|per\s+)\s*(?:years?|yr|annum)'
        return any(math.isclose(float(n.replace(',','')),value) for n in
                   re.findall(rf'(?<![\w.-])({NUMBER})\s*{suffix}\b',quote,re.I))
    parts=unit.split('/')
    head=parts[0]
    amount=rf'(?<![\w.-])({NUMBER})\s*(million\b|billion\b|thousand\b)?\s*'
    synonym={canonical(k):v for k,v in {**ALIASES,**MONEY}.items()}
    head_pattern=synonym.get(head,re.escape(head))
    suffix=''.join(r'\s*(?:/|per\s+)\s*'+synonym.get(p,re.escape(p))+r'\b' for p in parts[1:])
    # Reject a quoted denominator when extracting a whole-amount cost.
    end=r'(?!\s*(?:/|per\b))' if len(parts)==1 else ''
    patterns=[amount+head_pattern+r'\b'+suffix+end]
    if head in {'omr','baisa'}:
        patterns.append(r'(?<!\w)'+head_pattern+r'\s+'+amount+suffix+end)
    multipliers={'million':1e6,'billion':1e9,'thousand':1e3}
    return any(math.isclose(float(raw.replace(',',''))*multipliers.get(mag.casefold(),1),value)
               for pattern in patterns for raw,mag in re.findall(pattern,quote,re.I))


def normalize(value, source_unit, target_unit):
    """Convert only compatible units, keeping the original quotation in the record."""
    src,dst=canonical(source_unit),canonical(target_unit)
    if src==dst:return value
    if dst=='fraction' and src in ('%','percent'):return value/100
    s,d=src.split('/'),dst.split('/')
    if len(s)!=len(d):raise ValueError('Incompatible units')
    money={'baisa':.001,'omr':1.}
    energy={'kwh':1.,'mwh':1000.}
    mass={'kg':.001,'tonne':1.,'t':1.,'metrictonne':1.}
    def ratio(first,second):
        if first==second:return 1.
        for group in (money,energy,mass):
            if first in group and second in group:return group[first]/group[second]
        raise ValueError('Incompatible units')
    return value*ratio(s[0],d[0])/math.prod(ratio(a,b) for a,b in zip(s[1:],d[1:]))


def normalize_observation(item, target, sources):
    if not isinstance(item,dict) or not sources:return None
    value=item.get('value')
    source_unit=item.get('unit','')
    quote=item.get('quote')
    if not isinstance(quote,str):return None
    quoted_unit='fraction' if canonical(source_unit) in ('%','percent') else source_unit
    quoted_value=value/100 if quoted_unit=='fraction' and canonical(source_unit) in ('%','percent') and isinstance(value,(int,float)) and not isinstance(value,bool) else value
    if not quote_number(quote,quoted_value,quoted_unit):return None
    try:result=normalize(value,source_unit,target)
    except (ValueError,TypeError):return None
    numeric=canonical(source_unit)!=canonical(target)
    return {'value':result,'basis':str(item.get('basis','')).strip()+
            (f' | Converted {value:g} {source_unit} to {result:g} {target}.' if numeric else ''),
            'quote':quote,'links':[source['url'] for source in sources],
            'status':'Engineering estimate — unit conversion' if numeric else 'Excerpt matched — applicability requires review'}


def equipment_only(quote):
    text=str(quote)
    return bool(re.search(r'\bequipment\b',text,re.I)) and not re.search(
        r'\b(?:total (?:project|plant|capital)|whole[- ]project|overall investment)\b',text,re.I)


def engineering_equipment(cost, capacity, exponent, target_capacity, method_sources, index_ratio=1):
    """Scale like-for-like equipment only, preserving cited operands and price basis."""
    if not method_sources or not all(x.get('quote') and x.get('links') for x in (cost,capacity,exponent)):
        return None
    if not equipment_only(cost['quote']) or capacity['value']<=0:return None
    if not 0 < exponent['value'] <= 1 or not .5 <= target_capacity / capacity['value'] <= 2:
        return None
    estimated=scale_cost(cost['value'],capacity['value'],target_capacity,exponent['value'],1,index_ratio)
    return {'value':estimated,'status':'Engineering estimate — comparable equipment capacity scaling',
            'basis':f"{cost['value']:g} OMR × ({target_capacity:g}/{capacity['value']:g})^{exponent['value']:g} × {index_ratio:g}. Retains source price-year basis unless separately indexed.",
            'quote':' | '.join(x['quote'] for x in (cost,capacity,exponent)),
            'links':list(dict.fromkeys(sum((x['links'] for x in (cost,capacity,exponent)),[])+method_sources+[SCALING_METHOD]))}
