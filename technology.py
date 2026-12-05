"""Validate structured, evidence-backed technology comparison rows."""
REQUIRED_FIELDS = ('technology', 'maturity', 'efficiency', 'cost_basis', 'operating_cost', 'resource_needs', 'scalability', 'environmental_performance', 'limitations', 'quote', 'source_ids')

def normalize_comparisons(payload, source_ids):
    """Flatten stage alternatives, retaining only options citing known source IDs and quotes."""
    if not isinstance(payload, dict): return []
    stages = payload.get('stages', [])
    if not isinstance(stages, list): return []
    allowed = {str(value) for value in source_ids}
    rows = []
    for stage in stages:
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
