import json
from pathlib import Path

from economics import calculate
from evidence_costs import mass_capacity


def test_capacity_keeps_reported_ammonia_and_hydrogen_quantities_separate():
    quote='Each phase is expected to produce 71,000 tonnes of green hydrogen and 400,000 tonnes of green ammonia annually.'
    assert mass_capacity(quote,'ammonia')==400000
    assert mass_capacity(quote,'hydrogen')==71000


def test_optional_depreciation_changes_cash_flows_only_while_asset_is_depreciating():
    data=next(iter(json.loads(Path('cases.json').read_text()).values()))
    current,flows=calculate(data)
    changed,other=calculate({**data,'depreciation_years':5})
    assert changed['TCI (OMR)']==current['TCI (OMR)']
    assert other[0]['depreciation']>flows[0]['depreciation']
    assert all(year['depreciation']==0 for year in other[5:])


def test_location_land_and_logistics_alone_cannot_trigger_recommendation():
    from location_screen import provisional_site
    established={'status':'constraint','source_ids':[1]}
    assert not provisional_site({'criteria':{'Land':established,'Logistics':established}})
    assert provisional_site({'criteria':{'Energy':established,'Water':established}})
