"""Traceable arithmetic over explicitly cited numerical evidence; no invented factors."""
import math
import re


def _validated_inputs(inputs, records):
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 5: return None
    values, links, quotes, source_ids = [], [], [], []
    for item in inputs:
        if not isinstance(item, dict): return None
        value, quote = item.get('value'), item.get('quote', '')
        record = next((r for r in records if str(r.get('id')) == str(item.get('source_id'))), None)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0: return None
        if not record or not isinstance(quote, str) or len(quote.strip()) < 12: return None
        if ' '.join(quote.casefold().split()) not in ' '.join(record.get('text', '').casefold().split()): return None
        numbers = [float(token.replace(',', '')) for token in re.findall(r'(?<!\w)\d[\d,]*(?:\.\d+)?', quote)]
        if not any(math.isclose(value, number, rel_tol=1e-9) for number in numbers): return None
        values.append(float(value)); links.append(record.get('url')); quotes.append(quote)
        source_ids.append(item.get('source_id'))
    return values, links, quotes, source_ids


def derive(item, records, unit):
    """Allowed operations use cited numbers only; percent requires a base and rate."""
    if not isinstance(item, dict): return None
    operation = str(item.get('operation', 'direct')).casefold()
    validated = _validated_inputs(item.get('inputs'), records)
    if not validated: return None
    values, links, quotes, source_ids = validated
    try:
        if operation == 'direct' and len(values) == 1: result = values[0]
        elif operation == 'percent' and len(values) == 2: result = values[0] * values[1] / 100
        elif operation == 'product' and 2 <= len(values) <= 5: result = math.prod(values)
        elif operation == 'ratio' and len(values) == 2 and values[1] != 0: result = values[0] / values[1]
        elif operation == 'sum' and len(values) >= 2: result = sum(values)
        else: return None
    except (ValueError, ZeroDivisionError, OverflowError): return None
    if not math.isfinite(result): return None
    basis = str(item.get('basis', '')).strip()
    return {'value': result, 'status': 'Source-derived arithmetic estimate — verify units and scope',
            'basis': f'{operation}({values}); {basis}; target unit {unit}',
            'links': list(dict.fromkeys(x for x in links if x)),
            'quote': ' | '.join(quotes), 'source_ids': source_ids}
