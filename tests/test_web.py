from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "edgebench" / "web.py"


def test_streamlit_dashboard_starts():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    assert any("Edge Bench" in item.value for item in app.markdown)
    assert app.radio(key="nav").value == "🏠 Dashboard"


def test_new_run_defaults_to_hourly():
    app = AppTest.from_file(APP).run(timeout=30)
    app.radio(key="nav").set_value("🧪 New run").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key="new_timeframe").value == "1h"
    assert app.selectbox(key="new_strategy").value == "ema_cross"
    assert app.selectbox(key="new_position_mode").value == "default"
    assert app.multiselect(key="new_symbols").value == ["BTCUSDT"]


def test_settings_page_renders():
    app = AppTest.from_file(APP).run(timeout=30)
    app.radio(key="nav").set_value("⚙️ تنظیمات").run(timeout=30)
    assert not app.exception
    assert any("پیش‌فرض‌های سراسری پژوهش" in item.value for item in app.markdown)
    assert app.selectbox(key="settings_position_mode").value == "default"


def test_language_switch_english():
    app = AppTest.from_file(APP).run(timeout=30)
    app.button(key="lang_toggle").click().run(timeout=30)
    assert not app.exception
    assert any("PyBroker research" in item.value for item in app.markdown)
