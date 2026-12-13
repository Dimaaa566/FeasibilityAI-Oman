"""Conservative financial evidence normalization and screening calculations."""
import math
import re

from assessment_tools import SCALING_METHOD, scale_cost

NUMBER = r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
ALIASES = {
    'tonne': r'(?:metric\s+ton(?:ne)?s?|tonnes?|t)',
    'kg': r'(?:kilograms?|kg)',
    'kWh': r'kwh(?:electric|e\b)?',
    'MWh': r'mwh(?:electric|e\b)?',
    'hour': r'(?:hours?|hrs?|h)',
    'MJ': r'mj',
    'GJ': r'gj',
    'L': r'(?:lit(?:er|re)s?|l)',
    'm3': r'(?:m[³3]|cubic\s+met(?:er|re)s?)',
    'year': r'(?:years?|yr|annum)',
    'FTE': r'(?:ftes?|full[- ]time equivalents?)',
    'km': r'(?:km|kilomet(?:re|er)s?)',
}
CBO_PEG = 'https://cbo.gov.om/Pages/FixedPeg.aspx'
USD_PER_OMR = 2.6008
MONEY = {'USD': r'(?:USD|US\s*dollars?)', 'OMR': r'(?:OMR|RO|Omani\s+rials?)', 'baisa': r'(?:baisa|baiza|bz)'}


def canonical(unit):
    compact=re.sub(r'\s+per\s+', '/', str(unit).strip().casefold()).replace('³','3').replace(' ','')
    aliases={'tonnes':'tonne','t':'tonne','kilograms':'kg','kilogram':'kg','years':'years','metrictonnes':'tonne','metrictonne':'tonne','yr':'year','annum':'year','hrs':'hour','hr':'hour','hours':'hour','usd$':'usd','us$':'usd','mwh_e':'mwh','kwh_e':'kwh','kwh-electric':'kwh','litre':'l','litres':'l','liter':'l','liters':'l'}
    return '/'.join(aliases.get(part,part) for part in compact.split('/'))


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
    if unit in ('years','hour/year'):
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
    if head == 'usd':
        patterns.append(r'(?<!\w)(?:US\$|\$)\s*'+amount+suffix+end)
    if head in {'omr','baisa','usd'}:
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
    money={'baisa':.001,'omr':1.,'usd':1/USD_PER_OMR}
    energy={'kwh':1.,'mwh':1000.,'mj':1/3.6,'gj':1000/3.6}
    volume={'l':.001,'m3':1.}
    mass={'kg':.001,'tonne':1.,'t':1.,'metrictonne':1.}
    def ratio(first,second):
        if first==second:return 1.
        for group in (money,energy,mass,volume):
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
            'quote':quote,'links':list(dict.fromkeys([source['url'] for source in sources]+
                ([CBO_PEG] if 'usd' in canonical(source_unit).split('/') and numeric else []))),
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


RATIO_FIELDS = {
    'price': ('OMR/year','product/year',r'\b(?:sales revenue|net sales|turnover)\b',r'\b(?:sales volume|volume sold|sold|shipments)\b'),
    'utilization': ('product/year','product/year',r'\b(?:actual production|actual output|produced|production volume)\b',r'\b(?:nameplate|installed capacity|annual capacity|production capacity)\b'),
    'water': ('m3/year','product/year',r'water (?:consumption|use|intake|withdrawal)',r'(?:production|output|produced)'),
    'tariff': ('OMR/year','kWh/year',r'\b(?:electricity bill|electricity cost|power cost)\b',r'\b(?:consumption|consumed|electricity use)\b'),
}


def scoped_ratio(key, spec, product_unit, normalize_item):
    """Calculate a published ratio only from explicitly compatible, cited annual data."""
    if not isinstance(spec,dict) or spec.get('same_scope') is not True:
        return None
    period=spec.get('period')
    if not isinstance(period,str) or not re.fullmatch(r'(?:19|20)\d{2}',period):
        return None
    first, second, lhs, rhs=RATIO_FIELDS[key]
    numerator=normalize_item(spec.get('numerator'),first.replace('product',product_unit))
    denominator=normalize_item(spec.get('denominator'),second.replace('product',product_unit))
    if not numerator or not denominator or denominator['value']<=0:
        return None
    quotes=[item['quote'] for item in (numerator,denominator)]
    links=sorted(set(numerator['links']) & set(denominator['links']))
    if not links or any(period not in q for q in quotes) or not re.search(lhs,quotes[0],re.I) or not re.search(rhs,quotes[1],re.I):
        return None
    value=numerator['value']/denominator['value']
    if key=='utilization' and not 0<value<=1:return None
    return {'value':value,'status':'Engineering estimate — ratio of published observations',
            'basis':f"{period}, {numerator['value']:g} {first.replace('product',product_unit)} ÷ {denominator['value']:g} {second.replace('product',product_unit)}. Comparable figure from the cited source. Confirm applicability.",
            'quote':' | '.join(quotes),'links':links}



