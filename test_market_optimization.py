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

def test_editable_validation_recalculates_independent_example():
    from economics import published_validation
    rows=published_validation(1000,600,0,2,0,(200,13.0662386,200))
    assert rows[0]['Calculated']==pytest.approx(200)
    assert rows[2]['Calculated']==pytest.approx(200)
    assert rows[0]['Pass'] and rows[2]['Pass']
    assert published_validation()[0]['Calculated']==pytest.approx(934.29,abs=.02)

def test_market_manual_scenario_ui():
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')))
    state=app.session_state
    state['step']=6
    state['project']='Market interaction test'
    state['unit']='tonne'
    state['site']='Duqm'
    state['a']=fixture()
    state['done']={'market_options':[{'name':'Early route'}]}
    app.run(timeout=15)
    assert not list(app.exception)
    next(w for w in app.text_input if w.label=='Market or product application').set_value('Hypothetical export')
    next(w for w in app.button if w.label=='Add hypothetical market').click().run(timeout=15)
    assert not list(app.exception)
    assert state['done']['economic_market_options'][0]['name']=='Hypothetical export'
    assert state['done']['market_options'][0]['name']=='Early route'
    for prefix,value in [('Net selling price',100),('Additional installed capital',0),('Additional annual fixed OPEX',0),('Additional variable cost',0),('Addressable annual sales volume',10)]:
        next(w for w in app.number_input if w.label.startswith(prefix)).set_value(value)
    next(w for w in app.checkbox if w.label.startswith('Confirm scope')).check().run(timeout=15)
    assert not list(app.exception)
    next(w for w in app.button if w.label=='Apply this market scenario').click().run(timeout=15)
    assert not list(app.exception)
    assert state['a']['price']==100
    assert state['a']['capacity']*state['a']['utilization']<=10.000001

def test_exact_optimizer_reaches_threshold_without_mutating_base():
    from feasibility_optimizer import optimize
    base={**fixture(),'price':1}
    before=dict(base)
    results=optimize(base)
    exact=next(r for r in results if r['mode']=='Exact selling price')
    assert exact['npv']>=-1e-6
    assert base==before
    assert exact['inputs']['discount']==base['discount']

def test_location_comparison_marks_missing_evidence():
    from location_economics import compare_locations
    base=fixture()
    sites=[{'name':'Alternative','economic_parameters':{'land':{'value':0,'unit':'OMR/year','links':['https://example.org/test']}}}]
    row=compare_locations(base,sites,'Current','tonne')[0]
    assert row['Missing inputs']
    assert 'Partial' in row['Status']
    assert row['Screening NPV (OMR)']==pytest.approx(calculate({**base,'land':0})[0]['NPV, project (OMR)'])


def test_simple_early_market_recommendation_and_apply():
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')))
    state=app.session_state
    state['step']=1
    state['project']='Market matrix test'
    state['unit']='tonne'
    quote='Documented buyer demand and commercial infrastructure available.'
    state['sources']=[{'id':'S1','title':'Test evidence','url':'https://example.org/test','kind':'test','text':quote}]
    score={'value':8,'basis':'Test rating','quote':quote,'source_ids':['S1']}
    option={'name':'Export test','channel':'Export','destination':'Test buyer','infrastructure':'Storage','scores':{k:score for k in ['Demand and offtake','Market access','Infrastructure readiness','Commercial maturity','Regulatory readiness']}}
    state['done']={'market_options':[option]}
    app.run()
    assert not list(app.exception)
    assert not any(b.label=='Use AI recommended market' for b in app.button)
    state['done']['early_recommendation']={'recommendation':{'candidate_id':'1','name':'Different AI wording','justification':'Test recommendation','quote':quote,'source_ids':['S1']}}
    app.run()
    assert not list(app.exception)
    next(b for b in app.button if b.label=='Recommend Market Route with AI').click().run()
    assert not list(app.exception)
    assert not list(app.dataframe)
    assert app.selectbox(key='early_route').value=='Export test'
    assert not list(app.text_area)
    assert app.selectbox(key='early_channel').value=='Export'
    assert any(b.label=='Recommend Market Route with AI' for b in app.button)
    assert not any(b.label=='Use AI recommended market' for b in app.button)
