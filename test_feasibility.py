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

def test_location_mocked_research(monkeypatch):
 import location_screen as ls
 r=source(); monkeypatch.setattr(ls,'search',lambda *a,**k:([r],[]))
 def ai(prompt,rows):
  if 'Identify' in prompt:return {'sites':[{'name':'Example Free Zone','source_id':1}]}
  return {'sites':[{'name':'Example Free Zone','criteria':{'Energy':{'status':'supported','source_id':1,'quote':r['text']}}}]}
 monkeypatch.setattr(ls,'oman_news',lambda project: []); monkeypatch.setattr(ls,'ai',ai); result=ls.assess('Example plant',100,'tonne',[]);assert result['sites'][0]['coverage']==20
