"""StreamlitSDV — app didáctica para explicar cómo usar SDV (Synthetic Data Vault).

Cuatro pasos: datos -> metadata -> entrenar y generar -> evaluar. En cada paso
se muestra el código de SDV que se ejecuta por detrás.

==============================================================================
GUÍA DE INSTALACIÓN DE LIBRERÍAS (pip install):
------------------------------------------------------------------------------
Para ejecutar este script necesitas instalar las siguientes dependencias:

    pip install streamlit pandas numpy sdv openpyxl

Explicación de cada librería utilizada:
- `streamlit`: Framework para construir aplicaciones web interactivas en Python
               enfocadas en Ciencia de Datos y Machine Learning sin escribir HTML/JS/CSS.
- `pandas`: Manipulación y análisis de estructuras de datos tabulares (DataFrames).
- `numpy`: Cálculo numérico optimizado y generación de números pseudoaleatorios.
- `sdv` (Synthetic Data Vault): Ecosistema para modelar y sintetizar datos tabulares
               usando técnicas estadísticas y de Deep Learning (Copulas, CTGAN, TVAE).
- `openpyxl`: Motor complementario que permite a pandas leer y procesar archivos Excel (.xlsx).
- `io`, `re`, `pathlib`: Módulos integrados en la librería estándar de Python (no requieren instalación).
==============================================================================
"""
from __future__ import annotations

# Librerías de la biblioteca estándar de Python (no requieren 'pip install')
import io  # Manejo de flujos de entrada/salida en memoria (BytesIO para leer buffers de archivos)
import re  # Operaciones con expresiones regulares para limpieza de cadenas
from pathlib import Path  # Manejo orientado a objetos de rutas de archivos

# Librerías externas (requieren 'pip install')
import numpy as np  # Álgebra lineal y generación de números aleatorios
import pandas as pd  # Manipulación estructurada de tablas de datos (DataFrames)
import streamlit as st  # Creación de interfaces web interactivas

# Configuración inicial de la página en Streamlit (título en pestaña, ícono y ancho completo)
st.set_page_config(page_title="StreamlitSDV", page_icon=":material/database:",
                   layout="wide")

# ---------------------------------------------------------------- configuración
# Nombres que ve el usuario. Las clases de SDV se importan en el primer uso
# (ver _sdv): arrastran torch y en frío tardan varios segundos.
MODELOS = ("Gaussian Copula", "CTGAN", "TVAE", "CopulaGAN")
# Estos tres son redes neuronales: tardan más y aceptan "epochs".
MODELOS_GENERATIVOS = {"CTGAN", "TVAE", "CopulaGAN"}
DESCRIPCIONES = {
    "Gaussian Copula": "Rápido y buena base: copia la distribución de tus datos.",
    "CTGAN": "Red generativa: captura relaciones complejas, entrena lento.",
    "TVAE": "Autoencoder: rápido y estable, buena opción intermedia.",
    "CopulaGAN": "Variante de CTGAN con copulas: más lenta, a veces más fiel.",
}
# Tipos de columna que SDV entiende. Ojo: "pii" NO existe como sdtype.
SDTYPES_CORREGIBLES = ["numerical", "categorical", "ordinal", "datetime", "boolean",
                       "id", "unknown", "email", "first_name", "last_name",
                       "phone_number", "country_code"]
TABLA_DEMO = "hoteles"

