# StreamlitSDV didáctica — diseño

Fecha: 2026-11-18
Estado: propuesto (pendiente de aprobación)

## Intención y porqué

La app actual funciona (verificado con AppTest y SDV 2.2.0), pero enseña *la app*,
no *la librería*. Tiene 470 líneas con una máquina de estados propia, claves de
widget dinámicas y post-proceso avanzado. El objetivo es material de curso:
que un alumno lea `app.py` de arriba abajo y entienda el flujo de SDV.

## Objetivos

- Mostrar el flujo mínimo de SDV en pantalla y en el código:
  `Metadata.detect_from_dataframes` → `Synthesizer(metadata)` → `fit` → `sample`.
- `app.py` de ~200 líneas, comentado en español, nivel básico-intermedio.
- Solo Streamlit nativo (sin CSS, sin HTML, sin componentes de terceros).
- Una sola página con 4 pasos numerados; sin navegación ni estado propio.
- Evaluación real vs sintético y descarga en CSV.

## No objetivos

- Multi-tabla, HMA, reglas de cardinalidad, agregación de encabezados.
- Diseñador de esquemas con Faker.
- Edición masiva de metadata por JSON.
- Despliegue o autenticación.

## Restricciones

- Stack instalado: Streamlit 1.65.0, SDV 2.2.0, pandas 2.3.3, numpy 2.4.4, Python 3.14.
- `sdtype="pii"` no existe en SDV: no se ofrece en la UI.
- Nada de `describe(include="all").T` (mezcla tipos y dispara el aviso de pyarrow).
- No se borra trabajo existente: la app avanzada se conserva.

## Enfoques considerados

- **A. Reescribir mínima y didáctica (elegido).** Un archivo autocontenido de
  ~200 líneas. Máxima claridad; se pierden funciones avanzadas.
- **B. Refactor conservador.** Mantiene todo; el archivo sigue siendo grande y
  el flujo de SDV queda enterrado. No cumple "básico-intermedio".
- **C. Solo informe.** No cambia nada; el requisito didáctico queda sin cubrir.

## Diseño

### Archivos

| Archivo | Acción |
|---|---|
| `app.py` | Se reescribe: app didáctica autocontenida |
| `app_avanzada.py` | Nuevo: copia literal de la `app.py` actual |
| `sdv_core.py` | Sin cambios (lo usa `app_avanzada.py` y los tests) |
| `tests/test_sdv_app.py` | Sin cambios |
| `tests/test_app_didactica.py` | Nuevo: humo con `AppTest` |
| `.streamlit/config.toml` | Reescrito: tema claro + oscuro, tablas y gráficos |
| `requirements.txt` | Pins reales del stack |
| `README.md` | Actualizado: app simple primero, avanzada al final |

### Estructura de `app.py`

1. **Cabecera**: docstring de 3 líneas, imports, `st.set_page_config`.
2. **Constantes**: `MODELOS` (nombre → descripción y si es lento) y `COLUMNAS_DEMO`.
3. **Funciones puras** (sin Streamlit): `cargar_tabla(archivo)`, `tabla_demo()`,
   `resumen_nulos(df)`, `comparar_medias(real, sintetico)`.
4. **Paso 1 — Datos**: `st.file_uploader` de un archivo (CSV/XLSX/JSON) o botón
   de demo. Guarda `df` en `st.session_state`.
5. **Paso 2 — Metadata**: `Metadata.detect_from_dataframes({tabla: df})`,
   `st.json` del resultado, y un corrector de tipo para una columna
   (`selectbox` columna + `selectbox` sdtype + botón → `metadata.update_column`).
   Incluye `st.code` con esas 4 líneas de SDV.
6. **Paso 3 — Entrenar y generar**: `selectbox` de modelo (GaussianCopula por
   defecto), `slider` de épocas visible solo para modelos generativos,
   `number_input` de filas y botón. `fit` + `sample` dentro del `if` del botón.
