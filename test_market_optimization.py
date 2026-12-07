import pytest
from economics import calculate
from test_feasibility import fixture

def test_msp_independent_of_market_price():
    base=fixture()
    m=calculate({**base,'price':0})[0]
    p=m['MSP, NPV=0 (OMR/unit)']
    assert calculate({**base,'price':p})[0]['NPV, project (OMR)']==pytest.approx(0,abs=1e-7)
    assert calculate({**base,'price':p*2})[0]['MSP, NPV=0 (OMR/unit)']==pytest.approx(p)

def test_incremental_market_costs_increase_msp():
    base=fixture()
    before=calculate(base)[0]
    trial={**base,'infrastructure':base['infrastructure']+100,'overhead':base['overhead']+10,'other':base['other']+1}
    after=calculate(trial)[0]
    assert after['TCI (OMR)']>before['TCI (OMR)']
    assert after['MSP, NPV=0 (OMR/unit)']>before['MSP, NPV=0 (OMR/unit)']
    assert after['NPV, project (OMR)']<before['NPV, project (OMR)']
    assert calculate(base)[0]==before
