from __future__ import annotations

from datetime import date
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


def _fake_batch():
    return {
        "batch_id": "b-test",
        "created_at": "2026-12-27T00:00:00+00:00",
        "mode": "batch_backtest",
        "strategy": "fixture_trend",
        "timeframe": "1h",
        "params": {"fast": 9, "slow": 20},
        "start": "2024-01-01",
        "end": "2024-04-01",
        "symbols": ["BTCUSDT", "NOSUCH"],
        "summary": {
            "successful": 1,
            "failed": 1,
            "profitable": 1,
            "unprofitable": 0,
            "median_profit_factor": 1.5,
        },
        "items": [
            {
                "symbol": "BTCUSDT",
                "run_id": "r-test",
                "ok": True,
                "error": None,
                "metrics": {
                    "trades": 12,
                    "net_pnl": 42.0,
                    "profit_factor": 1.5,
                    "win_rate": 0.5,
                    "expectancy": 3.5,
                    "max_drawdown_pct": 4.0,
                    "sharpe": 1.2,
                    "costs": 2.0,
                },
            },
            {
                "symbol": "NOSUCH",
                "run_id": None,
                "ok": False,
                "error": "ValueError: timeframe not available",
                "metrics": {},
            },
        ],
    }


def test_runs_page_offers_multi_symbol_view():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧾 Runs"
    app.run(timeout=30)
    assert not app.exception
    view = app.segmented_control(key="runs_view")
    assert view.value == "single"
    assert any("چندنمادی" in str(option) for option in view.options)


def test_multi_symbol_view_renders_batch_comparison(monkeypatch):
    batch = _fake_batch()
    monkeypatch.setattr("edgebench.batch.list_batches", lambda root=None: [batch])
    monkeypatch.setattr(
        "edgebench.batch.load_batch",
        lambda batch_id, root=None: batch if batch_id == "b-test" else None,
    )
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧾 Runs"
    app.session_state["runs_view"] = "multi"
    app.run(timeout=30)
    assert not app.exception
    assert any("NOSUCH" in str(frame.value.to_dict("records")) for frame in app.dataframe)
    assert all(
        "Error" not in map(str, frame.value.columns) and "خطا" not in map(str, frame.value.columns)
        for frame in app.dataframe
    )
    assert any(
        "زمان‌بندی" in item.value or "timeframe not available" in item.value for item in app.error
    )


def test_multi_symbol_open_run_switches_to_single_view(monkeypatch):
    batch = _fake_batch()
    monkeypatch.setattr("edgebench.batch.list_batches", lambda root=None: [batch])
    monkeypatch.setattr(
        "edgebench.batch.load_batch",
        lambda batch_id, root=None: batch if batch_id == "b-test" else None,
    )
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧾 Runs"
    app.session_state["runs_view"] = "multi"
    app.run(timeout=30)
    app.button(key="open_batch_run_r-test").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["runs_view"] == "single"


def test_new_run_start_date_clamps_to_symbol_minimum():
    app = AppTest.from_file(APP).run(timeout=30)
    app.session_state["nav_page"] = "🧪 New run"
    app.session_state["new_symbol"] = "BTCUSDT_PERP"
    app.session_state["new_timeframe"] = "1h"
    app.session_state["new_start"] = date(2020, 1, 1)
    app.session_state["new_end"] = date(2026, 6, 30)
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["new_start"] == date(2020, 1, 1)

    app.selectbox(key="new_symbol").set_value("ADAUSDT_PERP").run(timeout=30)
    assert not app.exception
    assert app.session_state["new_start"] == date(2020, 1, 31)
