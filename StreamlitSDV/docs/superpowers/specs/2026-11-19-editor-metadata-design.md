# Editor de metadata — diseño corto

> Cambio sobre la app didáctica de `StreamlitSDV`. Aprobado el enfoque A
> (tabla única con todos los parámetros y aplicación en vivo).

## Intención

En el paso 2, además del JSON que detecta SDV, el alumno debe poder **tocar la
metadata como si fuera una tabla**: cambiar el tipo de una columna y sus
parámetros, ver el JSON actualizarse y que los pasos 3 y 4 usen la metadata
nueva. Hoy solo hay dos selectboxes para cambiar un `sdtype` y un JSON de solo
lectura.

## Objetivos

- Dos pestañas dentro del paso 2: **Metadata editable** (por defecto) y **JSON**.
- Una fila por columna y **todos los parámetros que SDV 2.2 acepta**, con una
  celda por parámetro.
- Aplicación inmediata: al soltar una celda, la metadata cambia en esa misma
  pasada, así que el JSON y los pasos siguientes ya la ven.
- Un error de validación de SDV se muestra con `st.error` y no impide aplicar
  el resto de filas. Nunca un traceback.
- Al cargar datos nuevos, el editor se reinicia (no hereda ediciones del
  dataset anterior).

## No objetivos

- Relaciones entre tablas, `sequence_key`, `sequence_index` y
  `alternate_keys`: esta app es de una sola tabla.
- Hiperparámetros del sintetizador (eso vive en el paso 3).
- Editar los datos reales: la tabla del paso 1 sigue siendo de solo lectura.

## Restricciones

- Streamlit 1.65, SDV ≥2.2,<3, sin CSS ni HTML, iconos Material, textos en
  español.
- `Metadata.update_column` **reemplaza** el diccionario de la columna: si no le
  pasas un parámetro, ese parámetro desaparece. Por eso la tabla precarga todo
  lo detectado y reconstruye la columna completa en cada aplicación.
- `st.data_editor` no existe en `AppTest` 1.65 (solo `Dataframe`), así que los
  tests parchean `streamlit.data_editor` para devolver una tabla editada; el
  resto del flujo se ejecuta de verdad. Verificado con un spike.

## Enfoques

- **A. Tabla única con todas las columnas (elegido).** Todo a la vista y en
  vivo; paga scroll horizontal en pantallas estrechas.
- B. La misma tabla con botón «Aplicar cambios». Más control, pero el JSON deja
  de seguir al usuario mientras edita.
- C. Tabla mínima (tipo y clave) y un formulario de detalle por columna. Más
  estrecha, pero obliga a dos pasos por columna y esconde el resto.

## El cómo

**Pestañas.** `st.badge`, `st.subheader`, la explicación y `st.code` siguen
fuera; debajo, `st.tabs(["Metadata editable", "JSON"])`. La tabla va en la
primera y `st.json(metadata.to_dict())` en la segunda. Los selectboxes
`sel_columna`/`sel_sdtype` y el botón `btn_aplicar` se eliminan: el editor los
sustituye.

**Columnas de la tabla** (11, `hide_index=True`, índice fijo):

| Celda | Widget | Se usa en | Clave de SDV |
|---|---|---|---|
| `columna` | texto, bloqueada | todas | — |
| `tipo` | selectbox | todas | `sdtype` |
| `clave_primaria` | checkbox | tabla | `primary_key` |
| `nulos` | checkbox | todas | `range_is_nullable` |
| `formato` | texto | `datetime` / `id` | `datetime_format` / `regex_format` |
| `decimales` | número entero ≥ 0 | `numerical` | `decimal_places` |
| `minimo` | texto | `numerical` / `datetime` | `range_min` |
| `maximo` | texto | `numerical` / `datetime` | `range_max` |
| `valores` | texto separado por comas | `categorical` / `ordinal` | `range_values` |
| `alta_cardinalidad` | checkbox | `categorical` / `ordinal` | `high_cardinality` |
| `pii` | checkbox | `unknown` | `pii` |

Tipos ofrecidos en `tipo`: `numerical`, `categorical`, `ordinal`, `datetime`,
`boolean`, `id`, `unknown`, `email`, `first_name`, `last_name`,
`phone_number`, `country_code`. `pii` deja de ser un `sdtype` (no existe) y pasa
a ser una casilla que solo aplica a `unknown`.

Cada columna lleva `help` con qué tipos la usan y qué significa dejarla vacía
(SDV decide). `minimo`/`maximo` van como texto y se convierten a número en
columnas numéricas y se dejan como cadena en fechas; `valores` se parte por
comas y se recortan espacios.

**Precarga y aplicación.** Dos funciones puras en `app.py`:

- `filas_metadata(metadata, tabla) -> pd.DataFrame`: lee
  `metadata.to_dict()["tables"][tabla]` y rellena las 11 columnas, incluida la
  clave primaria (que puede ser `str` o `list`).
- `aplicar_filas(metadata, tabla, filas) -> list[str]`: recorre las filas,
  reconstruye los kwargs que corresponden al `sdtype` elegido y llama a
  `update_column`. Devuelve la lista de errores legibles. Después resuelve la
  clave primaria: una marcada → `set_primary_key`; ninguna y había una →
  `remove_primary_key`; más de una → error y no se toca.

Si el `tipo` de una fila cambia respecto al que tenía en la metadata, esa fila
se aplica **solo con el `sdtype` y `range_is_nullable`**: los parámetros del
tipo anterior (rangos, formato, decimales, valores) no se arrastran al nuevo,
porque chocarían con él (p. ej. `minimo = "1"` al pasar una columna numérica a
datetime). En la siguiente pasada, ya con la tabla limpia, el usuario los
ajusta si quiere.

En cada pasada: `filas = st.data_editor(...)`; `errores = aplicar_filas(...)`;
`st.error` por error; y el JSON se escribe después, así que muestra el
resultado. Si no hay datos, el paso 2 mantiene el `st.info` actual y no hay
pestañas.

**Reinicio.** `_cargar` incrementa `version_editor` y la tabla se crea con la
clave `editor_metadata_{version_editor}`, así que un dataset nuevo estrena
widget y no hereda ediciones del anterior. La clave versionada, en vez de
borrar la fija, es lo que se puede comprobar desde `AppTest`.

## Tests

- `test_editor_precarga_la_metadata`: con los datos demo, la tabla tiene una
  fila por columna y `estrellas` aparece como `numerical` con sus decimales.
- `test_editor_cambia_tipo_y_json`: parcheando `streamlit.data_editor` para
  devolver `estrellas` como `categorical`, la metadata de la sesión y el JSON
  quedan con `categorical`.
- `test_editor_marca_clave_primaria`: marcar `hotel_id` la pone como
  `primary_key`; marcar dos a la vez muestra error y no cambia nada.
- `test_editor_valor_invalido_muestra_error`: un `formato` de fecha inválido
  produce `st.error` y no rompe la pasada.
- `test_sin_datos_no_hay_pestanas`: sin datos, paso 2 muestra el `st.info` y no
  hay editor.

## Lo que queda al implementador

- Textos exactos de `help`, anchos de columna y orden fino de las celdas.
- Parseo de `minimo`/`maximo` vacíos y de números con coma decimal.
- Comprobar a mano en el navegador el arrastre de la tabla y el scroll
  horizontal (AppTest no puede pulsar celdas).
