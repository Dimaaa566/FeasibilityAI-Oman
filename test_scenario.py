from scenario import proposals
from economics import calculate
import json
from pathlib import Path

def test_scenario_labels_and_missing():
    p=proposals({'equipment':{'value':100,'basis':'Hypothetical test'},'raw':{'value':2}},['equipment','raw'],lambda item,k:item.get('value'))
    assert list(p)==['equipment'] and 'UNVERIFIED' in p['equipment']['status']

def test_both_cases_and_stress():
    for a in json.loads(Path('cases.json').read_text()).values():
        m,rows=calculate(a)
        assert len(rows)==a['years']
        assert calculate(dict(a,price=a['price']*1.2))[0]['NPV, project (OMR)']>m['NPV, project (OMR)']
        assert abs(calculate(dict(a,price=m['MSP, NPV=0 (OMR/unit)']))[0]['NPV, project (OMR)'])<.001


def test_scenario_rejects_price_when_returned_basis_uses_kg_instead_of_tonnes():
    expected = {'price':'OMR/tonne'}
    bad = {'price':{'value':2.5,'unit':'OMR/tonne','basis':'Assumed selling price per kg.'}}
    valid = {'price':{'value':2500,'unit':'OMR/tonne','basis':'Hypothetical selling price per tonne.'}}
    validator = lambda item, key: item['value']
    assert not proposals(bad, ['price'], validator, expected)
    assert proposals(valid, ['price'], validator, expected)['price']['value'] == 2500
