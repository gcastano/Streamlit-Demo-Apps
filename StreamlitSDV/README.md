# StreamlitSDV

App **Streamlit** didáctica para generar **datos sintéticos tabulares** con
[SDV (Synthetic Data Vault)](https://docs.sdv.dev/sdv).

## Dos versiones

| App | Para qué |
|-----|----------|
| `app.py` | **Didáctica**: cuatro pasos (datos → metadata → generar → evaluar), código comentado y el flujo de SDV a la vista. Empieza aquí. |
| `app_avanzada.py` | **Completa**: dos modos (archivos o diseñador de esquemas), tablas relacionadas con HMA, reglas de cardinalidad y exportación ZIP. Usa `sdv_core.py`. |

## Uso

```bash
pip install -r requirements.txt
streamlit run app.py
```

Para la versión completa: `streamlit run app_avanzada.py`.

## Flujo de SDV que ilustra la app

1. **Metadata**: `Metadata.detect_from_dataframes` deduce el `sdtype` de cada
   columna y las claves. En el paso 2 puedes editarla en una tabla —tipo,
   clave primaria, nulos, formato, decimales, rangos, valores, alta
   cardinalidad y PII— y el JSON y los pasos siguientes cambian al instante.
2. **Sintetizador**: `GaussianCopulaSynthesizer`, `CTGANSynthesizer`,
   `TVAESynthesizer` o `CopulaGANSynthesizer` (una tabla).
3. **`fit`**: el sintetizador aprende la distribución de tus datos reales.
4. **`sample(num_rows=n)`**: genera exactamente `n` filas nuevas.

La app avanzada añade `HMASynthesizer` para varias tablas relacionadas, con
`sample_scale` o filas exactas en la tabla raíz.

## Estructura

```
app.py                       App didáctica (empieza aquí)
app_avanzada.py              App completa de referencia
sdv_core.py                  Lógica de la app avanzada (sin Streamlit)
tests/test_app_didactica.py  Tests de la app didáctica (streamlit.testing)
tests/test_sdv_app.py        Tests del núcleo
.streamlit/config.toml       Tema claro/oscuro nativo
docs/superpowers/            Diseño y plan de la reescritura
```

## Apariencia

Sin CSS ni HTML: solo tema nativo y parámetros `icon=`.

- `.streamlit/config.toml` define `[theme.light]` y `[theme.dark]`, así que el
  modo se puede alternar desde el menú de Streamlit.
- Fuentes Inter y JetBrains Mono desde Google Fonts. Sin internet, el navegador
  usa su fuente por defecto y el resto del tema no cambia.
- Iconos Material Symbols (`:material/...:`), nunca emojis.

## Tests

```bash
pip install pytest
pytest tests/ -q
```

La app didáctica se prueba con `streamlit.testing.v1.AppTest`: carga los datos
demo, entrena un sintetizador y comprueba el resultado sin abrir navegador.
Como `AppTest` no puede pulsar celdas de `st.data_editor`, los tests del editor
parchean `streamlit.data_editor` y devuelven la tabla ya editada.

## Notas

- Los datos sintéticos aprenden patrones estadísticos; no son datos reales.
  Revisa la evaluación antes de compartirlos.
- En la app didáctica, CTGAN/TVAE/CopulaGAN usan 15 épocas por defecto (slider
  visible). En `app_avanzada.py` son 50 (`EPOCHS`), así que pueden tardar
  minutos con muchos datos.
