"""Normalize and validate evidence-backed process technology comparisons."""

REQUIRED_FIELDS = ('technology', 'maturity', 'efficiency', 'cost_basis', 'resource_needs', 'limitations', 'quote', 'source_ids')

def normalize_comparisons(payload, source_ids):
    """Return stage/option rows only when each option has a quote and valid source references."""
    if not isinstance(payload, dict): return []
    stages = payload.get('stages', [])
    if not isinstance(stages, list): return []
    allowed = {str(x) for x in source_ids}
    rows = []
    for stage in stages:
        if not isinstance(stage, dict): continue
        name = str(stage.get('stage', '')).strip()
        options = stage.get('alternatives', [])
        if not name or not isinstance(options, list): continue
        for option in options:
            if not isinstance(option, dict): continue
            ids = option.get('source_ids', [])
            if not isinstance(ids, list) or not ids or not all(str(x) in allowed for x in ids): continue
            if not str(option.get('quote', '')).strip(): continue
            rows.append({'Stage': name, **{field.replace('_', ' ').title(): option.get(field) for field in REQUIRED_FIELDS if field != 'source_ids'}, 'Source IDs': ids})
    return rows
