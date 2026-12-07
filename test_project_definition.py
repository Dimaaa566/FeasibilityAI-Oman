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
    assert any(panel.label=='Design Basis and References' and not panel.proto.expanded for panel in app.expander)
    assert any('100,000 tonne/year' in item.value for item in app.caption)
    assert app.session_state['definition_capacity'] == 100000.
    assert app.session_state['definition_hours'] == 7500.
    assert app.session_state['definition_utilization'] == 90.
    assert app.session_state['definition_budget'] is None


def test_case_templates_edit_and_follow_regular_project_flow(monkeypatch):
    import location_screen

    calls=[]
    def assess(project,capacity,unit,sources,product=''):
        calls.append((project,capacity,unit))
        return {'sites':[],'errors':['No evidence in test stub']}
    monkeypatch.setattr(location_screen,'assess',assess)
    for name,product in (
        ('Green Ammonia Production','Green ammonia'),
        ('Clay Brick Manufacturing','Clay bricks'),
        ('Green Hydrogen Production','Green hydrogen')
    ):
        app=AppTest.from_file(str(Path(__file__).with_name('app.py'))).run()
        app.radio(key='definition_start').set_value('Select a Case Study').run()
        app.selectbox(key='definition_case').select(name).run()
        assert app.text_input(key='definition_name').value==name
        assert app.text_input(key='definition_product').value==product
        assert app.number_input(key='definition_capacity').value is None
        assert app.number_input(key='definition_budget').value is None
        assert next(b for b in app.button if b.label=='Research design basis with AI').proto.disabled is False
        app.text_input(key='definition_name').set_value(name+' study')
        for key,value in {'capacity':12000.,'hours':7500.,'utilization':80.,'years':22}.items():
            app.number_input(key='definition_'+key).set_value(value)
        app.run()
        next(b for b in app.button if b.label=='Approve project definition and continue').click().run()
        assert not app.exception
        assert app.session_state['step']==1
        assert app.session_state['case']=='Automatic with manual overrides'
        assert app.session_state['project_definition']['starting_template']==name
        next(b for b in app.button if b.label=='Approve preliminary commercial basis').click().run()
        assert not app.exception
        assert app.session_state['step']==2
        assert calls[-1]==(name+' study',12000.,'tonne')


def test_switching_from_case_to_new_project_clears_case_defaults():
    app=AppTest.from_file(str(Path(__file__).with_name('app.py'))).run()
    app.radio(key='definition_start').set_value('Select a Case Study').run()
    app.selectbox(key='definition_case').select('Green Hydrogen Production').run()
    app.radio(key='definition_start').set_value('Start a New Project').run()
    assert app.text_input(key='definition_name').value==''
    assert app.text_input(key='definition_product').value==''
