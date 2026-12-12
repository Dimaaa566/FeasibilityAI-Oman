import research
import ddgs

def test_capacity_queries_are_unit_neutral():
    queries = research._queries("Industrial glass bottle manufacturing", "commercial plant annual production capacity")
    assert all("tonnes" not in q for q in queries)
    assert all("glass bottle" in q for q in queries)

def test_parallel_provider_fallback(monkeypatch):
    class Search:
        def __init__(self, **kwargs):
            pass
        def text(self, q, **kwargs):
            if kwargs["backend"] != "brave":
                raise RuntimeError("simulated provider failure")
            return [{"title":"Marble calcium carbonate", "href":"https://example.org", "body":"Marble calcium carbonate production capacity"}]
    monkeypatch.setattr(ddgs, "DDGS", Search)
    assert research._web("marble calcium carbonate")[0]["title"] == "Marble calcium carbonate"
