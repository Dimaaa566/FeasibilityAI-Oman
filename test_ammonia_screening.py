import json
from pathlib import Path

from ammonia_screening import applies, costs, locations
from economics import calculate
from evidence_costs import mass_capacity


def test_ammonia_basis_keeps_consistent_cost_scope_and_approval_status():
    references=json.loads(Path('oman_sources.json').read_text())
    rows=costs(300_000,references)
    assert applies('New green ammonia production plant Oman','tonne')
    assert not applies('Green ammonia cracking project','tonne')
    assert rows['equipment']['status'].startswith('Hypothetical')
    assert rows['gas']['value']==0 and 'not applicable' in rows['gas']['status']
    values={key:row['value'] for key,row in rows.items()}
    values.update(capacity=300_000,tax=.15,vat=.05)
    metrics,cashflows=calculate(values)
    assert metrics['Annual output']==255_000
    assert len(cashflows)==25
    assert not any(row['eligible'] for row in locations()['sites'])


def test_capacity_compact_units():
    assert mass_capacity('The proposed production capacity is 400 ktpa of ammonia.')==400_000
    assert mass_capacity('The published capacity is 1.2 Mt/year of product.')==1_200_000