def mass_capacity(quote, product=None):
    """Accept a mass figure only when the same clause makes it annual output."""
    if re.search(r'\b(?:feedstock|feed capacity|input capacity|storage|inventory|waste\s+\w+|raw material intake)\b', quote, re.I):
        return None
    # Explicit annual mass rates with a capacity/output label; never annualize daily rates.
    for clause in re.split(r'[;.]\s+|,\s+(?=(?:about|and|while)\b)', quote, flags=re.I):
        if product and re.search(r'\b(?:produce|production|capacity|output)\b',clause,re.I):
            matches=re.findall(rf'(?<![\d,.])({NUMBER})\s*(?:metric\s+)?(?:tonnes?|tons?)\s+of\s+(.+?)(?=\s+and\s+{NUMBER}|[;.]|$)',clause,re.I)
            local=[float(amount.replace(',','')) for amount,tail in matches
                   if re.search(r'\b'+re.escape(product)+r's?\b',tail,re.I)]
            if len(local)==1 and re.search(r'\b(?:annual(?:ly)?|per annum|per year|each year)\b',clause,re.I):
                return local[0]
            if matches:
                continue
        explicit=re.search(
            rf'\b(?:capacity|output|production)\b[^.;0-9]{{0,45}}({NUMBER})\s*(million|thousand)?\s*(?:metric\s+)?(?:tonnes?|t)\s*(?:per\s+(?:year|annum)|/\s*(?:year|yr|y)|annually)\b',
            clause,re.I)
        if explicit and not re.search(r'\b(?:wastewater|effluent|inventory|storage|waste handling)\b',clause,re.I):
            return float(explicit[1].replace(',',''))*{'million':1e6,'thousand':1e3}.get((explicit[2] or '').lower(),1)
        abbreviated=re.search(
            rf'\b(?:capacity|output|production)\b[^.;0-9]{{0,28}}({NUMBER})\s*([km])t\s*(?:pa|/y(?:r|ear)?|per\s+annum)\b',
            clause,re.I)
        if abbreviated and not re.search(r'\b(?:wastewater|effluent|inventory|storage)\b',clause,re.I):
            scale=1_000 if abbreviated[2].casefold()=='k' else 1_000_000
            return float(abbreviated[1].replace(',',''))*scale
        match=re.search(
            rf'\b((?:(?:annual|yearly)\s+)?(?:(?:nameplate|production|output)\s+)?capacity|production\s+at\s+a\s+rate)\b'
            rf'[^.;0-9]{{0,25}}({NUMBER})\s*(?:metric\s+)?(?:tonnes?|MT|t)\b'
            rf'(?:\s*((?:/|per\s+)(?:yr|year|annum|day|month|week|h|hour)s?\b))?',clause,re.I)
        if not match:
            continue
        label, amount, period=match.groups()
        if period and not re.search(r'(?:yr|year|annum)s?$',period,re.I):
            continue
        if not period and not re.search(r'\b(?:annual|yearly)\b',label,re.I):
            continue
        if re.search(r'\b(?:wastewater|effluent|inventory|waste handling|storage)\b',clause,re.I):
            continue
        return float(amount.replace(',',''))
    return None


def capacity_from_excerpt(project, target_unit, records):
    """Recover a documented mass nameplate benchmark when AI extraction is unavailable."""
    from assessment_tools import local_capacity_source

    if canonical(target_unit) not in ('tonne','tonnes','t','kg'):
        return None
    def terms(value):
        return {w.rstrip('s') if w.endswith('s') and not w.endswith('ss') else w
                for w in re.findall(r'[a-z]{3,}',value.casefold().replace('aluminum','aluminium'))}
    keywords=terms(project)-{'oman','plant','project','production','manufacture','manufacturing','industrial'}
    if not keywords:
        return None
    matches=[]
    for row in records:
        coverage=len(keywords & terms(row['title']+' '+row['text']))
        if coverage<min(2,len(keywords)):
            continue
        for sentence in re.split(r'(?<=[.!?])\s+',row['text']):
            value=mass_capacity(sentence, next((w for w in reversed(re.findall(r'[a-z]{3,}', project.casefold())) if w in keywords and w not in {'green','renewable'}),None))
            # Some studies place a rate before an acronym defined in the abstract.
            rate = re.search(rf'\b({NUMBER})\s*(?:t|tonnes?)\s*/\s*(?:y|yr|year)\s+([A-Z]{{2,10}})\s+production\b', sentence)
            if rate and value is None:
                definition = re.search(r'([\w -]{3,100})\s*\('+rate[2]+r'\)', row['text'])
                if definition and len(terms(definition[1]) & keywords)>=min(2,len(keywords)):
                    value = float(rate[1].replace(',',''))
            if not value:
                continue
            local=local_capacity_source(row)
            matches.append((not local,-coverage,row['id'],{
                'value':normalize(value,'tonne',target_unit),'quote':sentence.strip(),
                'basis':('Conceptual study scale only. Verify product route and commercial applicability.'
                         if re.search(r'\b(?:conceptual|hypothetical|preprint)\b',row['text'],re.I)
                         else 'Published annual nameplate output for the cited comparator. Confirm product mix, market and scale before adopting.'),
                'source_ids':[row['id']],'local':local}))
    return min(matches,key=lambda row:row[:3])[3] if matches else None


