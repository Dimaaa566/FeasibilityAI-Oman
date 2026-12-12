"""Deterministic evidence replay and independent unit checks, no network required."""
import pytest
import cache_store
import cloud_ai
import research
from streamlit.testing.v1 import AppTest

from benchmarks import industry_estimates, throughput, SECTORS, sector_basis
from industry_sources import archived
from identification import compatible_passages, name_parts
from evidence_costs import capacity_from_excerpt


def rate(quote,unit='tonne',hours=2400):
    rows=[dict(id=3,title='Milled silica',url='https://example.org/study',text=quote)]
    return throughput('silica',unit,rows,dict(value=hours,links=['https://example.org/calendar']))


@pytest.mark.parametrize('quote,unit,value',[
    ('Production capacity: 500 kg/hour','tonne',1200),
    ('Rated capacity 2.5 t/h','kg',6000000),
    ('Output 24 tonnes per day at 8 hours/day','tonne',7200),
    ('Rated output of 3 m³/h','litre',7200000),
    ('Output of 500 MT / month','tonne',6000),
    ('Capacity: 35,000 kg/year','tonne',35),
])
def test_units(quote,unit,value):
    item=rate(quote,unit)
    assert item['value']==pytest.approx(value)
    assert item['quote']==quote and item['source_ids']==[3]
    assert 'Engineering estimate' in item['status']


@pytest.mark.parametrize('quote',[
    'Storage capacity 100 t/h','Feed capacity of 200 t/h','Rated 50 t/day',
    'Capacity 2–5 t/h','Capacity 1 t/h or 2 t/h','Capacity 5 m3/h',
    'Production capacity of 30,000t/h','Production capacity 9 t/day at 2 hours/day',
])
def test_unclear_or_incompatible_rate(quote):
    assert rate(quote) is None


def test_concordance_uses_only_available_published_data():
    assert not industry_estimates('unknown product',{})
    for code,asset,_ in SECTORS:
        basis=sector_basis(code,asset)
        assert 0<basis['hours']['value']<=8760
        assert 0<basis['years']['value']<=100
        assert all(item['links'] and item['status'].startswith('Engineering estimate') for item in basis.values())


@pytest.mark.parametrize('name', ['Calcium carbonate from marble ground','green ammonia',
                                  'aluminium extrusion','Barite milling','Talc grinding','Quartz grinding'])
def test_dated_source_replay(name):
    product,_,_=name_parts(name)
    rows=compatible_passages(name,[dict(r,id=i) for i,r in enumerate(archived(product),1)])
    estimates=industry_estimates(name,{})
    output=capacity_from_excerpt(product,'tonne',rows) or throughput(product,'tonne',rows,estimates['hours'])
    assert output['value']>0
    assert any(output['quote'] in r['text'] and r['id'] in output['source_ids'] for r in rows)


def test_real_excerpts_with_simulated_identity_and_completed_cache(monkeypatch,tmp_path):
    monkeypatch.setattr(cache_store,'DB',tmp_path/'archive.sqlite')
    calls=[]
    def search(project,extra):
        calls.append(extra)
        return (archived(project),[]) if extra.startswith('commercial') else ([],[])
    monkeypatch.setattr(research,'collect',search)
    monkeypatch.setattr(cloud_ai,'complete',lambda *a,**kw:
        '{"sector":"Minerals","product":"Ground calcium carbonate","unit":"tonne","feedstock":["marble"],'
        '"routes":["grinding"],"overview":"Grind marble for use as filler."}')
    for _ in range(2):
        app=AppTest.from_file('app.py',default_timeout=30).run()
        app.text_input(key='definition_name').set_value('Calcium carbonate from marble ground').run()
        next(w for w in app.button if w.label=='Research project with AI').click().run()
        assert not app.exception
        values=app.session_state['definition_recommendations']['values']
        assert values['capacity']['value']==50000
        assert 'archived' in values['capacity']['basis']
        assert values['hours']['value']==8*8*52
        assert values['years']['value']==15
        assert len(calls)==3
    assert any('marble grinding' in x for x in calls)
