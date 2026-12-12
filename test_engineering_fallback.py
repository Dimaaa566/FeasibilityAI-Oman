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


def test_investment_resume_retries_unresolved_batch(monkeypatch):
    import research
    searches=[]
    def collect(project,extra=''):
        searches.append(extra)
        return [],[]
    monkeypatch.setattr(research,'collect',collect)
    import cloud_ai
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    calls=[]
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        if len(calls)==2:
            raise cloud_ai.QuotaUnavailable('Paused for test.')
        if len(calls)==1:
            return '{"parameters":{"equipment":{"method":"equipment_items","unit":"OMR","basis":"Synthetic test schedule","items":[{"name":"Test machine","count":1,"unit_cost_omr":1000,"basis":"Test only"}]}}}'
        return '{}'
    monkeypatch.setattr(cloud_ai,'complete',complete)
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')))
    state=app.session_state
    for k,v in dict(step=4,project='Resume interaction test',capacity=1000,unit='tonne',
                    site='Test location',route='Test route',done={'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}).items():
        state[k]=v
    app.run()
    next(b for b in app.button if b.label=='Build preliminary engineering estimate').click().run()
    assert state['investment_draft']['completed_batches']==['capital']
    assert 'equipment' in state['investment_draft']['recipes']
    next(b for b in app.button if b.label=='Resume preliminary engineering estimate').click().run()
    assert len(calls)>2
    assert not any('capital' in q for q in searches)  # Reuse existing research, including after interruption.
    assert any('Return JSON parameters keyed by input' in p for p in calls)
    assert not any('Request equipment (' in p for p in calls[2:])
    assert len(state['investment_draft']['completed_batches'])==4
    assert 'equipment' in state['investment_draft']['recipes']


def test_http_413_splits_investment_batch(monkeypatch):
    import cloud_ai
    import research
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    calls=[]
    monkeypatch.setattr(research,'collect',lambda project,extra='':([],[]))
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        if len(calls)==1:
            raise cloud_ai.RequestTooLarge('HTTP 413')
        return '{}'
    monkeypatch.setattr(cloud_ai,'complete',complete)
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')))
    for k,v in dict(step=4,project='Adaptive batch test',capacity=1000,unit='tonne',
                    site='Test location',route='Test route',done={'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}).items():
        app.session_state[k]=v
    app.run()
    next(b for b in app.button if b.label=='Build preliminary engineering estimate').click().run()
    assert not app.exception
    assert len(calls)>=6
    assert all(p.startswith('COMPACT INVESTMENT') and len(p.encode())<=2200 for p in calls)
    assert 'Request equipment (' in calls[0] and 'Request equipment (' in calls[1]
    # The mocked provider returns no numbers after recovering from HTTP 413.
    # The estimator must expose unresolved inputs rather than report completion.
    assert app.session_state['investment_draft'].get('paused','').startswith('Remaining estimates require another pass:')
    assert not app.session_state['investment_draft']['recipes']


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


def test_individual_equipment_resume(monkeypatch):
    import cloud_ai, research, json
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    monkeypatch.setattr(research,'collect',lambda *a,**kw:([],[]))
    calls=[]
    interrupted=[False]
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        if 'Estimate one Test mill' in prompt and not interrupted[0]:
            interrupted[0]=True
            raise cloud_ai.QuotaUnavailable('Test interruption')
        if 'Estimate one Test crusher' in prompt:
            return json.dumps({'unit_cost_omr':1000,'basis':'Synthetic crusher price only'})
        if 'Estimate one Test mill' in prompt:
            return json.dumps({'unit_cost_omr':2000,'basis':'Synthetic mill price only'})
        return '{}'
    monkeypatch.setattr(cloud_ai,'complete',complete)
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=60)
    schedule=[{'equipment':'Test crusher','count':2,'basis':'Test duty A'},
              {'equipment':'Test mill','count':1,'basis':'Test duty B'}]
    for k,v in dict(step=4,project='Synthetic equipment resume',capacity=1000,unit='tonne',
                    site='Test location',route='Test route',done={'engineering':{'selected_route':{'equipment_schedule':schedule}},
                    'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}).items():
        app.session_state[k]=v
    app.run()
    next(b for b in app.button if b.label=='Build preliminary engineering estimate').click().run()
    assert not app.exception
    assert len(app.session_state['investment_draft']['equipment_item_costs'])==1
    next(b for b in app.button if b.label=='Resume preliminary engineering estimate').click().run()
    assert not app.exception
    draft=app.session_state['investment_draft']
    assert sum(i['count']*i['unit_cost_omr'] for i in draft['recipes']['equipment']['items'])==4000
    assert sum('Estimate one Test crusher' in p for p in calls)==1
    assert sum('Estimate one Test mill' in p for p in calls)==2


def test_invalid_group_completion_splits_into_single_inputs(monkeypatch):
    import cloud_ai, research, json
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    calls=[]
    monkeypatch.setattr(research,'collect',lambda *a,**kw:([],[]))
    def complete(prompt,json_mode=False):
        calls.append(prompt)
        if 'Request equipment (' in prompt:
            return json.dumps({'parameters':{'equipment':{'method':'equipment_items','unit':'OMR','basis':'Synthetic schedule','items':[{'name':'Test machine','count':1,'unit_cost_omr':1000,'basis':'Synthetic fixture'}]}}})
        if 'Return JSON parameters keyed by input' in prompt:
            raise cloud_ai.InvalidCompletion('Synthetic malformed response')
        if 'Request installation (' in prompt:
            return json.dumps({'parameters':{'installation':{'method':'factor','unit':'OMR','rate':0.2,'basis':'Synthetic installation factor'}}})
        return '{}'
    monkeypatch.setattr(cloud_ai,'complete',complete)
    app=AppTest.from_file(str(Path(__file__).with_name('app.py')),default_timeout=60)
    for k,v in dict(step=4,project='Synthetic malformed batch test',capacity=1000,unit='tonne',
                    site='Test location',route='Test route',done={'investment_v588':{'capacity':{'value':1000,'status':'User approved'}}}).items():
        app.session_state[k]=v
    app.run()
    next(b for b in app.button if b.label=='Build preliminary engineering estimate').click().run()
    assert not app.exception
    assert any('Return JSON parameters keyed by input' in p for p in calls)
    assert any('Request installation (' in p for p in calls)
    assert app.session_state['investment_draft']['recipes']['installation']['rate']==0.2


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
