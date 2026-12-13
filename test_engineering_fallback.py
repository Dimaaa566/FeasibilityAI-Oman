import math

from engineering_fallback import calculate_recipes, stoichiometric_ratio


def test_stoichiometry_checks_element_balance_and_converts_to_utility_volume():
    ratio = stoichiometric_ratio('2 H2 + O2 -> 2 H2O', 'H2', 'H2O')
    targets = {'water':'m3/tonne'}
    payload = {'water':{'method':'stoichiometry','reaction':'2 H2 + O2 -> 2 H2O',
        'feed':'H2','product':'H2O','operands':[
            {'value':1,'unit':'m3/tonne','assumption':True,'basis':'Demonstration of a dimension conversion.'}]}}
    results = calculate_recipes(payload,targets,{},10,'tonne',[],lambda x,k:x['value'])
    assert math.isclose(results['water']['value'], ratio)
    payload['water']['reaction']='2 H2 + O2 -> H2O'
    assert calculate_recipes(payload,targets,{},10,'tonne',[],lambda x,k:x['value']) == {}


def test_operating_power_and_cited_output_calculate_intensity():
    payload = {'energy':{'method':'quotient','operands':[
        {'value':2,'unit':'MW','passage_id':1},
        {'value':4,'unit':'tonne/hour','passage_id':1}]}}
    sources = [{'id':1,'url':'https://example.org','title':'Process design',
                'text':'The line uses 2 MW at a production rate of 4 tonnes per hour.'}]
    calculate=lambda:calculate_recipes(payload,{'energy':'kWh/tonne'}, {},80,'tonne',sources,lambda x,k:x['value'])
    assert calculate()['energy']['value']==500
    payload['energy']['operands'][1]['unit']='tonne'
    assert calculate()=={}


def test_qualitative_route_rows_require_an_exact_passage():
    from technology import qualitative_route_evidence
    records = [{'id': 7, 'title': 'Packed tower and tray absorption alternatives',
                'text': 'Tray absorption was tested. Packed tower absorption has a lower pressure drop.'}]
    stages = qualitative_route_evidence(['Tray absorption','Invented option'], records)
    assert len(stages) == 1
    assert stages[0]['alternatives'][0]['quote'] == 'Tray absorption was tested.'
    assert stages[0]['alternatives'][0]['source_ids'] == [7]


def test_flat_physical_guesses_cannot_mix_utilities_into_feed_cost():
    from screening import draft_inputs
    flat = {'raw':{'method':'direct','value':150,'unit':'OMR/tonne',
                   'basis':'Combines water, natural gas and electricity as feed costs.'},
            'installation':{'method':'direct','value':12,'unit':'OMR',
                            'basis':'Installation assumed at 20% of bare equipment cost.'}}
    rows = draft_inputs(flat,list(flat),{'raw':'OMR/tonne','installation':'OMR'})
    assert list(rows) == ['installation']
    assert rows['installation']['rate'] == .2


def test_replay_schema_source_aliases_and_exact_rejection_reasons():
    import math
    from engineering_fallback import calculate_recipes

    sources=[{'id':57,'title':'Published energy comparison','url':'https://example.org/study',
              'text':'A renewable electricity price of U.S.$0.02 per kWhelectric is assumed.'}]
    specs={'recipes':{
        'tariff':{'operation':'multiply','inputs':[{'value':'0.02','unit':'USD per kWh','source_ids':[57]}]},
        'price':{'method':'product','operands':[{'value':.02,'unit':'USD/kWh','source_id':57}]},
        'labor':{'method':'product','operands':[{'value':55,'unit':'OMR/year','source_id':99}]},
    }}
    rejected={}
    accepted=calculate_recipes(specs,{'tariff':'OMR/kWh','price':'OMR/tonne','labor':'OMR/year'},
                               {},300,'tonne',sources,lambda item,key:item['value'],rejected)
    assert math.isclose(accepted['tariff']['value'],.02/2.6008)
    assert 'does not produce OMR/tonne' in rejected['price']
    assert 'Passages [99] did not establish 55 OMR/year' in rejected['labor']