# Contenido del popup de ayuda. Son datos puros para poder testearlos sin abrir
# el modal; una fila por sdtype del selector, en el mismo orden.
AYUDA_SDTYPES = [
    {"tipo": "numerical", "espera": "Números enteros o decimales",
     "parametros": "range_min, range_max, decimal_places",
     "ejemplo": "precio entre 0 y 450 con 2 decimales"},
    {"tipo": "categorical", "espera": "Texto repetido en categorías",
     "parametros": "range_values, high_cardinality",
     "ejemplo": "web, app, agencia"},
    {"tipo": "ordinal", "espera": "Categorías con un orden natural",
     "parametros": "range_values, high_cardinality",
     "ejemplo": "1 a 5 estrellas"},
    {"tipo": "datetime", "espera": "Fechas u horas",
     "parametros": "datetime_format, range_min, range_max",
     "ejemplo": "2026-11-22"},
    {"tipo": "boolean", "espera": "Verdadero o falso",
     "parametros": "ninguno",
     "ejemplo": "True / False"},
    {"tipo": "id", "espera": "Identificador único (PK o FK)",
     "parametros": "regex_format",
     "ejemplo": "C-0001"},
    {"tipo": "unknown", "espera": "Texto libre sin tipo claro",
     "parametros": "pii (anonimizar)",
     "ejemplo": "notas, comentarios"},
    {"tipo": "email", "espera": "Correo electrónico (PII)",
     "parametros": "sin formato: Faker genera uno nuevo",
     "ejemplo": "ana@ejemplo.com"},
    {"tipo": "first_name", "espera": "Nombre de pila (PII)",
     "parametros": "sin formato: Faker genera uno nuevo",
     "ejemplo": "Ana"},
    {"tipo": "last_name", "espera": "Apellido (PII)",
     "parametros": "sin formato: Faker genera uno nuevo",
     "ejemplo": "García"},
    {"tipo": "phone_number", "espera": "Teléfono (PII)",
     "parametros": "sin formato: Faker genera uno nuevo",
     "ejemplo": "+34 600 123 456"},
    {"tipo": "country_code", "espera": "Código ISO de país (PII)",
     "parametros": "sin formato: Faker genera uno nuevo",
     "ejemplo": "ES"},
]
AYUDA_FORMATOS = [
    {"columna": "Formato · datetime",
     "formatos": "%Y-%m-%d · %d/%m/%Y · %Y-%m-%d %H:%M:%S",
     "ejemplo": "2026-11-22 · 22/11/2026 · 2026-11-22 14:30:00"},
    {"columna": "Formato · id",
     "formatos": "regex: C-[0-9]{4} · [0-9]{4} · [A-Z]{2}-[0-9]{4} · "
                 "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
     "ejemplo": "C-0001 · 0001 · AB-1234 · 550e8400-e29b-41d4-a716-446655440000"},
    {"columna": "Mínimo / máximo · numerical",
     "formatos": "números; la app acepta coma decimal",
     "ejemplo": "0 y 450"},
    {"columna": "Decimales · numerical",
     "formatos": "entero mayor o igual que 0",
     "ejemplo": "2"},
    {"columna": "Valores · categorical / ordinal",
     "formatos": "separados por comas; vacío = SDV aprende de los datos",
     "ejemplo": "web, app, agencia"},
    {"columna": "PII · email, first_name, last_name, phone_number, country_code",
     "formatos": "sin formato: Faker genera valores nuevos",
     "ejemplo": "ana@ejemplo.com"},
]

# Contenido del popup de ayuda de algoritmos (paso 3).
AYUDA_ALGORITMOS = [
    {"algoritmo": "Gaussian Copula",
     "qué_hace": "Ajusta cópulas gaussianas a las marginales",
     "cuándo_usarlo": "Primera prueba; rápido y buena base",
     "coste": "Segundos"},
    {"algoritmo": "CTGAN",
     "qué_hace": "Red generativa adversaria condicional",
     "cuándo_usarlo": "Relaciones no lineales complejas",
     "coste": "Minutos (usa épocas)"},
    {"algoritmo": "TVAE",
     "qué_hace": "Autoencoder variacional tabular",
     "cuándo_usarlo": "Equilibrio velocidad/fidelidad",
     "coste": "Segundos-minutos (usa épocas)"},
    {"algoritmo": "CopulaGAN",
     "qué_hace": "CTGAN con capa de cópulas",
     "cuándo_usarlo": "Más fiel que CTGAN, más lento",
     "coste": "Minutos (usa épocas)"},
]

@st.dialog("Algoritmos de SDV", width="large", icon=":material/tune:")
def mostrar_ayuda_algoritmos() -> None:
    """Muestra un modal informativo en Streamlit sobre los algoritmos de SDV.

    Explica las características, casos de uso recomendados y costo computacional
    de cada sintetizador tabular disponible.
    """
    st.caption("Cuatro sintetizadores para una tabla. Elige por tiempo y fidelidad.")
    # Transformación pandas: conversión de lista de diccionarios a DataFrame y renombrado de columnas
    st.dataframe(pd.DataFrame(AYUDA_ALGORITMOS).rename(columns={
        "algoritmo": "Algoritmo",
        "qué_hace": "Qué hace",
        "cuándo_usarlo": "Cuándo usarlo",
        "coste": "Coste"
    }), hide_index=True, alt="Algoritmos de SDV")
    st.caption("Épocas: una vuelta completa a los datos. Más épocas = más tiempo, "
               "no siempre mejor. Empieza con 15.")
    st.caption("Esta app entrena una sola tabla. Para varias relacionadas, "
               "HMA en app_avanzada.py.")


# Es el mismo código que ejecuta la app: el alumno puede copiarlo y probarlo.
CODIGO_SDV = '''from sdv.metadata import Metadata
from sdv.single_table import GaussianCopulaSynthesizer

# 1) SDV mira los datos y deduce tipos y claves
metadata = Metadata.detect_from_dataframes({"hoteles": df})

# 2) El sintetizador aprende de los datos reales
sintetizador = GaussianCopulaSynthesizer(metadata)
sintetizador.fit({"hoteles": df})

# 3) Se generan filas nuevas, no copias
sintetico = sintetizador.sample(num_rows=500)["hoteles"]'''


