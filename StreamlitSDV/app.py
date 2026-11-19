"""StreamlitSDV — app didáctica para explicar cómo usar SDV (Synthetic Data Vault).

Cuatro pasos: tus datos -> metadata que detecta SDV -> entrenar y generar -> evaluar.
En cada paso se muestra el código de SDV que se está ejecutando por detrás.
"""
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from sdv.metadata import Metadata
from sdv.single_table import (
    CTGANSynthesizer,
    CopulaGANSynthesizer,
    GaussianCopulaSynthesizer,
    TVAESynthesizer,
)

# ---------------------------------------------------------------- página
st.set_page_config(
    page_title="StreamlitSDV",
    page_icon=":material/database:",
    layout="wide",
)

# ---------------------------------------------------------------- configuración
# Nombre que ve el usuario -> clase del sintetizador de SDV.
MODELOS = {
    "Gaussian Copula": GaussianCopulaSynthesizer,
    "CTGAN": CTGANSynthesizer,
    "TVAE": TVAESynthesizer,
    "CopulaGAN": CopulaGANSynthesizer,
}
# Estos tres son redes neuronales: tardan más y aceptan "epochs".
MODELOS_GENERATIVOS = {"CTGAN", "TVAE", "CopulaGAN"}
DESCRIPCIONES = {
    "Gaussian Copula": "Rápido y buena base: copia la distribución de tus datos.",
    "CTGAN": "Red generativa: captura relaciones complejas, pero entrena lento.",
    "TVAE": "Autoencoder: rápido y estable, buena opción intermedia.",
    "CopulaGAN": "Variante de CTGAN con copulas: más lenta, a veces más fiel.",
}
# Tipos de columna que SDV entiende. "pii" NO existe como sdtype.
SDTYPES_CORREGIBLES = [
    "numerical",
    "categorical",
    "datetime",
    "boolean",
    "id",
    "email",
    "first_name",
    "last_name",
    "phone_number",
    "country_code",
]
TABLA_DEMO = "hoteles"

# Código de SDV que se muestra al alumno (es el mismo que ejecuta la app).
CODIGO_SDV = '''from sdv.metadata import Metadata
from sdv.single_table import GaussianCopulaSynthesizer

# 1) SDV mira los datos y deduce tipos y claves
metadata = Metadata.detect_from_dataframes({"hoteles": df})

# 2) El sintetizador aprende de los datos reales
sintetizador = GaussianCopulaSynthesizer(metadata)
sintetizador.fit({"hoteles": df})

# 3) Se generan filas nuevas, no copias
sintetico = sintetizador.sample(num_rows=500)["hoteles"]'''


# ---------------------------------------------------------------- funciones puras
def tabla_demo() -> pd.DataFrame:
    """Datos de ejemplo: 200 hoteles inventados con semilla fija (reproducible)."""
    rng = np.random.default_rng(42)
    n = 200
    return pd.DataFrame(
        {
            "hotel_id": [f"H-{i:04d}" for i in range(1, n + 1)],
            "ciudad": rng.choice(["Madrid", "Bogotá", "CDMX", "Buenos Aires"], n),
            "estrellas": rng.integers(1, 6, n),
            "habitaciones": rng.integers(10, 400, n),
            "precio_noche": np.round(rng.uniform(50, 450, n), 2),
            "apertura": pd.to_datetime("2020-01-01")
            + pd.to_timedelta(rng.integers(0, 2000, n), unit="D"),
        }
    )


