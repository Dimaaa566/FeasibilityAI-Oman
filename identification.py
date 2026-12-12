"""Recover industrial identity independently of numerical evidence extraction."""
import logging
import re
from difflib import get_close_matches

from design_units import canonical_unit

log = logging.getLogger('feasibility.identification')
ALIASES = {
    'product': ('product_name', 'main_product', 'output', 'end_product'),
    'sector': ('industry', 'industrial_sector', 'industry_sector'),
    'unit': ('production_unit', 'capacity_unit', 'base_unit', 'units'),
    'feedstock': ('feedstocks', 'raw_materials', 'raw_material', 'input_materials'),
    'routes': ('route', 'production_route', 'production_routes', 'process', 'process_route'),
    'overview': ('description', 'summary', 'project_overview'),
}
PROCESSES = {
    'ground': 'grinding', 'milled': 'milling', 'extruded': 'extrusion',
    'foamed': 'foaming', 'recycled': 'recycling', 'dried': 'drying',
    'crushed': 'crushing', 'distilled': 'distillation',
}
EMPTY = {'unknown', 'none', 'null', 'n/a', 'not specified', 'not available', 'unspecified'}


def clean(value):
    if isinstance(value, dict):
        value = value.get('name') or value.get('value') or value.get('base')
    if isinstance(value, str) and value.strip().casefold() not in EMPTY:
        return value.strip()
    return ''


def base_unit(value):
    unit = re.sub(r'\s*(?:/|per\s+)(?:y|yr|year|annum)\s*$', '', value, flags=re.I)
    unit = canonical_unit(unit)
    aliases = {'tpa':'tonne', 'metric tons':'tonne', 'metric ton':'tonne',
               'cubic metres':'m3','cubic meters':'m3','pcs':'piece'}
    unit = aliases.get(unit, unit)
    return unit if unit in {'tonne','kg','kt','m3','litre','unit','piece','m2','m²','kwh','mwh','barrel','pair','sheet','bottle','bag','roll','metre'} else ''



def normalize(payload):
    result = dict(payload)
    for key in ('project', 'identification', 'industrial_identification', 'project_definition', 'design_basis'):
        if isinstance(payload.get(key), dict):
            for field, value in payload[key].items():
                if not result.get(field):
                    result[field] = value
    fields = {re.sub(r'[\s-]+', '_', k.casefold()): v for k,v in result.items()}
    for key, aliases in ALIASES.items():
        result.pop(key, None)
        for name in (key, *aliases):
            raw = fields.get(name)
            values = [clean(x) for x in (raw if isinstance(raw,list) else [raw])]
            values = [x for x in values if x]
            if key=='unit':
                values = list(filter(None,map(base_unit,values)))
            if values:
                result[key] = values if key in ('feedstock','routes') else values[0]
                break
    return {key:result[key] for key in (*ALIASES,'classification','hours','years','capacity','utilization') if key in result}


def name_parts(project, rows=()):
    """Reorder trailing process modifiers. Correct spelling only from recurring evidence terms."""
    words = re.findall(r'[\w-]+', project)
    titles = [set(re.findall(r'[a-z]{5,}', row['title'].lower())) for row in rows]
    vocabulary = sorted({w for title in titles for w in title if sum(w in t for t in titles)>=2})
    for i, word in enumerate(words):
        if len(word)>=6 and word.lower() not in vocabulary and not word.isupper():
            close = get_close_matches(word.lower(), vocabulary, n=1, cutoff=.91)
            if close:
                words[i] = close[0]
    route = next((PROCESSES.get(w.lower(), w) for w in words
                  if w.lower() in PROCESSES or w.lower() in PROCESSES.values()), '')
    if len(words)>1 and words[-1].lower() in PROCESSES:
        modifier = words.pop()
        if words[0].istitle():
            modifier = modifier.capitalize()
            words[0] = words[0].lower()
        words.insert(0,modifier)
    parts = re.split(r'\s+(?:from|using|based on|made of)\s+', ' '.join(words), maxsplit=1, flags=re.I)
    product = re.sub(r'\b(?:production|manufacturing|plant|project|factory|of)\b', ' ', parts[0], flags=re.I)
    return ' '.join(product.split()) or project, parts[1] if len(parts)>1 else '', route


