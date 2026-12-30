import importlib.util
import os
import re

PATH = os.path.join(os.path.dirname(__file__), "..", "dashboard", "app.py")
spec = importlib.util.spec_from_file_location("dashboard_app", PATH)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def test_summary_lists_every_method(tmp_path, monkeypatch):
    saved = tmp_path / "saved.csv"
    saved.write_text("policy,p1_outage_ms,p3_outage_ms\nbaseline_a,100,200\n")
    monkeypatch.setattr(app, "SAVED", str(saved))
    out = app.summary()
    assert [m["key"] for m in out] == list(app.METHODS)
    assert out[0]["p1"]["mean"] == 100 and out[1]["p1"] is None


def test_page_does_not_redeclare_browser_globals():
    assert not re.search(r"\b(const|let)\s+(top|window|document|location)\b", app.PAGE)
