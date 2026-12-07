import json
from pathlib import Path

import pytest

from economics import calculate
from engineering_assessment import sizing, stage_options
from investment_preview import cost_breakdown, installed_benchmarks
from investment_scenario import preliminary_scenario


@pytest.mark.parametrize('product, profile, capacity', [
    ('Green ammonia','ammonia',300000),('Clay bricks','brick',24000),('Green hydrogen','hydrogen',50000)
])
def test_complete_scoped_case(product, profile, capacity):
    refs = json.loads(Path(__file__).with_name('oman_sources.json').read_text())
    selections = {k:opts[0] for k,opts in stage_options(profile).items()}
    rows, transfer = sizing(profile,selections,capacity,'tonne',8000,.9,None,'Test site')
    route = {'site':'Test site','quantities':rows,'stage_technologies':{k:v['name'] for k,v in selections.items()}}
    basis = {k:{'value':v} for k,v in dict(capacity=capacity, utilization=.9, hours=8000, years=25, tax=.15, vat=.05).items()}
    basis.update(transfer)
    draft = preliminary_scenario(product,route,'Test site','tonne',basis,refs,{})
    proposed = {**draft,**basis}
    cap, op = cost_breakdown(proposed)
    metrics, _ = calculate({k:v['value'] for k,v in proposed.items()})
    assert not cap['pending'] and not op['pending']
    assert cap['total'] == pytest.approx(metrics['TCI (OMR)'])
    assert op['total'] == pytest.approx(metrics['Annual fixed OPEX (OMR)']+metrics['Annual variable OPEX (OMR)'])
    assert proposed['working_capital']['value']==pytest.approx(op['total']/12)
    if profile!='brick':
        packages=installed_benchmarks(product,route,capacity,'tonne')
        midpoint=sum((p['Installed CAPEX low (OMR)']+p['Installed CAPEX high (OMR)'])/2 for p in packages)
        assert sum(draft[k]['value'] for k in ('equipment','installation','construction','infrastructure','engineering')) == pytest.approx(midpoint)
    assert all(row['basis'] for row in draft.values())
    assert preliminary_scenario(product,route,'Changed site','tonne',basis,refs,{}) == {}