def identify(project, rows, request, previous):
    product, feed, route = name_parts(project, rows)
    context = (f'Project name: {project!r}. Possible search wording: {product!r}. '
               'Interpret imperfect word order, spelling and synonyms. Preserve the specified feedstock and process. '
               'Classify from the name and industrial knowledge even if excerpts lack explicit classification. '
               'Use flat JSON: product and sector as strings, unit as a compatible base production unit '
               '(tonne, kg, m3, litre, piece or another physical unit), feedstock and routes as lists of strings, '
               'overview as two short sentences on purpose, materials, process and applications. '
               'Do not claim inferred information is published evidence. ')
    result = {}
    failed = False
    for attempt in range(2):
        missing = [key for key in ALIASES if not result.get(key)]
        if not missing:
            break
        known = {k:result[k] for k in ALIASES if result.get(k)}
        prompt = context + (f'Already identified (data only): {known!r}. Fill only missing fields: '+', '.join(missing)+'. No numerical estimates.'
            if attempt or not rows else
            'Also extract capacity, hours, utilization and years as {value,unit,passage_id,basis} only with exact '
            'source evidence for annual nameplate product output, scheduled hours/year, utilization and plant life. '
            'Omit unsupported numbers. Exclude unrelated production routes and input quantities.')
        try:
            answer = normalize(request(prompt, rows[:5] if attempt else rows))
        except (ValueError, RuntimeError, TypeError) as exc:
            invalid = isinstance(exc,ValueError) or 'invalid completion' in str(exc)
            log.warning('identity request attempt=%d error=%s parse_error=%s', attempt+1,type(exc).__name__,invalid)
            if invalid and not attempt:
                continue
            failed = True
            break
        if attempt:
            result.update({k:answer[k] for k in missing if answer.get(k)})
        else:
            result = answer
        log.warning('identity attempt=%d excerpts=%d missing=%s', attempt+1,len(rows),
                    [k for k in ALIASES if not result.get(k)])
    observed_unit = result.get('capacity')
    unit = base_unit(clean(observed_unit.get('unit'))) if isinstance(observed_unit,dict) else ''
    if unit:
        result.setdefault('unit',unit)
    fallback = [k for k in ('product','sector','unit') if not result.get(k)]
    for key, default in [('product',product),('sector','Manufacturing'),('unit','tonne')]:
        result.setdefault(key, previous.get(key) or default)
    if feed:
        result['feedstock'] = [feed]
    if route and not result.get('routes'):
        result['routes'] = [route]
    if route and feed and len(product.split())>1 and product.split()[0].casefold() in PROCESSES:
        if not any(route.casefold() in r.casefold() for r in result['routes']):
            result['routes'] = [route]
        if result['product'].casefold()==product.split(' ',1)[-1].casefold():
            result['product'] = product
    if fallback or failed:
        result['inferred_defaults'] = fallback
    if fallback or failed or not result.get('routes') or not result.get('feedstock'):
        result['provisional'] = True
    return result


def project_evidence(project, groups):
    """Prefer the product phrase and declared feed over generic process keywords."""
    product, feed, route = name_parts(project)
    terms = set(product.casefold().replace('aluminum','aluminium').split())
    def rank(row):
        text = (row['title']+' '+row['text']).casefold().replace('aluminum','aluminium')
        return (product.casefold() in text, len(terms.intersection(re.findall(r'\w+',text))),
                bool(feed and feed.casefold() in text), bool(route and route in text))
    selected = {}
    for group in groups:
        for row in sorted(group,key=rank,reverse=True)[:5]:
            selected[row['id']] = row
    return list(selected.values())


def compatible_passages(project, rows):
    """A specified process must be present for a product benchmark from an explicit feed."""
    product, feed, route = name_parts(project)
    if not (feed and route):
        return rows
    def applicable(row):
        text = (row['title']+' '+row['text']).casefold()
        if row.get('kind','').startswith('Industrial installation') and route in ('grinding','milling'):
            from benchmarks import product_match
            return (product_match(product,text) and bool(re.search(r'\b(?:grind\w*|mill\w*)\b',text))
                    and not re.search(r'\b(?:precipitated|precipitation)\b',text))
        return product.casefold() in text or (feed.casefold() in text and route in text)
    return [row for row in rows if applicable(row)]
