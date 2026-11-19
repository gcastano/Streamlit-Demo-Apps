# StreamlitSDV didáctica — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reescribir `app.py` como app didáctica de ~230 líneas que enseñe el flujo de SDV en pantalla, con tema claro/oscuro nativo e iconos Material.

**Architecture:** Un único script de Streamlit autocontenido, en cuatro pasos lineales (Datos → Metadata → Generar → Evaluación) dentro de contenedores con borde. Funciones puras arriba, UI abajo. Estado en tres claves de `session_state`.

**Tech Stack:** Python 3.14, Streamlit 1.65.0, SDV 2.2.0, pandas 2.3.3, numpy 2.4.4.

**Spec:** `docs/superpowers/specs/2026-11-18-app-didactica-sdv-design.md`

## Global Constraints

- Streamlit **1.65.0**, SDV **≥2.2,<3**, pandas **≥2.2**, numpy **≥1.26**, openpyxl **≥3.1**.
- Cero CSS, cero `unsafe_allow_html`, cero componentes de terceros, cero `st.components`.
- Solo iconos Material (`:material/nombre:` o `icon=`); nunca emojis.
- Comentarios y textos de UI en español; sentence casing.
- `sdtype="pii"` prohibido: no existe en SDV (falla con `InvalidMetadataError`).
- Prohibido `describe(include="all")`: mezcla tipos y dispara el aviso de pyarrow.
- `st.dataframe` y gráficos siempre con `alt=`; nunca `use_container_width`.
- `app_avanzada.py`, `sdv_core.py` y `tests/test_sdv_app.py` no se modifican.

## Review Focus

1. Sesión sin datos: la app debe mostrar el paso 1 y nada de evaluación, sin excepciones.
2. Dataset vacío (0 filas): `fit` de SDV falla; la app debe mostrar `st.error`, nunca un traceback.
3. Modelo generativo (CTGAN/TVAE/CopulaGAN): el slider de épocas debe existir y usarse.
4. Columna numérica con nulos: métricas y tabla de medias deben renderizar sin romper.
5. Pedir más filas que las reales (500 sobre 200): el muestreo debe devolver exactamente lo pedido.

---

### Task 1: Conservar la app avanzada y fijar el stack

**Files:**
- Create: `app_avanzada.py` (copia literal de `app.py`)
- Modify: `requirements.txt`

**Interfaces:**
- Consumes: nada.
- Produces: `app_avanzada.py` que importa `sdv_core`; `requirements.txt` con los pins.

- [ ] **Step 1: Copiar la app actual**

Run: `Copy-Item app.py app_avanzada.py`
Comprobar que `app_avanzada.py` sigue empezando por el mismo docstring que `app.py`.

- [ ] **Step 2: Fijar versiones en `requirements.txt`**

Contenido exacto:

```text
streamlit>=1.65
pandas>=2.2
numpy>=1.26
sdv>=2.2,<3
openpyxl>=3.1
```

- [ ] **Step 3: Verificar que la app avanzada y los tests siguen funcionando**

Run: `python -c "import ast,pathlib; ast.parse(pathlib.Path('app_avanzada.py').read_text(encoding='utf-8')); print('sintaxis ok')"`
Expected: `sintaxis ok`

Run: `python -m pytest tests/test_sdv_app.py -q`
Expected: `11 passed`

- [ ] **Step 4: Commit**

```bash
git add StreamlitSDV/app_avanzada.py StreamlitSDV/requirements.txt
git commit -m "refactor(sdv): conservar app avanzada y fijar versiones"
```

---

### Task 2: Tema claro/oscuro

**Files:**
- Modify: `.streamlit/config.toml`
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: nada.
- Produces: `config.toml` con `[theme.light]` y `[theme.dark]` (más sus `[theme.*.sidebar]`), que el resto de tareas hereda.

- [ ] **Step 1: Escribir el test que falla**

En `tests/test_app_didactica.py`:

```python
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
APP = RAIZ / "app.py"


def test_tema_tiene_modo_claro_y_oscuro():
    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["primaryColor"] == "#4f46e5"
    assert cfg["theme"]["dark"]["primaryColor"] == "#a5b4fc"
    assert cfg["theme"]["light"]["sidebar"]["backgroundColor"] == "#f5f7ff"
```

- [ ] **Step 2: Ejecutar el test y verlo fallar**

Run: `python -m pytest tests/test_app_didactica.py::test_tema_tiene_modo_claro_y_oscuro -q`
Expected: FAIL con `KeyError: 'light'`

- [ ] **Step 3: Reescribir `.streamlit/config.toml`**

