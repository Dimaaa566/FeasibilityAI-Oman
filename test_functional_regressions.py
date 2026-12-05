import pytest
from economics import calculate
from location_screen import evaluate, is_geographic_site, WEIGHTS
from estimation import derive
from technology import normalize_comparisons


def economic_fixture():
    return dict(capacity=100, utilization=1, hours=8000, years=2, equipment=1000,
        installation=0, construction=0, infrastructure=0, working_capital=0,
        contingency=0, import_share=0, raw=2, logistics=0, other=0, energy=0,
        tariff=0, water=0, water_price=0, gas=0, gas_price=0, labor=0,
        maintenance=0, land=0, overhead=0, price=10, byproduct=0, customs=0,
        vat=0, vat_recovery=0, tax=0, tax_holiday=0, debt_share=0, interest=0,
        loan_years=0, discount=.1)


def test_economic_engine_rejects_missing_inputs_without_zero_filling():
    with pytest.raises((KeyError, ValueError)):
        calculate({'capacity': 100})


def test_location_evidence_acceptance_and_rejection():
    source = {'id': 1, 'title': 'Example Free Zone', 'text': 'Example Free Zone has a documented renewable electricity supply of 50 MW.', 'url': 'https://example.org'}
    good = evaluate('Example Free Zone', {'energy': {'status': 'SUPPORTED', 'source_ids': [1], 'quote': source['text'], 'basis': 'published utility statement'}}, [source])
    assert good['criteria']['Energy']['score'] == 10
    assert good['coverage'] == WEIGHTS['Energy']
    assert evaluate('Other Free Zone', {'Energy': {'status': 'supported', 'source_id': 1, 'quote': source['text']}}, [source])['coverage'] == 0
    assert evaluate('Example Free Zone', {'Energy': {'status': 'supported', 'source_id': 1, 'quote': 'invented excerpt'}}, [source])['coverage'] == 0


def test_project_name_is_not_a_geographical_location():
    project = {'id': 1, 'title': 'Green Steel Project', 'text': 'Green Steel Project is an industrial plant under construction.', 'url': 'https://example.org'}
    site = {'id': 2, 'title': 'Sohar Free Zone', 'text': 'Sohar Free Zone is a geographic industrial location with port access.', 'url': 'https://example.org/site'}
    assert not is_geographic_site('Green Steel Project', project)
    assert is_geographic_site('Sohar Free Zone', site)


def test_estimation_requires_evidence_and_percent_base():
    source = {'id': 1, 'text': 'The plant capital cost is OMR 2,000,000 and installation is 15 percent of capital cost.', 'url': 'https://example.org'}
    direct = {'operation': 'direct', 'inputs': [{'value': 2000000, 'source_id': 1, 'quote': source['text']}], 'basis': 'published plant cost'}
    assert derive(direct, [source], 'OMR')['value'] == 2000000
    percent = {'operation': 'percent', 'inputs': [{'value': 2000000, 'source_id': 1, 'quote': source['text']}, {'value': 15, 'source_id': 1, 'quote': source['text']}], 'basis': 'installation share'}
    assert derive(percent, [source], 'OMR')['value'] == 300000
    assert derive({'operation': 'percent', 'inputs': percent['inputs'][:1]}, [source], 'OMR') is None


def test_technology_comparisons_require_valid_source():
    payload = {'stages': [{'stage': 'Separation', 'alternatives': [
        {'technology': 'Option A', 'maturity': 'Commercial', 'efficiency': 'reported', 'cost_basis': 'published', 'resource_needs': 'reported', 'limitations': 'reported', 'quote': 'exact evidence', 'source_ids': [1]},
        {'technology': 'Unsupported', 'quote': 'no valid source', 'source_ids': [9]}]}]}
    rows = normalize_comparisons(payload, [1])
    assert len(rows) == 1 and rows[0]['Stage'] == 'Separation'