def test_theoretical_stoichiometry_with_no_extra_operand_requires_approval():
    from engineering_fallback import calculate_recipes

    specs={'raw':{'method':'stoichiometry','reaction':'2 H₂ + O₂ → 2 H₂O',
                  'feed':'H2','product':'H2O','operands':[]}}
    accepted=calculate_recipes(specs,{'raw':'kg/kg'}, {},300,'tonne',[],lambda item,key:item['value'])
    assert accepted['raw']['value'] > .11
    assert 'approval required' in accepted['raw']['status']


def test_fixed_recipe_recalculates_with_equipment_cost():
    from engineering_fallback import calculate_recipes, fixed_recipes
    from screening import FACTORS
    payload={'installation':{'factor':{'value':0.2,'unit':'fraction','assumption':True,
                                      'basis':'Screening factor for installation scope.'}}}
    recipes=fixed_recipes(payload,{k:v[0] for k,v in FACTORS.items()})
    targets={'installation':'OMR','equipment':'OMR'}
    for base in (1000,2000):
        approved={'equipment':{'value':base,'status':'User scenario assumption'}}
        result=calculate_recipes(recipes,targets,approved,10,'tonne',[],lambda row,key:row['value'])
        assert result['installation']['value']==base*.2


def test_quota_and_invalid_responses_leave_approval_available(monkeypatch):
    import cloud_ai
    import research
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    from investment_preview import cost_breakdown
    calls=[]
    monkeypatch.setattr(research,'collect',lambda *a,**kw:([],[]))
    monkeypatch.setattr(research,'trade_report_excerpts',lambda *a,**kw:[])
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        if len(calls)==1:
            raise cloud_ai.QuotaUnavailable('Test quota exhausted')
        raise cloud_ai.RequestTooLarge('HTTP 413')
    monkeypatch.setattr(cloud_ai,'complete',complete)
    for product,capacity in [('Green ammonia',100000),('Plastics manufacturing',15000)]:
        app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=20)
        for k,v in dict(step=4,project=product,capacity=capacity,unit='tonne',site='Test location',
                        route='Test route',done={'investment_v588':{'capacity':{'value':capacity,'status':'User approved'},
                        'tax':{'value':.15},'vat':{'value':.05}}}).items():
            app.session_state[k]=v
        app.run()
        before=len(calls)
        next(b for b in app.button if b.label=='Refine cost assumptions with AI').click().run()
        assert len(calls)==before+1
        assert app.session_state['investment_draft'].get('paused')
        next(c for c in app.checkbox if c.label=='I approve the preliminary cost and economic assumptions').check().run()
        approve=next(b for b in app.button if b.label=='Approve assumptions & continue')
        assert not approve.disabled
        approve.click().run()
        assert not app.exception
        assert app.session_state['step']==5
        capex,opex=cost_breakdown(app.session_state['basis'])
        assert not capex['pending'] and not opex['pending']
        assert capex['total']>0 and opex['total']>0

def test_itemized_equipment_and_dependent_costs():
    from screening import draft_inputs, calculate_draft
    expected={'equipment':'OMR','installation':'OMR','maintenance':'OMR/year'}
    payload={'parameters':{
        'equipment':{'method':'equipment_items','unit':'OMR','basis':'Illustrative sized equipment schedule.',
                     'items':[{'name':'Test machine A','count':2,'unit_cost_omr':1000,'basis':'Hypothetical unit cost for test.'},
                              {'name':'Test machine B','count':1,'unit_cost_omr':500,'basis':'Hypothetical unit cost for test.'}]},
        'installation':{'method':'factor','unit':'OMR','rate':.2,'basis':'Installation fraction of equipment.'},
        'maintenance':{'method':'factor','unit':'OMR/year','rate':.05,'basis':'Annual maintenance fraction.'}}}
    draft=draft_inputs(payload,list(expected),expected)
    result=calculate_draft(draft,{},1000,lambda item,key:item.get('value'))
    assert result['equipment']['value']==2500
    assert result['installation']['value']==500
    assert result['maintenance']['value']==125
    assert 'Hypothetical' in result['equipment']['status']
    payload['parameters']['equipment']['items'][0]['count']=-1
    assert not calculate_draft(draft_inputs(payload,list(expected),expected),{},1000,lambda item,key:item.get('value'))