def leer_archivo(nombre: str, contenido: bytes) -> pd.DataFrame:
    """Lee un CSV, un Excel (primera hoja) o un JSON y devuelve un DataFrame."""
    sufijo = nombre.rsplit(".", 1)[-1].lower()
    if sufijo == "csv":
        for encoding in ("utf-8", "latin-1"):
            try:
                return pd.read_csv(io.BytesIO(contenido), encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("No pude decodificar el CSV.")
    if sufijo in ("xlsx", "xls"):
        return pd.read_excel(io.BytesIO(contenido))
    if sufijo == "json":
        return pd.read_json(io.BytesIO(contenido))
    raise ValueError(f"Formato no soportado: {nombre}")


def detectar_metadata(df: pd.DataFrame, tabla: str) -> Metadata:
    """SDV mira los datos y deduce el tipo (sdtype) de cada columna y sus claves."""
    return Metadata.detect_from_dataframes({tabla: df})


def nombre_tabla(archivo: str) -> str:
    """Convierte el nombre del archivo en un nombre de tabla válido."""
    limpio = re.sub(r"[^0-9a-zA-Z_]+", "_", Path(archivo).stem).strip("_").lower()
    return limpio or "datos"


def tabla_medias(real: pd.DataFrame, sintetico: pd.DataFrame) -> pd.DataFrame:
    """Media de cada columna numérica: datos reales frente a sintéticos."""
    comunes = [
        col for col in real.select_dtypes("number").columns if col in sintetico.columns
    ]
    if not comunes:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "real": real[comunes].mean(numeric_only=True).astype(float),
            "sintetico": sintetico[comunes].mean(numeric_only=True).astype(float),
        }
    )


def correlacion(medias: pd.DataFrame) -> float | None:
    """Correlación entre las medias reales y las sintéticas (1 = muy parecido)."""
    if medias.empty or len(medias) < 2:
        return None
    valor = medias["real"].corr(medias["sintetico"])
    return None if pd.isna(valor) else float(valor)


def distribucion(real: pd.Series, sintetico: pd.Series, top: int = 10) -> pd.DataFrame:
    """Porcentaje de los valores más frecuentes en real y en sintético."""
    real_pct = real.astype(str).value_counts(normalize=True).head(top) * 100
    sint_pct = sintetico.astype(str).value_counts(normalize=True).head(top) * 100
    tabla = pd.concat(
        [real_pct.rename("real_%"), sint_pct.rename("sintetico_%")], axis=1
    ).fillna(0.0)
    tabla.index.name = "valor"
    tabla = tabla.reset_index()
    tabla["valor"] = tabla["valor"].astype(str)
    tabla["real_%"] = tabla["real_%"].astype(float)
    tabla["sintetico_%"] = tabla["sintetico_%"].astype(float)
    return tabla


def entrenar(
    df: pd.DataFrame,
    metadata: Metadata,
    tabla: str,
    modelo: str,
    filas: int,
    epocas: int = 15,
) -> pd.DataFrame:
    """Entrena el sintetizador elegido y devuelve las filas sintéticas."""
    if modelo in MODELOS_GENERATIVOS:
        sintetizador = MODELOS[modelo](
            metadata, epochs=epocas, verbose=False, locales=["es_ES"]
        )
    else:
        sintetizador = MODELOS[modelo](metadata, locales=["es_ES"])
    sintetizador.fit({tabla: df})
    salida = sintetizador.sample(num_rows=filas)
    # Con una tabla, SDV devuelve {tabla: DataFrame} o un DataFrame.
    return salida[tabla] if isinstance(salida, dict) else salida


def _cargar(df: pd.DataFrame, tabla: str) -> None:
    """Guarda los datos en la sesión y detecta su metadata."""
    st.session_state["df"] = df
    st.session_state["tabla"] = tabla
    st.session_state["sintetico"] = None
    try:
        st.session_state["metadata"] = detectar_metadata(df, tabla)
    except Exception as exc:  # noqa: BLE001 - SDV puede rechazar los datos
        st.session_state["metadata"] = None
        st.error(f"No pude detectar la metadata: {exc}")


# ---------------------------------------------------------------- estado
ss = st.session_state
ss.setdefault("df", None)
ss.setdefault("tabla", None)
ss.setdefault("metadata", None)
ss.setdefault("sintetico", None)

