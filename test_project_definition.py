from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_definition_manual_approval_keeps_optional_budget_blank():
    app = AppTest.from_file(str(Path(__file__).with_name('app.py'))).run()
    next(w for w in app.selectbox if w.label == 'Assessment type').select('Manual (research off)')
    for key, value in [('Industrial sector','Manufacturing'), ('Project name','Paper box plant'), ('Product type','Corrugated cardboard'), ('Preferred location (optional)','Sohar')]:
        next(w for w in app.text_input if w.label == key).set_value(value)
    for key,value in {'capacity':24000.,'hours':7400.,'utilization':82.,'years':20}.items():
        next(w for w in app.number_input if w.key == 'definition_'+key).set_value(value)
    app.run()
    next(w for w in app.button if w.label == 'Approve project definition and continue').click().run()
    assert not app.exception
    assert app.session_state['step'] == 1
    definition=app.session_state['project_definition']
    assert definition['budget'] is None
    assert definition['approved_inputs']['utilization']['value'] == .82
    assert definition['preferred_location'] == 'Sohar'


def test_blank_capacity_fetches_cited_comparator_without_overwriting_edits(monkeypatch):
    import research
    import cloud_ai
    example={'id':1,'title':'Green ammonia production at industrial estate',
             'url':'https://www.fm.gov.om/example','kind':'Test source',
             'text':'The green ammonia facility has annual production capacity of 100,000 tonnes of ammonia per year.'}
    monkeypatch.setattr(research,'collect',lambda *a,**k:([example],[]))
    monkeypatch.setattr(cloud_ai,'complete',lambda *a,**k:'{}')
    app=AppTest.from_file(str(Path(__file__).with_name('app.py'))).run()
    for key,value in [('Industrial sector','Chemicals'),('Project name','Ammonia'),('Product type','Green ammonia')]:
        next(w for w in app.text_input if w.label==key).set_value(value)
    next(w for w in app.number_input if w.key=='definition_hours').set_value(7500.)
    app.run()
    next(w for w in app.button if w.label=='Research design basis with AI').click().run()
    assert not app.exception
    next(w for w in app.button if w.label=='Use recommendations for blank fields').click().run()
    assert app.session_state['definition_capacity'] == 100000.
    assert app.session_state['definition_hours'] == 7500.
