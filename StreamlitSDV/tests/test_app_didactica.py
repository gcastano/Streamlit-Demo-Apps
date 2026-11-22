"""Tests de humo de la app didáctica (Streamlit 1.65 + SDV 2.x)."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from unittest.mock import patch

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


def test_paso_3_entrena_y_genera_filas_exactas():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    _el(at.number_input, "num_filas").set_value(500)
    _el(at.button, "btn_generar").click()
    at.run()
    assert not at.exception
    assert len(at.session_state["sintetico"]) == 500


def test_tvae_entrena_y_genera():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.selectbox, "sel_modelo").set_value("TVAE")
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    _el(at.number_input, "num_filas").set_value(50)
    _el(at.button, "btn_generar").click()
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
    assert any("No pude entrenar" in e.value for e in at.error)


def test_paso_4_muestra_metricas_y_descarga():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    _el(at.button, "btn_generar").click()
    at.run()
    assert not at.exception
    assert len(at.metric) == 3
    assert len(at.download_button) == 1


def test_sin_datos_no_hay_evaluacion():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception
    assert len(at.metric) == 0
    assert at.session_state["sintetico"] is None


def test_arranque_no_importa_sdv():
    """El primer pintado no espera a torch: SDV se importa recién al usarlo."""
    codigo = (
        "import sys\n"
        "from streamlit.testing.v1 import AppTest\n"
        f"AppTest.from_file({str(APP)!r}, default_timeout=180).run()\n"
        "print('SDV_IMPORTADO' if 'sdv' in sys.modules else 'SDV_DIFERIDO')\n"
    )
    salida = subprocess.run([sys.executable, "-c", codigo], cwd=str(RAIZ),
                            capture_output=True, text=True, timeout=300)
    assert salida.returncode == 0, salida.stderr
    assert "SDV_DIFERIDO" in salida.stdout, salida.stdout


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
    _el(at.button, "btn_generar").click()
    at.run()
    assert not at.exception
    assert len(at.metric) == 3


def _editor(**cambios):
    """Falso st.data_editor: aplica cambios por nombre de columna y devuelve la tabla."""
    def falso(data, **kwargs):
        tabla = data.copy()
        for nombre, valores in cambios.items():
            fila = tabla.index[tabla["columna"] == nombre][0]
            for campo, valor in valores.items():
                tabla.loc[fila, campo] = valor
        return tabla
    return patch("streamlit.data_editor", side_effect=falso)


def test_editor_precarga_la_metadata():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    vistas = {}

    def capturar(data, **kwargs):
        vistas["filas"] = data
        return data

    with patch("streamlit.data_editor", side_effect=capturar):
        at.run()
    filas = vistas["filas"].set_index("columna")
    assert list(filas.index) == [
        "hotel_id", "ciudad", "estrellas", "habitaciones", "precio_noche", "apertura",
    ]
    assert filas.loc["habitaciones", "tipo"] == "numerical"
    assert filas.loc["habitaciones", "decimales"] == 0
    assert filas.loc["estrellas", "tipo"] == "ordinal"
    assert filas.loc["apertura", "tipo"] == "datetime"
    assert bool(filas.loc["hotel_id", "clave_primaria"]) is True


def test_editor_cambia_tipo_y_json():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    with _editor(estrellas={"tipo": "datetime"}):
        at.run()
    assert not at.exception
    columna = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]["estrellas"]
    assert columna["sdtype"] == "datetime"
    assert "range_min" not in columna
    assert json.loads(at.json[0].value)["tables"]["hoteles"]["columns"]["estrellas"]["sdtype"] == "datetime"


def test_editor_desmarca_la_clave_primaria():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    with _editor(hotel_id={"clave_primaria": False}):
        at.run()
    assert not at.exception
    assert at.session_state["metadata"].to_dict()["tables"]["hoteles"].get("primary_key") is None


def test_editor_dos_claves_primarias_muestran_error():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    with _editor(hotel_id={"clave_primaria": True}, estrellas={"clave_primaria": True}):
        at.run()
    assert not at.exception
    assert any("Solo puede haber una clave primaria" in e.value for e in at.error)
    assert at.session_state["metadata"].to_dict()["tables"]["hoteles"]["primary_key"] == "hotel_id"


def test_editor_rango_invalido_muestra_error():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    antes = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]["habitaciones"]
    with _editor(habitaciones={"minimo": "500", "maximo": "1"}):
        at.run()
    assert not at.exception
    assert any("habitaciones" in e.value for e in at.error)
    columna = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]["habitaciones"]
    assert columna["range_min"] == antes["range_min"]


def test_editor_acepta_coma_decimal():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    with _editor(habitaciones={"minimo": "10,5"}):
        at.run()
    assert not at.exception
    columna = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]["habitaciones"]
    assert columna["range_min"] == 10.5


def test_sin_datos_no_hay_pestanas():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception
    assert len(at.tabs) == 0
    assert any("Carga datos" in i.value for i in at.info)


def test_cargar_datos_nuevos_reinicia_el_editor():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    claves = []

    def capturar(data, **kwargs):
        claves.append(kwargs.get("key"))
        return data

    with patch("streamlit.data_editor", side_effect=capturar):
        _el(at.button, "btn_demo").click()
        at.run()
        assert claves[-1] == "editor_metadata_1"
        _el(at.button, "btn_demo").click()
        at.run()
        assert claves[-1] == "editor_metadata_2"


def test_boton_ayuda_sdtypes_existe():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception
    assert any(b.key == "btn_ayuda_sdtypes" for b in at.button)


def test_popup_ayuda_muestra_tipos_y_formatos():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_ayuda_sdtypes").click()
    at.run()
    assert not at.exception
    tablas = [df.value for df in at.dataframe]
    tipos = next(t for t in tablas if "tipo" in t.columns)
    assert list(tipos["tipo"]) == [
        "numerical", "categorical", "ordinal", "datetime", "boolean", "id",
        "unknown", "email", "first_name", "last_name", "phone_number",
        "country_code",
    ]
    texto = " ".join(str(v) for t in tablas for v in t.to_numpy().ravel())
    assert "%Y-%m-%d" in texto
    assert "C-[0-9]{4}" in texto
    assert "Faker" in texto
    # Cerrar y reabrir: el modal se repinta sin errores.
    _el(at.button, "btn_ayuda_sdtypes").click()
    at.run()
    assert not at.exception
    assert len(at.dataframe) >= 2


def _app_module():
    """Importa app.py en modo bare para leer sus constantes puras."""
    import importlib
    import sys

    sys.path.insert(0, str(RAIZ))
    return importlib.import_module("app")


def test_constantes_ayuda_cubren_el_selector():
    app = _app_module()
    assert [f["tipo"] for f in app.AYUDA_SDTYPES] == app.SDTYPES_CORREGIBLES


def test_formatos_de_ayuda_son_validos():
    """Cada ejemplo de la ayuda debe cumplir su formato real."""
    import re
    from datetime import datetime

    app = _app_module()
    filas = {f["columna"]: f for f in app.AYUDA_FORMATOS}
    fechas = filas["Formato · datetime"]
    for formato, ejemplo in zip(fechas["formatos"].split(" · "),
                                fechas["ejemplo"].split(" · ")):
        datetime.strptime(ejemplo, formato)
    ids = filas["Formato · id"]
    patrones = [p.removeprefix("regex: ") for p in ids["formatos"].split(" · ")]
    for patron, ejemplo in zip(patrones, ids["ejemplo"].split(" · ")):
        assert re.fullmatch(patron, ejemplo), (patron, ejemplo)


def test_boton_ayuda_algoritmos_existe_con_datos():
    """El botón de ayuda de algoritmos solo existe en el paso 3 (con datos)."""
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    assert not at.exception
    # Paso 3 es visible solo con datos; el botón debería estar ahí.
    assert any(b.key == "btn_ayuda_algoritmos" for b in at.button)


def test_popup_ayuda_algoritmos_muestra_4_y_epocas_y_hma():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.button, "btn_ayuda_algoritmos").click()
    at.run()
    assert not at.exception
    # Solo el dataframe del dialog (el último renderizado)
    texto_df = " ".join(str(v) for v in at.dataframe[-1].value.to_numpy().ravel())
    # También buscar en captions del dialog
    texto_captions = " ".join(str(c.value) for c in at.caption)
    texto = texto_df + " " + texto_captions
    for modelo in ["Gaussian Copula", "CTGAN", "TVAE", "CopulaGAN"]:
        assert modelo in texto
    assert "época" in texto.lower() or "epoca" in texto.lower()
    assert "HMA" in texto or "hma" in texto.lower()


def test_constantes_ayuda_algoritmos_cubren_modelos():
    app = _app_module()
    assert [f["algoritmo"] for f in app.AYUDA_ALGORITMOS] == list(app.MODELOS)
