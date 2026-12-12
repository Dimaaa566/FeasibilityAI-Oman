import json
import pytest
from streamlit.testing.v1 import AppTest

import cache_store
import cloud_ai
import research
from design_research import design_observation
from economics import calculate
from test_feasibility import fixture


def launch():
    app = AppTest.from_file('app.py',default_timeout=30).run()
    assert not app.exception
    return app


@pytest.mark.parametrize('product,capacity', [('Calcium carbonate', 61500), ('Foamed glass', 23900)])
def test_research_and_reopen(monkeypatch, tmp_path, product, capacity):
    monkeypatch.setattr(cache_store, 'DB', tmp_path / 'cache.db')
    calls = []
    def collect(project, extra):
        calls.append(extra)
        return [dict(title=product, url='https://example.org/plant', kind='fixture',
                     text=f'{product} production capacity is {capacity:,} tonnes per year. '
                          'Scheduled operation is 7,920 hours per year. Plant life is 22 years.')], []
    def complete(prompt, json_mode):
        assert product in prompt and f'{capacity:,}' in prompt
        def observation(value, unit):
            return dict(value=value, unit=unit, basis='Plant study', passage_id=1)
        return json.dumps(dict(product=product, sector='Materials', unit='tonne',
                               overview=f'Manufactures {product} for construction.',
                               capacity=observation(capacity, 'tonne/year'),
                               hours=observation(7920, 'hours/year'), years=observation(22, 'years')))
    monkeypatch.setattr(research, 'collect', collect)
    monkeypatch.setattr(cloud_ai, 'complete', complete)
    for i in range(2):
        app = launch()
        if i:
            app.session_state['sources'] = [dict(id=1, title='Other', kind='fixture', url='https://example.org/other', text='Other')]
        app.text_input(key='definition_name').set_value(product+' production').run()
        next(b for b in app.button if b.label=='Research project with AI').click().run()
        assert not app.exception
        assert len(calls)==3
        assert product in app.session_state['definition_overview']
        assert [app.session_state['definition_'+k] for k in ('capacity','hours','years')]==[capacity,7920,22]
        assert app.session_state['definition_recommendations']['values']['hours']['source_ids']==[i+1]


def test_conversion_edits_survive_reruns():
    app=launch()
    app.number_input(key='definition_capacity').set_value(52.)
    app.number_input(key='definition_hours').set_value(7200.)
    app.number_input(key='definition_years').set_value(20).run()
    app.selectbox(key='capacity_display_unit_tonne').select('kg')
    app.selectbox(key='definition_display_hours').select('days/year')
    app.selectbox(key='definition_display_years').select('months').run()
    assert not app.exception
    for key, expected, updated in [('capacity_converted_tonne_kg',52000,61000.),
                                    ('hours_converted_hours/year_days/year',300,320.)]:
        widget=app.number_input(key=key)
        assert widget.value==expected
        widget.set_value(updated)
    months=app.selectbox(key='years_converted_years_months')
    assert months.value==240
    months.select(288).run()
    app.selectbox(key='capacity_display_unit_tonne').select('tonne')
    app.selectbox(key='definition_display_hours').select('hours/year')
    app.selectbox(key='definition_display_years').select('years').run()
    assert not app.exception
    assert [app.number_input(key='definition_'+k).value for k in ('capacity','hours','years')]==[61,7680,24]


def test_unrelated_numbers_rejected():
    source=dict(id=4,title='Glass',url='https://example.org',text='Plant life is unknown. Loan term is 20 years.')
    assert not design_observation('years',dict(value=20,unit='years',basis='test'),'years',[source],'Glass')


def test_utilization_scenario():
    full,_=calculate(fixture())
    half,rows=calculate(dict(fixture(),utilization=.5))
    for key in ('Annual output','Annual revenue (OMR)','Annual variable OPEX (OMR)'):
        assert half[key]==full[key]/2
    for key in ('Annual fixed OPEX (OMR)','TCI (OMR)'):
        assert half[key]==full[key]
    for key in ('NPV, project (OMR)','Equity NPV (OMR)','IRR, project (%)','ROI, year 1 project (%)'):
        assert half[key]<full[key]
    for key in ('LCOP (OMR/unit)','MSP, NPV=0 (OMR/unit)','Unit production cost (OMR/unit)'):
        assert half[key]>full[key]
    assert all(row['project_cash']==row['equity_cash']==300 for row in rows)


def test_economic_edit_and_approval():
    app=launch()
    assert not any(w.label=='Capacity utilization (%)' for w in app.number_input)
    app.session_state['step']=5
    app.session_state['a']=fixture()
    app.session_state['capacity']=100
    app.session_state['project']='Glass'
    app.session_state['done']={'market_matrix':{'stale':True},'sensitivity':{'stale':True}}
    app.run(timeout=30)
    assert not app.exception
    control, = [w for w in app.number_input if w.label=='Capacity utilization (%)']
    control.set_value(50.).run(timeout=30)
    assert not app.exception
    assert any('Actual annual production: 50.00' in c.value for c in app.caption)
    assert app.session_state['a']['utilization']==1
    next(b for b in app.button if b.label=='Approve live economic assumptions').click().run(timeout=30)
    assert not app.exception
    assert app.session_state['a']['utilization']==.5
    assert not {'market_matrix','sensitivity'}.intersection(app.session_state['done'])


def test_input_mass_and_conceptual_output_are_distinct():
    from evidence_costs import capacity_from_excerpt
    row=dict(id=1,title='Recovered polymer',url='https://example.org',
             text='Annual capacity of 28,000 MT of waste packaging. Recovered polymer (RP) is the product. A conceptual 9,800 t/y RP production case was evaluated.')
    result=capacity_from_excerpt('Recovered polymer','tonne',[row])
    assert result['value']==9800 and 'Conceptual' in result['basis']
