import pytest
from economics import calculate
from location_screen import evaluate, register, WEIGHTS
from estimation import derive

def fixture():
 a=dict(capacity=100,utilization=1,hours=8000,years=2,equipment=1000,installation=0,construction=0,infrastructure=0,working_capital=0,contingency=0,import_share=0,raw=2,logistics=0,other=0,energy=0,tariff=0,water=0,water_price=0,gas=0,gas_price=0,labor=100,maintenance=0,land=0,overhead=0,price=10,byproduct=0,customs=0,vat=0,vat_recovery=0,tax=0,tax_holiday=0,debt_share=0,interest=0,loan_years=1,discount=.1)
 return a

def test_economics_independent():
 m,r=calculate(fixture()); assert m['TCI (OMR)']==1000; assert m['Annual revenue (OMR)']==1000; assert m['NPV, project (OMR)']==pytest.approx(-1000+700/1.1+700/1.21); assert m['Simple payback (years)']==pytest.approx(1000/700); assert m['IRR, project (%)']==pytest.approx(25.6918,abs=.001)

def test_sensitivity():
 a=fixture(); m,_=calculate(a); a['price']*=1.1; n,_=calculate(a); assert n['NPV, project (OMR)']>m['NPV, project (OMR)']

def test_invalid_rates():
 a=fixture();a['utilization']=2
 with pytest.raises(ValueError):calculate(a)

def source():return {'id':1,'title':'Example Free Zone','text':'Example Free Zone has a documented renewable electricity supply of 50 MW.','url':'https://example.org'}

def test_location_case_and_flat_schema():
 r=source(); x=evaluate('Example Free Zone',{'energy':{'status':'SUPPORTED','source_id':1,'quote':r['text'],'basis':'fixture'}},[r]);assert x['criteria']['Energy']['score']==10;assert x['coverage']==20;assert x['upper']==10;assert not x['eligible']

def test_location_rejects_wrong_site():
 r=source(); x=evaluate('Other Free Zone',{'criteria':{'Energy':{'status':'supported','source_id':1,'quote':r['text']}}},[r]);assert x['coverage']==0

def test_location_rejects_fabricated_quote():
 x=evaluate('Example Free Zone',{'criteria':{'Energy':{'status':'supported','source_id':1,'quote':'Invented electricity supply'}}},[source()]);assert x['coverage']==0

def test_weights():assert sum(WEIGHTS.values())==100

def test_estimate():
 r=source(); x={'operation':'product','inputs':[{'value':50,'source_id':1,'quote':r['text']},{'value':50,'source_id':1,'quote':r['text']}]};assert derive(x,[r],'fixture')['value']==2500;x['inputs'][0]['value']=99;assert derive(x,[r],'fixture') is None

def test_location_list_response():
 from location_screen import normalize_assessment
 r=source(); payload={'sites':[{'name':'Example Free Zone','criteria':[{'criterion':'Energy','status':'supported','source_ids':[1],'quote':r['text']}]}]}
 x=evaluate('Example Free Zone',normalize_assessment(payload,'Example Free Zone'),[r]);assert x['coverage']==20

def test_location_mapping_response():
 from location_screen import normalize_assessment
 assert normalize_assessment({'sites':{'Example Free Zone':{'criteria':{}}}},'Example Free Zone')=={'criteria':{}}

def test_location_research_retains_shortlist_without_complete_evidence(monkeypatch):
 import location_screen as ls
 monkeypatch.setattr(ls,'search',lambda *a,**k:([],[]))
 monkeypatch.setattr(ls,'fresh_profile',lambda *a:[])
 result=ls.assess('Green ammonia production Oman',300000,'tonne',[])
 assert len(result['sites'])>=3
 assert result['preferred']==result['sites'][0]['name']
 assert result['sites'][0]['lower']>0
 assert all(s['criteria']['Water']['status'] for s in result['sites'])
 assert all(s['economic_parameters']['tariff']['value'] is None for s in result['sites'])
 duqm=next(s for s in result['sites'] if s['name']=='Special Economic Zone at Duqm')
 assert duqm['criteria']['Feedstock']['status']=='precedent'
 assert duqm['economic_parameters']['land_rate']['value']==0.5
 assert 'nitrogen' in result['feedstock_basis']
 assert ls.alternative_risks(result['sites'][1],result['sites'][0],result['weights'])
 clay=ls.assess('Clay brick manufacturing',24000,'tonne',[])
 assert len(clay['sites'])>=3 and 'Gas' in clay['weights']
 assert 'Brick-grade clay or shale' in clay['feedstock_basis']
 assert all(s['criteria']['Feedstock']['status']=='pending' and
            s['criteria']['Feedstock']['source_ids'] for s in clay['sites'])
 priced=next(x for x in clay['sites'] if x['economic_parameters']['land_rate']['value']==1)
 assert any(x['name']=='Special Economic Zone at Duqm' for x in clay['sites'])
 ls.apply_plot_area(priced,20000)
 assert priced['economic_parameters']['land']['value']==20000
 assert priced['economic_parameters']['land']['status']=='Engineering estimate'


def test_provisional_location_aliases_keep_shortlist_economics():
 from location_screen import canonical_location, location_proposals, alternative_risks
 sohar = 'Sohar Free Zone'
 duqm = 'Special Economic Zone at Duqm'
 assert canonical_location(' Suhar free-zone ', [sohar, duqm]) == sohar
 assert canonical_location('SOHAR region', [sohar, duqm]) == sohar
 assert canonical_location('SEZAD', [sohar, duqm]) == duqm
 assert canonical_location('Sohar Industrial City', [sohar, duqm]) == 'Sohar Industrial City'
 assert canonical_location('Sohar Port', [sohar, duqm]) == 'Sohar Port'
 reference = {'value': 10, 'links': ['https://madayn.om/'], 'status': 'Engineering estimate'}
 approved = {'economic_parameters': {'land': reference, 'land_rate': reference, 'tariff': {'value': None}}}
 assert location_proposals(approved) == {'land': reference}
 warnings = alternative_risks({'criteria': {}}, {'criteria': {
     'Water': {'score': 6, 'basis': 'Desalinated water precedent'}}}, {'Water': 1})
 assert 'Missing site evidence' in warnings[0] and 'Desalinated water precedent' in warnings[0]
 assert 'CAPEX' in warnings[0] and 'OPEX' in warnings[0]