def test_non_case_investment_approval_transfers_calculated_costs(monkeypatch):
    import math
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    from economics import calculate
    # Synthetic fixture only: not a market estimate or a live AI response.
    values=dict(capacity=1000,utilization=.8,hours=8000,years=20,
        construction=300, infrastructure=200, engineering=100, land_capital=100,
        working_capital=200,contingency=.1,import_share=.5,raw=10,logistics=2,
        other=1,waste=1,energy=20,tariff=.03,water=.2,water_price=.5,
        gas=1,gas_price=.1,labor=2000,land=100,overhead=100,price=0,
        byproduct=0,customs=.05,vat=.05,vat_recovery=.8,tax=.15,
        tax_holiday=0,debt_share=.5,interest=.05,loan_years=10,discount=.1)
    basis={k:{'value':v,'status':'Synthetic test fixture','basis':'Test only','links':[]} for k,v in values.items()}
    recipes={
        'equipment':{'method':'equipment_items','unit':'OMR','basis':'Synthetic equipment schedule',
                     'items':[{'name':'Test machine','count':2,'unit_cost_omr':1000,'basis':'Test only'}]},
        'installation':{'method':'factor','unit':'OMR','rate':.2,'basis':'Test only'},
        'maintenance':{'method':'factor','unit':'OMR/year','rate':.05,'basis':'Test only'}}
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=20)
    for k,v in dict(step=4,project='Synthetic unfamiliar industrial acceptance project',
                    capacity=1000,unit='tonne',site='Test location',route='Test route',
                    done={'investment_v588':basis},
                    investment_draft={'seed':{},'recipes':recipes,'calculations':{},'approved_keys':[]}).items():
        app.session_state[k]=v
    app.run()
    assert not app.exception
    assert next(b for b in app.button if b.label=='Approve assumptions & continue').disabled
    next(b for b in app.button if b.label=='Adopt preliminary screening estimates').click().run()
    assert not app.exception
    approve=next(b for b in app.button if b.label=='Approve assumptions & continue')
    assert not approve.disabled
    approve.click().run()
    assert not app.exception
    assert app.session_state['step']==5
    a=app.session_state['a']
    assert a['equipment']==2000 and a['installation']==400 and a['maintenance']==100
    m,_=calculate(a)
    assert m['Annual output']==800
    assert math.isclose(m['Annual variable OPEX (OMR)'],800*14.8)
    assert math.isclose(m['Annual fixed OPEX (OMR)'],2300)
    assert math.isclose(m['TCI (OMR)'],3699.65)
    assert m['MSP, NPV=0 (OMR/unit)']>0


