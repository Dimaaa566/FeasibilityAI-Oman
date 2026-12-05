import json
import math
from pathlib import Path

from assessment_tools import NPV, stress
from economics import calculate
from screening import calculate_draft, draft_inputs, portable_estimate, screening_range
from evidence_costs import normalize_observation


def validate(item, key):
    value = item['value']
    return float(value) if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def test_linked_equipment_and_cost_lines_recalculate_with_approved_driver():
    payload = {
        'equipment': dict(unit='OMR', method='scaled_package', reference_cost=1000, reference_capacity=500,
                          exponent=.6, basis='Hypothetical comparable dry process equipment package.'),
        'installation': dict(unit='OMR', method='factor', rate=.25, basis='Installation work, excluding civil.'),
        'raw': dict(unit='OMR/tonne', method='quantity_rate', quantity=1.1, rate=90,
                    basis='1.1 tonne feed per tonne of product at 90 OMR per tonne feed.'),
        'waste': dict(unit='OMR/tonne', value=0, basis='The status and disposal cost are unknown.'),
    }
    recipes = draft_inputs(payload, payload.keys(), {key:item['unit'] for key,item in payload.items()})
    result = calculate_draft(recipes, {}, 1000, validate)
    assert math.isclose(result['equipment']['value'],1000*2**.6)
    assert math.isclose(result['installation']['value'],result['equipment']['value']*.25)
    assert math.isclose(result['raw']['value'],99)
    assert 'waste' not in result
    assert calculate_draft(recipes,{'equipment':{'value':2000}},1000,validate)['installation']['value']==500


def test_sourced_factor_requires_exact_cost_units_and_a_compatible_cost_scope():
    def normalize(item, target):
        return normalize_observation(item,target,[{'url':'https://example.org/document'}])

    spec={'same_scope':True, 'basis':'Separate bare equipment and installation.',
          'quantity':{'value':1000000,'unit':'OMR','quote':'The bare equipment cost was 1 million OMR.'},
          'rate':{'value':.20,'unit':'fraction','quote':'Installation labor is 20% of purchased equipment cost.'}}
    assert portable_estimate('installation',spec,'OMR',normalize)['value']==200000
    assert not portable_estimate('construction',spec,'OMR',normalize)
    assert not portable_estimate('installation',{**spec,'same_scope':False},'OMR',normalize)
    assert not portable_estimate('installation',{**spec,'quantity':{**spec['quantity'],'quote':'Total plant equipment cost was 1 million OMR.'}},'OMR',normalize)


def test_screening_scenarios_use_approved_bounds_and_keep_baseline():
    approved=next(iter(json.loads(Path('cases.json').read_text()).values()))
    price=approved['price']
    bounds={'price':(price*.7,price*1.1),'equipment':(approved['equipment']*.9,approved['equipment']*1.7)}
    scenarios, tornado=stress(approved,.20,bounds)
    assert len(tornado)==8
    assert scenarios[1][NPV]==calculate(approved)[0][NPV]
    assert scenarios[0][NPV]==calculate({**approved,'price':price*.7,'equipment':approved['equipment']*1.7})[0][NPV]
    assert scenarios[0][NPV]<scenarios[1][NPV]<scenarios[2][NPV]
    assert screening_range('utilization',.95)['high']==1
