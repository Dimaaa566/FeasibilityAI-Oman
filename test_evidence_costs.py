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
    assert not normalize_observation({'value':10,'unit':'USD/kg','quote':'USD 10 per kg'},'OMR/tonne',SOURCE)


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