Sustituir todo el contenido por: `[theme.light]` con `primaryColor "#4f46e5"`, `backgroundColor "#ffffff"`, `secondaryBackgroundColor "#f5f7ff"`, `textColor "#1e1b4b"`, `linkColor "#4338ca"`, `borderColor "#e0e7ff"`, `codeBackgroundColor "#f5f7ff"`, `baseRadius "large"`, `buttonRadius "large"`, `showWidgetBorder true`, `showSidebarBorder true`, `linkUnderline false`, `font` y `codeFont` de Google Fonts (Inter 400/600, JetBrains Mono 400/500), `headingFontSizes ["2.1rem","1.6rem","1.25rem","1.05rem","1rem","0.9rem"]`, `headingFontWeights [700,600,600,600,600,600]`, `dataframeBorderColor "#e0e7ff"`, `dataframeHeaderBackgroundColor "#eef2ff"`, `dataframeHeaderTextColor "#312e81"`, `chartCategoricalColors` con 7 colores que empiecen por `#4f46e5`, y `greenColor/orangeColor/redColor`. Después `[theme.light.sidebar]` con `backgroundColor "#f5f7ff"` y `borderColor "#e0e7ff"`, `[theme.dark]` con los mismos papeles sobre `#0b1020` / `#151b2e` / `#e2e8f0` y primario `#a5b4fc`, y `[theme.dark.sidebar]` con `backgroundColor "#0b1020"` y `borderColor "#26304a"`.

- [ ] **Step 4: Ejecutar el test y verlo pasar**

Run: `python -m pytest tests/test_app_didactica.py::test_tema_tiene_modo_claro_y_oscuro -q`
Expected: `1 passed`

Run: `streamlit config show | Select-String "theme"`
Expected: secciones `[theme]`, `[theme.light]`, `[theme.dark]` sin claves desconocidas.

- [ ] **Step 5: Commit**

```bash
git add StreamlitSDV/.streamlit/config.toml StreamlitSDV/tests/test_app_didactica.py
git commit -m "feat(sdv): tema claro/oscuro nativo"
```

---

### Task 3: `app.py` — cabecera, Paso 1 (datos) y Paso 2 (metadata)

**Files:**
- Modify: `app.py` (sustitución completa)
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: el `config.toml` de Task 2.
- Produces (nombres exactos que usan las tareas siguientes):
  - `MODELOS: dict[str, type]` con claves `"Gaussian Copula"`, `"CTGAN"`, `"TVAE"`, `"CopulaGAN"`.
  - `MODELOS_GENERATIVOS: set[str]` = esas tres últimas.
  - `SDTYPES_CORREGIBLES: list[str]` sin `"pii"`.
  - `tabla_demo() -> pd.DataFrame` (200 filas; columnas `hotel_id, ciudad, estrellas, habitaciones, precio_noche, apertura`; semilla 42).
  - `leer_archivo(nombre: str, contenido: bytes) -> pd.DataFrame` (csv/xlsx/xls/json; `utf-8` con fallback `latin-1`).
  - `detectar_metadata(df: pd.DataFrame, tabla: str) -> Metadata`.
  - Estado: `st.session_state["df"]`, `["tabla"]`, `["metadata"]`, `["sintetico"]` (inicializado a `None`).
  - Claves de widget: `archivo`, `btn_demo`, `sel_columna`, `sel_sdtype`, `btn_aplicar`.

- [ ] **Step 1: Escribir los tests que fallan**

Añadir a `tests/test_app_didactica.py`:

```python
from streamlit.testing.v1 import AppTest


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
```

