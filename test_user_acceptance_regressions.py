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


def test_live_government_search_uses_project_keywords(monkeypatch):
    import research

    class Response:
        status_code=200
        def __init__(self,data):self.data=data
        def raise_for_status(self):pass
        def json(self):return self.data

    def get(url,**kwargs):
        assert kwargs['allow_redirects'] is False
        if url.endswith('/search'):
            assert kwargs['params']['search']=='recycled polyester'
            return Response([{'id':12,'subtype':'post','title':'Industrial update','url':'https://www.fm.gov.om/en/example/'}])
        assert url.endswith('/posts/12')
        return Response({'content':{'rendered':'<p>The proposed recycled polyester production plant will produce 18,000 tonnes of polyester per year.</p>'}})
    monkeypatch.setattr(research.requests,'get',get)
    monkeypatch.setattr(research,'cached',lambda namespace,key,fn:fn())
    rows=research.oman_news('Oman recycled polyester production plant')
    assert len(rows)==1 and '18,000' in rows[0]['text']
    assert rows[0]['kind']=='Oman Foreign Ministry live publication'


def test_adopting_reviewed_draft_commits_session_state():
    from streamlit.testing.v1 import AppTest

    app=AppTest.from_file(str(Path(__file__).with_name('app.py')))
    state=app.session_state
    state['step']=3
    state['project']='Industrial screening interaction test'
    state['capacity']=1000
    state['unit']='tonne'
    state['site']='Industrial location'
    state['route']='Process route'
    state['done']={'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}
    state['investment_draft']={'seed':{'equipment':{'value':60000,'basis':'Test assumption','status':'Hypothetical','links':[]}},'recipes':{},'adopted':False}
    app.run(timeout=10)
    next(button for button in app.button if button.label=='Adopt preliminary screening estimates').click().run(timeout=10)
    assert state['investment_draft']['adopted']
    assert not list(app.exception)
