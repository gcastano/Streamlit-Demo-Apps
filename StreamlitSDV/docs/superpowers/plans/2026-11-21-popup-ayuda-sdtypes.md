# Popup de ayuda de tipos SDV — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir al paso 2 de `app.py` un botón que abre un modal con los sdtypes de SDV y los formatos permitidos para cada columna.

**Architecture:** Dos constantes de datos (`AYUDA_SDTYPES`, `AYUDA_FORMATOS`) y una función `mostrar_ayuda()` decorada con `st.dialog` en `app.py`. El botón del paso 2 la invoca; el contenido se pinta como dos `st.dataframe`. Los tests usan `AppTest`: pulsan el botón y leen el contenido del modal.

**Tech Stack:** Python 3.14, Streamlit 1.65.0, SDV 2.2.0, pandas 2.3.3, pytest.

**Spec:** `docs/superpowers/specs/2026-11-21-popup-ayuda-sdtypes-design.md`

## Global Constraints

- Streamlit **1.65**, SDV **≥2.2,<3**.
- Sin CSS, sin HTML, sin dependencias nuevas. Iconos Material (`:material/...:`), nunca emojis.
- Comentarios y UI en español; sentence casing.
- `app_avanzada.py`, `sdv_core.py` y `tests/test_sdv_app.py` no se tocan.
- `st.dataframe` siempre con `alt=` y `hide_index=True`.
- `pii` no es un sdtype: es una casilla que solo aplica a `unknown`.
- El botón de ayuda está visible aunque no haya datos cargados.

## Review Focus

1. Pulsar la ayuda sin datos: el modal debe abrirse igual y no arrastrar el `st.info` del paso 2.
2. Cerrar y volver a abrir el modal: debe repintar el mismo contenido sin errores de clave de widget.
3. Los 12 sdtypes del selector (`SDTYPES_CORREGIBLES`) deben aparecer todos en la tabla; uno ausente confunde al alumno.
4. Los ejemplos de formato deben ser copiables tal cual al editor: `%Y-%m-%d` para fechas y `C-[0-9]{4}` para IDs.
5. Los sdtypes PII deben explicar que SDV genera valores nuevos con Faker, no que copia los reales.

---

### Task 1: Constantes de ayuda, modal y botón

**Files:**
- Modify: `app.py` (constantes junto a `SDTYPES_CORREGIBLES`; función `mostrar_ayuda()` antes del bloque de UI; botón en el paso 2)
- Test: `tests/test_app_didactica.py`

**Interfaces:**
- Consumes: `SDTYPES_CORREGIBLES` (`list[str]`, 12 valores) ya existente.
- Produces:
  - `AYUDA_SDTYPES: list[dict[str, str]]` con claves `tipo`, `espera`, `parametros`, `ejemplo`; una fila por cada valor de `SDTYPES_CORREGIBLES`.
  - `AYUDA_FORMATOS: list[dict[str, str]]` con claves `columna`, `formatos`, `ejemplo`; al menos filas para `datetime`, `id`, `numerical`, `categorical`/`ordinal` y PII.
  - `mostrar_ayuda() -> None`, decorada con `@st.dialog("Tipos de datos de SDV", width="large", icon=":material/menu_book:")`.
  - Botón con `key="btn_ayuda_sdtypes"` y etiqueta `"Ayuda: tipos y formatos"`.

- [ ] **Step 1: Escribir los tests que fallan**

Añadir al final de `tests/test_app_didactica.py`:

```python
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
```

- [ ] **Step 2: Ejecutar los tests y ver que fallan**

Run: `python -m pytest tests/test_app_didactica.py -k ayuda -v`
Expected: FAIL porque `btn_ayuda_sdtypes` no existe (`StopIteration` en `_el`).

- [ ] **Step 3: Implementar las constantes**

En `app.py`, debajo de `SDTYPES_CORREGIBLES`, añadir `AYUDA_SDTYPES` (12 filas en el orden del selector) y `AYUDA_FORMATOS`. Contenido mínimo por fila:

- `numerical`: números; `range_min`, `range_max`, `decimal_places`; ejemplo `0–100, 2 decimales`.
- `categorical`: texto repetido; `range_values`, `high_cardinality`; ejemplo `web, app, agencia`.
- `ordinal`: categorías con orden; igual que categorical; ejemplo `1–5 estrellas`.
- `datetime`: fechas; `datetime_format`, `range_min`, `range_max`; ejemplo `%Y-%m-%d`.
- `boolean`: verdadero/falso; sin parámetros; ejemplo `True/False`.
- `id`: identificador único; `regex_format`; ejemplo `C-[0-9]{4}`.
- `unknown`: texto sin tipo claro; `pii`; ejemplo `texto libre`.
- `email`, `first_name`, `last_name`, `phone_number`, `country_code`: PII; sin formato; ejemplo y nota de Faker.

`AYUDA_FORMATOS` debe incluir, como mínimo:
`datetime_format` con `%Y-%m-%d`, `%d/%m/%Y` y `%Y-%m-%d %H:%M:%S`; `regex_format` con `C-[0-9]{4}`, `[0-9]{4}`, `[A-Z]{2}-[0-9]{4}` y el regex UUID explícito `[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}`; mínimo/máximo y decimales de `numerical`; valores separados por comas de `categorical`/`ordinal`; y PII con «Faker genera valores nuevos».

- [ ] **Step 4: Implementar el modal y el botón**

Antes del bloque `# ---------------------------------------------------------------- cabecera`, añadir:

```python
@st.dialog("Tipos de datos de SDV", width="large", icon=":material/menu_book:")
def mostrar_ayuda() -> None:
    """Popup con los sdtypes y los formatos que acepta cada columna."""
    st.caption("El `sdtype` decide cómo SDV aprende y genera cada columna. "
               "Los parámetros de la tabla solo aplican al tipo indicado.")
    st.dataframe(pd.DataFrame(AYUDA_SDTYPES), hide_index=True,
                 alt="Tipos de datos de SDV y sus parámetros")
    st.subheader("Formatos permitidos")
    st.dataframe(pd.DataFrame(AYUDA_FORMATOS), hide_index=True,
                 alt="Formatos permitidos por columna")
    st.caption("Documentación oficial: https://docs.sdv.dev/sdv")
```

En el paso 2, justo después del `st.caption(...)` que explica la metadata y antes de `st.code(CODIGO_SDV, ...)`:

```python
if st.button("Ayuda: tipos y formatos", icon=":material/help:",
             key="btn_ayuda_sdtypes"):
    mostrar_ayuda()
```

- [ ] **Step 5: Ejecutar los tests y ver que pasan**

Run: `python -m pytest tests/test_app_didactica.py -k ayuda -v`
Expected: 2 passed.

- [ ] **Step 6: Ejecutar la suite completa**

Run: `python -m pytest tests/ -q`
Expected: todos los tests pasan.

- [ ] **Step 7: Commit**

```bash
git add app.py tests/test_app_didactica.py docs/superpowers/specs/2026-11-21-popup-ayuda-sdtypes-design.md docs/superpowers/plans/2026-11-21-popup-ayuda-sdtypes.md
git commit -m "feat: popup de ayuda con tipos SDV y formatos permitidos"
```
