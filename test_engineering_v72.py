"""Simulation at provider boundaries; financial calculations and UI use production code."""
import json
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

import cache_store
import cloud_ai
import engineering_research as research
from economics import calculate
from investment_preview import cost_breakdown
from investment_scenario import preliminary_scenario
from process_design import seed, rank, matrix, design_package, design_context, WEIGHTS
from test_feasibility import fixture

PROJECTS=['Ground calcium carbonate production from marble','Green ammonia production',
          'Aluminium extrusion','Clay brick manufacturing','Cold pressed sesame oil']


def definition(project):
    return dict(name=project,product=project,unit='tonne',sector='Manufacturing',
                approved_inputs={k:dict(value=v,status='User approved',basis='Test design',links=[])
                                 for k,v in dict(capacity=50000.,hours=5000.,utilization=.8,years=20).items()})


def context(project):
    return design_context(definition(project),{'channel':'Export'},'Sohar')


@pytest.mark.parametrize('project',PROJECTS)
def test_stages_scores_bfd_and_line_handoff(project):
    ctx=context(project)
    stages=rank(seed(ctx),ctx)
    assert len(stages)>=3 and sum(WEIGHTS.values())==100
    for opts in stages.values():
        for o in opts:
            row=matrix(o,ctx)
            assert 0<row['Score / 10']<=10 and len(row)==10
            assert all(v and 'unknown' not in str(v).lower() for v in row.values())
    chosen={s:opts[0] for s,opts in stages.items()}
    data={s:dict(power=15.,rating=6.,price=10000.) for s in stages}
    package=design_package(ctx,chosen,dict(packages=data,complete_power=True,complete_price=True),'Full supplier basis')
    assert all(o['name'] in package['bfd'] for o in chosen.values())
    assert len(package['equipment'])==len(package['stage_table'])==len(stages)
    assert all(m['count']==2 for m in package['equipment_schedule'])
    values={k:v['value'] for k,v in package['engineering_transfer'].items()}
    assert values['energy']==pytest.approx(3*len(stages))
    assert values['equipment']==20000*len(stages)
    inputs={**fixture(),**values,'engineering':0.,'land_capital':0.,'waste':0.,'capacity':50000,'utilization':.8,'tariff':.025,'years':20}
    cap,op=cost_breakdown({k:{'value':v} for k,v in inputs.items()})
    results,_=calculate(inputs)
    assert op['lines']['Electricity']==pytest.approx(40000*values['energy']*.025)
    assert results['TCI (OMR)']==cap['total']==values['equipment']
    assert len(research.paths(stages,ctx))>1


@pytest.mark.parametrize('project', [PROJECTS[1],PROJECTS[3]])
def test_published_scope_compatible_with_investment_and_economics(project):
    ctx=context(project)
    choices={s:v[0] for s,v in rank(seed(ctx),ctx).items()}
    route=design_package(ctx,choices,{},'Screening')
    refs=json.loads(Path('oman_sources.json').read_text())
    basis={**definition(project)['approved_inputs'],**route['engineering_transfer'],'tax':{'value':.15},'vat':{'value':.05}}
    proposed={**preliminary_scenario(project,route,'Sohar','tonne',basis,refs,{}),**basis}
    cap,op=cost_breakdown(proposed)
    assert not cap['pending'] and not op['pending']
    metrics,_=calculate({k:v['value'] for k,v in proposed.items()})
    assert metrics['Annual output']==40000
    assert metrics['TCI (OMR)']==pytest.approx(cap['total'])
    assert metrics['Annual variable OPEX (OMR)']+metrics['Annual fixed OPEX (OMR)']==pytest.approx(op['total'])


def test_specification_changes_process_and_counts():
    ctx=context(PROJECTS[2])
    assert 'Age hardening' not in seed(ctx)
    assert 'Age hardening' in seed({**ctx,'specification':'T6 extrusion'})
    assert 'Packaging' in seed({**ctx,'market':{'scope':'packaged export'}})
    assert 'Packaging' not in seed(ctx)


def test_novel_duty_requires_equipment_and_a_matching_technology(monkeypatch):
    ctx=context('Salt recovery from brine')
    ctx['feed']=['brine']
    sample=dict(name='Vacuum evaporation',equipment='Vacuum evaporator',resources='Steam',quality='Controls purity',
                impact='Waste heat',scale='Multiple effects',classes='2323322')
    options=[sample,dict(sample,name='Fresh lime'),dict(sample,name='Brine'),dict(sample,name='Imaginary distillation')]
    rows=[dict(id=1,title='Salt recovery',url='https://example.org/plant',kind='fixture',
               text='Vacuum evaporation is used in a commercial plant for salt recovery.')]
    monkeypatch.setattr(research,'query',lambda *args:(rows,[]))
    def model(prompt,records):
        return {'stages':[dict(stage='Concentration',purpose='Remove water for recovery',technologies=options)]}
    study=research.discover(ctx,model,lambda rows,errors:rows)
    assert [o['name'] for o in study['stages']['Concentration']]==['Vacuum evaporation']
    assert study['stages']['Concentration'][0]['passage']==1
    invalid=research.suggest(ctx,study,lambda *a:dict(selections={'Concentration':'Brine'},reason='Wrong duty'))
    assert not invalid[2] and invalid[0]['Concentration']=='Vacuum evaporation'


