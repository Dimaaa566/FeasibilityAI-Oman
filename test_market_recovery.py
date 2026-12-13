from market_recovery import discover_market, normalize_market

def test_market_aliases_and_evidence_scope():
    rows=[{'id':1,'title':'Fixture','text':'Synthetic example'}]
    result=normalize_market({'data':{'market_routes':[{'route_name':'Industrial customers','sales_channel':'local Oman','source_ids':[1,99],'pros':['Short delivery']},{'route_name':'Overseas customers','sales_channel':'International'}],'recommended_route':{'route_name':'Industrial customers','justification':'Screening assumption'}}},rows)
    assert [o['channel'] for o in result['options']]==['Domestic','Export']
    assert result['options'][0]['source_ids']==[1]
    assert result['recommendation']['basis']=='Screening assumption'

def test_switching_products_retries_without_cross_contamination():
    calls=[]
    def search(topic):return []
    def ask(prompt,rows):
        calls.append(prompt)
        if len(calls)==1:return {'invalid':[]}
        name='Mineral filler' if 'Calcium carbonate' in prompt else 'Agricultural formulation'
        return {'options':[{'name':name,'channel':'Domestic'}]}
    first=discover_market('Calcium carbonate','Mineral plant',search,ask)
    second=discover_market('Sulfur WDG','Sulfur plant',search,ask)
    assert first['options'][0]['name']=='Mineral filler'
    assert second['options'][0]['name']=='Agricultural formulation'
    assert len(calls)==3 and all('hypothetical screening assumptions' in p for p in calls)

def test_failed_research_does_not_invent_routes():
    def fail(*args):raise RuntimeError('quota')
    assert discover_market('Unknown grade','Plant',fail,fail)=={'options':[],'recommendation':{}}
