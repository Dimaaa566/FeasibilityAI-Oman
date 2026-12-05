"""Deterministic screening calculations shared by the app and its assistant."""
import math

from economics import calculate

NPV = 'NPV, project (OMR)'
SCALING_METHOD = 'https://www.netl.doe.gov/projects/files/QualityGuidelinesforEnergySystemStudiesCapitalCostScalingMethodologyRevision4Report_110719.pdf'
COST_GROUPS = {
    'Installed CAPEX': ('equipment', 'installation', 'construction', 'infrastructure', 'engineering', 'land_capital'),
    'Controllable OPEX': ('raw', 'logistics', 'other', 'waste', 'tariff', 'water_price', 'gas_price',
                         'labor', 'maintenance', 'land', 'overhead'),
    'Selling price': ('price',),
    'Nameplate capacity': ('capacity',),
    'Utilization': ('utilization',),
    'Raw material cost': ('raw',),
    'Utility prices': ('tariff', 'water_price', 'gas_price'),
    'Discount rate': ('discount',),
}


def scale_cost(cost, reference_capacity, project_capacity, exponent, omr_per_currency, index_ratio):
    terms = (cost, reference_capacity, project_capacity, exponent, omr_per_currency, index_ratio)
    if any(not math.isfinite(value) or value <= 0 for value in terms):
        raise ValueError('Enter positive finite cost, capacities, exponent, exchange and index factors.')
    scaled = cost * omr_per_currency * index_ratio * (project_capacity / reference_capacity) ** exponent
    if not math.isfinite(scaled):
        raise ValueError('The normalized cost exceeds the model range.')
    return scaled


def what_if(approved, changes):
    if not approved:
        raise ValueError('Approve a complete economic baseline first.')
    if not changes or not changes.keys() <= approved.keys():
        raise ValueError('Select at least one existing economic input.')
    baseline, _ = calculate(approved)
    revised, _ = calculate({**approved, **changes})
    return [
        {'Indicator': key, 'Approved': value, 'What-if': revised[key],
         'Difference': revised[key] - value if value is not None and revised[key] is not None else None}
        for key, value in baseline.items()
    ]


def stress(approved, spread, bounds=None):
    def vary(data, params, factor):
        for key in params:
            if key in data:
                data[key] *= factor
                if key in {'utilization', 'discount'}:
                    data[key] = min(1.0, data[key])

    baseline = calculate(approved)[0][NPV]
    drivers = []
    for label, params in COST_GROUPS.items():
        values = []
        for factor in (1 - spread, 1 + spread):
            scenario = dict(approved)
            vary(scenario, params, factor)
            values.append(calculate(scenario)[0][NPV] - baseline)
        drivers.append({'Driver': label, 'Low input': values[0], 'High input': values[1]})
    drivers.sort(key=lambda row: abs(row['High input'] - row['Low input']), reverse=True)
    scenarios = []
    for label, direction in [('Pessimistic', -1), ('Realistic baseline', 0), ('Optimistic', 1)]:
        scenario = dict(approved)
        if bounds and direction:
            upside={'price','utilization'}
            for key,(low,high) in bounds.items():
                if key in scenario:
                    scenario[key]=high if (key in upside)==(direction>0) else low
        elif not bounds:
            vary(scenario, ('price', 'utilization'), 1 + direction * spread)
            vary(scenario, COST_GROUPS['Installed CAPEX'] + COST_GROUPS['Controllable OPEX'], 1 - direction * spread)
        scenarios.append({'Scenario': label, **calculate(scenario)[0]})
    return scenarios, drivers


def local_capacity_source(record):
    """Distinguish an Oman capacity source from a foreign comparison."""
    import re
    from urllib.parse import urlsplit

    host = (urlsplit(record.get('url', '')).hostname or '').casefold()
    text = record.get('title', '') + ' ' + record.get('text', '')
    official = host.endswith('.gov.om') or host in {
        'investoman.om', 'www.investoman.om', 'suharinvest.om', 'www.suharinvest.om',
        'madayn.om', 'www.madayn.om',
    }
    locations = r'\b(?:oman|omani|duqm|sohar|suhar|salalah|rusayl|muscat|sur industrial|nizwa|samail)\b'
    return official or bool(re.search(locations, text, flags=re.I))


# A linked price or financing term is inapplicable only if its driver is known to be zero.
DEPENDENT_TERMS = {
    'tariff': 'energy',
    'water_price': 'water',
    'gas_price': 'gas',
    'interest': 'debt_share',
    'loan_years': 'debt_share',
    'vat_recovery': 'vat',
}


def validate_not_applicable(approved):
    violations = []
    for field, driver in DEPENDENT_TERMS.items():
        record = approved.get(field, {})
        driver_value = approved.get(driver, {}).get('value')
        if record.get('status') in ('User scenario assumption — not applicable',
                                    'Hypothetical screening assumption — explicitly not applicable') and driver_value != 0:
            violations.append(f'{field} can be marked N/A only when {driver} is explicitly zero.')
    return violations


def register_benchmarks(project, references):
    """Return clearly scoped public comparisons and preserve the original values."""
    import re

    description = ' '.join(re.findall(r'[a-z0-9]+',project.casefold()))
    padded = f' {description} '
    results = []
    for reference in references:
        item = reference.get('investment_benchmark')
        if not item:
            continue
        if any(all(f' {term} ' in padded for term in group) for group in item['aliases']):
            results.append({'Benchmark':reference['topic'],'Value':item['value'],
                            'Currency':item['currency'],'Scope':item['scope'],
                            'References':[reference['url']]})
    return results