# ---------------------------------------------------------------- funciones
@st.cache_resource(show_spinner="Cargando SDV…")
def _sdv():
    """Carga de forma diferida (lazy load) y en caché las librerías de SDV.

    Importa PyTorch y SDV solo cuando es necesario para evitar bloquear la carga
    inicial de la interfaz web en Streamlit.

    Returns:
        tuple: (Metadata, dict con las clases de sintetizadores disponibles).
    """
    from sdv.metadata import Metadata
    from sdv.single_table import (CTGANSynthesizer, CopulaGANSynthesizer,
                                  GaussianCopulaSynthesizer, TVAESynthesizer)
    return Metadata, {
        "Gaussian Copula": GaussianCopulaSynthesizer,
        "CTGAN": CTGANSynthesizer,
        "TVAE": TVAESynthesizer,
        "CopulaGAN": CopulaGANSynthesizer,
    }


def tabla_demo() -> pd.DataFrame:
    """Genera un DataFrame de ejemplo sintético con 200 filas sobre hoteles.

    Aplica transformaciones de pandas y numpy para simular identificadores,
    categorías, calificaciones enteras, precios continuos y fechas dinámicas.

    Returns:
        pd.DataFrame: Conjunto de datos reproducibles con tipos mixtos.
    """
    # Generador de números aleatorios con semilla fija (42) para asegurar reproducibilidad
    rng = np.random.default_rng(42)
    n = 200
    # Construcción del DataFrame mediante un diccionario de columnas
    return pd.DataFrame({
        "hotel_id": [f"H-{i:04d}" for i in range(1, n + 1)],
        "ciudad": rng.choice(["Madrid", "Bogotá", "CDMX", "Buenos Aires"], n),
        "estrellas": rng.integers(1, 6, n),
        "habitaciones": rng.integers(10, 400, n),
        # np.round redondea los valores flotantes a dos cifras decimales
        "precio_noche": np.round(rng.uniform(50, 450, n), 2),
        # Transformación pandas: conversión a tipo fecha y suma de desplazamientos temporales (Timedelta)
        "apertura": pd.to_datetime("2020-01-01")
        + pd.to_timedelta(rng.integers(0, 2000, n), unit="D"),
    })


