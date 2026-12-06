"""Validate structured, evidence-backed technology comparison rows."""
import re

REQUIRED_FIELDS = ('technology', 'maturity', 'efficiency', 'cost_basis', 'operating_cost', 'resource_needs', 'scalability', 'environmental_performance', 'limitations', 'quote', 'source_ids')

def group_stages(stages):
    """Group alternatives by operation when the model appends an option qualifier."""
    groups = {}
    for stage in stages:
        if not isinstance(stage, dict) or not isinstance(stage.get('alternatives'), list):
            continue
        name = str(stage.get('stage') or '').strip()
        root = re.split(r'\s+[–—-]\s+|\s*:\s+', name, maxsplit=1)[0].strip()
        if not root:
            continue
        group = groups.setdefault(root.casefold(), {**stage, 'stage': root, 'alternatives': []})
        for option in stage['alternatives']:
            if isinstance(option, dict) and str(option.get('technology') or '').strip() and option not in group['alternatives']:
                group['alternatives'].append(option)
    return list(groups.values())


def normalize_comparisons(payload, source_ids):
    """Flatten stage alternatives, retaining only options citing known source IDs and quotes."""
    if not isinstance(payload, dict): return []
    stages = payload.get('stages', [])
    if not isinstance(stages, list): return []
    allowed = {str(value) for value in source_ids}
    rows = []
    for stage in group_stages(stages):
        if not isinstance(stage, dict): continue
        name = str(stage.get('stage', '')).strip()
        alternatives = stage.get('alternatives', [])
        if not name or not isinstance(alternatives, list): continue
        for option in alternatives:
            if not isinstance(option, dict): continue
            ids = option.get('source_ids', [])
            if not isinstance(ids, list) or not ids or not all(str(value) in allowed for value in ids): continue
            if not str(option.get('quote', '')).strip(): continue
            rows.append({'Stage': name, **{field.replace('_', ' ').title(): option.get(field)
                for field in REQUIRED_FIELDS if field != 'source_ids'}, 'Source IDs': ids})
    return rows


def fallback_process_options(project, records):
    """Use explicit source mentions for a provisional route reference when AI returns no routes."""
    import re

    def words(text):
        return set(re.findall(r'[a-z]{3,}',text.casefold().replace('aluminum','aluminium')))
    project_terms=words(project)-{'production','plant','manufacture','manufacturing','project','industrial','oman'}
    if not project_terms:return []
    process_pattern=r'\b(?:process (?:uses|consists|includes|involves)|manufacturing process|production process|equipment|machinery|production line|processing line)\b'
    rows=[]
    for item in records:
        title=item.get('title','')
        for quote in re.split(r'(?<=[.!?])\s+',item.get('text','')):
            hit=len(project_terms & words(title+' '+quote))
            if hit<min(2,len(project_terms)) or len(quote)<40 or not re.search(process_pattern,quote,re.I):
                continue
            if not re.search(r'\b(?:heated|pressed|processed|converted|formed|sized|extruded|coated|dried|bonded|passes|machines?|presses|kiln|oven|mixer|line)\b',quote,re.I):
                continue
            rows.append((-hit,item['id'],quote.strip(),title))
    result=[]
    for _,source_id,quote,title in sorted(rows):
        if source_id in {row['source_ids'][0] for row in result}:continue
        result.append({'name':('Provisional comparator: '+title)[:130],'quote':quote,'source_ids':[source_id],
                       'basis':'This excerpt describes a comparable process or equipment item. Review its applicability before use.',
                       'limitations':'Detailed process sequence, scale, material and utility balances remain unverified.',
                       'equipment':[],'process_blocks':[],'technology_choices':[]})
        if len(result)==2:break
    return result


def qualitative_route_evidence(choices, records):
    """Recover descriptive options from exact live passages when structured extraction fails."""
    def words(value):
        return ' '.join(re.findall(r'[a-z0-9]+',value.casefold()))

    stages = []
    ignored = {'the','and','with','using','for','from','and','or','as','by','of','phase','separation'}
    for choice in choices:
        if not isinstance(choice,str) or not choice.strip():
            continue
        parts = re.findall(r'\(([^()]*)\)',choice)
        names = [re.sub(r'\([^()]*\)','',choice).strip(),*parts]
        alternatives = {}
        for row in records:
            title, passage = row['title'],row['text']
            combined = title+' '+passage
            for name in names:
                norm = words(name)
                if not norm or f' {norm} ' not in f' {words(combined)} ':
                    continue
                labels = [name]
                # Recover named variants within the same duty from explicitly comparative titles.
                if re.search(r'compar|alternativ|pathway|\bor\b',title,re.I):
                    root = norm.split()[-1]
                    pattern = rf'\b([A-Za-z]+(?:[- ][A-Za-z]+)?)\s+({re.escape(root)})\b'
                    labels.extend(f'{a} {b}' for a,b in re.findall(pattern,title,re.I)
                                  if not (set(words(a).split()) & ignored))
                for label in labels:
                    normalized = words(label)
                    if not normalized or normalized in alternatives:
                        continue
                    # Match the actual text used for acceptance, not a title-only assertion.
                    sentences = re.split(r'(?<=[.!?])\s+',passage)
                    quote = next((part for part in sentences if f' {normalized} ' in f' {words(part)} '),None)
                    if not quote or len(quote)<12:
                        continue
                    alternatives[normalized] = {'technology':label,'efficiency':'See source comparison',
                        'limitations':'Qualitative screening evidence. Applicability, maturity and sizing require review.',
                        'quote':quote,'source_ids':[row['id']]}
        if alternatives:
            stages.append({'stage':names[0] or choice,'alternatives':list(alternatives.values())[:4]})
    return stages