- [ ] **Step 2: Ejecutar y ver fallar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "paso_1 or corrector"`
Expected: FAIL (`StopIteration` por falta de `btn_demo`, o `KeyError` de estado)

- [ ] **Step 3: Reescribir `app.py` hasta el Paso 2**

Estructura exacta del archivo:

1. Docstring de 3 líneas + imports (`re`, `pandas`, `streamlit`, `sdv.metadata.Metadata`, los 4 sintetizadores) + `st.set_page_config(page_title="StreamlitSDV", page_icon=":material/database:", layout="wide")`.
2. Constantes `MODELOS`, `MODELOS_GENERATIVOS`, `SDTYPES_CORREGIBLES` y `TABLA_DEMO = "hoteles"`.
3. Funciones puras con las firmas del bloque Interfaces. `tabla_demo` usa `np.random.default_rng(42)`; `hotel_id` con formato `H-0001`; `ciudad` entre `["Madrid","Bogotá","CDMX","Buenos Aires"]`.
4. `_cargar(df: pd.DataFrame, tabla: str) -> None`: guarda `df`/`tabla`, calcula `metadata` y pone `sintetico` a `None`. Al inicio del render, si `df` existe y `metadata` sigue a `None` (por ejemplo, estado sembrado a mano), detectar la metadata ahí, dentro de `try/except`, y en caso de fallo dejar `metadata` a `None` y mostrar `st.error("No pude detectar la metadata: ...")`.
5. Título con `icon=":material/database:"` y `st.caption` con enlace a `https://docs.sdv.dev/sdv`.
6. **Paso 1** en `st.container(border=True)` con `st.badge("Paso 1", color="violet")`, `st.subheader("Tus datos", icon=":material/table_view:")`, `st.file_uploader("Archivo CSV, Excel o JSON", type=["csv","xlsx","xls","json"], key="archivo")` y `st.button("Usar datos de ejemplo", icon=":material/casino:", key="btn_demo")`. Si el uploader devuelve archivo, `_cargar(leer_archivo(...))`; si se pulsa el botón, `_cargar(tabla_demo(), TABLA_DEMO)`. Con `df` cargado: `st.dataframe(df.head(10), alt="Primeras filas de los datos reales")` y `st.caption` con la forma.
7. **Paso 2** en `st.container(border=True)` con `st.badge("Paso 2", color="violet")`, `st.subheader("Metadata detectada por SDV", icon=":material/account_tree:")`, `st.code` con las 4 líneas del flujo (`detect_from_dataframes`, `GaussianCopulaSynthesizer(metadata)`, `fit`, `sample`), el corrector (`st.selectbox("Columna", df.columns, key="sel_columna")`, `st.selectbox("Nuevo tipo", SDTYPES_CORREGIBLES, key="sel_sdtype")`, `st.button("Aplicar tipo", key="btn_aplicar")` → `metadata.update_column(column_name=..., sdtype=..., table_name=tabla)` dentro de `try/except` con `st.error`) y por último `st.json(metadata.to_dict())`.
8. Si no hay `df`, solo se muestran los pasos 1 y la metadata pendiente; nada de Pasos 3 y 4.

- [ ] **Step 4: Ejecutar los tests y verlos pasar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "paso_1 or corrector"`
Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add StreamlitSDV/app.py StreamlitSDV/tests/test_app_didactica.py
git commit -m "feat(sdv): app didáctica con datos y metadata"
```

---

### Task 4: Paso 3 — entrenar y generar

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: `MODELOS`, `MODELOS_GENERATIVOS`, `detectar_metadata`, estado de Task 3.
- Produces:
  - `entrenar(df: pd.DataFrame, metadata, tabla: str, modelo: str, filas: int, epocas: int = 15) -> pd.DataFrame`.
  - Claves `sel_modelo`, `slider_epocas` (solo si el modelo es generativo), `num_filas`, `btn_entrenar`.
  - `st.session_state["sintetico"]` con el `DataFrame` generado.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_paso_3_entrena_y_genera_filas_exactas():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    _el(at.button, "btn_demo").click()
    at.run()
    _el(at.number_input, "num_filas").set_value(500)
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert len(at.session_state["sintetico"]) == 500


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
```

- [ ] **Step 2: Ejecutar y ver fallar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "paso_3 or generativo or vacio"`
Expected: FAIL (`StopIteration` por `btn_entrenar`)

- [ ] **Step 3: Implementar el Paso 3**

En `app.py`, tras el Paso 2: `st.container(border=True)` con `st.badge("Paso 3", color="violet")`, `st.subheader("Entrenar y generar", icon=":material/tune:")`, `st.selectbox("Algoritmo", list(MODELOS), key="sel_modelo")` con `help`, `st.slider("Épocas de entrenamiento", 1, 100, 15, key="slider_epocas")` **solo** si `modelo in MODELOS_GENERATIVOS`, `st.number_input("Filas sintéticas", 10, 100_000, 500, step=50, key="num_filas")`, `st.caption` con la descripción del algoritmo y un `st.button("Entrenar y generar", type="primary", icon=":material/play_arrow:", key="btn_entrenar")` deshabilitado si no hay `df`.

Al pulsar: si `metadata` es `None`, `st.error("No pude generar los datos: no hay metadata válida.")` y no se entrena. En caso contrario `with st.spinner("Entrenando…"):` → `st.session_state["sintetico"] = entrenar(...)` dentro de `try/except Exception` que hace `st.error(f"No pude generar los datos: {exc}")`. `entrenar` instancia `MODELOS[modelo](metadata, locales=["es_ES"])`, pasa `epochs=epocas` solo si el modelo es generativo (con `verbose=False`), llama `fit({tabla: df})` y `sample(num_rows=n)`, y devuelve `salida[tabla]` si es dict o `salida` si es `DataFrame`.

- [ ] **Step 4: Ejecutar y ver pasar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "paso_3 or generativo or vacio"`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add StreamlitSDV/app.py StreamlitSDV/tests/test_app_didactica.py
git commit -m "feat(sdv): entrenamiento y muestreo en la app didáctica"
```

---