7. **Paso 4 — Evaluación**: 3 `st.metric` (filas, nulos medios, correlación de
   medias), tabla de medias real vs sintético, `st.bar_chart` de una categoría
   elegida y `st.download_button` del CSV.
8. **Cierre**: `st.expander("¿Qué hace SDV por dentro?")` con el flujo en prosa.

### Apariencia: tema nativo + Material Symbols

Sin CSS ni HTML. Todo por `.streamlit/config.toml` y por parámetros `icon=`.

**Tema** — se definen `[theme.light]` y `[theme.dark]` para que el alumno pueda
cambiar de modo desde el menú de Streamlit (eso solo aparece si existen ambos).

- Base de color: índigo `#4f46e5` (conserva la identidad actual) sobre blanco.
- Fondo secundario y bordes lavanda (`#f5f7ff`, `#e0e7ff`) para las tarjetas.
- Radios `large` en base y botones; `showWidgetBorder = true`.
- Tipografía: **Inter** (400/600) e **JetBrains Mono** para código, vía Google
  Fonts. Si no hay internet, el navegador cae al fallback y el layout no se rompe.
- Escala de títulos `["2.1rem", "1.6rem", "1.25rem", "1.05rem", "1rem", "0.9rem"]`
  con pesos `[700, 600, 600, 600, 600, 600]`.
- Tablas: cabecera índigo claro (`#eef2ff`) con texto `#312e81`.
- Gráficos: `chartCategoricalColors` de 7 colores armónicos con el índigo.
- Colores semánticos: `greenColor`, `orangeColor`, `redColor` para los estados.
- Modo oscuro: mismo esquema sobre `#0b1020`, primario `#a5b4fc`.
- `[theme.light.sidebar]` y `[theme.dark.sidebar]` ajustados (borde y fondo).

**Iconos Material** (nunca emojis), en este mapa:

| Elemento | Icono |
|---|---|
| `page_icon` / título | `:material/database:` |
| Paso 1 · Datos | `:material/table_view:` |
| Botón demo | `:material/casino:` |
| Paso 2 · Metadata | `:material/account_tree:` |
| Expander "¿Qué hace SDV?" | `:material/lightbulb:` |
| Paso 3 · Generar | `:material/tune:` |
| Botón entrenar | `:material/play_arrow:` |
| Paso 4 · Evaluación | `:material/insights:` |
| Descarga CSV | `:material/download:` |
| Métricas | `:material/table_rows:`, `:material/percent:`, `:material/timeline:` |

Cada paso va en `st.container(border=True)`, con `st.badge("Paso N", color="violet")`
como numeración y `st.divider()` entre pasos. Los `st.metric` usan `border=True`.

### Estado

Tres claves: `df`, `metadata`, `sintetico`. Sin `_goto`, sin `_toast`, sin
setters de `session_state` para widgets. Los botones escriben el estado y llaman
`st.rerun()` solo cuando hace falta.

### Decisiones tomadas (no consultadas)

- Un solo archivo, sin `sdv_core`: el alumno ve todo en un sitio.
- Demo de una tabla (`hoteles`, 200 filas, semilla fija 42).
- `alt=` en tablas y gráficos; iconos Material; sentence casing.
- Épocas por defecto 15 (no 50): primeros resultados en segundos en CPU.
- El tema reemplaza el `config.toml` actual (que fijaba un solo modo claro).

## Verificación

- `pytest tests/ -q` (los 10 tests existentes deben seguir pasando).
- `tests/test_app_didactica.py` con `AppTest`: carga demo, detecta metadata,
  entrena GaussianCopula y genera filas, sin excepciones.
- Arranque real: `streamlit run app.py` y revisar las 4 secciones.
- Tema: `streamlit config show` sin claves inválidas; conmutar claro/oscuro en
  el menú y comprobar tablas, gráficos, botón primario y código.
- Iconos: cada `icon=` y `:material/...:` renderiza (sin cuadros vacíos).
- Repetir el chequeo de tipos con pyarrow: sin avisos de serialización.