def test_ai_refinement_prices_the_schedule_in_one_request(monkeypatch):
    import cloud_ai, json
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    calls=[]
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        return json.dumps({'parameters':{'equipment':{'method':'equipment_items','unit':'OMR','basis':'Synthetic schedule',
            'items':[{'name':'Crusher','count':2,'unit_cost_omr':1000,'basis':'Synthetic crusher'},
                     {'name':'Mill','count':1,'unit_cost_omr':2000,'basis':'Synthetic mill'}]}}})
    monkeypatch.setattr(cloud_ai,'complete',complete)
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=20)
    schedule=[{'equipment':'Test crusher','count':2,'basis':'Test duty A'},
              {'equipment':'Test mill','count':1,'basis':'Test duty B'}]
    for k,v in dict(step=4,project='Synthetic equipment costs',capacity=1000,unit='tonne',
                    site='Test location',route='Test route',done={'engineering':{'selected_route':{'equipment_schedule':schedule}},
                    'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}).items():
        app.session_state[k]=v
    app.run()
    next(b for b in app.button if b.label=='Refine cost assumptions with AI').click().run()
    assert not app.exception
    assert len(calls)==1 and 'Test crusher' in calls[0] and 'Test mill' in calls[0]
    items=app.session_state['investment_draft']['recipes']['equipment']['items']
    assert sum(i['count']*i['unit_cost_omr'] for i in items)==4000

def test_general_screening_costs_transfer_to_economics():
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    from economics import calculate
    import math
    # Synthetic quantities and prices, independent of any live market assertion.
    values=dict(capacity=1000,utilization=.8,hours=8000,years=20,equipment=2000,
        land_capital=0,contingency=.1,import_share=.5,raw=10,logistics=2,
        other=1,waste=1,energy=20,tariff=.03,water=.2,water_price=.5,
        gas=1,gas_price=.1,labor=2000,land=100,price=30,
        byproduct=0,customs=.05,vat=.05,vat_recovery=.8,tax=.15,
        tax_holiday=0,debt_share=.5,interest=.05,loan_years=10,discount=.1)
    basis={k:{'value':v,'status':'Synthetic test fixture','basis':'Test only','links':[]} for k,v in values.items()}
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=30)
    for k,v in dict(step=4,project='Synthetic unfamiliar industrial model',
                    capacity=1000,unit='tonne',site='Test location',route='Test route',
                    done={'investment_v588':basis},
                    investment_draft={'seed':{},'recipes':{},'calculations':{},'approved_keys':[],
                                      'general_screening':True}).items():
        app.session_state[k]=v
    app.run()
    assert not app.exception
    next(b for b in app.button if b.label=='Adopt preliminary screening estimates').click().run()
    assert not app.exception
    approve=next(b for b in app.button if b.label=='Approve assumptions & continue')
    assert not approve.disabled
    approve.click().run()
    assert not app.exception
    assert app.session_state['step']==5
    a=app.session_state['a']
    for key,value in dict(installation=600,construction=500,infrastructure=400,
                          engineering=300,maintenance=80,overhead=400).items():
        assert math.isclose(a[key],value)
    m,_=calculate(a)
    assert math.isclose(m['Annual variable OPEX (OMR)'],800*14.8)
    assert math.isclose(m['Annual fixed OPEX (OMR)'],2580)
    assert math.isclose(a['working_capital'],(800*14.8+2580)/12)
    assert m['TCI (OMR)']>3800


def test_waste_intensity_rejects_annual_mass_and_preserves_valid_cost():
    from screening import draft_inputs, calculate_draft
    targets={'raw':'OMR/tonne','waste':'OMR/tonne'}
    def recipe(quantity,rate):
        return {'method':'quantity_rate','quantity':quantity,'rate':rate,
                'quantity_unit':'tonne/tonne','rate_unit':'OMR/tonne',
                'unit':'OMR/tonne','basis':'Synthetic material balance test'}
    payload={'raw':recipe(1.05,10),'waste':recipe(900,1)}
    results=calculate_draft(draft_inputs(payload,list(targets),targets),{},50000,lambda x,k:x.get('value'))
    assert 'waste' not in results
    payload['waste']=recipe(.05,20)
    results=calculate_draft(draft_inputs(payload,list(targets),targets),{},50000,lambda x,k:x.get('value'))
    assert results['waste']['value']==1
    assert 50000*.9*results['waste']['value']==45000


def test_partial_equipment_survives_refinement_retry(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import cloud_ai
    calls = []
    def provider(prompt, json_mode):
        calls.append(prompt)
        if len(calls)==1:
            return '{"parameters":{"equipment":{"method":"equipment_items","basis":"Purchase estimate","unit":"OMR","items":[{"name":"Motor","count":2,"unit_cost_omr":500,"basis":"Motor allowance"}]}}}'
        raise cloud_ai.QuotaUnavailable('Quota exhausted')
    monkeypatch.setattr(cloud_ai,'complete',provider)
    app=AppTest.from_file('app.py',default_timeout=30)
    for key,value in dict(step=4,project='Pilot process',site='Sohar',route='Rolling',capacity=1000,
                          done={'investment_v588':{'capacity':{'value':1000}}}).items():
        app.session_state[key]=value
    app.run()
    for _ in range(2):
        next(b for b in app.button if b.label=='Refine cost assumptions with AI').click().run()
        assert not app.exception
    assert len(calls)==2 and 'equipment (OMR)' not in calls[1]
    assert app.session_state['investment_draft']['recipes']['equipment']['items'][0]['count']==2


def test_malformed_refinement_is_resumable(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import cloud_ai
    replies=iter(['{broken','{}'])
    monkeypatch.setattr(cloud_ai,'complete',lambda *args,**kw: next(replies))
    app=AppTest.from_file('app.py',default_timeout=30)
    for key,value in dict(step=4,project='Steel rolling',site='Sohar',route='Rolling',capacity=1000,
                          done={'investment_v588':{'capacity':{'value':1000}}}).items():
        app.session_state[key]=value
    app.run()
    for label in ('Refine cost assumptions with AI','Retry AI cost refinement'):
        next(b for b in app.button if b.label==label).click().run()
        assert not app.exception
    assert not app.session_state['investment_draft'].get('paused')


def test_price_proposal_normalizes_units_and_flags_missing_evidence():
    from evidence_costs import selling_proposal
    row={'url':'https://wits.worldbank.org/trade/comtrade/en/country/OMN/year/2024/tradeflow/Exports/partner/ALL/product/481910',
         'text':'Oman exports of Cartons, boxes and cases, of corrugated paper o was $7,934.52K and quantity 8,550,640Kg.'}
    for unit,expected in [('tonne',356.79),('kg',.35679)]:
        p=selling_proposal('Corrugated cartons','',unit,[row],['481910'],{},100)
        assert abs(p['value']/expected-1)<.0001 and p['low']<p['value']<p['high']
    p=selling_proposal('Steel','304','tonne',[row],[],{},100)
    assert 'cost-based' in p['label'] and not p['links']


def test_conceptual_design_basis_generic_units_and_preservation():
    from benchmarks import conceptual_design_basis
    result=conceptual_design_basis({},'tonne')
    assert result['capacity']['value']==2000
    assert result['hours']['value']==2000
    assert result['utilization']['value']==.85
    assert result['years']['value']==15
    assert all(not item['links'] for item in result.values())
    assert conceptual_design_basis({},'kg')['capacity']['value']==2000000
    assert conceptual_design_basis({},'piece')['capacity']['value']==200000
    assert 'capacity' not in conceptual_design_basis({},'unknown dimension')
    existing={'capacity':{'value':12000,'status':'Published comparator','links':['https://example.com']},
              'hours':{'value':6000}}
    updated=conceptual_design_basis(existing,'tonne')
    assert updated['capacity']==existing['capacity']
    assert updated['hours']==existing['hours']
    assert conceptual_design_basis({},'tonne',{'hours':4000})['capacity']['value']==4000


def test_location_supplier_discovery_retains_zones_and_user_candidates(monkeypatch):
    import location_screen as loc
    calls=[]
    def search(queries,timeout=24):
        calls.extend(queries)
        return [dict(title='Sohar Free Zone',url='https://example.invalid',text='Unverified source'),
                dict(title='Sohar Free Zone',url='https://oq.com/test-fixture',
                     text='Sohar Free Zone polymer production and supplier availability.'),
                dict(title='Example Industrial City',url='https://madayn.om/test-fixture',
                     text='Example Industrial City electricity and water supply.')], []
    monkeypatch.setattr(loc,'search',search)
    monkeypatch.setattr(loc,'fresh_profile',lambda *args:[])
    result=loc.assess('Packaging project',1000,'tonne',[],product='Packaging',feedstock=['polymer'],
                      requested=['Example Industrial City','Unverified Industrial Park'])
    sites={s['name']:s for s in result['sites']}
    assert {'Sohar Free Zone','Salalah Free Zone','Special Economic Zone at Duqm','Example Industrial City','Unverified Industrial Park'}<=set(sites)
    assert sites['Sohar Free Zone']['criteria']['Feedstock']['status']=='indicative'
    assert sites['Example Industrial City']['criteria']['Energy']['score'] is not None
    assert sites['Unverified Industrial Park']['criteria']['Feedstock']['score'] is None
    assert any('polymer' in q and 'supplier' in q for q in calls)
    assert any('Example Industrial City' in q for q in calls)
    assert 'polymer' in result['feedstock_basis']


def test_capacity_search_recognizes_commercial_finished_product_rate():
    from benchmarks import throughput
    rows=[dict(id=1,title='Packaging film production line',url='https://example.invalid/fixture',
               text='Packaging film rated output is 500 kg/hour.')]
    result=throughput('Packaging film','tonne',rows,{'value':6000})
    assert result['value']==3000
    assert result['source_ids']==[1]


def test_unfamiliar_engineering_concepts_generate_reviewable_package(monkeypatch):
    import engineering_research as er
    from process_design import design_package
    ctx=dict(project='Synthetic precision ceramic component',product='Precision ceramic component',
             feed=['ceramic powder'],routes=[],market={},specification='',sector='Manufacturing',
             site='Test site',capacity=12000.,hours=6000.,unit='tonne',utilization=.8)
    monkeypatch.setattr(er,'seed',lambda ctx:{})
    monkeypatch.setattr(er,'query',lambda *args:([],[]))
    def option(name,equipment):
        return dict(name=name,equipment=equipment,resources='Raw materials and electricity',
                    quality='Inspect dimensions',impact='Collect dust',scale='continuous',classes='2222222')
    payload={'stages':[dict(stage='Forming',purpose='Shape the component',
                           technologies=[option('Die pressing','Hydraulic press'),option('Extrusion forming','Screw extruder')]),
                       dict(stage='Finishing',purpose='Meet dimensional specification',
                            technologies=[option('Precision grinding','Surface grinder')])]}
    study=er.discover(ctx,lambda *args:payload,lambda *args:[])
    assert len(study['stages'])==2
    assert len(study['stages']['Forming'])==2
    assert 'unverified' in study['mode']
    assert all(not o['sources'] and 'unverified' in study['mode'] for opts in study['stages'].values() for o in opts)
    selected={stage:opts[0] for stage,opts in study['stages'].items()}
    route=design_package(ctx,selected,{},'Synthetic preliminary fixture')
    assert len(route['equipment_schedule'])==2
    assert 'digraph' in route['bfd']
    assert er.paths(study['stages'],ctx)
    assert er.suggest(ctx,study,lambda *args:None)[0]


def test_nested_unfamiliar_schema_recovers_and_builds_package(monkeypatch):
    import engineering_research as er
    from process_design import design_context, design_package
    definition=dict(name='Specialty granule plant',product='Specialty granules',sector='Manufacturing',
                    feedstock=['Mineral powder'],routes=['Granulation'],overview='Granular product for industrial use',
                    specification='Controlled particle size',unit='tonne',
                    approved_inputs={k:dict(value=v) for k,v in dict(capacity=15000,hours=6000,utilization=.85).items()})
    ctx=design_context(definition,{},'Test site')
    assert 'Controlled particle size' in ctx['specification'] and definition['overview'] in ctx['specification']
    assert ctx['feed']==definition['feedstock'] and ctx['routes']==definition['routes']
    monkeypatch.setattr(er,'seed',lambda ctx:{})
    monkeypatch.setattr(er,'query',lambda *args:([],[]))
    payload={'data':{'process_sequence':[{'stage_name':'Granulation','objective':'Form granules',
               'alternatives':[{'technology':'Wet granulation','machinery':['High shear mixer','Granulator'],
                                'utilities':['Water','Electricity'],'ratings':[2,2,2,2,2,2,2]},
                               {'technology':'Roll compaction','equipment':'Roll press'}]},
              {'stage_name':'Screening','options':[{'technology_name':'Vibratory screening','equipment_name':'Vibrating sieve'}]}]}}
    study=er.discover(ctx,lambda *args:payload,lambda *args:[])
    assert len(study['stages'])==2 and len(study['stages']['Granulation'])==2
    assert all(not o['sources'] for opts in study['stages'].values() for o in opts)
    selected={stage:opts[0] for stage,opts in study['stages'].items()}
    package=design_package(ctx,selected,{},'Synthetic fixture')
    assert len(package['equipment_schedule'])==2 and 'digraph' in package['bfd']
    assert er.paths(study['stages'],ctx)
    assert er.suggest(ctx,study,lambda *args:None)[0]
