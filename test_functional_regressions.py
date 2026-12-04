import pytest
from economics import calculate
from location_screen import evaluate, is_geographic_site, WEIGHTS
from estimation import derive
from technology import normalize_comparisons


def test_criteria_reject_wrong_location_and_quote():
    record = {'id': 1, 'title': 'Example Free Zone', 'text': 'Example Free Zone has a documented renewable electricity supply of 50 MW.', 'url': 'https://example.org'}
    assert evaluate('Other Free Zone', {'Energy': {'status': 'supported', 'source_id': 1, 'quote': record['text']}}, [record])['coverage'] == 0
    assert evaluate('Example Free Zone', {'Energy': {'status': 'supported', 'source_id': 1, 'quote': 'fabricated source text'}}, [record])['coverage'] == 0
    result = evaluate('Example Free Zone', {'Energy': {'status': 'SUPPORTED', 'source_ids': [1], 'quote': record['text']}}, [record])
    assert result['criteria']['Energy']['score'] == 10
    assert result['coverage'] == WEIGHTS['Energy']


def test_project_name_not_geographic_location():
    project = {'id': 1, 'title': 'Green Steel Project', 'text': 'Green Steel Project is an industrial plant under construction.', 'url': 'https://example.org'}
    site = {'id': 2, 'title': 'Sohar Free Zone', 'text': 'Sohar Free Zone is an industrial location with port access.', 'url': 'https://example.org/site'}
    assert not is_geographic_site('Green Steel Project', project)
    assert is_geographic_site('Sohar Free Zone', site)


def test_estimation_requires_evidence_and_percent_base():
    record = {'id': 1, 'text': 'The plant capital cost is OMR 2,000,000 and installation is 15 percent of capital cost.', 'url': 'https://example.org'}
    direct = {'operation': 'direct', 'inputs': [{'value': 2000000, 'source_id': 1, 'quote': record['text']}], 'basis': 'published plant cost'}
    assert derive(direct, [record], 'OMR')['value'] == 2000000
    percent = {'operation': 'percent', 'inputs': [{'value': 2000000, 'source_id': 1, 'quote': record['text']}, {'value': 15, 'source_id': 1, 'quote': record['text']}], 'basis': 'installation share'}
    assert derive(percent, [record], 'OMR')['value'] == 300000
    percent['inputs'] = percent['inputs'][:1]
    assert derive(percent, [record], 'OMR') is None


def test_technology_comparisons_require_valid_source():
    payload = {'stages': [{'stage': 'Separation', 'alternatives': [
        {'technology': 'Option A', 'maturity': 'Commercial', 'efficiency': 'reported', 'cost_basis': 'published', 'resource_needs': 'reported', 'limitations': 'reported', 'quote': 'exact evidence', 'source_ids': [1]},
        {'technology': 'Unsupported', 'quote': 'no valid source', 'source_ids': [9]}]}]}
    rows = normalize_comparisons(payload, [1])
    assert len(rows) == 1 and rows[0]['Stage'] == 'Separation'


def test_economic_engine_rejects_missing_inputs_without_zero_filling():
    with pytest.raises((KeyError, ValueError)):
        calculate({'capacity': 100})