_WITS_REPORT = re.compile(
    r'/trade/comtrade/en/country/OMN/year/((?:19|20)\d{2})/tradeflow/Exports/partner/ALL/product/(\d{6})/?')
_TRADE_HEADLINE = re.compile(
    rf"Oman exports of (.+?) was \$({NUMBER})K and quantity ({NUMBER})\s*Kg\b", re.I)


def export_price_comparisons(project, target_unit, records, compatible_codes=()):
    """Read public trade unit values as opt-in, broad market comparisons."""
    from urllib.parse import urlsplit

    if canonical(target_unit) not in {'tonne', 't', 'kg'}:
        return []
    def terms(text):
        generic={'oman','manufacturing','manufacture','plant','project','production','process','industrial'}
        equivalent={'cardboard':'paper','paperboard':'paper'}
        words=re.findall(r'[a-z]{3,}',text.casefold().replace('aluminum','aluminium'))
        return {equivalent.get(word,word.rstrip('s')) for word in words}-generic

    product_terms=terms(project)
    matches={}
    for row in records:
        try:
            url=urlsplit(row['url'])
        except ValueError:
            continue
        if url.scheme!='https' or url.netloc!='wits.worldbank.org':
            continue
        path=_WITS_REPORT.fullmatch(url.path)
        quote=_TRADE_HEADLINE.search(row['text'])
        if not path or not quote:
            continue
        period,code=path.groups()
        product,usd_thousand,kg=quote.groups()
        overlap=product_terms & terms(product)
        if len(overlap)<2 and code not in compatible_codes:
            continue
        value=float(usd_thousand.replace(',',''))
        quantity=float(kg.replace(',',''))
        if value<=0 or quantity<=0:
            continue
        unit_value=value*1000/quantity/USD_PER_OMR
        if canonical(target_unit)!='kg':
            unit_value*=1000
        matches.setdefault(code,{})[period]={'value':unit_value,'period':period,'label':f'{period} · HS {code} · {product}',
            'status':'Engineering estimate — adopted export unit-value proxy',
            'basis':f'{period} Oman exports, HS {code}. USD {value*1000:,.0f} ÷ {quantity:,.0f} kg, converted at the CBO peg to OMR/{target_unit}. Aggregate customs value, sensitive to product mix and sales terms. This trade classification does not distinguish renewable production or establish a green premium. Confirm product match and adjust to ex-works terms.',
            'quote':quote[0],'links':[row['url'],CBO_PEG]}
    offers=[]
    for periods in matches.values():
        current=dict(periods[max(periods)])
        if len(periods)>1:
            values=[row['value'] for row in periods.values()]
            current.update(low=min(values),high=max(values),
                range_basis='Observed spread of comparable Oman export unit values for '+', '.join(sorted(periods))+'. Product mix and terms can vary.',
                range_links=list(dict.fromkeys(row['links'][0] for row in periods.values())))
        offers.append(current)
    return offers


def selling_proposal(product, specification, unit, records, codes, observation, msp):
    """Keep market comparisons separate from a cost-based trial price."""
    from urllib.parse import urlsplit
    offers = export_price_comparisons(product, unit, records, codes)
    offers = [row for row in offers if any('HS '+code+' ' in row['label'] for code in codes)]
    quote = str(observation.get('quote', '')).casefold()
    terms = set(re.findall(r'[a-z0-9]+', product.casefold())) - {'production','manufacturing','plant'}
    grade = set(re.findall(r'[a-z0-9]+', specification.casefold()))
    sources = [urlsplit(url) for url in observation.get('links', []) if url != CBO_PEG]
    credible = any(url.scheme == 'https' and (url.hostname or '').endswith(
        ('.gov.om','.gov','.worldbank.org','.un.org','.europa.eu','.iea.org','.oecd.org')) for url in sources)
    if (credible and terms and (terms | grade).issubset(set(re.findall(r'[a-z0-9]+',quote)))
            and re.search(r'price|sold|sales|offtake',quote)
            and not re.search(r'production cost|minimum selling|forecast|target price|projected',quote)
            and observation.get('value',0)>0):
        row = dict(observation)
        label = 'Published price comparison'
    elif offers:
        row = dict(max(offers,key=lambda item:item['period']))
        label = 'Preliminary export benchmark'
        row['basis'] += ' Confirm grade and delivery terms against '+(specification or product)+'.'
    else:
        if not math.isfinite(msp) or msp <= 0:
            return None
        row = dict(value=msp*1.10,links=[],basis='No comparable price verified. Trial price = 110% of zero-NPV selling price. The 10% allowance is hypothetical and cannot establish demand or profitability.')
        label = 'Preliminary cost-based assumption'
    value = row['value']
    if row.get('low',value) >= row.get('high',value):
        row.update(low=.8*value,high=1.2*value,range_basis='Illustrative ±20% sensitivity range.')
    row.update(status='User scenario assumption — '+label, label=label)
    return row
