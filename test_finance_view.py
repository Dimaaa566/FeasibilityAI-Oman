import pytest
from economics import calculate
from finance_view import adjust
from test_feasibility import fixture
from streamlit.testing.v1 import AppTest

def test_independent_financing_and_price():
    a=dict(fixture(),years=3,working_capital=200,land_capital=100,depreciation_years=2,
           tax=.2,tax_holiday=1,debt_share=.5,interest=.1,loan_years=2,terminal_net_salvage=50)
    m,rows=calculate(a)
    debt=650
    pmt=650*1.21/2.1
    project=[-1300,700,660,810]
    equity=[-650]
    for i,row in enumerate(rows):
        interest=debt*.1 if i<2 else 0
        principal=pmt-interest if i<2 else 0
        debt-=principal
        dep=500 if i<2 else 0
        tax=(700-dep-interest)*.2 if i else 0
        equity.append(700-interest-principal-tax+(250 if i==2 else 0))
        assert [row[k] for k in ('revenue','variable','fixed','depreciation','tax','principal','interest','project_cash','equity_cash')]==pytest.approx([1000,200,100,dep,tax,principal,interest,project[i+1],equity[-1]])
    assert debt==pytest.approx(0)
    def pv(c,r=.1):return sum(x/(1+r)**i for i,x in enumerate(c))
    assert m['NPV, project (OMR)']==pytest.approx(pv(project))
    assert m['Equity NPV (OMR)']==pytest.approx(pv(equity))
    assert pv(project,m['IRR, project (%)']/100)==pytest.approx(0,abs=1e-7)
    assert m['ROI, year 1 project (%)']==pytest.approx(20000/1300)
    assert m['Simple payback (years)']==pytest.approx(1+600/660)
    assert m['Discounted payback (years)']==pytest.approx(2+(1300-700/1.1-660/1.21)*1.331/560)
    assert m['LCOP (OMR/unit)']==pytest.approx(pv([1300,300,300,50])/pv([0,100,100,100]))
    price=m['MSP, NPV=0 (OMR/unit)']
    assert price==pytest.approx(8-pv([-1300,500,500,650])/pv([0,100,100,80]))
    zero=calculate(dict(a,price=price))[0]
    assert zero['NPV, project (OMR)']==pytest.approx(0,abs=1e-8)
    assert zero['IRR, project (%)']==pytest.approx(10)
    assert a['price']==10

def test_terminal_only_recovery():
    m,_=calculate(dict(fixture(),working_capital=500))
    assert m['Simple payback (years)']==2
    assert m['Discounted payback (years)']==2

def test_combined():
    a=dict(fixture(),tariff=.1,energy=2)
    b=adjust(a,[10,20,10,20,-20,-10,80,5])
    assert [b[k] for k in ('price','equipment','labor','raw','tariff','capacity','utilization','discount')]==pytest.approx([11,1200,110,2.64,.088,90,.8,.05])
    assert a['raw']==2

def test_simulator_controls():
    app=AppTest.from_file('app.py',default_timeout=35).run()
    app.session_state['step']=7
    app.session_state['a']=fixture()
    app.run()
    assert not app.exception
    def find(items,label):return next(x for x in items if x.label.startswith(label))
    initial=app.metric[0].value
    find(app.slider,'CAPEX change').set_value(20.).run()
    assert find(app.number_input,'CAPEX change').value==20
    find(app.number_input,'OPEX change').set_value(10.).run()
    assert find(app.slider,'OPEX change').value==10
    value=app.metric[0].value
    assert value==f'{-1200+670/1.1+670/1.21:,.0f}'
    find(app.radio,'Cash flow basis').set_value('Equity').run()
    find(app.button,'Save Scenario').click().run()
    find(app.button,'Reset to Baseline').click().run()
    assert app.metric[0].value==initial
    find(app.button,'Load 1').click().run()
    assert app.metric[0].value==value
    assert app.session_state['a']==fixture()
    assert not app.exception
