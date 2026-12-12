"""Project-specific evidence checks and portable research snapshots."""
import re
from evidence_costs import normalize_observation

CONTEXT = {
    'hours': r'\b(?:scheduled|calendar|gross|before downtime)\b',
    'years': r'\b(?:plant|project|economic|design|operating|facility|useful|service)\s+(?:life(?:time)?|horizon|period)\b',
    'capacity': r'\b(?:capacity|nameplate|annual output|production|produce[sd]?)\b',
    'utilization': r'\b(?:utili[sz]ation|on[- ]stream|capacity factor|availability)\b',
}
EXCLUDE = {
    'capacity': r'\b(?:storage|inventory|waste|feed|feedstock|consumption|demand|imports?|exports?|wastewater)\b',
    'years': r'\b(?:loan|warranty|payback|construction|repayment)\b',
    'hours': r'\b(?:net|on[- ]stream)\b',
}


def design_observation(key, raw, target, sources, product):
    if not sources or not isinstance(raw.get('unit'), str):
        return None
    if not isinstance(raw.get('basis'), str) or not raw['basis'].strip():
        return None
    terms = set(re.findall(r'\w{3,}', product.casefold())) - {
        'plant', 'industrial', 'production', 'manufacturing', 'project'}
    for source in sources:
        text = (source['title'] + ' ' + source['text']).casefold()
        if sum(term in text for term in terms) < min(2, len(terms)):
            continue
        for sentence in re.split(r'(?<=[.;!?])\s+', source['text']):
            if not re.search(CONTEXT[key], sentence, re.I):
                continue
            if key in EXCLUDE and re.search(EXCLUDE[key], sentence, re.I):
                continue
            result = normalize_observation({**raw, 'quote': sentence}, target, [source])
            if result:
                return {**result, 'source_ids': [source['id']]}
    return None


def restore_snapshot(snapshot, register):
    """Session evidence IDs can change when another project was opened first."""
    groups, result = snapshot
    restored = [register(group, []) for group in groups]
    ids = {str(old['id']): new['id'] for before, after in zip(groups, restored)
           for old, new in zip(before, after)}
    result = dict(result)
    for key in CONTEXT:
        item = result.get(key)
        if isinstance(item, dict):
            result[key] = {**item, 'passage_id': ids.get(str(item.get('passage_id')))}
    return restored, result


def operating_evidence(product, rows):
    """Recover explicit schedules and study lives even if omitted from a model completion."""
    patterns = {
        'years': (r'(\d{1,3})\s*(?:years?|yrs?)\b', 'years', 100),
        'hours': (r'(\d{1,2},\d{3}|\d{1,4})\s*(?:hours?|hrs?|h)\s*(?:/|per\s+)(?:year|yr|annum)\b', 'hours/year', 8760)
    }
    found = {}
    for row in rows:
        for key, (pattern, unit, maximum) in patterns.items():
            if key in found:
                continue
            for sentence in re.split(r'(?<=[.;!?])\s+',row['text']):
                matches = re.findall(r'(?<![\w.,-])'+pattern,sentence,re.I)
                if len(matches)!=1 or not re.search(CONTEXT[key],sentence,re.I):
                    continue
                value = int(matches[0].replace(',',''))
                if not 0 < value <= maximum:
                    continue
                raw = dict(unit=unit,value=value,basis='Explicit operating assumption in the cited study.')
                result = design_observation(key,raw,unit,[row],product)
                if result:
                    found[key]=result
                    break
    return found
