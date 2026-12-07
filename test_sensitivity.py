import pytest
from sensitivity import DRIVERS, assess_sensitivity, economic_thresholds, risk_register
from test_feasibility import fixture


def test_price_axis_and_combined_stresses_reconcile():
    base=fixture()
    ranges=dict.fromkeys(DRIVERS,(-20,20))
    combined={'Optimistic':{'Selling price':20,'Cash OPEX':-20}}
    scenarios,tornado,curves=assess_sensitivity(base,ranges,combined)
    assert len(curves)==40 and len(tornado)==8
    price=next(r for r in tornado if r['Driver']=='Selling price')
    annuity=1/1.1+1/1.1**2
    assert price['High input']==pytest.approx(200*annuity)
    assert price['Low input']==pytest.approx(-200*annuity)
    assert scenarios[1]['NPV, project (OMR)']==pytest.approx(-1000+960*annuity)
    assert base['price']==10


def test_thresholds_match_closed_form_and_rank_risks():
    base=fixture()
    thresholds=economic_thresholds(base)
    annuity=1/1.1+1/1.1**2
    assert thresholds['Maximum total investment']==pytest.approx(700*annuity)
    assert thresholds['Minimum selling price']==pytest.approx((1000/annuity+300)/100)
    assert thresholds['Minimum utilization (%)']==pytest.approx((1000/annuity+100)/800*100)
    assert thresholds['Maximum annual OPEX']==pytest.approx(1000-1000/annuity)
    risks=risk_register('brick','Sur',{'NPV, project (OMR)':-1},{},{})
    assert {risk['Category'] for risk in risks}=={'Technical','Economic','Market','Environmental','Location'}
    assert [risk['Score'] for risk in risks]==sorted((risk['Score'] for risk in risks),reverse=True)
