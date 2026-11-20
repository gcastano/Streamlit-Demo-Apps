# Editor de metadata — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir al paso 2 una tabla editable con todos los parámetros de metadata que acepta SDV, en pestañas junto al JSON, aplicando cada cambio en vivo.

**Architecture:** Dos funciones puras nuevas en `app.py` (leer la metadata a un `DataFrame` y aplicarlo de vuelta) y `st.tabs` + `st.data_editor` en el paso 2. El estado vive en `st.session_state["metadata"]`, así que los pasos 3 y 4 ya usan lo editado. Los tests parchean `streamlit.data_editor` para simular celdas editadas.

**Tech Stack:** Python 3.14, Streamlit 1.65.0, SDV 2.2.0, pandas 2.3.3, numpy 2.4.4.

**Spec:** `docs/superpowers/specs/2026-11-19-editor-metadata-design.md`

## Global Constraints

- Streamlit **1.65**, SDV **≥2.2,<3**, pandas **≥2.2**, numpy **≥1.26**.
- Sin CSS, sin HTML, sin componentes de terceros. Iconos Material (`:material/...:` o `icon=`), nunca emojis.
- Comentarios y UI en español; sentence casing.
- `sdtype="pii"` sigue prohibido. `pii` es una casilla que solo aplica al tipo `unknown`.
- `st.dataframe` y `st.data_editor` siempre con `alt=`; nunca `use_container_width`.
- `app_avanzada.py`, `sdv_core.py` y `tests/test_sdv_app.py` no se tocan.
- `Metadata.update_column` reemplaza el diccionario completo de la columna: la tabla precarga todo y reconstruye la columna entera en cada aplicación.

## Review Focus

1. Poner un `tipo` incompatible con los datos (p. ej. `datetime` sobre enteros) no debe romper el paso 2; el fallo aparecerá al entrenar como `st.error`, nunca como traceback.
2. `minimo` mayor que `maximo` en una columna numérica: SDV lanza `InvalidMetadataError`; la app debe mostrar el error con el nombre de la columna y no cambiar esa fila.
3. Marcar dos claves primarias: error propio y la clave anterior intacta.
4. Cargar un dataset nuevo después de editar: la metadata y el editor vuelven a lo detectado.
5. `minimo` numérico con coma decimal (`"10,5"`): se acepta como `10.5`.

---

### Task 1: Tabla editable de metadata con aplicación en vivo

**Files:**
- Modify: `app.py` (constantes, funciones puras, `_cargar` y bloque del paso 2)
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: `ss.metadata` (`Metadata | None`), `ss.tabla` (`str | None`) y `SDTYPES_CORREGIBLES`, ya existentes.
- Produces:
  - `SDTYPES_CORREGIBLES: list[str]` con 12 valores: `numerical`, `categorical`, `ordinal`, `datetime`, `boolean`, `id`, `unknown`, `email`, `first_name`, `last_name`, `phone_number`, `country_code`.
  - `filas_metadata(metadata: Metadata, tabla: str) -> pd.DataFrame` con columnas exactas `columna`, `tipo`, `clave_primaria`, `nulos`, `formato`, `decimales`, `minimo`, `maximo`, `valores`, `alta_cardinalidad`, `pii`.
  - `aplicar_filas(metadata: Metadata, tabla: str, filas: pd.DataFrame) -> list[str]` (lista de errores legibles; vacía si todo fue bien).
  - Clave del editor `"editor_metadata"` (Task 2 la versiona).
  - Helpers `_texto(valor) -> str`, `_numero(valor) -> float | None`, `_si(valor) -> bool`.

- [ ] **Step 1: Escribir los tests que fallan**

En `tests/test_app_didactica.py`, añadir los imports `json` y `patch`, y al final:

```python
import json
from unittest.mock import patch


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
    assert filas.loc["estrellas", "tipo"] == "numerical"
    assert filas.loc["estrellas", "decimales"] == 0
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
    with _editor(estrellas={"minimo": "5", "maximo": "1"}):
        at.run()
    assert not at.exception
    assert any("estrellas" in e.value for e in at.error)
    columna = at.session_state["metadata"].to_dict()["tables"]["hoteles"]["columns"]["estrellas"]
    assert columna["range_min"] == 1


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
```

Borrar `test_corrector_de_tipo_actualiza_sdtype`: sus widgets desaparecen en este cambio.

