"""Industry schedules and equipment comparisons. No product-specific design values."""
from pathlib import Path
from statistics import mean, median
from math import ceil
import json
import re

from design_units import unit_factor
from evidence_costs import NUMBER

TABLES = json.loads(Path(__file__).with_name('industry_tables.json').read_text())
# Industry concordance only. Census operating hours and IRS class lives are separate series.
SECTORS = (
    ('3112','20.1',r'grain|flour|cereal'),
    ('3113,4','20.2',r'sugar'),
    ('3115','20.4',r'dairy|milk'),
    ('31192','20.4',r'coffee|tea'),
    ('32212','26.1',r'paper mill|papermaking'),
    ('3222','26.2',r'carton|corrugated|paper conversion'),
    ('3261','30.2',r'plastics?|polymer|pvc|polyethylene'),
    ('3313','33.2',r'alumini?um|alumina'),
    ('3314','33.2',r'copper|brass|nonferrous metals?'),
    ('3311,2','33.4',r'iron|steel'),
    ('32731','32.2',r'cement'),
    ('3272','32.1',r'glass'),
    ('3271','32.3',r'ceramic|clay|bricks?|refractories'),
    ('3274','32.3',r'lime|gypsum'),
    ('3279','32.3',r'minerals?|stone|marble|rock|quartz|bentonite|barite|talc|calcite|limestone|silica|kaolin|feldspar|dolomite|nonmetallic'),
    ('32531','28.0',r'fertili[sz]ers?|urea|compost'),
    ('32511','28.0',r'petrochemicals?'),
    ('32512,3,8','28.0',r'inorganic|industrial gas(?:es)?|ammonia|hydrogen|oxygen|nitrogen|pigments?'),
)


def industry_estimates(project, result):
    identity = ' '.join([project,result.get('product',''),*result.get('feedstock',[])])
    for text in (identity,result.get('sector','')):
        for code, asset, pattern in SECTORS:
            if re.search(r'\b(?:'+pattern+r')\b',text,re.I):
                return sector_basis(code,asset)
    return {}


def sector_basis(code,asset):
    sector = TABLES['sectors'][code]
    quarters = sector['hours']
    life = TABLES['classes'][asset]
    # Round up to a schedulable whole shift. Do not divide by utilization.
    shifts = ceil(mean(quarters.values())/8)
    hours = shifts*8*52
    years = ceil(life['class_life'])
    periods = ', '.join(f'Q{q} {v:g}' for q,v in quarters.items())
    return {
        'hours':dict(value=hours,status='Engineering estimate — sector schedule',
            basis=f"US Census QPC 2025 Table 1, NAICS {code} ({sector['industry']}). Reported hours/week: {periods}. "
                  f"Mean {mean(quarters.values()):.2f}. Plan {shifts} whole 8-hour shifts/week × 52 weeks = {hours:,} scheduled hours. "
                  "This uses observed operating time as a shift-planning proxy. Verify local staffing and maintenance. Utilization applies only to annual output.",
            links=[TABLES['quarterly_sources'][int(q)-1] for q in quarters]),
        'years':dict(value=years,status='Engineering estimate — first equipment cycle',
            basis=f"Use one major equipment cycle as the study horizon before reinvestment. IRS Publication 946 (2025), "
                  f"Table B-2 class {asset}, {life['activity']}: {life['class_life']:g} years, rounded up to {years} full cash-flow years. "
                  "US asset class life is a planning proxy. Verify vendor service life and replacement scope. No change to tax depreciation.",
            links=[TABLES['class_source']])
    }


RATE = re.compile(rf'(?<![\w.,–-])({NUMBER})\s*(metric ton(?:ne)?s?|tonnes?|mt|t|kg|kt|m3|m³|litres?|liters?|pieces?|units?)\s*'
                  r'(?:/\s*|per\s+)(hours?|hrs?|h|days?|d|months?|mo|years?|yr|annum|y)\b', re.I)
BAD = re.compile(r'\b(?:storage|feed rate|feed capacity|input capacity|emissions?|inventory|wastewater|consumption|demand|imports?|exports?|press force)\b',re.I)


