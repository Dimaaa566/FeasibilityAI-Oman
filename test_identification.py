"""Synthetic model and source fixtures, no paid services or outbound requests."""
import json
import pytest
from streamlit.testing.v1 import AppTest
import cache_store
import cloud_ai
import research
from identification import identify, name_parts

CASES = [
    ('Calcium carbonate from marble ground','Ground calcium carbonate','Mineral processing','marble','grinding'),
    ('green ammonia','Green ammonia','Chemicals','water and nitrogen','synthesis'),
    ('aluminium extrusion','Aluminium profiles','Metals','aluminium billets','extrusion'),
    ('foamed glass manufacturing','Foamed glass','Materials','glass powder','foaming'),
]


@pytest.mark.parametrize('name,product,sector,feed,route', CASES)
def test_partial_provider_response_recovers_in_ui(name,product,sector,feed,route,tmp_path,monkeypatch):
    monkeypatch.setattr(cache_store,'DB',tmp_path/'cache.sqlite')
    source = dict(title=product,url='https://example.org/study',kind='fixture',
                  text=f'{product} production capacity is 62,400 tonnes per year. '
                       'Scheduled operation is 7,680 hours per year. Plant life is 21 years.')
    monkeypatch.setattr(research,'collect',lambda *a,**kw:([source],[]))
    attempts=[]
    def model(prompt,json_mode):
        attempts.append(prompt)
        if len(attempts)==1:
            return json.dumps({'product':product,'sector':None,'unit':'','feedstock':feed,
                               'hours':dict(value=7680,unit='hours/year',passage_id=1,basis='study'),
                               'years':dict(value=21,unit='years',passage_id=1,basis='study')})
        assert 'Fill only missing fields: sector, unit, routes, overview.' in prompt
        return json.dumps({'identification':{'product':'Incorrect replacement','industrial_sector':sector,
                                            'production_unit':'metric tonnes per year','production_route':route,
                                            'summary':f'{product} via {route}.'}})
    monkeypatch.setattr(cloud_ai,'complete',model)
    app=AppTest.from_file('app.py',default_timeout=30).run()
    app.text_input(key='definition_name').set_value(name).run()
    next(b for b in app.button if b.label=='Research project with AI').click().run()
    assert not app.exception and len(attempts)==2
    assert not any('unavailable' in w.value.lower() for w in app.warning)
    assert [app.session_state['definition_'+k] for k in
            ('product','sector','unit','feedstock','routes','capacity','hours','years')]==[
                product,sector,'tonne',[feed],[route],62400.,7680.,21]


def test_empty_completion_and_groq_outage_preserve_name(caplog):
    name=CASES[0][0]
    def unavailable(*args):
        raise RuntimeError('secret-test-key')
    for request in (unavailable, lambda *a:{}):
        result=identify(name,[],request,{})
        assert result['product'].casefold()=='ground calcium carbonate'
        assert result['feedstock']==['marble'] and result['routes']==['grinding']
        assert result['provisional'] and 'capacity' not in result
    assert 'secret-test-key' not in caplog.text


def test_typo_repair_requires_corroboration():
    assert name_parts('calcium carbonte from marble ground',
                      [{'title':'carbonate process'},{'title':'carbonate product'}])[0]=='ground calcium carbonate'


def test_invalid_json_retries_identity_without_evidence():
    replies=iter(['invalid','{"product":"Sizing","sector":"Textiles","unit":"kg"}'])
    result=identify('Sizing',[],lambda *a:cloud_ai.parse_object(next(replies)),{})
    assert result['unit']=='kg' and result['sector']=='Textiles'


def test_no_cross_route_or_invented_assumptions():
    from identification import compatible_passages
    from design_research import operating_evidence
    name=CASES[0][0]
    row=dict(id=1,title='Different product',text='Precipitated calcium carbonate plant life is 20 years.')
    assert not compatible_passages(name,[row])
    row.update(title='Ground calcium carbonate',url='https://example.org',
               text='Scheduled operation is 7,750 hours/year. Plant life is 19 years. Loan term is 10 years.')
    obs=operating_evidence('Ground calcium carbonate',compatible_passages(name,[row]))
    assert {k:v['value'] for k,v in obs.items()}=={'years':19,'hours':7750}
    assert all(v['links']==[row['url']] for v in obs.values())


def test_groq_protocol_partial_cached_json_is_repaired(monkeypatch,tmp_path,caplog):
    """Exercise the actual client/cache/parser with a simulated HTTP boundary."""
    monkeypatch.setattr(cache_store,'DB',tmp_path/'cache.sqlite')
    monkeypatch.setattr(cloud_ai,'configuration',lambda:('fake-token','test-model','https://api.groq.com/openai/v1'))
    calls=[]
    def post(url,headers,json,timeout):
        assert url.endswith('/chat/completions') and headers['Authorization']=='Bearer fake-token'
        calls.append(json['messages'][-1]['content'])
        content = ('\x60\x60\x60json\n{"product":"Extruded profiles","unit":null}\n\x60\x60\x60' if len(calls)==1 else
                   '{"sector":"Metals","unit":"kg/year","feedstock":["billets"],"routes":["extrusion"],"overview":"Forms profiles."}')
        class Reply:
            ok=True
            status_code=200
            def json(self):
                return {'choices':[{'message':{'content':content}}]}
        return Reply()
    monkeypatch.setattr(cloud_ai.requests,'post',post)
    for _ in range(2):
        result=identify('aluminium extrusion',[],lambda p,r:cloud_ai.parse_object(cloud_ai.complete(p,json_mode=True)),{})
        assert result['unit']=='kg' and result['product']=='Extruded profiles'
    assert len(calls)==2 and 'fake-token' not in caplog.text
