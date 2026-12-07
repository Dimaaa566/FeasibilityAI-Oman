import pytest
from engineering_assessment import diagram, sizing, stage_options


def test_ammonia_sizing_and_selection_change_utility_handoff():
    options = stage_options('ammonia')
    selected = {stage: choices[0] for stage, choices in options.items()}
    rows, baseline = sizing('ammonia', selected, 300000, 'tonne', 8000, .9, 8, 'Duqm')
    values = {row['quantity']: row['value'] for row in rows}
    assert values['Saleable output'] == 270000
    assert values['Equipment design throughput'] == 37.5
    assert values['Product storage inventory'] == 300
    assert values['Actual water intake'] is None
    assert baseline['energy']['value'] == pytest.approx(12136.6667)
    selected['Electrolysis'] = options['Electrolysis'][1]
    _, revised = sizing('ammonia', selected, 300000, 'tonne', 8000, .9, 8, 'Duqm')
    assert revised['energy']['value'] > baseline['energy']['value']
    assert 'PEM electrolysis' in diagram('ammonia', selected, True)
    assert 'Cryogenic air separation' in diagram('ammonia', selected, True)


def test_brick_uses_yield_and_gas_quality_only_when_supplied():
    options = stage_options('brick')
    selected = {stage: choices[0] for stage, choices in options.items()}
    rows, transfer = sizing('brick', selected, 30000, 'tonne', 7500, .8, None, 'Sur',
                            {'dry_yield': .8, 'forming_water': .1, 'gas_lhv': .036})
    assert next(row['value'] for row in rows if row['quantity']=='Clay/shale annual dry feed') == 30000
    assert transfer['water']['value'] == pytest.approx(.125)
    assert transfer['gas']['value'] == pytest.approx(83.3333)
    selected['Firing'] = options['Firing'][1]
    assert 'gas' not in sizing('brick', selected, 30000, 'tonne', 7500, .8, None, 'Sur')[1]