# ---------------------------------------------------------------- cabecera
st.title("StreamlitSDV", icon=":material/database:")
st.caption(
    "Aprende a generar datos sintéticos con [SDV](https://docs.sdv.dev/sdv) "
    "en cuatro pasos. Todo lo que hace la app está en el código de cada paso."
)

# ---------------------------------------------------------------- paso 1
with st.container(border=True):
    st.badge("Paso 1", color="violet")
    st.subheader("Tus datos", icon=":material/table_view:")
    st.caption("Sube un archivo real o usa los datos de ejemplo.")

    subido = st.file_uploader(
        "Archivo CSV, Excel o JSON",
        type=["csv", "xlsx", "xls", "json"],
        key="archivo",
        help="Un archivo = una tabla. En Excel se lee la primera hoja.",
    )
    if st.button("Usar datos de ejemplo", icon=":material/casino:", key="btn_demo"):
        _cargar(tabla_demo(), TABLA_DEMO)

    # Solo se relee si cambió el archivo (nombre y tamaño).
    if subido is not None and ss.get("archivo_visto") != (subido.name, subido.size):
        try:
            df_subido = leer_archivo(subido.name, subido.getvalue())
        except Exception as exc:  # noqa: BLE001 - archivo del usuario
            st.error(f"No pude leer el archivo: {exc}")
        else:
            ss["archivo_visto"] = (subido.name, subido.size)
            _cargar(df_subido, nombre_tabla(subido.name))

    if ss.df is not None:
        st.dataframe(
            ss.df.head(10),
            alt="Primeras diez filas de los datos reales",
        )
        st.caption(
            f"{ss.tabla}: {ss.df.shape[0]} filas x {ss.df.shape[1]} columnas."
        )

# ---------------------------------------------------------------- paso 2
with st.container(border=True):
    st.badge("Paso 2", color="violet")
    st.subheader("Metadata detectada por SDV", icon=":material/account_tree:")
    st.caption(
        "La metadata dice qué tipo tiene cada columna. SDV la deduce solo, "
        "pero puedes corregir una columna mal clasificada."
    )
    st.code(CODIGO_SDV, language="python")

    if ss.df is not None and ss.metadata is None:
        # Estado sembrado a mano (tests) o detección previa fallida.
        try:
            ss.metadata = detectar_metadata(ss.df, ss.tabla or "datos")
        except Exception as exc:  # noqa: BLE001
            st.error(f"No pude detectar la metadata: {exc}")

    if ss.metadata is not None:
        columna, tipo = st.columns(2)
        elegida = columna.selectbox("Columna", list(ss.df.columns), key="sel_columna")
        nuevo_tipo = tipo.selectbox("Nuevo tipo", SDTYPES_CORREGIBLES, key="sel_sdtype")
        if st.button("Aplicar tipo", key="btn_aplicar"):
            try:
                ss.metadata.update_column(
                    column_name=elegida, sdtype=nuevo_tipo, table_name=ss.tabla
                )
                st.success(f"`{elegida}` ahora es `{nuevo_tipo}`.")
            except Exception as exc:  # noqa: BLE001
                st.error(f"No pude cambiar el tipo: {exc}")
        st.json(ss.metadata.to_dict())
    else:
        st.info("Carga datos en el paso 1 para ver la metadata.")

# Sin datos no hay nada que entrenar: se detiene aquí.
if ss.df is None:
    st.stop()

