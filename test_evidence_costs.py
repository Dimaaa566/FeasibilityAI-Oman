import pytest

from evidence_costs import engineering_equipment, normalize_observation, quote_number
from location_screen import evaluate

SOURCE = [{'id':1,'url':'https://example.org/evidence'}]


@pytest.mark.parametrize('value,unit,quote,target,expected', [
    (2.5,'OMR/kg','Quoted selling price OMR 2.5 per kg at the factory.','OMR/tonne',2500),
    (48,'baisa/kWh','The applicable energy rate was 48 baisa/kWh.','OMR/kWh',.048),
    (.6,'MWh/tonne','Energy intensity is 0.6 MWh per tonne.','kWh/tonne',600),
    (85,'%','The plant operated at 85 percent utilization.','fraction',.85),
    (36000,'tonne/year','The plant makes 36,000 metric tonnes per annum.','tonne/year',36000),
])
def test_normalization_keeps_source_units(value,unit,quote,target,expected):
    result=normalize_observation(dict(value=value,unit=unit,quote=quote),target,SOURCE)
    assert result['value']==pytest.approx(expected)
    assert result['quote']==quote and result['links']==[SOURCE[0]['url']]


def test_numeric_quote_rejects_wrong_units_and_unlinked_numbers():
    assert not quote_number('Prices were OMR 2.5 per kg and power was 1200 kWh.',1200,'OMR')
    assert not quote_number('Prices were OMR 2.5 per kg.',2.5,'OMR/tonne')
    assert not quote_number('Prices were OMR 2.5 per kg.',2.5,'OMR')
    assert not normalize_observation({'value':10,'unit':'EUR/kg','quote':'EUR 10 per kg'},'OMR/tonne',SOURCE)


def test_scaling_needs_supported_scope_and_a_comparable_capacity_range():
    def operand(value, quote):
        return {'value':value,'quote':quote,'links':[SOURCE[0]['url']]}
    cap=operand(10000,'Reference capacity 10,000 tonnes per year')
    exponent=operand(.6,'Equipment cost scaling exponent is 0.6')
    cost=operand(100000,'Equipment cost OMR 100,000')
    assert engineering_equipment(cost,cap,exponent,20000,[SOURCE[0]['url']])['value']==pytest.approx(100000*2**.6)
    assert engineering_equipment(cost,cap,exponent,21000,[SOURCE[0]['url']]) is None
    assert engineering_equipment(cost,cap,exponent,12000,[]) is None


def test_site_availability_is_partial_until_project_scale_is_evidenced():
    quote='The Rusayl Industrial City has an electricity service connection.'
    rows=[{**SOURCE[0],'title':'Rusayl Industrial City electricity','text':quote}]
    report=evaluate('Rusayl Industrial City',{'Energy':{'status':'supported','quote':quote,'source_id':1}},
                    rows,require_resource_scale=True)
    assert report['criteria']['Energy']['status']=='constraint'
    assert report['criteria']['Energy']['source_ids']==[1]
    assert not report['eligible']


def test_derived_price_requires_same_period_product_scope_and_cited_source():
    from evidence_costs import scoped_ratio

    numerator={'value':24000000,'unit':'OMR/year','quote':'In 2025 net sales were OMR 24 million per year.'}
    denominator={'value':30000,'unit':'tonne/year','quote':'In 2025 sales volume was 30,000 tonnes per year.'}
    spec={'same_scope':True,'period':'2025','numerator':numerator,'denominator':denominator}
    validate=lambda item,target:normalize_observation(item,target,SOURCE)
    assert scoped_ratio('price',spec,'tonne',validate)['value']==800
    assert not scoped_ratio('price',{**spec,'period':'2024'},'tonne',validate)
    assert not scoped_ratio('price',{**spec,'same_scope':False},'tonne',validate)


def test_capacity_fallback_requires_comparable_product_and_explicit_annual_capacity():
    from evidence_costs import capacity_from_excerpt
    rows=[{'id':1,'title':'Aluminium profile extrusion in Oman','url':'https://example.org/rusayl',
           'text':'The installed annual production capacity is 36,000 MT.'}]
    assert capacity_from_excerpt('Aluminium profile extrusion','tonne',rows)['value']==36000
    assert capacity_from_excerpt('Paper corrugated cartons','tonne',rows) is None
    assert not capacity_from_excerpt('Aluminium profile extrusion','barrels',rows)
    rows[0]['text']='The factory has capacity for 36,000 tonnes of inventory.'
    assert not capacity_from_excerpt('Aluminium profile extrusion','tonne',rows)