### Task 5: Paso 4 — evaluación y descarga

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: `st.session_state["df"]`, `st.session_state["sintetico"]`.
- Produces:
  - `tabla_medias(real: pd.DataFrame, sintetico: pd.DataFrame) -> pd.DataFrame` (índice = columna, columnas `real` y `sintetico`, solo numéricas comunes, todo `float`).
  - `correlacion(medias: pd.DataFrame) -> float | None`.
  - `distribucion(real: pd.Series, sintetico: pd.Series, top: int = 10) -> pd.DataFrame` (columnas `valor`, `real_%`, `sintetico_%`; `valor` como `str`, porcentajes `float`).
  - Clave `sel_categoria` y `st.download_button` del CSV.

- [ ] **Step 1: Escribir los tests que fallan**

```python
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
    import numpy as np

    df = pd.DataFrame({"precio": [1.0, 2.0, np.nan, 4.0] * 50, "ciudad": ["a", "b"] * 100})
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.session_state["df"] = df
    at.session_state["tabla"] = "datos"
    at.run()
    _el(at.button, "btn_entrenar").click()
    at.run()
    assert not at.exception
    assert len(at.metric) == 3
```

- [ ] **Step 2: Ejecutar y ver fallar**

Run: `python -m pytest tests/test_app_didactica.py -q -k "paso_4 or sin_datos or nulos"`
Expected: FAIL (`len(at.metric) == 0`)

- [ ] **Step 3: Implementar el Paso 4**

`st.container(border=True)` con `st.badge("Paso 4", color="violet")`, `st.subheader("Evaluación", icon=":material/insights:")`.

Si `sintetico is None`: `st.info("Genera datos en el paso 3 para ver la comparación.")`. Si existe:
- Tres `st.metric(border=True)` con `icon=":material/table_rows:"` (filas reales), `:material/auto_awesome:` (filas sintéticas) y `:material/timeline:` (correlación de medias; `f"{valor:.3f}"` o `"—"` si es `None`).
- `st.dataframe(tabla_medias(...), alt="Medias reales frente a sintéticas por columna numérica")`.
- `st.selectbox("Columna categórica", columnas categóricas comunes, key="sel_categoria")`, `dist = distribucion(real[col], sint[col])` y `st.bar_chart(dist, x="valor", y=["real_%", "sintetico_%"], alt="Distribución real frente a sintética")`.
- `st.dataframe(sintetico.head(10), alt="Primeras filas de los datos sintéticos")`.
- `st.download_button("Descargar CSV", sintetico.to_csv(index=False).encode("utf-8"), file_name="sintetico.csv", mime="text/csv", icon=":material/download:")`.

`tabla_medias` y `distribucion` deben castear a `float` antes de devolver (evita el aviso de pyarrow); `distribucion` recorta a `top` valores y usa `pd.concat(axis=1)` de dos `value_counts(normalize=True)`.

Cerrar el archivo con `st.expander("¿Qué hace SDV por dentro?", icon=":material/lightbulb:")` que explique en 4 viñetas metadata → sintetizador → fit → sample.

- [ ] **Step 4: Ejecutar y ver pasar**

Run: `python -m pytest tests/test_app_didactica.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add StreamlitSDV/app.py StreamlitSDV/tests/test_app_didactica.py
git commit -m "feat(sdv): evaluación y descarga en la app didáctica"
```

---

### Task 6: README y verificación final

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: documentación que apunta a `app.py` como app principal.

- [ ] **Step 1: Actualizar `README.md`**

Reescribir "Uso" y "Estructura" para que `app.py` sea la app didáctica (4 pasos, tema claro/oscuro, iconos Material) y `app_avanzada.py` + `sdv_core.py` figuren como versión completa. Mantener la sección "Flujo de SDV que ilustra la app" y añadir una nota: el tema usa Google Fonts, sin internet cae al fallback del sistema.

- [ ] **Step 2: Verificación completa**

Run: `python -m pytest tests/ -q`
Expected: `20 passed` (11 de `test_sdv_app.py` + 9 de `test_app_didactica.py`)

Run: `$logicas = (Get-Content app.py) | Where-Object { $_.Trim() -ne "" -and -not $_.Trim().StartsWith("#") }; $logicas.Count`
Expected: entre 180 y 260 líneas de código (el total incluye comentarios y líneas en blanco)

Run: `Select-String -Path app.py -Pattern "unsafe_allow_html|use_container_width|components\.v1" -SimpleMatch`
Expected: sin resultados

- [ ] **Step 3: Arranque real**

Run: `streamlit run app.py --server.headless true --server.port 8501` (en segundo plano)
Expected: `You can now view your Streamlit app`; abrir la URL y comprobar los 4 pasos, el tema claro/oscuro y los iconos.

- [ ] **Step 4: Commit**

```bash
git add StreamlitSDV/README.md
git commit -m "docs(sdv): README de la app didáctica"
```