- [ ] **Step 2: Ejecutar y ver fallar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "editor or pestanas"`
Expected: FAIL (`StopIteration` por falta de `at.tabs` / el editor no existe).

- [ ] **Step 3: Ampliar los tipos y añadir los helpers**

En `app.py`, sustituir `SDTYPES_CORREGIBLES` por la lista de 12 valores del bloque Interfaces (añade `ordinal` y `unknown`).

Antes de `_cargar`, añadir los helpers:

```python
def _texto(valor) -> str:
    return "" if pd.isna(valor) else str(valor).strip()


def _numero(valor) -> float | None:
    """Convierte a float aceptando coma decimal. Devuelve None si está vacío."""
    limpio = _texto(valor).replace(",", ".")
    return float(limpio) if limpio else None


def _si(valor) -> bool:
    return bool(valor) if pd.notna(valor) else False
```

- [ ] **Step 4: Implementar `filas_metadata`**

Una fila por columna de `metadata.to_dict()["tables"][tabla]["columns"]`. Reglas exactas:

- `columna`: nombre; `tipo`: `sdtype`.
- `clave_primaria`: la columna está en `primary_key` (que puede ser `str` o `list`).
- `nulos`: `range_is_nullable` (por defecto `False`).
- `formato`: `datetime_format` o `regex_format`; `""` si no hay.
- `decimales`: `decimal_places`; `None` si no hay.
- `minimo`/`maximo`: `str(range_min)` / `str(range_max)`; `""` si no hay.
- `valores`: `", ".join(str(v) for v in range_values)`; `""` si no hay.
- `alta_cardinalidad` y `pii`: booleanos del diccionario, `False` por defecto.

Devuelve un `pd.DataFrame` en el orden de las columnas del bloque Interfaces, con `decimales` como columna numérica (`pd.to_numeric(..., errors="coerce")`, para que `NumberColumn` la acepte aunque haya nulos).

- [ ] **Step 5: Implementar `aplicar_filas`**

Por cada fila, construir `kwargs` con `sdtype` y **solo** las claves válidas para ese tipo:

| tipo | claves |
|---|---|
| `numerical` | `range_min`, `range_max` (números), `decimal_places` (entero), `range_is_nullable` |
| `datetime` | `datetime_format`, `range_min`, `range_max` (texto), `range_is_nullable` |
| `categorical`, `ordinal` | `range_values` (lista), `high_cardinality`, `range_is_nullable` |
| `boolean` | `range_is_nullable` |
| `id` | `regex_format`, `range_is_nullable` |
| `unknown` | `pii`, `range_is_nullable` |
| PII (`email`, `first_name`, …) | solo `sdtype` |

Reglas de parseo: `minimo`/`maximo` vacíos se omiten; en numéricas se convierten con `_numero`; `decimales` se pasa como `int(...)` si no es nulo; `valores` se parte por comas, se recorta y se descartan vacíos; los booleanos con `_si`.

**Cambio de tipo:** si el `sdtype` de la fila difiere del que tiene esa columna en la metadata, los `kwargs` se reducen a `sdtype` y `range_is_nullable`. Así los valores del tipo anterior (p. ej. `minimo = "1"` al pasar de `numerical` a `datetime`) no se arrastran y no hacen fallar el cambio. El usuario ajusta el resto en la siguiente pasada, ya con las celdas vacías.

Si `_numero` falla (`ValueError`), añadir a errores ``f"`{columna}`: `minimo` debe ser un número."`` (o `maximo`) y **saltar esa fila** sin llamar a `update_column`. Si `update_column` lanza, añadir ``f"`{columna}`: {exc}"`` y seguir con las demás filas.

Al final, con las casillas de clave primaria:

```python
marcadas = [fila["columna"] for _, fila in filas.iterrows() if _si(fila["clave_primaria"])]
actual = metadata.to_dict()["tables"][tabla].get("primary_key")
if len(marcadas) > 1:
    errores.append("Solo puede haber una clave primaria.")
elif marcadas:
    metadata.set_primary_key(marcadas[0], table_name=tabla)
elif actual:
    metadata.remove_primary_key(table_name=tabla)
```

Envolver `set_primary_key`/`remove_primary_key` en `try/except` que añade el error con el prefijo `"Clave primaria: "`.

- [ ] **Step 6: Reescribir el bloque del paso 2**

Mantener badge, `subheader`, caption y `st.code`. Sustituir los dos selectboxes, el botón y el JSON por:

```python
if ss.metadata is None:
    st.info("Carga datos en el paso 1 para ver la metadata.")
