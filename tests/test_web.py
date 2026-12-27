from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "edgebench" / "web.py"


def test_streamlit_dashboard_starts():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    assert any("Edge Bench" in item.value for item in app.markdown)


def test_new_run_defaults_to_hourly():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧪 New run"
    app.run(timeout=30)
    assert not app.exception
    assert app.selectbox(key="new_timeframe").value == "1h"
    assert app.selectbox(key="new_strategy").value
    assert app.selectbox(key="new_position_mode_fa").value == "default"
    assert app.selectbox(key="new_symbol").value == "BTCUSDT"


def test_settings_page_renders():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "⚙️ Settings"
    app.run(timeout=30)
    assert not app.exception
    assert app.selectbox(key="settings_position_mode").value == "default"


def test_language_switch_english():
    app = AppTest.from_file(APP).run(timeout=30)
    app.button(key="lang_toggle").click().run(timeout=30)
    assert not app.exception
    assert any("PyBroker research" in item.value for item in app.markdown)


def test_new_run_position_mode_options_follow_language():
    app = AppTest.from_file(APP)
    app.session_state["nav_page"] = "🧪 New run"
    app.session_state["new_position_mode_fa"] = "long_only"
    app.run(timeout=30)
    mode = app.selectbox(key="new_position_mode_fa")
    assert mode.options == [
        "هر دو (پیش‌فرض)",
        "فقط خرید",
        "فقط فروش",
    ]
    assert mode.value == "long_only"

    app.button(key="lang_toggle").click().run(timeout=30)

    assert not app.exception
    mode = app.selectbox(key="new_position_mode_en")
    assert mode.options == [
        "Both (default)",
        "Long only",
        "Short only",
    ]
    assert mode.value == "long_only"


def test_strategy_import_success_message_survives_rerun(monkeypatch):
    def fake_import_plugin_source(source, *, root):
        return {"name": "test_strategy"}

    monkeypatch.setattr("edgebench.strategies.import_plugin_source", fake_import_plugin_source)
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧩 Strategies"
    app.run(timeout=30)
    app.file_uploader[0].upload("test_strategy.py", b"valid source", "text/x-python").run(
        timeout=30
    )

    assert app.button(key="import_strategy").label == "ایمپورت استراتژی"
    app.button(key="import_strategy").click().run(timeout=30)

    assert not app.exception
    assert any("test_strategy" in item.value for item in app.success)


def test_strategy_import_failure_shows_reason(monkeypatch):
    def fake_import_plugin_source(source, *, root):
        raise ValueError("invalid strategy definition")

    monkeypatch.setattr("edgebench.strategies.import_plugin_source", fake_import_plugin_source)
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧩 Strategies"
    app.run(timeout=30)
    app.file_uploader[0].upload("broken.py", b"invalid source", "text/x-python").run(timeout=30)

    app.button(key="import_strategy").click().run(timeout=30)

    assert not app.exception
    assert any(
        "ایمپورت نشد:" in item.value
        and "ValueError" in item.value
        and "invalid strategy definition" in item.value
        for item in app.error
    )


def test_language_toggle_keeps_page():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🏠 Dashboard"
    app.run(timeout=30)
    app.button(key="lang_toggle").click().run(timeout=30)
    app.button(key="lang_toggle").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["nav_page"] == "🏠 Dashboard"


def test_batch_mode_offers_multiselect():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧪 New run"
    app.run(timeout=30)
    app.segmented_control(key="new_mode").set_value("Batch Backtest").run(timeout=30)
    assert not app.exception
    assert app.multiselect(key="new_batch_symbols").options


def test_batch_mode_requires_two_symbols(monkeypatch):
    calls = []

    def fake_batch(**kwargs):
        calls.append(kwargs)
        return "b-test", {"batch_id": "b-test", "items": []}

    monkeypatch.setattr("edgebench.batch.run_batch_backtest_job", fake_batch)
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧪 New run"
    app.run(timeout=30)
    app.segmented_control(key="new_mode").set_value("Batch Backtest").run(timeout=30)
    app.multiselect(key="new_batch_symbols").set_value(["BTCUSDT"]).run(timeout=30)
    assert not app.exception
    assert not calls
    assert any("حداقل دو نماد" in item.value for item in app.error)


def test_batch_submit_calls_batch_job_with_shared_timeframe(monkeypatch):
    calls = {}

    def fake_batch(**kwargs):
        calls.update(kwargs)
        return "b-test", {"batch_id": "b-test", "items": []}

    monkeypatch.setattr("edgebench.batch.run_batch_backtest_job", fake_batch)
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧪 New run"
    app.run(timeout=30)
    app.segmented_control(key="new_mode").set_value("Batch Backtest").run(timeout=30)
    app.multiselect(key="new_batch_symbols").set_value(["BTCUSDT", "XAUUSD"]).run(timeout=30)
    submit = next(
        button for button in app.button if button.key.startswith("FormSubmitter:new_run_form")
    )
    submit.click().run(timeout=30)
    assert not app.exception
    assert calls["symbols"] == ["BTCUSDT", "XAUUSD"]
    assert calls["timeframe"] == "1h"
    assert calls["strategy"]
