# Popup de ayuda de tipos SDV — diseño corto

> Cambio sobre `app.py` (app didáctica). Aprobado el enfoque A: modal `st.dialog`.

## Intención

En el paso 2 el alumno cambia `sdtype`s y escribe formatos (`datetime_format`,
`regex_format`, rangos, valores) sin saber qué acepta SDV. Un popup de ayuda con
los tipos disponibles y los formatos permitidos evita salir a la documentación.

## Objetivos

- Botón secundario **«Ayuda: tipos y formatos»** en el paso 2, visible siempre.
- Al pulsarlo, un `st.dialog("Tipos de datos de SDV", width="large")` con:
  - una tabla de los 12 sdtypes que ofrece la app: qué espera en la columna,
    parámetros de la tabla y un ejemplo;
  - un bloque de formatos permitidos: fechas (`%Y-%m-%d`…), IDs (regex),
    numéricos (mínimo/máximo/decimales), categóricos (valores por comas) y PII
    (Faker genera valores nuevos).
- El contenido son constantes puras para poder testearlo sin abrir el modal.

## No objetivos

- Cambiar el editor, la validación o la lógica de metadata.
- Tocar `app_avanzada.py`, `sdv_core.py` o los tests del núcleo.
- Añadir HTML, CSS ni dependencias.

## Restricciones

- Streamlit 1.65, SDV ≥2.2,<3. Textos en español, iconos Material.
- `st.dataframe` con `alt=`, `hide_index=True`.
- `pii` no es un sdtype: es una casilla que solo aplica a `unknown`.
- Los sdtypes PII del selector son `email`, `first_name`, `last_name`,
  `phone_number` y `country_code`; SDV los genera con Faker.

## Enfoques

- **A. Modal `st.dialog` (elegido).** Popup real, ancho, fuera del flujo hasta
  que se pide. `AppTest` lee su contenido tras pulsar el botón (verificado con
  un spike).
- B. `st.popover` anclado al botón: más ligero, pero la tabla se recorta en
  pantallas estrechas.
- C. `st.expander`: no es un popup y alarga el paso 2.

## El cómo

- Constantes en `app.py`:
  - `AYUDA_SDTYPES: list[tuple[str, str, str, str]]` con
    `(tipo, qué espera, parámetros de la tabla, ejemplo)` para los 12 tipos.
  - `AYUDA_FORMATOS: list[tuple[str, str]]` con `(columna o caso, formatos y
    ejemplo)`: fechas, IDs, numéricos, categóricos y PII.
- Función `mostrar_ayuda()` decorada con
  `@st.dialog("Tipos de datos de SDV", width="large", icon=":material/menu_book:")`:
  un `st.caption` de entrada, un `st.dataframe` con los tipos y otro con los
  formatos, más un enlace a la documentación.
- En el paso 2, tras el caption:
  `if st.button("Ayuda: tipos y formatos", icon=":material/help:", key="btn_ayuda_sdtypes"): mostrar_ayuda()`.
- El botón no depende de que haya datos: la ayuda sirve antes de cargarlos.

## Tests

- `test_boton_ayuda_sdtypes_existe`: el botón aparece en el paso 2.
- `test_popup_ayuda_muestra_tipos_y_formatos`: al pulsarlo, el modal muestra los
  12 tipos, `%Y-%m-%d`, `C-[0-9]{4}` y una mención a Faker/PII.
- `test_constantes_ayuda_cubren_el_selector`: todo `SDTYPES_CORREGIBLES` está en
  `AYUDA_SDTYPES`.

## Lo que queda al implementador

- Textos exactos de cada fila y orden fino de las tablas.
- Ancho de las columnas dentro del modal.