else:
    pestana_editor, pestana_json = st.tabs(["Metadata editable", "JSON"])
    with pestana_editor:
        filas = st.data_editor(
            filas_metadata(ss.metadata, ss.tabla),
            key="editor_metadata",
            hide_index=True,
            num_rows="fixed",
            disabled=["columna"],
            alt="Metadata editable: una fila por columna",
            column_config={...},
        )
        for error in aplicar_filas(ss.metadata, ss.tabla, filas):
            st.error(error)
    with pestana_json:
        st.json(ss.metadata.to_dict())
```

`column_config` con: `TextColumn` para `columna`, `formato`, `minimo`, `maximo`, `valores`; `SelectboxColumn` para `tipo` con `options=SDTYPES_CORREGIBLES` y `required=True`; `CheckboxColumn` para `clave_primaria`, `nulos`, `alta_cardinalidad`, `pii`; `NumberColumn` para `decimales` con `min_value=0`, `step=1`, `format="%d"`.

Cada `help` debe decir a qué tipos aplica y que vacío = SDV decide; `clave_primaria` avisa de que solo puede haber una; `pii` avisa de que solo aplica a `unknown`.

- [ ] **Step 7: Ejecutar los tests y verlos pasar**

Run: `python -m pytest tests/test_app_didactica.py -q`
Expected: `17 passed` (10 previos + 7 nuevos).

- [ ] **Step 8: Commit**

```bash
git add StreamlitSDV/app.py StreamlitSDV/tests/test_app_didactica.py
git commit -m "feat(sdv): editor de metadata en el paso 2"
```

---

### Task 2: Reinicio al cambiar de dataset, README y verificación final

**Files:**
- Modify: `app.py` (test del reinicio; sin código nuevo si Task 1 lo dejó bien)
- Modify: `README.md`
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: la clave fija `"editor_metadata"` de Task 1.
- Produces: estado `ss.version_editor: int`, clave `f"editor_metadata_{ss.version_editor}"`; el editor pierde las ediciones al cargar datos nuevos; README al día.

- [ ] **Step 1: Escribir el test que falla**

```python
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
```

- [ ] **Step 2: Ejecutar y ver fallar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "reinicia"`
Expected: FAIL en `assert claves[-1] == "editor_metadata_1"` (la clave fija es `"editor_metadata"`).

- [ ] **Step 3: Versionar la clave**

En `_cargar`, después de guardar `df`/`tabla`:

```python
st.session_state["version_editor"] = st.session_state.get("version_editor", 0) + 1
```

En el bloque de estado, `ss.setdefault("version_editor", 0)`. En el paso 2, cambiar la clave a `f"editor_metadata_{ss.version_editor}"`.

- [ ] **Step 4: Ejecutar el test y verlo pasar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "reinicia"`
Expected: `1 passed`

- [ ] **Step 5: Actualizar `README.md`**

En «Flujo de SDV que ilustra la app», añadir al punto 1 que el paso 2 permite editar la metadata en una tabla (tipo, clave primaria, nulos, formato, decimales, rangos, valores, alta cardinalidad, PII) y que el JSON y los pasos siguientes se actualizan al instante. En «Apariencia» o «Tests», una línea sobre que los tests simulan el editor parcheando `st.data_editor`, porque `AppTest` no lo soporta.

- [ ] **Step 6: Verificación completa**

Run: `python -m pytest tests/ -q`
Expected: `29 passed`

Run: `$logicas = (Get-Content app.py) | Where-Object { $_.Trim() -ne "" -and -not $_.Trim().StartsWith("#") }; $logicas.Count`
Expected: entre 280 y 380 líneas lógicas

Run: `Select-String -Path app.py -Pattern "unsafe_allow_html","use_container_width","components.v1" -SimpleMatch`
Expected: sin resultados

Run: `streamlit run app.py --server.headless true --server.port 8599` (en segundo plano) y abrir la URL
Expected: las dos pestañas del paso 2; editar `estrellas` a `categorical` actualiza el JSON; cargar datos nuevos vuelve a `numerical`.

- [ ] **Step 7: Commit**

```bash
git add StreamlitSDV/app.py StreamlitSDV/tests/test_app_didactica.py StreamlitSDV/README.md
git commit -m "feat(sdv): reinicio del editor y README al dia"
```
