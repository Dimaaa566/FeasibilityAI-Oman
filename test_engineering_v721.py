"""Simulated Groq boundary, real suitability, evidence screening and ranking."""
import pytest
from engineering_research import suggest, commercial, paths
from engineering_screen import limits, route_error, conflict
from process_design import rank, seed
from test_engineering_v72 import context

PROJECTS=['Calcium carbonate from marble ground','Green ammonia production',
          'Cold pressed flaxseed oil','Copper billet extrusion','Talc grinding']
ROWS=[dict(id=1,title='Test only',text='Simulated technical abstract')]


@pytest.mark.parametrize('name',PROJECTS)
def test_model_ids_and_valid_project_numbers(name):
    ctx=context(name)
    stages=rank(seed(ctx),ctx)
    assert stages
    def model(prompt,rows):
        assert name in prompt and rows
        return dict(selections={f'S{i}':f'S{i}T1' for i in range(1,len(stages)+1)},
                    reason='Feedstock and grade require control at 50,000 tonnes/year.')
    result,reason,ai=suggest(ctx,dict(stages=stages,sources=ROWS),model)
    assert ai and set(result)==set(stages)
    assert all(f'{stage} — {technology}:' in reason for stage,technology in result.items())
    assert 'Feedstock and grade require control' not in reason
    assert all(s in reason for s in stages)


def test_hard_limits_precede_score_and_repair_disallowed_pick():
    ctx=context(PROJECTS[0])
    ctx['specification']='no compressed air, d97 <= 10 microns'
    stages=seed(ctx)
    high=dict(stages['Grinding'][0],classes='1113311')
    limits(high,'Ball milling maximum line capacity is 8000 kg/h.',ctx)
    assert high['max_rate']==8
    coarse=dict(high)
    coarse.pop('max_rate')
    limits(coarse,'Ball milling minimum D97 is 20 microns.',ctx)
    assert conflict(coarse,ctx)
    assert conflict(stages['Powder recovery'][0],ctx)
    groups=rank({'Grinding':[high,stages['Grinding'][1]]},ctx)
    assert groups['Grinding'][1]==high
    def model(prompt,rows):
        assert 'Ball milling' not in prompt
        return dict(selections={'Grinding':'Ball milling' if 'invalid_option' not in prompt else 'vertical roller MILLING'})
    result,_,ok=suggest(ctx,dict(stages=groups,sources=ROWS),model)
    assert ok and result['Grinding']=='Vertical roller milling'


def test_incompatible_pair_rejected_for_model_and_fallback():
    ctx=context('Clay brick manufacturing')
    stages=seed(ctx)
    groups={s:stages[s] for s in ('Drying','Firing')}
    invalid={s:v[i] for i,(s,v) in enumerate(groups.items())}
    assert route_error(invalid,ctx)
    result,_,ok=suggest(ctx,dict(stages=groups,sources=ROWS),
                        lambda *_:dict(selections={'S1':'S1T1','S2':'S2T2'}))
    assert not ok and result!={s:o['name'] for s,o in invalid.items()}
    blocked={s:[v] for s,v in invalid.items()}
    assert not paths(blocked,ctx)
    assert not suggest(ctx,dict(stages=blocked,sources=ROWS),None)[0]
    ctx['specification']='continuous operation only'
    assert conflict(invalid['Firing'],ctx)


@pytest.mark.parametrize('error,label',[(RuntimeError('HTTP 401 secret'),'authentication'),
 (RuntimeError('HTTP 429 secret'),'rate_limit'),(ValueError('secret'),'json_parse'),
 (RuntimeError('invalid completion secret'),'completion_envelope')])
def test_failure_categories_safe_logs(error,label,caplog):
    ctx=context(PROJECTS[0])
    def fail(*args):
        raise error
    result,_,ok=suggest(ctx,dict(stages=seed(ctx),sources=ROWS),fail)
    assert result and not ok and label in caplog.text and 'secret' not in caplog.text


def test_missing_evidence_and_unsupported_maturity(caplog):
    ctx=context(PROJECTS[0])
    assert not suggest(ctx,dict(stages=seed(ctx),sources=[]),None)[2]
    assert 'missing_evidence' in caplog.text
    row=dict(title='Ball milling',kind='Crossref abstract',text='Ball milling is not commercially available.')
    assert not commercial('Ball milling',row)
    row['text']='Ball milling is used in commercial production.'
    assert commercial('Ball milling',row)
    assert not commercial('Ball milling',dict(row,kind='Search excerpt'))


def test_approved_single_line_and_supplier_data():
    ctx=context(PROJECTS[0])
    option=seed(ctx)['Grinding'][0]
    ctx['specification']='Single line only'
    assert conflict(dict(option,rating=5),ctx)
    ctx['specification']='Ball milling maximum line throughput: 8 t/h'
    assert conflict(option,ctx)
    assert not conflict(seed(ctx)['Grinding'][1],ctx)
    ctx['specification']=''
    assert not conflict(dict(option,rating=5),ctx)


def test_unapproved_quantity_does_not_replace_valid_ai_selection():
    ctx=context(PROJECTS[0])
    result,why,ai=suggest(ctx,dict(stages={'Grinding':seed(ctx)['Grinding']},sources=ROWS),
        lambda *_:dict(selections={'S1':'S1T2'},reason='This system costs 50000 USD.'))
    assert ai and result['Grinding']=='Vertical roller milling' and 'USD' not in why
