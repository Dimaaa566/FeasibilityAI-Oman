from streamlit.testing.v1 import AppTest

def test_name_only_research_enabled():
    app = AppTest.from_file("app.py").run(timeout=60)
    assert not app.exception
    next(w for w in app.text_input if w.label == "Project name").set_value("Calcium Carbonate Production Plant").run(timeout=60)
    assert not app.exception
    assert not next(w for w in app.button if w.label == "Research design basis with AI").disabled

def test_manual_design_mode():
    app = AppTest.from_file("app.py").run(timeout=60)
    next(w for w in app.selectbox if w.label == "Assessment type").select("Manual (research off)").run(timeout=60)
    assert not app.exception
    assert next(w for w in app.button if w.label == "Research design basis with AI").disabled
    assert any(w.label == "Operating hours per year" for w in app.number_input)