def leer_archivo(nombre: str, contenido: bytes) -> pd.DataFrame:
    """Lee el contenido binario de un archivo subido y lo convierte a DataFrame.

    Soporta formatos CSV (probando codificaciones UTF-8 y Latin-1), Excel (XLSX, XLS)
    y JSON a través de buffers de memoria `io.BytesIO`.

    Args:
        nombre: Nombre original del archivo con su extensión.
        contenido: Cadena binaria de bytes con los datos del archivo.

    Returns:
        pd.DataFrame: Datos cargados en memoria.

    Raises:
        ValueError: Si la codificación del CSV falla o si el formato no está soportado.
    """
    sufijo = nombre.rsplit(".", 1)[-1].lower()
    if sufijo == "csv":
        # Transformación pandas: intento de lectura con diferentes encodings para evitar errores de decodificación
        for encoding in ("utf-8", "latin-1"):
            try:
                return pd.read_csv(io.BytesIO(contenido), encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("No pude decodificar el CSV.")
    if sufijo in ("xlsx", "xls"):
        # Transformación pandas: lectura de archivos de hoja de cálculo usando openpyxl por debajo
        return pd.read_excel(io.BytesIO(contenido))
    if sufijo == "json":
        # Transformación pandas: parsing de estructura JSON en un DataFrame tabular
        return pd.read_json(io.BytesIO(contenido))
    raise ValueError(f"Formato no soportado: {nombre}")


def detectar_metadata(df: pd.DataFrame, tabla: str) -> Metadata:
    """Infiere y genera el esquema de metadata de SDV a partir de un DataFrame.

    Analiza automáticamente los tipos estadísticos (sdtypes), claves primarias
    y restricciones de las columnas.

    Args:
        df: DataFrame de pandas a inspeccionar.
        tabla: Nombre representativo asignado a la tabla.

    Returns:
        Metadata: Objeto de metadatos de SDV configurado.
    """
    Metadata, _ = _sdv()
    return Metadata.detect_from_dataframes({tabla: df})


def entrenar(df: pd.DataFrame, metadata: Metadata, tabla: str, modelo: str,
             filas: int, epocas: int = 15) -> pd.DataFrame:
    """Entrena un modelo sintetizador seleccionado y genera nuevas filas artificiales.

    Args:
        df: Datos originales de entrenamiento.
        metadata: Definición de tipos y restricciones del esquema.
        tabla: Nombre de la tabla en el diccionario de datos.
        modelo: Nombre del algoritmo seleccionado (Gaussian Copula, CTGAN, TVAE, etc.).
        filas: Cantidad de nuevas filas sintéticas a generar.
        epocas: Número de épocas para modelos basados en redes neuronales.

    Returns:
        pd.DataFrame: Nuevos datos sintéticos muestreados.
    """
    kwargs = {"epochs": epocas, "verbose": False} if modelo in MODELOS_GENERATIVOS else {}
    # TVAE no acepta `locales` en SDV 2.2 (los demás sí lo usan para los sdtypes PII).
    if modelo != "TVAE":
        kwargs["locales"] = ["es_ES"]
    _, modelos = _sdv()
    sintetizador = modelos[modelo](metadata, **kwargs)
    sintetizador.fit({tabla: df})
    salida = sintetizador.sample(num_rows=filas)
    # Con una tabla, SDV devuelve {tabla: DataFrame} o un DataFrame.
    return salida[tabla] if isinstance(salida, dict) else salida


def tabla_medias(real: pd.DataFrame, sintetico: pd.DataFrame) -> pd.DataFrame:
    """Calcula y compara la media de cada columna numérica entre datos reales y sintéticos.

    Args:
        real: DataFrame con datos originales.
        sintetico: DataFrame con datos generados por SDV.

    Returns:
        pd.DataFrame: Tabla con columnas 'real' y 'sintetico' conteniendo las medias calculadas.
    """
    # Transformación pandas: filtrar únicamente columnas con tipos numéricos presentes en ambos DataFrames
    comunes = [c for c in real.select_dtypes("number").columns
               if c in sintetico.columns]
    if not comunes:
        return pd.DataFrame()
    # Transformación pandas: cálculo de la media aritmética por columna forzando conversión a float
    return pd.DataFrame({
        "real": real[comunes].mean(numeric_only=True).astype(float),
        "sintetico": sintetico[comunes].mean(numeric_only=True).astype(float),
    })


def correlacion(medias: pd.DataFrame) -> float | None:
    """Calcula el coeficiente de correlación de Pearson entre las medias reales y sintéticas.

    Args:
        medias: DataFrame generado por `tabla_medias` con columnas 'real' y 'sintetico'.

    Returns:
        float | None: Coeficiente de correlación (entre -1 y 1) o None si no hay suficientes columnas.
    """
    if medias.empty or len(medias) < 2:
        return None
    # Transformación pandas: método .corr() entre dos series numéricas
    valor = medias["real"].corr(medias["sintetico"])
    return None if pd.isna(valor) else float(valor)


def distribucion(real: pd.Series, sintetico: pd.Series, top: int = 10) -> pd.DataFrame:
    """Compara las frecuencias relativas porcentuales de los valores más comunes de una columna.

    Args:
        real: Serie de pandas de la columna original.
        sintetico: Serie de pandas de la columna sintética generada.
        top: Número máximo de categorías más frecuentes a comparar.

    Returns:
        pd.DataFrame: Tabla con los porcentajes de aparición ('real_%' y 'sintetico_%') ordenados.
    """
    # Transformación pandas: value_counts(normalize=True) obtiene frecuencias relativas (multiplicadas por 100 para %)
    real_pct = real.astype(str).value_counts(normalize=True).head(top) * 100
    sint_pct = sintetico.astype(str).value_counts(normalize=True).head(top) * 100
    # Transformación pandas: unir horizontalmente (axis=1), rellenar categorías ausentes con 0.0 y limpiar índice
    tabla = pd.concat([real_pct.rename("real_%"), sint_pct.rename("sintetico_%")],
                      axis=1).fillna(0.0)
    tabla.index.name = "valor"
    # reset_index convierte el índice categórico en una columna regular del DataFrame
    tabla = tabla.reset_index()
    tabla["valor"] = tabla["valor"].astype(str)
    tabla["real_%"] = tabla["real_%"].astype(float)
    tabla["sintetico_%"] = tabla["sintetico_%"].astype(float)
    return tabla


def nombre_tabla(archivo: str) -> str:
    """Convierte el nombre de un archivo en un identificador limpio apto para tablas.

    Args:
        archivo: Ruta o nombre del archivo subido.

    Returns:
        str: Nombre saneado sin caracteres especiales en minúsculas.
    """
    limpio = re.sub(r"[^0-9a-zA-Z_]+", "_", Path(archivo).stem).strip("_").lower()
    return limpio or "datos"


def _texto(valor) -> str:
    """Convierte un valor de celda a cadena limpia, retornando texto vacío si es nulo.

    Args:
        valor: Cualquier elemento o celda de un DataFrame.

    Returns:
        str: Cadena sin espacios laterales o cadena vacía si es NaN/None.
    """
    return "" if pd.isna(valor) else str(valor).strip()


def _numero(valor) -> float | None:
    """Convierte una cadena o número a float, admitiendo formato con coma decimal.

    Args:
        valor: Valor numérico o representación en texto.

    Returns:
        float | None: Número decimal procesado o None si el campo está vacío.
    """
    limpio = _texto(valor).replace(",", ".")
    return float(limpio) if limpio else None


def _si(valor) -> bool:
    """Determina si un valor representa un booleano verdadero asegurando control de nulos.

    Args:
        valor: Booleano, valor numérico o nulo.

    Returns:
        bool: True si es equivalente a verdadero y no es nulo, False en caso contrario.
    """
    return bool(valor) if pd.notna(valor) else False


def filas_metadata(metadata: Metadata, tabla: str) -> pd.DataFrame:
    """Extrae el diccionario de metadata de SDV y lo convierte en un DataFrame editable.

    Args:
        metadata: Instancia del objeto Metadata de SDV.
        tabla: Nombre de la tabla a inspeccionar dentro de la metadata.

    Returns:
        pd.DataFrame: Tabla estructurada con las propiedades configurables de cada columna.
    """
    datos = metadata.to_dict()["tables"][tabla]
    claves = datos.get("primary_key") or []
    claves = [claves] if isinstance(claves, str) else claves
    filas = []
    for nombre, info in datos["columns"].items():
        filas.append({
            "columna": nombre,
            "tipo": info["sdtype"],
            "clave_primaria": nombre in claves,
            "nulos": bool(info.get("range_is_nullable", False)),
            "formato": info.get("datetime_format") or info.get("regex_format") or "",
            "decimales": info.get("decimal_places"),
            "minimo": "" if "range_min" not in info else str(info["range_min"]),
            "maximo": "" if "range_max" not in info else str(info["range_max"]),
            "valores": ", ".join(str(v) for v in info.get("range_values", [])),
            "alta_cardinalidad": bool(info.get("high_cardinality", False)),
            "pii": bool(info.get("pii", False)),
        })
    tabla_filas = pd.DataFrame(filas)
    # Transformación pandas: coerción a numérico (NumberColumn en Streamlit requiere tipo numérico)
    tabla_filas["decimales"] = pd.to_numeric(tabla_filas["decimales"], errors="coerce")
    return tabla_filas


def aplicar_filas(metadata: Metadata, tabla: str, filas: pd.DataFrame) -> list[str]:
    """Actualiza la metadata de SDV aplicando los cambios realizados en el DataFrame editable.

    Valida tipos numéricos, rangos mínimos/máximos, expresiones regulares para IDs,
    valores categóricos y claves primarias.

    Args:
        metadata: Objeto Metadata a modificar en memoria.
        tabla: Nombre de la tabla a modificar.
        filas: DataFrame editado por el usuario con las nuevas configuraciones.

    Returns:
        list[str]: Lista con mensajes de error descriptivos si falló alguna validación.
    """
    errores = []
    actuales = metadata.to_dict()["tables"][tabla]["columns"]
    # Iteración fila por fila sobre el DataFrame editado
    for _, fila in filas.iterrows():
        columna = str(fila["columna"])
        tipo = _texto(fila["tipo"])
        cambio_tipo = actuales.get(columna, {}).get("sdtype") != tipo
        kwargs = {"sdtype": tipo, "range_is_nullable": _si(fila["nulos"])}

        # Al cambiar de tipo no se arrastran los parámetros del tipo anterior:
        # un `minimo` numérico no es una fecha válida.
        if not cambio_tipo:
            if tipo == "numerical":
                try:
                    minimo, maximo = _numero(fila["minimo"]), _numero(fila["maximo"])
                except ValueError:
                    errores.append(f"`{columna}`: `minimo` y `maximo` deben ser números.")
                    continue
                for clave, valor in (("range_min", minimo), ("range_max", maximo)):
                    if valor is not None:
                        kwargs[clave] = valor
                if pd.notna(fila["decimales"]):
                    kwargs["decimal_places"] = int(fila["decimales"])
            elif tipo == "datetime":
                formato = _texto(fila["formato"])
                if formato:
                    kwargs["datetime_format"] = formato
                for clave, celda in (("range_min", "minimo"), ("range_max", "maximo")):
                    valor = _texto(fila[celda])
                    if valor:
                        kwargs[clave] = valor
            elif tipo in ("categorical", "ordinal"):
                texto = _texto(fila["valores"])
                previos = actuales.get(columna, {}).get("range_values", [])
                if previos and texto == ", ".join(str(v) for v in previos):
                    # Sin cambios: se conservan los tipos originales (p. ej. ordinales int).
                    kwargs["range_values"] = previos
                else:
                    valores = [v.strip() for v in texto.split(",") if v.strip()]
                    if valores:
                        kwargs["range_values"] = valores
                kwargs["high_cardinality"] = _si(fila["alta_cardinalidad"])
            elif tipo == "id":
                formato = _texto(fila["formato"])
                if formato:
                    kwargs["regex_format"] = formato
            elif tipo == "unknown":
                kwargs["pii"] = _si(fila["pii"])

        try:
            metadata.update_column(column_name=columna, table_name=tabla, **kwargs)
        except Exception as exc:  # noqa: BLE001 - SDV valida cada columna
            errores.append(f"`{columna}`: {exc}")

    # Validación y asignación de Primary Key en el esquema
    marcadas = [f["columna"] for _, f in filas.iterrows() if _si(f["clave_primaria"])]
    actual = metadata.to_dict()["tables"][tabla].get("primary_key")
    try:
        if len(marcadas) > 1:
            errores.append("Solo puede haber una clave primaria.")
        elif marcadas and actual != marcadas[0]:
            metadata.set_primary_key(marcadas[0], table_name=tabla)
        elif not marcadas and actual:
            metadata.remove_primary_key(table_name=tabla)
    except Exception as exc:  # noqa: BLE001 - p. ej. una columna que no es id
        errores.append(f"Clave primaria: {exc}")
    return errores


def _cargar(df: pd.DataFrame, tabla: str) -> None:
    """Almacena el DataFrame en `st.session_state` e inicializa su detección de metadata.

    Args:
        df: DataFrame de datos cargado por el usuario o demo.
        tabla: Nombre representativo de la tabla cargada.
    """
    st.session_state["df"] = df
    st.session_state["tabla"] = tabla
    st.session_state["sintetico"] = None
    # Clave nueva para el editor: así no hereda las ediciones del dataset anterior.
    st.session_state["version_editor"] = st.session_state.get("version_editor", 0) + 1
    try:
        st.session_state["metadata"] = detectar_metadata(df, tabla)
    except Exception as exc:  # noqa: BLE001 - SDV puede rechazar los datos
        st.session_state["metadata"] = None
        st.error(f"No pude detectar la metadata: {exc}")


# ---------------------------------------------------------------- estado
# Inicialización de variables de estado global de la aplicación (st.session_state)
ss = st.session_state
ss.setdefault("df", None)
ss.setdefault("tabla", None)
ss.setdefault("metadata", None)
ss.setdefault("sintetico", None)
ss.setdefault("sintetizador", None)
ss.setdefault("version_editor", 0)


@st.dialog("Tipos de datos de SDV", width="large", icon=":material/menu_book:")
def mostrar_ayuda() -> None:
    """Muestra un modal con la guía de tipos de datos estadísticos (sdtypes) y formatos."""
    st.caption("El `sdtype` decide cómo SDV aprende y genera cada columna. "
               "Los parámetros de la tabla solo aplican al tipo indicado.")
    st.dataframe(pd.DataFrame(AYUDA_SDTYPES), hide_index=True,
                 alt="Tipos de datos de SDV y sus parámetros")
    st.subheader("Formatos permitidos")
    st.dataframe(pd.DataFrame(AYUDA_FORMATOS), hide_index=True,
                 alt="Formatos permitidos por columna")
    st.caption("Documentación oficial: https://docs.sdv.dev/sdv")


# ---------------------------------------------------------------- cabecera
st.title("StreamlitSDV", icon=":material/database:")
st.caption("Aprende a generar datos sintéticos con [SDV](https://docs.sdv.dev/sdv) "
           "en cuatro pasos. Todo lo que hace la app está en el código de cada paso.")

# ---------------------------------------------------------------- paso 1: datos
with st.expander("Paso 1: Tus datos", expanded=True, icon=":material/table_view:"):
    st.caption("Sube un archivo real o usa los datos de ejemplo.")

    # Componente de carga de archivos (Streamlit File Uploader)
    subido = st.file_uploader("Archivo CSV, Excel o JSON",
                              type=["csv", "xlsx", "xls", "json"], key="archivo",
                              help="Un archivo = una tabla. En Excel se lee la primera hoja.")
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
        # Transformación pandas: ss.df.head(10) muestra únicamente los primeros 10 registros
        st.dataframe(ss.df.head(10), alt="Primeras diez filas de los datos reales")
        st.caption(f"{ss.tabla}: {ss.df.shape[0]} filas x {ss.df.shape[1]} columnas.")

# ---------------------------------------------------------------- paso 2: metadata
with st.expander("Paso 2: Metadata", expanded=ss.df is not None, icon=":material/account_tree:"):
    st.caption("La metadata dice qué tipo tiene cada columna. Edita la tabla y el "
               "JSON y los pasos siguientes se actualizan al instante.")
    if st.button("Ayuda: tipos y formatos", icon=":material/help:",
                 key="btn_ayuda_sdtypes"):
        mostrar_ayuda()
    st.code(CODIGO_SDV, language="python")

    if ss.df is not None and ss.metadata is None:
        # Estado sembrado a mano (tests) o detección previa fallida.
        try:
            ss.metadata = detectar_metadata(ss.df, ss.tabla or "datos")
        except Exception as exc:  # noqa: BLE001
            st.error(f"No pude detectar la metadata: {exc}")

    if ss.metadata is None:
        st.info("Carga datos en el paso 1 para ver la metadata.")
    else:
        pestana_editor, pestana_json = st.tabs(["Metadata editable", "JSON"])
        with pestana_editor:
            # Editor interactivo de Streamlit integrado con la metadata de SDV
            filas = st.data_editor(
                filas_metadata(ss.metadata, ss.tabla),
                key=f"editor_metadata_{ss.version_editor}",
                hide_index=True,
                num_rows="fixed",
                disabled=["columna"],
                alt="Metadata editable: una fila por columna",
                column_config={
                    "columna": st.column_config.TextColumn(
                        "Columna", help="Nombre de la columna en tus datos."),
                    "tipo": st.column_config.SelectboxColumn(
                        "Tipo", options=SDTYPES_CORREGIBLES, required=True,
                        help="sdtype que SDV usará para esta columna."),
                    "clave_primaria": st.column_config.CheckboxColumn(
                        "Clave primaria", help="Solo una por tabla; debe ser de tipo id."),
                    "nulos": st.column_config.CheckboxColumn(
                        "Nulos", help="range_is_nullable: si el rango admite nulos."),
                    "formato": st.column_config.TextColumn(
                        "Formato", help="datetime: %Y-%m-%d. id: una regex. Vacío = SDV decide."),
                    "decimales": st.column_config.NumberColumn(
                        "Decimales", min_value=0, step=1, format="%d",
                        help="Solo numerical: decimal_places."),
                    "minimo": st.column_config.TextColumn(
                        "Mínimo", help="range_min. Solo numerical y datetime. Vacío = SDV decide."),
                    "maximo": st.column_config.TextColumn(
                        "Máximo", help="range_max. Solo numerical y datetime. Vacío = SDV decide."),
                    "valores": st.column_config.TextColumn(
                        "Valores", help="range_values separados por comas. Solo categorical y ordinal."),
                    "alta_cardinalidad": st.column_config.CheckboxColumn(
                        "Alta cardinalidad", help="high_cardinality. Solo categorical y ordinal."),
                    "pii": st.column_config.CheckboxColumn(
                        "PII", help="Solo si el tipo es unknown: SDV anonimiza los datos."),
                },
            )
            for error in aplicar_filas(ss.metadata, ss.tabla, filas):
                st.error(error)
        with pestana_json:
            st.json(ss.metadata.to_dict())

if ss.df is None:  # sin datos no hay nada que entrenar
    st.stop()

# ---------------------------------------------------------------- paso 3: entrenar y generar
with st.expander("Paso 3: Entrenar y generar", expanded=ss.df is not None, icon=":material/tune:"):
    st.caption("El sintetizador aprende la distribución de tus datos con `fit` "
               "y luego genera filas nuevas con `sample`.")

    # --- Entrenar ---
    with st.expander("Entrenar (fit)", expanded=ss.sintetizador is None, icon=":material/fitness_center:"):
        st.caption("Elige el algoritmo y entrena el modelo con tus datos.")
        modelo = st.selectbox("Algoritmo", MODELOS, key="sel_modelo",
                              help="Gaussian Copula es el más rápido para empezar.")
        if st.button("Ayuda: algoritmos", icon=":material/help:",
                     key="btn_ayuda_algoritmos"):
            mostrar_ayuda_algoritmos()
        epocas = 15
        if modelo in MODELOS_GENERATIVOS:
            epocas = st.slider("Épocas de entrenamiento", min_value=1, max_value=100,
                               value=15, key="slider_epocas",
                               help="Cuántas vueltas da la red. Más épocas, más tiempo.")
        st.caption(DESCRIPCIONES[modelo])

        if st.button("Entrenar", type="primary",
                     icon=":material/play_arrow:", key="btn_entrenar"):
            if ss.metadata is None:
                st.error("No pude entrenar: no hay metadata válida.")
            else:
                try:
                    with st.spinner("Entrenando el sintetizador…"):
                        kwargs = {"epochs": epocas, "verbose": False} if modelo in MODELOS_GENERATIVOS else {}
                        if modelo != "TVAE":
                            kwargs["locales"] = ["es_ES"]
                        _, modelos = _sdv()
                        sintetizador = modelos[modelo](ss.metadata, **kwargs)
                        sintetizador.fit({ss.tabla: ss.df})
                        ss.sintetizador = sintetizador
                        ss.sintetico = None  # reset datos previos
                        st.success("Sintetizador entrenado. Ahora genera datos.")
                except Exception as exc:  # noqa: BLE001 - SDV falla con pocos datos
                    ss.sintetizador = None
                    st.error(f"No pude entrenar: {exc}")

    # --- Generar ---
    with st.expander("Generar (sample)", expanded=ss.sintetizador is not None, icon=":material/auto_awesome:"):
        if ss.sintetizador is None:
            st.info("Entrena primero un sintetizador para poder generar datos.")
        else:
            filas = st.number_input("Filas sintéticas", min_value=10, max_value=100_000,
                                    value=500, step=50, key="num_filas")
            if st.button("Generar", type="primary",
                         icon=":material/auto_awesome:", key="btn_generar"):
                try:
                    with st.spinner("Generando filas sintéticas…"):
                        salida = ss.sintetizador.sample(num_rows=int(filas))
                        ss.sintetico = salida[ss.tabla] if isinstance(salida, dict) else salida
                        st.success(f"{len(ss.sintetico)} filas generadas.")
                except Exception as exc:  # noqa: BLE001
                    ss.sintetico = None
                    st.error(f"No pude generar: {exc}")

# ---------------------------------------------------------------- paso 4: evaluar
with st.expander("Paso 4: Evaluación", expanded=ss.sintetico is not None, icon=":material/insights:"):
    st.caption("Compara los datos reales con los sintéticos antes de usarlos.")

    if ss.sintetico is None:
        st.info("Genera datos en el paso 3 para ver la comparación.")
    else:
        real, sintetico = ss.df, ss.sintetico
        medias = tabla_medias(real, sintetico)
        parecido = correlacion(medias)

        c1, c2, c3 = st.columns(3)
        c1.metric("Filas reales", len(real), icon=":material/table_rows:", border=True)
        c2.metric("Filas sintéticas", len(sintetico),
                  icon=":material/auto_awesome:", border=True)
        c3.metric("Correlación de medias", "—" if parecido is None else f"{parecido:.3f}",
                  icon=":material/timeline:", border=True,
                  help="Cerca de 1 = medias parecidas. Necesita 2+ columnas numéricas.")

        if not medias.empty:
            st.dataframe(medias, alt="Medias reales frente a sintéticas")

        # Transformación pandas: discriminación de tipos con `is_numeric_dtype` e `is_datetime64_any_dtype`
        # para aislar únicamente variables de texto/categorías discretas
        categoricas = [c for c in real.columns if c in sintetico.columns
                       and not pd.api.types.is_numeric_dtype(real[c])
                       and not pd.api.types.is_datetime64_any_dtype(real[c])]
        if categoricas:
            columna = st.selectbox("Columna categórica", categoricas,
                                   key="sel_categoria")
            # Gráfico de barras comparativo de distribuciones reales vs sintéticas
            st.bar_chart(distribucion(real[columna], sintetico[columna]),
                         x="valor", y=["real_%", "sintetico_%"],
                         alt="Porcentaje de cada valor: real frente a sintético")

        st.dataframe(sintetico.head(10), alt="Primeras filas sintéticas")
        # Transformación pandas: exportación del DataFrame a bytes CSV usando codificación UTF-8
        st.download_button("Descargar CSV",
                           sintetico.to_csv(index=False).encode("utf-8"),
                           file_name="sintetico.csv", mime="text/csv",
                           icon=":material/download:")

# ---------------------------------------------------------------- cierre
with st.expander("¿Qué hace SDV por dentro?", icon=":material/lightbulb:"):
    st.markdown("""
1. **Metadata**: SDV decide el tipo de cada columna (`numerical`, `categorical`,
   `datetime`, `id`…) y qué columnas son claves.
2. **Sintetizador**: aprende la distribución conjunta de tus columnas, no los
   registros concretos.
3. **`fit`**: el entrenamiento. Guarda esa distribución en el objeto sintetizador.
4. **`sample`**: genera filas nuevas. Nunca devuelve copias exactas de tus datos.
""")
    st.caption("Documentación oficial: https://docs.sdv.dev/sdv")