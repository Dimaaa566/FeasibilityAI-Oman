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
        'raw': dict(unit='OMR/tonne', method='quantity_rate', quantity=1.1, rate=90, quantity_unit='tonne/tonne', rate_unit='OMR/tonne',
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


def test_minor_consumables_allowance_recalculates_without_defaulting_unknown_to_zero():
    assert 'other' not in calculate_draft({}, {'raw':{'value':100}}, 1000, validate)
    base={'raw':{'value':100}, 'logistics':{'value':20}}
    addon=calculate_draft({},base,1000,validate)['other']
    assert addon['value']==2.4 and addon['depends_on']==['raw','logistics']
    assert addon['status']=='Hypothetical screening assumption'
    assert calculate_draft({}, {**base,'raw':{'value':200}},1000,validate)['other']['value']==4.4


def test_trade_candidates_fetch_only_fixed_world_bank_url(monkeypatch):
    import research
    from evidence_costs import export_price_comparisons

    calls=[]
    class Response:
        status_code=200
        headers={'Content-Type':'text/html'}
        def __enter__(self): return self
        def __exit__(self,*args): return None
        def iter_content(self,_):
            yield b'<p>Oman exports of Cartons, boxes and cases, of corrugated paper was $7,934.52K and quantity 8,550,640Kg.</p>'

    def fetch(url, **kwargs):
        calls.append(url)
        assert kwargs['allow_redirects'] is False
        return Response()
    monkeypatch.setattr(research.requests,'get',fetch)
    monkeypatch.setattr(research,'cached',lambda _,key,fn:fn())
    rows=research.trade_report_excerpts(['481910','481910','https://example.test'])
    assert len(rows)==len(calls)==2
    assert all(url.startswith('https://wits.worldbank.org/') and url.endswith('/481910') for url in calls)
    offers=export_price_comparisons('Corrugated cardboard boxes','tonne',rows)
    assert len(offers)==1 and len(offers[0]['range_links'])==2
    assert round(offers[0]['value'],2)==356.79


def test_annual_quantities_do_not_pass_as_per_tonne_costs():
    draft={'raw':{'unit':'OMR/tonne','method':'quantity_rate','quantity':30000,
                  'quantity_unit':'tonne/year','rate':120,'rate_unit':'OMR/tonne',
                  'basis':'Annual feed for the project.'}}
    assert not draft_inputs(draft,['raw'],{'raw':'OMR/tonne'})
    draft['raw']['quantity_unit']='tonne/tonne'
    result=calculate_draft(draft,{'price':{'value':120}},30000,validate)
    assert 'raw' not in result


def test_inactive_utility_rate_has_explicit_provenance():
    base={'gas':{'value':0,'status':'Hypothetical screening assumption — explicitly not applicable'}}
    item=calculate_draft({},base,36000,validate)['gas_price']
    assert item['value']==0 and item['method']=='inactive' and item['depends_on']==['gas']
    assert 'gas_price' not in calculate_draft({}, {'gas':{'value':.1}},36000,validate)


def test_hypothetical_cost_factor_retains_its_driver_when_model_returns_direct_value():
    from screening import draft_inputs

    assumptions = {'installation': {'method': 'direct', 'value': 180, 'unit': 'OMR',
                                     'basis': 'Installation factor 0.15 × equipment value'}}
    result = draft_inputs(assumptions, ['installation'], {'installation':'OMR'})
    assert result['installation']['method'] == 'factor'
    assert result['installation']['rate'] == .15
