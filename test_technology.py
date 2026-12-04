import json
import pytest
from technology import normalize_comparisons


def test_multiple_technology_options_are_flattened():
    data = {'stages': [{'stage': 'Conversion', 'alternatives': [
        {'technology': 'Route A', 'maturity': 'commercial', 'efficiency': 'source states 80%', 'cost_basis': 'reported', 'resource_needs': 'reported', 'limitations': 'reported', 'quote': 'verbatim source excerpt', 'source_ids': [1]},
        {'technology': 'Route B', 'maturity': 'pilot', 'efficiency': 'unknown', 'cost_basis': 'unknown', 'resource_needs': 'reported', 'limitations': 'reported', 'quote': 'another exact excerpt', 'source_ids': [2]}]}]}
    rows = normalize_comparisons(data, [1, 2])
    assert len(rows) == 2
    assert {row['Technology'] for row in rows} == {'Route A', 'Route B'}


def test_invalid_technology_payload_returns_no_rows():
    assert normalize_comparisons({'stages': 'not-a-list'}, [1]) == []