def test_suggestion_override_approval_and_investment_screen(monkeypatch,tmp_path):
    monkeypatch.setattr(cache_store,'DB',tmp_path/'cache.db')
    project=PROJECTS[0]
    sources=[dict(id=1,title='Grinding process',text='Ball milling and vertical roller milling are alternative grinding processes.',
                  kind='fixture',url='https://example.org/grinding')]
    monkeypatch.setattr(research,'query',lambda *args:(sources,[]))
    choices={s:opts[0]['name'] for s,opts in seed(context(project)).items()}
    def model(prompt,json_mode):
        if 'Select one coherent' in prompt:
            return json.dumps(dict(selections=choices,reason='Ball milling allows product size adjustment.'))
        return '{}'
    monkeypatch.setattr(cloud_ai,'complete',model)
    app=AppTest.from_file('app.py',default_timeout=30)
    state=app.session_state
    for key,val in dict(step=3,project=project,unit='tonne',capacity=50000.,project_definition=definition(project),
                        manual=False,site='Sohar',done={'investment_review':{'stale':True}}).items():
        state[key]=val
    def button(label):
        return next(w for w in app.button if w.label==label)
    app.run()
    assert not app.exception
    button('Suggest using AI').click().run()
    assert not app.exception
    grinding=next(w for w in app.selectbox if w.label.endswith('· Grinding'))
    assert grinding.value=='Ball milling'
    grinding.select('Vertical roller milling').run()
    assert button('Approve engineering assessment').disabled
    next(w for w in app.number_input if w.label.startswith('Total line electricity')).set_value(56.)
    next(w for w in app.number_input if w.label.startswith('Bare equipment for')).set_value(456000.)
    for w in app.checkbox:
        if w.label.startswith('Approve '):w.check()
    app.run()
    button('Approve engineering assessment').click().run()
    assert not app.exception
    route=state['done']['engineering']['selected_route']
    assert 'Vertical roller milling' in route['bfd'] and 'Ball milling' not in route['bfd']
    assert 'investment_review' not in state['done']
    monkeypatch.setattr('research.collect',lambda *a,**kw:([],[]))
    monkeypatch.setattr('research.trade_report_excerpts',lambda *a:[])
    button('Continue to Investment Estimation').click().run()
    assert not app.exception and state['step']==4
    actual=state['done']['investment_v588']
    assert actual['equipment']['value']==456000 and actual['energy']['value']==56


def test_comparator_numbers_are_scoped_and_converted():
    rows=[dict(url='https://example.org/equipment',text=(
        'Ball milling specific energy consumption was 32 kWh/t. Ball milling equipment cost was 26008 USD. '
        'Ball milling operating cost was 12 OMR/t. Crusher operating cost was 1 OMR/t.'))]
    verified=research.observations('Ball milling',rows,'tonne')
    assert verified['Energy efficiency']['value']==32
    assert verified['Capital cost']['value']==pytest.approx(10000)
    assert verified['Operating cost']['value']==12
    assert not research.observations('Air classification',rows,'tonne')


def test_partial_quotes_cannot_be_transferred_as_plant_totals():
    ctx=context(PROJECTS[0])
    selected={k:v[0] for k,v in seed(ctx).items()}
    route=design_package(ctx,selected,{'packages':{'Grinding':{'price':3000,'power':320}},
                                       'complete_price':True,'complete_power':True},'Partial quote')
    assert not {'energy','equipment'}.intersection(route['engineering_transfer'])


def test_approved_installation_reference_and_scoped_price(monkeypatch):
    ctx=context(PROJECTS[0])
    case=dict(id=8,title='Mineral plant ball mill installation',text='Line capacity: 3 t/h',
              kind='Industrial installation — publisher page',url='https://example.org/mill')
    monkeypatch.setattr(research,'query',lambda *args:([],[]))
    study=research.discover(ctx,lambda *args:{},lambda *args:[],approved_sources=[case])
    opt=study['stages']['Grinding'][0]
    assert opt['name']=='Ball milling' and opt['passage']==8
    assert 'Commercial installation' in opt['trl']
    assert not research.observations('Ball milling',[dict(case,text='Ball milling equipment cost was 140 USD/kW.')],'tonne')