def test_engineering_fallback_keeps_quoted_equipment_comparison_provisional():
    from technology import fallback_process_options
    quote='The aluminium extrusion manufacturing process uses heated billets and extrusion presses.'
    rows=[{'id':1,'title':'Aluminium profile extrusion in Oman','text':quote}]
    found=fallback_process_options('Aluminium profile extrusion',rows)
    assert found[0]['quote']==quote and found[0]['equipment']==[]
    assert found[0]['technology_choices']==[]
    assert not fallback_process_options('Corrugated cardboard boxes',rows)


def test_official_retrieval_scope_excludes_other_hosts_and_credentials():
    from research import official_url
    assert official_url('https://www.apsr.om/public/tariffs')
    assert not official_url('https://apsr.om.example.com/tariffs')
    assert not official_url('https://user:secret@apsr.om/tariffs')
    assert not official_url('http://apsr.om/tariffs')
    assert not official_url('https://apsr.om:444/tariffs')


def test_usd_conversion_and_cited_trade_price():
    from evidence_costs import CBO_PEG, export_price_comparisons, normalize_observation

    url = ('https://wits.worldbank.org/trade/comtrade/en/country/OMN/year/2024/'
           'tradeflow/Exports/partner/ALL/product/481910')
    row = {'url': url, 'text': 'Oman exports of Cartons, boxes and cases, of corrugated paper o was $7,934.52K and quantity 8,550,640Kg.'}
    offers = export_price_comparisons('Corrugated cardboard packaging manufacture', 'tonne', [row])
    assert abs(offers[0]['value'] - 356.79) < .01
    assert offers[0]['links'] == [url, CBO_PEG]
    assert not export_price_comparisons('Aluminium profile extrusion', 'tonne', [row])
    unrelated = {'url': url.replace('481910','760120'),
                 'text': 'Oman exports of Unwrought aluminium alloys was $1,234.56K and quantity 890,000Kg.'}
    assert not export_price_comparisons('Aluminium profile extrusion', 'tonne', [unrelated])
    assert not export_price_comparisons('Corrugated packaging', 'tonne', [{**row,'url':url.replace('Exports','Imports')}])
    evidence = normalize_observation({'value':2600.8,'unit':'USD/tonne','quote':'Price is 2600.8 USD per tonne.'},
                                     'OMR/tonne', [{'url':url}])
    assert abs(evidence['value'] - 1000) < 1e-8
    assert CBO_PEG in evidence['links']


def test_mixed_periods_and_storage_are_not_annual_output():
    from evidence_costs import mass_capacity

    assert mass_capacity('Production capacity of 60 t per day of paper, about 800 t per year of waste paper.') is None
    assert mass_capacity('Annual storage capacity is 18,000 tonnes.') is None
    assert mass_capacity('Annual production capacity is 30,000 MT.') == 30000
    assert mass_capacity('Factory capacity of 30,000 tonnes per annum.') == 30000


def test_water_litres_per_kg_normalizes_to_cubic_metres_per_tonne():
    from evidence_costs import normalize, quote_number

    assert quote_number('Process water demand was 2 litres per kg of product.', 2, 'L/kg')
    assert normalize(2, 'L/kg', 'm3/tonne') == 2


def test_ranked_extraction_coverage_and_source_text():
    from evidence_selection import hydrate_passages, relevant

    rows = [
        {'id': 'E1', 'text': 'The port has 3 berths.'},
        {'id': 'E2', 'text': 'The port has 4 terminals.'},
        {'id': 'E3', 'text': 'Water supply was announced.'},
    ]
    chosen = relevant(rows, ['port', 'water'], 2)
    assert [item['id'] for item in chosen] == ['E1', 'E3']
    result = hydrate_passages({'water': {'passage_id': 'E3'}, 'unknown': {'passage_id': 'E2'}}, chosen)
    assert result == {
        'water': {'quote': 'Water supply was announced.', 'source_ids': ['E3']},
        'unknown': {},
    }


def test_search_provider_filters_unrelated_results_before_accepting_batch():
    from research import search_relevance

    query = 'corrugated cardboard production process equipment Oman site:gov.om'
    assert not search_relevance(query, 'Microsoft 365', 'Microsoft account help center')
    assert search_relevance(query, 'Corrugated packaging', 'Cardboard lines and machinery')


def test_dollar_prefixed_cost_distinguishes_total_from_specific_cost():
    from evidence_costs import quote_number

    assert quote_number('Bare equipment costs US$5.4 million.', 5_400_000, 'USD')
    assert not quote_number('Bare equipment costs $45 per tonne.', 45, 'USD')


def test_technology_rows_group_option_qualified_stage_names():
    from technology import group_stages

    rows = group_stages([
        {'stage': 'Separation – membrane', 'alternatives': [{'technology': 'Membrane'}]},
        {'stage': 'Separation – distillation', 'alternatives': [{'technology': 'Distillation'}]},
    ])
    assert rows == [{'stage':'Separation','alternatives':[
        {'technology':'Membrane'}, {'technology':'Distillation'},
    ]}]
