"""Tests de humo de la app didáctica (Streamlit 1.65 + SDV 2.x)."""
import tomllib
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app.py"


def test_tema_tiene_modo_claro_y_oscuro():
    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["primaryColor"] == "#4f46e5"
    assert cfg["theme"]["dark"]["primaryColor"] == "#a5b4fc"
    assert cfg["theme"]["light"]["sidebar"]["backgroundColor"] == "#f5f7ff"


def _claves(diccionario, prefijo=""):
    """Aplana un TOML anidado en claves tipo 'theme.light.primaryColor'."""
    for clave, valor in diccionario.items():
        ruta = f"{prefijo}{clave}"
        if isinstance(valor, dict):
            yield from _claves(valor, f"{ruta}.")
        else:
            yield ruta


def test_todas_las_claves_del_tema_son_validas():
    from streamlit import config

    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    validas = set(config.get_config_options())
    invalidas = [clave for clave in _claves(cfg) if clave not in validas]
    assert invalidas == []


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


def test_paso_3_entrena_y_genera_filas_exactas():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.number_input, "num_filas").set_value(500)
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert len(at.session_state["sintetico"]) == 500


def test_tvae_entrena_y_genera():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.selectbox, "sel_modelo").set_value("TVAE")
    at.run()
    _el(at.number_input, "num_filas").set_value(50)
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert at.session_state["sintetico"] is not None, [e.value for e in at.error]


def test_modelo_generativo_expone_epocas():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.selectbox, "sel_modelo").set_value("CTGAN")
    at.run()
    assert not at.exception
    assert _el(at.slider, "slider_epocas").value == 15


def test_dataset_vacio_muestra_error_sin_traceback():
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.session_state["df"] = pd.DataFrame({"a": [], "b": []})
    at.session_state["tabla"] = "datos"
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert any("No pude generar" in e.value for e in at.error)


def test_paso_4_muestra_metricas_y_descarga():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert len(at.metric) == 3
    assert len(at.download_button) == 1


def test_sin_datos_no_hay_evaluacion():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception
    assert len(at.metric) == 0
    assert at.session_state["sintetico"] is None


def test_nulos_en_columna_numerica_no_rompen_metricas():
    df = pd.DataFrame(
        {"precio": [1.0, 2.0, float("nan"), 4.0] * 50, "ciudad": ["a", "b"] * 100}
    )
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.session_state["df"] = df
    at.session_state["tabla"] = "datos"
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert len(at.metric) == 3