# ---------------------------------------------------------------- paso 3
with st.container(border=True):
    st.badge("Paso 3", color="violet")
    st.subheader("Entrenar y generar", icon=":material/tune:")
    st.caption(
        "El sintetizador aprende la distribución de tus datos y genera filas "
        "nuevas con `fit` y `sample`."
    )

    # Las redes neuronales aceptan épocas; la copula gaussiana no.
    modelo = st.selectbox(
        "Algoritmo",
        list(MODELOS),
        key="sel_modelo",
        help="Gaussian Copula es el más rápido para empezar.",
    )
    epocas = 15
    if modelo in MODELOS_GENERATIVOS:
        epocas = st.slider(
            "Épocas de entrenamiento",
            min_value=1,
            max_value=100,
            value=15,
            key="slider_epocas",
            help="Cuántas vueltas da la red neuronal. Más épocas, más tiempo.",
        )

    filas = st.number_input(
        "Filas sintéticas",
        min_value=10,
        max_value=100_000,
        value=500,
        step=50,
        key="num_filas",
    )
    st.caption(DESCRIPCIONES[modelo])

    if st.button(
        "Entrenar y generar",
        type="primary",
        icon=":material/play_arrow:",
        key="btn_entrenar",
    ):
        if ss.metadata is None:
            st.error("No pude generar los datos: no hay metadata válida.")
        else:
            try:
                with st.spinner("Entrenando el sintetizador…"):
                    ss.sintetico = entrenar(
                        ss.df, ss.metadata, ss.tabla, modelo, int(filas), int(epocas)
                    )
            except Exception as exc:  # noqa: BLE001 - SDV puede fallar con pocos datos
                ss.sintetico = None
                st.error(f"No pude generar los datos: {exc}")

# ---------------------------------------------------------------- paso 4
with st.container(border=True):
    st.badge("Paso 4", color="violet")
    st.subheader("Evaluación", icon=":material/insights:")
    st.caption("Compara los datos reales con los sintéticos antes de usarlos.")

    if ss.sintetico is None:
        st.info("Genera datos en el paso 3 para ver la comparación.")
    else:
        real, sintetico = ss.df, ss.sintetico
        medias = tabla_medias(real, sintetico)
        parecido = correlacion(medias)

        c1, c2, c3 = st.columns(3)
        c1.metric(
            "Filas reales", len(real), icon=":material/table_rows:", border=True
        )
        c2.metric(
            "Filas sintéticas",
            len(sintetico),
            icon=":material/auto_awesome:",
            border=True,
        )
        c3.metric(
            "Correlación de medias",
            f"{parecido:.3f}" if parecido is not None else "—",
            icon=":material/timeline:",
            border=True,
            help="Cuanto más cerca de 1, más se parecen las medias. Necesita 2+ columnas numéricas.",
        )

        if not medias.empty:
            st.dataframe(
                medias, alt="Medias reales frente a sintéticas por columna numérica"
            )

        # Solo columnas de texto/fecha: se comparan como categorías.
        categoricas = [
            col
            for col in real.columns
            if col in sintetico.columns
            and not pd.api.types.is_numeric_dtype(real[col])
            and not pd.api.types.is_datetime64_any_dtype(real[col])
        ]
        if categoricas:
            columna = st.selectbox(
                "Columna categórica", categoricas, key="sel_categoria"
            )
            dist = distribucion(real[columna], sintetico[columna])
            st.bar_chart(
                dist,
                x="valor",
                y=["real_%", "sintetico_%"],
                alt="Porcentaje de cada valor: real frente a sintético",
            )

        st.dataframe(
            sintetico.head(10), alt="Primeras diez filas de los datos sintéticos"
        )
        st.download_button(
            "Descargar CSV",
            sintetico.to_csv(index=False).encode("utf-8"),
            file_name="sintetico.csv",
            mime="text/csv",
            icon=":material/download:",
        )

# ---------------------------------------------------------------- cierre
with st.expander("¿Qué hace SDV por dentro?", icon=":material/lightbulb:"):
    st.markdown(
        """
1. **Metadata**: SDV lee tus datos y decide el tipo de cada columna
   (`numerical`, `categorical`, `datetime`, `id`…) y qué columnas son claves.
2. **Sintetizador**: eliges un algoritmo. Aprende la distribución conjunta
   de tus columnas, no los registros concretos.
3. **`fit`**: el entrenamiento. Guarda esa distribución en el objeto
   sintetizador.
4. **`sample`**: genera filas nuevas. Nunca devuelve copias exactas de tus
   datos reales.
        """
    )
    st.caption(
        "Documentación oficial: https://docs.sdv.dev/sdv"
    )