def test_429_bounded_retry(monkeypatch, tmp_path):
    import cloud_ai
    class Response:
        def __init__(self, status): self.status_code=status; self.headers={'Retry-After':'0'}; self.ok=status == 200
        def json(self): return {'choices': [{'message': {'content': 'ok'}}]}
    calls=[]
    def post(*args, **kwargs):
        calls.append(1)
        return Response(429 if len(calls) == 1 else 200)
    monkeypatch.setattr(cloud_ai, 'configuration', lambda: ('key', 'model', 'https://example.test/v1'))
    monkeypatch.setattr(cloud_ai.requests, 'post', post)
    monkeypatch.setattr(cloud_ai.time, 'sleep', lambda *_: None)
    monkeypatch.setattr(cloud_ai.random, 'uniform', lambda *_: 0)
    monkeypatch.setattr(cloud_ai, 'cached', lambda namespace, key, fn: fn())
    assert cloud_ai._complete('prompt') == 'ok'
    assert len(calls) == 2


def test_ai_cache_key_includes_model_and_json_mode(monkeypatch):
    import cloud_ai
    calls=[]
    monkeypatch.setattr(cloud_ai, 'configuration', lambda: ('key', 'model-a', 'https://example.test/v1'))
    monkeypatch.setattr(cloud_ai, 'cached', lambda namespace, key, fn: (calls.append(key), fn())[1])
    monkeypatch.setattr(cloud_ai, '_complete_uncached', lambda prompt, mode: 'result')
    cloud_ai._complete('same', False)
    cloud_ai._complete('same', True)
    assert calls[0] != calls[1]


def test_nested_location_alias_schema():
    from location_screen import normalize_assessment
    r={'id':17,'title':'Special Economic Zone at Duqm','text':'Special Economic Zone at Duqm has a documented electricity supply.'}
    payload={'results':{'Duqm':{'scores':{'electricity':{'rating':'available','sources':['[17]'],'excerpt':r['text']}}}}}
    result=evaluate('Special Economic Zone at Duqm',normalize_assessment(payload,'Special Economic Zone at Duqm'),[r])
    assert result['criteria']['Energy']['score']==10
    assert result['criteria']['Water']['diagnostic']=='Criterion absent from AI response'


def test_json_mode_retries_provider_schema_error_without_accepting_unvalidated_json(monkeypatch):
    import cloud_ai

    class Response:
        def __init__(self, status, data):
            self.status_code = status
            self.ok = status == 200
            self.data = data

        def json(self):
            return self.data

    requests = []

    def post(*args, **kwargs):
        requests.append(dict(kwargs['json']))
        if len(requests) == 1:
            return Response(400, {'error': {'code': 'json_validate_failed'}})
        return Response(200, {'choices': [{'message': {'content': '{"ok": true}'}}]})

    monkeypatch.setattr(cloud_ai, 'configuration', lambda: ('key', 'model', 'https://example.test/v1'))
    monkeypatch.setattr(cloud_ai.requests, 'post', post)
    assert cloud_ai.parse_object(cloud_ai._complete_uncached('Return a JSON object.', True)) == {'ok': True}
    assert 'response_format' in requests[0]
    assert 'response_format' not in requests[1]


def test_groq_falls_through_model_quota_on_the_existing_connection(monkeypatch):
    import cloud_ai

    class Response:
        def __init__(self, status):
            self.status_code=status
            self.ok=status==200
            self.headers={'Retry-After':'60'}

        def json(self):
            return {'choices':[{'message':{'content':'{"ok":true}'}}]}

    called=[]
    def post(url, *, headers, json, timeout):
        assert url=='https://api.groq.com/openai/v1/chat/completions'
        called.append(json['model'])
        return Response(429 if json['model']=='configured' else 200)

    monkeypatch.setattr(cloud_ai,'configuration',lambda:('key','configured','https://api.groq.com/openai/v1'))
    monkeypatch.setattr(cloud_ai,'_MODEL_COOLDOWN',{})
    monkeypatch.setattr(cloud_ai.requests,'post',post)
    assert cloud_ai.parse_object(cloud_ai._complete_uncached('JSON object',True))=={'ok':True}
    assert called==['configured','openai/gpt-oss-20b']
    cloud_ai._complete_uncached('Next JSON object',True)
    assert called==['configured','openai/gpt-oss-20b','openai/gpt-oss-20b']
