import json
import math
from pathlib import Path

import pytest

from assessment_tools import NPV, scale_cost, stress, what_if
from economics import calculate
from research import _queries

CASES = json.loads(Path(__file__).with_name('cases.json').read_text())


def test_investment_queries_keep_the_capital_cost_search_intent():
    queries = _queries('PET pellets', 'equipment capital cost for a similar plant capacity')
    assert all('capital cost' in query for query in queries)
    assert any('site:investoman.om' in query for query in queries)


def test_benchmark_normalization_uses_explicit_factors():
    assert scale_cost(100, 1000, 4000, 0.5, 0.4, 1.2) == pytest.approx(96)
    with pytest.raises(ValueError):
        scale_cost(100, 1000, 4000, 0.5, 0, 1.2)


@pytest.mark.parametrize('case', CASES.values())
def test_what_if_tornado_and_new_cost_lines(case):
    revised = {**case, 'engineering': 1000, 'land_capital': 2000, 'waste': 1}
    baseline, _ = calculate(case)
    actual, rows = calculate(revised)
    increment = 3000*(1+case['contingency'])*(1+case['vat']*(1-case['vat_recovery']))
    assert actual['TCI (OMR)'] - baseline['TCI (OMR)'] == pytest.approx(increment)
    assert actual['Annual variable OPEX (OMR)'] - baseline['Annual variable OPEX (OMR)'] == pytest.approx(actual['Annual output'])
    assert actual[NPV] == pytest.approx(-actual['TCI (OMR)'] + sum(
        row['project_cash'] / (1 + revised['discount'])**row['year'] for row in rows))
    result = {row['Indicator']: row for row in what_if(revised, {'price': revised['price'] + 10})}
    assert result['Annual revenue (OMR)']['Difference'] == pytest.approx(actual['Annual output'] * 10)
    scenarios, drivers = stress(revised, 0.2)
    assert math.isclose(scenarios[1][NPV], actual[NPV])
    assert {row['Driver'] for row in drivers} == {
        'Installed CAPEX','Controllable OPEX','Selling price','Nameplate capacity','Utilization',
        'Raw material cost','Utility prices','Discount rate'}
    assert all(math.isfinite(row['High input']) for row in drivers)


def test_foreign_capacity_is_only_a_comparison():
    from assessment_tools import local_capacity_source

    assert not local_capacity_source({'url': 'https://wwd.com/polyester', 'text': 'Annual capacity of 600,000 tonnes in China.'})
    assert local_capacity_source({'url': 'https://opaz.gov.om/en/news', 'text': '100,000 tonnes per year.'})
    assert local_capacity_source({'url': 'https://example.org/industry', 'text': 'The facility is based in Sohar.'})


def test_unit_price_can_only_be_marked_inapplicable_when_demand_is_explicitly_zero():
    from assessment_tools import validate_not_applicable

    adjustment = {'gas_price': {'value': 0, 'status': 'User scenario assumption — not applicable'}}
    assert validate_not_applicable(adjustment)
    assert validate_not_applicable({**adjustment, 'gas': {'value': 12}})
    assert not validate_not_applicable({**adjustment, 'gas': {'value': 0}})


def test_official_comparables_match_process_scope_without_becoming_cost_inputs():
    from assessment_tools import register_benchmarks

    source = Path(__file__).with_name('oman_sources.json')
    refs = json.loads(source.read_text())
    pet = register_benchmarks('Polyester fiber manufacturing from recycled PET bottles', refs)
    assert len(pet)==1 and pet[0]['Value']==919000
    assert 'Entire published' in pet[0]['Scope']
    ammonia = register_benchmarks('Oman green ammonia production', refs)
    assert len(ammonia)==1 and 'phases 2 and 3' in ammonia[0]['Scope']
    assert not register_benchmarks('PET bottle collection and baling',refs)