def throughput(product, unit, rows, schedule):
    """Annualize unambiguous nameplate rates. Daily output needs an explicit shift duration."""
    candidates = []
    for row in rows:
        for sentence in re.split(r'(?<=[.;!?])\s+',row['text']):
            if BAD.search(sentence) or not re.search(r'\b(?:capacity|throughput|output|rated|produces?)\b',sentence,re.I):
                continue
            text = row['title']+' '+sentence
            if not product_match(product,text):
                continue
            matches = list(RATE.finditer(sentence))
            if len(matches)!=1:
                continue
            match = matches[0]
            if re.search(r'\d\s*(?:-|–|to)\s*$',sentence[:match.start()]):
                continue
            amount,source,period = match.groups()
            amount = float(amount.replace(',',''))
            if amount<=0 or (period.lower().startswith('h') and source.lower() in ('t','mt','tonnes') and amount>=10000):
                continue
            if source.lower().startswith('metric') or source=="MT":
                source='tonne'
            try:
                factor=unit_factor(source,unit)
            except ValueError:
                continue
            links=[row['url']]
            period=period.lower()
            if period.startswith(('y','annum')):
                multiplier,reason=1,'annual rate'
            elif period.startswith('mo'):
                multiplier,reason=12,'12 months/year'
            elif schedule:
                hours=schedule['value']
                links.extend(schedule.get('links',[]))
                if period.startswith('d'):
                    daily=re.search(r'\b(\d{1,2})\s*(?:hours?|h)\s*(?:/|per\s+)day\b',sentence,re.I)
                    if not daily or not 1<=int(daily[1])<=24:
                        continue
                    multiplier=hours/int(daily[1])
                    if multiplier>366:
                        continue
                    reason=f"{hours:g} hours/year ÷ {daily[1]} hours/day"
                else:
                    multiplier,reason=hours,f'{hours:g} scheduled hours/year'
            else:
                continue
            value=amount*factor*multiplier
            candidates.append((value, row, sentence, match[0],factor,reason,links))
    if not candidates:
        return None
    center=median(c[0] for c in candidates)
    value,row,sentence,rate,factor,reason,links=min(candidates,key=lambda c:(abs(c[0]-center),c[0],c[1]['url']))
    return dict(value=value,quote=sentence,source_ids=[row['id']],links=links,
                status='Engineering estimate — comparable production rate',
                basis=f"Comparable installation: {row['title']}. Selected the rate closest to the median of {len(candidates)} compatible observations (lower on ties). "
                      f"{rate} × {factor:g} unit conversion × ({reason}) = {value:,.2f} {unit}/year. "
                      "Assumes one equivalent installation at rated throughput. Confirm feed properties, product grade, equipment count and process yield. Utilization is applied separately.")


def product_terms(product):
    words=re.findall(r'[a-z0-9]+',product.lower().replace('aluminum','aluminium'))
    return [w for w in words if w not in {'plant','production','manufacturing','manufacture','processing','from','of','ground','grounded','grinding','mill','milling','powder','powders','ultrafine','micronized','fine','industrial','project','line','pulverized'}]


def product_match(product,text):
    terms=product_terms(product)
    words=set(re.findall(r'[a-z0-9]+',text.lower().replace('aluminum','aluminium')))
    return bool(terms) and all(t in words or t+'s' in words for t in terms)


def conceptual_design_basis(recommendations, unit, entered=None):
    """Fill gaps with an explicitly hypothetical, single-line screening scenario.
    Never infer a commercial scale or claim a published benchmark without evidence.
    Nameplate is scheduled throughput times hours; utilization is separate.
    """
    from math import isfinite
    from design_units import canonical_unit
    entered = entered or {}
    result = dict(recommendations)
    def valid(key, value):
        return (type(value) in (int,float) and isfinite(value) and value>0
                and (key!='hours' or value<=8760)
                and (key!='utilization' or value<=1)
                and (key!='years' or (value<=100 and int(value)==value)))
    def add(key, value, basis):
        if not valid(key,result.get(key,{}).get('value')):
            result[key] = dict(value=value, status='Conceptual screening assumption — approval required',
                               basis='Conceptual scenario, not a published benchmark. '+basis, links=[])
    add('hours', 2000., 'Assume one eight-hour shift for 250 working days per year; revise for the actual schedule.')
    add('utilization', .85, 'Assume 85% of scheduled nameplate output; review ramp-up, downtime and market demand.')
    add('years', 15, 'Assume a 15-year economic study horizon; confirm equipment life and replacement costs.')
    if not valid('capacity', result.get('capacity',{}).get('value')):
        hours = entered.get('hours')
        if not valid('hours',hours):hours=result['hours']['value']
        # Generic reference line, not a project-specific equipment specification.
        groups = (('tonne',1.),('m3',1.),('piece',100.))
        for source,rate in groups:
            try: factor=unit_factor(source,unit)
            except ValueError:continue
            add('capacity',rate*factor*hours,
                f'Illustrative single-line scale of {rate:g} {source}/hour × {hours:g} scheduled hours/year × {factor:g} unit conversion. Not a verified equipment rating or optimal plant size. Replace with vendor, demand or design data; utilization is applied separately.')
            break
        # Unknown dimensions must not receive arbitrary cross-dimensional conversions.
    return result
