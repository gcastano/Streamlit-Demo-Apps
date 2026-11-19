"""Tests de humo de la app didáctica (Streamlit 1.65 + SDV 2.x)."""
import tomllib
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app.py"


def test_tema_tiene_modo_claro_y_oscuro():
    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["primaryColor"] == "#4f46e5"
    assert cfg["theme"]["dark"]["primaryColor"] == "#a5b4fc"
    assert cfg["theme"]["light"]["sidebar"]["backgroundColor"] == "#f5f7ff"


def _el(elementos, key):
    return next(e for e in elementos if e.key == key)


def test_paso_1_demo_carga_datos_y_metadata():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception
    _el(at.button, "btn_demo").click()
    at.run()
    assert not at.exception
    assert len(at.session_state["df"]) == 200
    assert at.session_state["tabla"] == "hoteles"
    assert at.session_state["metadata"] is not None


def test_corrector_de_tipo_actualiza_sdtype():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.selectbox, "sel_columna").set_value("estrellas")
    _el(at.selectbox, "sel_sdtype").set_value("categorical")
    _el(at.button, "btn_aplicar").click()
    at.run()
    assert not at.exception
    columnas = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]
    assert columnas["estrellas"]["sdtype"] == "categorical"
