import pytest

from economics import calculate
from investment_preview import cost_breakdown, installed_benchmarks
from test_feasibility import fixture


def test_partial_preview_never_calls_known_amounts_totals():
    cap, op = cost_breakdown({'equipment':{'value':1000}, 'energy':{'value':10}})
    assert cap['subtotal'] == 1000
    assert cap['total'] is None and cap['lines']['Contingency'] is None
    assert op['subtotal'] is None and op['lines']['Electricity'] is None


def test_preview_totals_independently_match_full_financial_engine():
    a = {**fixture(), 'equipment':1000, 'engineering':50, 'land_capital':20,
         'construction':100, 'import_share':.4, 'customs':.05,
         'contingency':.1, 'vat':.05, 'vat_recovery':.5, 'working_capital':300,
         'energy':50, 'tariff':.025, 'water':1.2, 'water_price':.7, 'waste':0}
    cap, op = cost_breakdown({key:{'value':v} for key,v in a.items()})
    assert cap['total'] == pytest.approx(1641.725)
    assert op['total'] == pytest.approx(509)
    metrics, _ = calculate(a)
    assert cap['total']==pytest.approx(metrics['TCI (OMR)'])
    assert op['total']==pytest.approx(metrics['Annual fixed OPEX (OMR)']+metrics['Annual variable OPEX (OMR)'])


def test_installed_packages_exclude_overlapping_equipment_and_scale():
    basis = {'stage_technologies':{'Electrolysis':'Alkaline electrolysis',
                                  'Nitrogen separation':'Cryogenic air separation'},
             'quantities':[{'value':100,'unit':'MW','quantity':'Electrolysis electrical design load'}]}
    packages = installed_benchmarks('Green ammonia',basis,300000,'tonne')
    assert len(packages)==2
    assert packages[0]['Installed CAPEX low (OMR)']==pytest.approx(192000000/2.6008)
    assert packages[1]['Fixed OPEX high (OMR/year)']==pytest.approx(.03*300000*980/2.6008)
    assert installed_benchmarks('Clay bricks',basis,24000,'tonne')==[]
