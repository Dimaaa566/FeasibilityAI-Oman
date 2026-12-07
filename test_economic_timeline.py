import pytest
from economics import calculate, cashflow_timeline
from test_feasibility import fixture


def test_timeline_reconciles_construction_financing_and_terminal_working_capital():
    data={**fixture(),'working_capital':200,'debt_share':.5,'loan_years':2,
          'interest':.1,'tax':.15,'discount':.1}
    metrics, rows=calculate(data)
    timeline=cashflow_timeline(metrics,rows)
    assert [r['year'] for r in timeline]==[0,1,2]
    assert timeline[0]['project_cash']==-1200
    assert timeline[0]['equity_cash']==-600
    payment=600*.1/(1-1.1**-2)
    outstanding=600
    project=[-1200]
    equity=[-600]
    for year,row in enumerate(rows,1):
        interest=outstanding*.1
        principal=payment-interest
        outstanding-=principal
        recovery=200 if year==2 else 0
        project.append(700-200*.15+recovery)
        equity.append(700-max(200-interest,0)*.15-payment+recovery)
        assert row['working_capital_recovery']==recovery
        assert row['gross_operating_surplus']==700
        assert row['principal']==pytest.approx(principal)
        assert row['project_cash']==pytest.approx(project[-1])
        assert row['equity_cash']==pytest.approx(equity[-1])
    assert timeline[-1]['cumulative_equity']==pytest.approx(sum(equity))
    assert metrics['NPV, project (OMR)']==pytest.approx(sum(v/1.1**i for i,v in enumerate(project)))
