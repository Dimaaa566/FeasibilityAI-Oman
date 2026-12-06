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
