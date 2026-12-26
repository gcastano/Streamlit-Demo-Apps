"""
Dashboard financiero de e-commerce (Streamlit + Plotly + pandas).

Ejecutar:
    pip install -r requirements.txt
    streamlit run app.py
"""

import copy
import os
import re
import unicodedata
from collections import defaultdict

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import streamlit as st

# =============================================================================
# 1) CONFIGURACIÓN Y CONSTANTES
# =============================================================================

# Carpeta donde viven los CSV. Por defecto, la misma carpeta de app.py.
# Se puede cambiar con la variable de entorno DATA_DIR.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)

# Supuestos del ciclo de conversión de caja (CCC), en días.
DSO = 5
DPO = 30


def _ruta(nombre_principal, nombre_alterno=None):
    """Devuelve la ruta de un CSV aceptando el nombre principal o el alterno."""
    carpetas = [DATA_DIR, BASE_DIR, os.path.join(BASE_DIR, "StreamlitDashboardEcommerce")]
    for nombre in (nombre_principal, nombre_alterno):
        if not nombre:
            continue
        for carpeta in carpetas:
            ruta = os.path.join(carpeta, nombre)
            if os.path.exists(ruta):
                return ruta
    raise FileNotFoundError(
        f"No se encontró {nombre_principal!r}"
        + (f" ni {nombre_alterno!r}" if nombre_alterno else "")
        + f" en {DATA_DIR}"
    )


@st.cache_data(show_spinner=False)
def load_csv(nombre_principal, nombre_alterno=None):
    """Carga un CSV y devuelve un DataFrame."""
    return pd.read_csv(_ruta(nombre_principal, nombre_alterno))


# =============================================================================
# 2) PALETA Y ESTILOS
# =============================================================================

PALETA = ["#4098F5", "#1EC06A", "#F59C40", "#F53F4C", "#7F58F5", "#010101", "#FFFFFF"]

CSS = """
<style>
div[class*='st-key-kpi'] {
    background-color: #FFFFFF;
    border-radius: 10px;
    padding: 1rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}
</style>
"""

# Contador para generar keys únicas de los contenedores de KPI (se reinicia
# en cada ejecución del script).
_SECUENCIA_KPI = {"n": 0}


# =============================================================================
# 3) PROCESAMIENTO DE DATOS
# =============================================================================


@st.cache_data(show_spinner=False)
def procesar_datos(clientes, productos, canales, cabecera, lineas, costos):
    """Une todas las tablas a nivel línea de orden y calcula importes por línea.

    Los costos de la orden (envío, fee) y el marketing mensual por canal se
    reparten entre las líneas proporcionalmente a su ingreso bruto, de modo
    que cualquier filtro (categoría, ciudad, canal, fechas) mantiene las
    cuentas cuadradas.
    """
    # Los tres maestros comparten nombres de columna con otras tablas.
    clientes = clientes.rename(columns={"nombre": "nombre_cliente"})
    productos = productos.rename(
        columns={"nombre": "nombre_producto", "estado": "estado_producto"}
    )

    cabecera = cabecera.copy()
    cabecera["fecha"] = pd.to_datetime(cabecera["fecha"])
    cabecera["mes"] = cabecera["fecha"].dt.strftime("%Y-%m")
    primera = cabecera.groupby("customer_id")["fecha"].transform("min")
    cabecera["primera_compra"] = primera
    cabecera["mes_primera_compra"] = primera.dt.strftime("%Y-%m")

    j = cabecera.merge(lineas, on="order_id", how="inner")
    j = j.merge(productos, on="sku", how="left")
    j = j.merge(clientes, on="customer_id", how="left")
    j = j.merge(canales, on="canal", how="left")

    j["ingresos_brutos"] = j["cantidad"] * j["precio_unitario_usd"]
    j["ingresos_netos"] = j["ingresos_brutos"] - j["descuento_usd"] - j["devolucion_usd"]
    j["cogs"] = j["cantidad"] * j["cogs_unitario_usd"]

    # Envío y fee de pago: por orden -> repartidos entre sus líneas.
    base_orden = j.groupby("order_id")["ingresos_brutos"].transform("sum")
    peso = (j["ingresos_brutos"] / base_orden.where(base_orden > 0)).fillna(0)
    j["envio"] = j["costo_envio_usd"] * peso
    j["fee"] = j["fee_pago_usd"] * peso

    # Marketing: por mes y canal -> repartido entre las líneas de ese mes/canal.
    mkt = (
        costos[costos["tipo_registro"] == "MARKETING"]
        .groupby(["mes", "canal"], as_index=False)["valor_usd"].sum()
        .rename(columns={"valor_usd": "mkt_mes_canal"})
    )
    j = j.merge(mkt, on=["mes", "canal"], how="left")
    base_mc = j.groupby(["mes", "canal"])["ingresos_brutos"].transform("sum")
    j["marketing"] = (
        j["mkt_mes_canal"].fillna(0) * j["ingresos_brutos"] / base_mc.where(base_mc > 0)
    ).fillna(0)
    return j.drop(columns=["mkt_mes_canal"])


# =============================================================================
# 4) FORMATO Y UTILIDADES
# =============================================================================


def _md_moneda(texto):
    """Escapa los $ del texto para que Streamlit no lo lea como fórmula."""
    return texto.replace("$", "\\$")


def _delta(actual, previo):
    """Diferencia absoluta entre periodos; None si no hay base de comparación."""
    if actual is None or previo is None or pd.isna(actual) or pd.isna(previo):
        return None
    return actual - previo


def _delta_texto(delta, fmt="{:,.0f}", suffix=""):
    """Formatea el delta con signo, moneda, porcentaje o unidad según el KPI."""
    if delta is None or pd.isna(delta):
        return None
    signo = "+" if delta > 0 else ("-" if delta < 0 else "")
    return _md_moneda(f"{signo}{fmt.format(abs(delta))}{suffix}")


def _clave_kpi(label):
    """Genera una key única y estable para el contenedor de un KPI."""
    _SECUENCIA_KPI["n"] += 1
    base = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    return f"kpi-{_SECUENCIA_KPI['n']:02d}-{slug}"


def _texto_umbral(clave):
    """Devuelve el umbral configurado como frase legible."""
    u = UMBRALES[clave]
    valor = u["formato"].format(u["valor"]) + u["sufijo"]
    sentido = "mínimo" if u["direccion"] == "min" else "máximo"
    return f"Umbral {sentido} configurado: {valor}."


def _umbral_corto(clave):
    """Devuelve el umbral en formato compacto (por ejemplo "≥ 35.0%")."""
    u = UMBRALES[clave]
    signo = "≥" if u["direccion"] == "min" else "≤"
    return f"{signo} {u['formato'].format(u['valor'])}{u['sufijo']}"


def _cumple_umbral(valor, clave):
    """Indica si un KPI cumple con el umbral configurado."""
    u = UMBRALES.get(clave)
    if u is None or valor is None or pd.isna(valor):
        return True
    return valor >= u["valor"] if u["direccion"] == "min" else valor <= u["valor"]


def kpi_card(col, label, value, delta=None, fmt="{:,.0f}", suffix="",
             help_text=None, clave_umbral=None, delta_inverso=False):
    """Dibuja una tarjeta de KPI, marca en rojo los umbrales incumplidos
    y añade el umbral vigente al texto de ayuda.

    ``delta_inverso`` invierte el color del delta: en métricas donde subir es
    malo (devoluciones, CAC, días de caja) un aumento se pinta en rojo.
    """
    numerico = isinstance(value, (int, float, np.integer, np.floating))
    texto = _md_moneda(fmt.format(value) + suffix) if numerico else str(value)
    delta_texto = _delta_texto(delta, fmt, suffix)
    ayuda = help_text
    if clave_umbral in UMBRALES:
        ayuda = f"{help_text or ''}\n\n**{_texto_umbral(clave_umbral)}**".strip()
        if not _cumple_umbral(value, clave_umbral):
            texto = f":red[{texto}]"
    with col:
        with st.container(key=_clave_kpi(label)):
            st.metric(
                label,
                texto,
                delta=delta_texto,
                delta_color="inverse" if delta_inverso else "normal",
                help=ayuda,
            )


# =============================================================================
# 5) UMBRALES CONFIGURABLES
# =============================================================================

UMBRALES_BASE = {
    "margen_bruto_pct": {"valor": 35, "direccion": "min", "formato": "{:.1f}", "sufijo": "%"},
    "margen_contrib_pct": {"valor": 25, "direccion": "min", "formato": "{:.1f}", "sufijo": "%"},
    "margen_neto_pct": {"valor": 15, "direccion": "min", "formato": "{:.1f}", "sufijo": "%"},
    "ltv_cac": {"valor": 3, "direccion": "min", "formato": "{:.2f}", "sufijo": "x"},
    "roas": {"valor": 3, "direccion": "min", "formato": "{:.2f}", "sufijo": "x"},
    "mer": {"valor": 3, "direccion": "min", "formato": "{:.2f}", "sufijo": "x"},
    "pct_publicidad": {"valor": 15, "direccion": "max", "formato": "{:.1f}", "sufijo": "%"},
    "tasa_devolucion": {"valor": 5, "direccion": "max", "formato": "{:.1f}", "sufijo": "%"},
    "tasa_recompra": {"valor": 20, "direccion": "min", "formato": "{:.1f}", "sufijo": "%"},
    "rotacion": {"valor": 2, "direccion": "min", "formato": "{:.2f}", "sufijo": "x"},
    "dio": {"valor": 60, "direccion": "max", "formato": "{:.1f}", "sufijo": " días"},
    "ccc": {"valor": 90, "direccion": "max", "formato": "{:.1f}", "sufijo": " días"},
}

ETIQUETAS_UMBRAL = {
    "margen_bruto_pct": "Margen bruto % (mín.)",
    "margen_contrib_pct": "Margen contribución % (mín.)",
    "margen_neto_pct": "Margen neto % (mín.)",
    "ltv_cac": "LTV : CAC (mín.)",
    "roas": "ROAS (mín.)",
    "mer": "MER (mín.)",
    "pct_publicidad": "% ingresos en publicidad (máx.)",
    "tasa_devolucion": "Tasa de devolución % (máx.)",
    "tasa_recompra": "Tasa de recompra % (mín.)",
    "rotacion": "Rotación de inventario (mín.)",
    "dio": "DIO en días (máx.)",
    "ccc": "CCC en días (máx.)",
}

# Copia profunda: modificar UMBRALES nunca debe tocar UMBRALES_BASE.
UMBRALES = copy.deepcopy(UMBRALES_BASE)


def _guardados():
    """Valores de umbral editados por el usuario (sobreviven al cerrar el popup)."""
    return st.session_state.setdefault("umbrales_guardados", {})


def aplicar_umbrales_guardados():
    """Copia los valores guardados en session_state hacia UMBRALES."""
    for clave, valor in _guardados().items():
        if clave in UMBRALES:
            UMBRALES[clave]["valor"] = float(valor)


def _guardar_umbral(clave):
    """Callback: guarda el valor del widget del popup."""
    _guardados()[clave] = float(st.session_state[f"umbral-{clave}"])


def _restablecer_umbrales():
    """Callback: devuelve los umbrales a sus valores originales."""
    _guardados().clear()
    for clave in UMBRALES_BASE:
        st.session_state.pop(f"umbral-{clave}", None)


@st.dialog(":material/tune: Configurar umbrales", width="large")
def mostrar_umbrales():
    """Popup para editar los umbrales de los indicadores."""
    st.caption("Los indicadores que incumplan su umbral se marcan en rojo. "
               "Pulsa **Aplicar** para actualizar el tablero.")
    guardados = _guardados()
    izq, der = st.columns(2)
    for n, (clave, base) in enumerate(UMBRALES_BASE.items()):
        with (izq if n % 2 == 0 else der):
            st.number_input(
                ETIQUETAS_UMBRAL[clave],
                min_value=0.0,
                value=float(guardados.get(clave, base["valor"])),
                step=0.5,
                key=f"umbral-{clave}",
                on_change=_guardar_umbral,
                args=(clave,),
            )
    b1, b2 = st.columns(2)
    if b1.button("Restablecer valores", icon=":material/restart_alt:", width="stretch"):
        _restablecer_umbrales()
        st.rerun()
    if b2.button("Aplicar", type="primary", icon=":material/check:", width="stretch"):
        st.rerun()


def sidebar_umbrales():
    """Botón de la barra lateral que abre el popup de umbrales."""
    if st.sidebar.button(":material/tune: Configurar umbrales", width="stretch"):
        mostrar_umbrales()


# =============================================================================
# 6) CÁLCULO DE MÉTRICAS
# =============================================================================


def _pct(a, b):
    return float(a / b * 100) if b else 0.0


def _div(a, b):
    return float(a / b) if b else 0.0


def gastos_fijos_periodo(costos, inicio, fin):
    """Gastos fijos mensuales prorrateados por los días del periodo."""
    fijos = costos[costos["tipo_registro"] == "GASTO_FIJO"]
    total = 0.0
    for mes, valor in fijos.groupby("mes")["valor_usd"].sum().items():
        p = pd.Period(mes, freq="M")
        ini_m, fin_m = p.start_time, p.end_time.normalize()
        solape = (min(fin_m, fin) - max(ini_m, inicio)).days + 1
        if solape > 0:
            total += valor * solape / p.days_in_month
    return total


def calcular_metricas(df, costos, inicio, fin, share=1.0):
    """Calcula todos los KPI y tablas de apoyo del periodo. None si no hay datos.

    ``share`` es la participación del filtro activo dentro del total del
    periodo; escala los costos que no están a nivel de línea (gastos fijos
    e inventario).
    """
    if df.empty:
        return None

    brutos = df["ingresos_brutos"].sum()
    netos = df["ingresos_netos"].sum()
    devol = df["devolucion_usd"].sum()
    cogs = df["cogs"].sum()
    envio, fee, mkt = df["envio"].sum(), df["fee"].sum(), df["marketing"].sum()

    contribucion = netos - cogs - envio - fee - mkt
    fijos = gastos_fijos_periodo(costos, inicio, fin) * share
    utilidad = contribucion - fijos

    ordenes = df["order_id"].nunique()
    clientes_u = df["customer_id"].nunique()
    nuevos = df.loc[
        (df["primera_compra"] >= inicio) & (df["primera_compra"] <= fin), "customer_id"
    ].nunique()
    margen_bruto_pct = _pct(netos - cogs, netos)
    cac = _div(mkt, nuevos)
    ltv = _div(netos, clientes_u) * margen_bruto_pct / 100

    pagos = df[df["tipo"] == "Pago"]
    ordenes_por_cliente = df.groupby("customer_id")["order_id"].nunique()

    # Inventario promedio de los meses del periodo (escalado por el filtro).
    meses = [str(p) for p in pd.period_range(inicio, fin, freq="M")]
    inv = (
        costos[(costos["tipo_registro"] == "INVENTARIO") & costos["mes"].isin(meses)]
        .groupby("mes")["valor_usd"].sum()
    )
    inventario_prom = float(inv.mean() * share) if not inv.empty else 0.0
    dias = (fin - inicio).days + 1
    rotacion = _div(cogs * 365 / dias, inventario_prom)  # anualizada
    dio = _div(365, rotacion)

    # --- Por mes ---
    por_mes = df.groupby("mes").agg(
        bruto=("ingresos_brutos", "sum"),
        neto=("ingresos_netos", "sum"),
        devol=("devolucion_usd", "sum"),
        cogs=("cogs", "sum"),
        ordenes=("order_id", "nunique"),
    ).reset_index()
    por_mes["aov"] = por_mes["neto"] / por_mes["ordenes"]
    por_mes["tasa_devolucion"] = np.where(por_mes["bruto"] > 0,
                                          por_mes["devol"] / por_mes["bruto"] * 100, 0.0)
    inv_mes = (
        costos[costos["tipo_registro"] == "INVENTARIO"]
        .groupby("mes", as_index=False)["valor_usd"].sum()
        .rename(columns={"valor_usd": "inventario"})
    )
    inv_mes["inventario"] *= share
    por_mes = por_mes.merge(inv_mes, on="mes", how="left")
    inv_ok = por_mes["inventario"].fillna(0) > 0
    por_mes["rotacion"] = np.where(inv_ok, por_mes["cogs"] * 12 / por_mes["inventario"].where(inv_ok), 0.0)
    por_mes["dio"] = np.where(por_mes["rotacion"] > 0, 365 / por_mes["rotacion"].where(por_mes["rotacion"] > 0), 0.0)

    # --- Por canal ---
    por_canal = df.groupby("canal").agg(
        ingresos_netos=("ingresos_netos", "sum"), cogs=("cogs", "sum"),
        envio=("envio", "sum"), fee=("fee", "sum"), marketing=("marketing", "sum"),
    ).reset_index()
    por_canal["roas"] = np.where(por_canal["marketing"] > 0,
                                 por_canal["ingresos_netos"] / por_canal["marketing"].where(por_canal["marketing"] > 0), 0.0)
    por_canal["contribucion"] = (por_canal["ingresos_netos"] - por_canal["cogs"]
                                 - por_canal["envio"] - por_canal["fee"] - por_canal["marketing"])
    por_canal["margen_contrib_pct"] = np.where(por_canal["ingresos_netos"] > 0,
                                               por_canal["contribucion"] / por_canal["ingresos_netos"] * 100, 0.0)

    # --- Por SKU ---
    por_sku = df.groupby(["sku", "nombre_producto", "categoria"]).agg(
        ingresos_netos=("ingresos_netos", "sum"), cogs=("cogs", "sum"),
        envio=("envio", "sum"), fee=("fee", "sum"), marketing=("marketing", "sum"),
        unidades=("cantidad", "sum"),
    ).reset_index()
    por_sku["contribucion"] = (por_sku["ingresos_netos"] - por_sku["cogs"]
                               - por_sku["envio"] - por_sku["fee"] - por_sku["marketing"])
    por_sku["margen_contrib_pct"] = np.where(por_sku["ingresos_netos"] > 0,
                                             por_sku["contribucion"] / por_sku["ingresos_netos"] * 100, 0.0)

    return {
        "ingresos_brutos": float(brutos),
        "ingresos_netos": float(netos),
        "devoluciones": float(devol),
        "cogs": float(cogs),
        "marketing": float(mkt),
        "gastos_fijos": float(fijos),
        "utilidad_neta": float(utilidad),
        "margen_bruto_pct": margen_bruto_pct,
        "margen_contrib_pct": _pct(contribucion, netos),
        "margen_neto_pct": _pct(utilidad, netos),
        "aov": _div(netos, ordenes),
        "roas": _div(pagos["ingresos_netos"].sum(), pagos["marketing"].sum()),
        "mer": _div(netos, mkt),
        "pct_publicidad": _pct(mkt, netos),
        "cac": cac,
        "ltv": ltv,
        "ltv_cac": _div(ltv, cac),
        "tasa_devolucion": _pct(devol, brutos),
        "nuevos_clientes": int(nuevos),
        "num_ordenes": int(ordenes),
        "num_clientes": int(clientes_u),
        "tasa_recompra": float((ordenes_por_cliente > 1).mean() * 100),
        "rotacion": rotacion,
        "dio": dio,
        "ccc": dio + DSO - DPO,
        "inventario_prom": inventario_prom,
        "por_canal": por_canal,
        "por_sku": por_sku,
        "por_mes": por_mes,
        "ordenes": df.drop_duplicates("order_id")[
            ["order_id", "customer_id", "mes", "mes_primera_compra"]
        ],
    }


def calcular_periodo(datos, costos, inicio, fin, categorias, ciudades, canal):
    """Aplica los filtros al rango de fechas y devuelve (df, métricas)."""
    base = datos[(datos["fecha"] >= inicio) & (datos["fecha"] <= fin)]
    mascara = base["categoria"].isin(categorias) & base["ciudad"].isin(ciudades)
    if canal:
        mascara &= base["canal"] == canal
    df = base[mascara]
    total = base["ingresos_brutos"].sum()
    share = float(df["ingresos_brutos"].sum() / total) if total else 0.0
    return df, calcular_metricas(df, costos, inicio, fin, share)


# =============================================================================
# 7) LAYOUT Y GRÁFICOS PLOTLY
# =============================================================================


def _layout(fig, titulo=None, alto=400):
    """Aplica un estilo coherente a las figuras Plotly con fondo transparente."""
    texto = titulo or (fig.layout.title.text if fig.layout.title else None)
    # Popover unificado solo en gráficos de líneas; barras usan el por defecto.
    solo_lineas = bool(fig.data) and all(t.type == "scatter" and "lines" in (t.mode or "") for t in fig.data)
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=PALETA[5]),
        height=alto,
        margin=dict(l=10, r=10, t=120, b=60),
        colorway=PALETA,
        hovermode="x unified" if solo_lineas else "closest",
        title=dict(
            text=texto or "",
            font=dict(size=26, color=PALETA[5]),
            x=0,
            xanchor="left",
            y=0.97,
            yanchor="top",
            yref="container",
            pad=dict(t=10, b=16),
        ),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.15,
            x=0,
            xanchor="left",
            font=dict(size=11),
        ),
    )
    return fig


def _grafico(fig, clave):
    """Muestra un gráfico Plotly con key única y tema None (fondo transparente)."""
    with st.container(key=f"kpi-grafico-{clave}"):
        st.plotly_chart(fig, width="stretch", theme=None, key=clave)


# =============================================================================
# 8) TAB: VENTAS E INGRESOS
# =============================================================================


def tab_ventas(m, m_prev):
    """Ventas e ingresos."""
    st.subheader(":material/payments: Ventas e ingresos")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    kpi_card(c1, "Ingresos brutos", m["ingresos_brutos"],
             _delta(m["ingresos_brutos"], m_prev["ingresos_brutos"]), "${:,.0f}",
             help_text="Σ (cantidad × precio unitario).")
    kpi_card(c2, "Ingresos netos", m["ingresos_netos"],
             _delta(m["ingresos_netos"], m_prev["ingresos_netos"]), "${:,.0f}",
             help_text="Brutos − descuentos − devoluciones.")
    kpi_card(c3, "AOV", m["aov"], _delta(m["aov"], m_prev["aov"]),
             "${:,.0f}", help_text="Ingresos netos / órdenes.")
    kpi_card(c4, "Tasa devolución", m["tasa_devolucion"],
             _delta(m["tasa_devolucion"], m_prev["tasa_devolucion"]), "{:.1f}", "%",
             help_text="Devoluciones / Ingresos brutos.",
             clave_umbral="tasa_devolucion", delta_inverso=True)
    kpi_card(c5, "Órdenes", m["num_ordenes"],
             _delta(m["num_ordenes"], m_prev["num_ordenes"]), "{:,.0f}",
             help_text="Número de órdenes únicas.")
    kpi_card(c6, "Clientes únicos", m["num_clientes"],
             _delta(m["num_clientes"], m_prev["num_clientes"]), "{:,.0f}",
             help_text="Clientes distintos que compraron.")

    pm = m["por_mes"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=pm["mes"], y=pm["bruto"], name="Brutos",
                             mode="lines+markers", line=dict(color=PALETA[1])))
    fig.add_trace(go.Scatter(x=pm["mes"], y=pm["neto"], name="Netos",
                             mode="lines+markers", line=dict(color=PALETA[0])))
    _grafico(_layout(fig, "Ingresos brutos vs netos por mes"), "ventas-brutos-netos")

    g1, g2 = st.columns(2)
    with g1:
        fig = px.line(pm, x="mes", y="aov", markers=True,
                      title="AOV por mes", color_discrete_sequence=[PALETA[2]])
        _grafico(_layout(fig), "ventas-aov")
    with g2:
        fig = px.line(pm, x="mes", y="tasa_devolucion", markers=True,
                      title="Tasa de devolución por mes (%)",
                      color_discrete_sequence=[PALETA[3]])
        _grafico(_layout(fig), "ventas-devolucion")


# =============================================================================
# 9) TAB: RENTABILIDAD
# =============================================================================


def tab_rentabilidad(m, m_prev):
    """Rentabilidad y márgenes."""
    st.subheader(":material/trending_up: Rentabilidad")

    c1, c2, c3, c4, c5 = st.columns(5)
    kpi_card(c1, "Margen bruto %", m["margen_bruto_pct"],
             _delta(m["margen_bruto_pct"], m_prev["margen_bruto_pct"]),
             "{:.1f}", "%",
             help_text="(Ingresos netos − COGS) / Ingresos netos.",
             clave_umbral="margen_bruto_pct")
    kpi_card(c2, "Margen contribución %", m["margen_contrib_pct"],
             _delta(m["margen_contrib_pct"], m_prev["margen_contrib_pct"]),
             "{:.1f}", "%",
             help_text="Neto − COGS − envío − fee − marketing.",
             clave_umbral="margen_contrib_pct")
    kpi_card(c3, "Margen neto %", m["margen_neto_pct"],
             _delta(m["margen_neto_pct"], m_prev["margen_neto_pct"]),
             "{:.1f}", "%",
             help_text="Utilidad neta / Ingresos netos.",
             clave_umbral="margen_neto_pct")
    kpi_card(c4, "Utilidad neta", m["utilidad_neta"],
             _delta(m["utilidad_neta"], m_prev["utilidad_neta"]),
             "${:,.0f}", help_text="Contribución − gastos fijos del periodo.")
    kpi_card(c5, "ROAS", m["roas"],
             _delta(m["roas"], m_prev["roas"]),
             "{:.2f}", "x",
             help_text="Ingresos netos de canales de pago / gasto en esos canales.",
             clave_umbral="roas")

    d1, d2, _, _, _ = st.columns(5)
    kpi_card(d1, "COGS", m["cogs"], _delta(m["cogs"], m_prev["cogs"]), "${:,.0f}",
             help_text="Σ (cantidad × costo unitario) de lo vendido.")
    kpi_card(d2, "Gastos fijos", m["gastos_fijos"],
             _delta(m["gastos_fijos"], m_prev["gastos_fijos"]), "${:,.0f}",
             help_text="Gastos fijos del periodo, prorrateados por días.",
             delta_inverso=True)

    # Hallazgos automáticos
    pc = m["por_canal"]
    mejor = pc.sort_values("roas", ascending=False).iloc[0]
    st.success(f"Canal con mejor ROAS: **{mejor['canal']}** ({mejor['roas']:.2f}x).",
               icon=":material/campaign:")
    sku = m["por_sku"]
    top = sku.sort_values("margen_contrib_pct", ascending=False).iloc[0]
    peor = sku.sort_values("margen_contrib_pct").iloc[0]
    st.success(f"SKU con mejor margen de contribución: **{top['nombre_producto']}** "
               f"({top['margen_contrib_pct']:.1f}%).", icon=":material/workspace_premium:")
    if peor["margen_contrib_pct"] < UMBRALES["margen_contrib_pct"]["valor"]:
        st.warning(f"SKU con peor margen: **{peor['nombre_producto']}** "
                   f"({peor['margen_contrib_pct']:.1f}%).", icon=":material/warning:")

    g1, g2 = st.columns(2)
    with g1:
        fig = px.bar(pc.sort_values("margen_contrib_pct", ascending=False),
                     x="canal", y="margen_contrib_pct",
                     title="Margen de contribución % por canal",
                     color_discrete_sequence=[PALETA[0]])
        _grafico(_layout(fig), "rent-canal-margen")
    with g2:
        fig = px.bar(pc.sort_values("roas", ascending=False), x="canal", y="roas",
                     title="ROAS por canal", color_discrete_sequence=[PALETA[1]])
        _grafico(_layout(fig), "rent-canal-roas")

    top10 = sku.nlargest(10, "contribucion")
    fig = px.bar(top10, x="contribucion", y="nombre_producto", orientation="h",
                 color="margen_contrib_pct",
                 color_continuous_scale=[PALETA[3], PALETA[2], PALETA[1]],
                 labels={"margen_contrib_pct": "Margen contrib. %",
                         "contribucion": "Contribución (USD)"},
                 title="Top 10 SKU por contribución (USD)")
    fig.update_yaxes(categoryorder="total ascending", title=None)
    fig.update_layout(coloraxis_colorbar=dict(title="Margen %", ticksuffix="%"))
    _grafico(_layout(fig, alto=450), "rent-top-sku")

    fig = px.scatter(sku, x="unidades", y="margen_contrib_pct", size="ingresos_netos",
                     color="categoria", hover_name="nombre_producto",
                     labels={"unidades": "Unidades vendidas",
                             "margen_contrib_pct": "Margen contrib. %",
                             "ingresos_netos": "Ingresos netos",
                             "categoria": "Categoría"},
                     title="Margen de contribución % vs unidades vendidas por SKU")
    fig.add_hline(y=UMBRALES["margen_contrib_pct"]["valor"], line_dash="dash",
                  line_color=PALETA[3],
                  annotation_text="Umbral de margen", annotation_position="top left")
    fig.update_yaxes(ticksuffix="%")
    _grafico(_layout(fig, alto=500), "rent-scatter-sku")


# =============================================================================
# 10) TAB: CLIENTES Y MARKETING
# =============================================================================


def tab_clientes(m, m_prev):
    """Clientes y marketing."""
    st.subheader(":material/group: Clientes y marketing")
    c1, c2, c3, c4 = st.columns(4)
    kpi_card(c1, "Clientes nuevos", m["nuevos_clientes"],
             _delta(m["nuevos_clientes"], m_prev["nuevos_clientes"]), "{:,.0f}",
             help_text="Clientes cuya primera compra cae dentro del periodo.")
    kpi_card(c2, "CAC", m["cac"], _delta(m["cac"], m_prev["cac"]), "${:,.2f}",
             help_text="Marketing / clientes nuevos.", delta_inverso=True)
    kpi_card(c3, "LTV", m["ltv"], _delta(m["ltv"], m_prev["ltv"]), "${:,.0f}",
             help_text="Ingreso neto promedio por cliente × margen bruto %.")
    kpi_card(c4, "LTV : CAC", m["ltv_cac"], _delta(m["ltv_cac"], m_prev["ltv_cac"]),
             "{:.2f}", "x",
             help_text="Saludable ≈ 3x o más.",
             clave_umbral="ltv_cac")
    c5, c6, c7, c8 = st.columns(4)
    kpi_card(c5, "ROAS", m["roas"], _delta(m["roas"], m_prev["roas"]), "{:.2f}", "x",
             help_text="Ingresos netos de canales de pago / gasto en esos canales.",
             clave_umbral="roas")
    kpi_card(c6, "MER", m["mer"], _delta(m["mer"], m_prev["mer"]), "{:.2f}", "x",
             help_text="Ingresos netos totales / marketing total.", clave_umbral="mer")
    kpi_card(c7, "% ingresos en publicidad", m["pct_publicidad"],
             _delta(m["pct_publicidad"], m_prev["pct_publicidad"]), "{:.1f}", "%",
             help_text="Gasto total en marketing / ingresos netos.",
             clave_umbral="pct_publicidad", delta_inverso=True)
    kpi_card(c8, "Tasa de recompra", m["tasa_recompra"],
             _delta(m["tasa_recompra"], m_prev["tasa_recompra"]), "{:.1f}", "%",
             help_text="Clientes con más de 1 orden / clientes con al menos 1 orden.",
             clave_umbral="tasa_recompra")

    ordenes = m["ordenes"].copy()
    ordenes["tipo_cliente"] = np.where(
        ordenes["mes"] == ordenes["mes_primera_compra"], "Nuevo", "Recurrente"
    )
    por_mes_seg = (
        ordenes.groupby(["mes", "tipo_cliente"])["customer_id"]
        .nunique().reset_index(name="clientes")
    )
    fig = px.bar(por_mes_seg, x="mes", y="clientes", color="tipo_cliente",
                 barmode="stack", title="Clientes activos por mes: nuevos vs recurrentes",
                 color_discrete_map={"Nuevo": PALETA[0], "Recurrente": PALETA[1]})
    _grafico(_layout(fig), "clientes-nuevos-recurrentes")


# =============================================================================
# 11) TAB: FLUJO DE CAJA E INVENTARIO
# =============================================================================


def tab_flujo(m, m_prev):
    """Flujo de caja e inventario."""
    st.subheader(":material/inventory_2: Flujo de caja e inventario")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    kpi_card(c1, "Rotación inventario", m["rotacion"],
             _delta(m["rotacion"], m_prev["rotacion"]), "{:.2f}", "x",
             help_text="COGS anualizado del periodo / inventario promedio.",
             clave_umbral="rotacion")
    kpi_card(c2, "DIO", m["dio"], _delta(m["dio"], m_prev["dio"]), "{:.1f}", " días",
             help_text="365 / rotación. Días que el inventario permanece.",
             clave_umbral="dio", delta_inverso=True)
    kpi_card(c3, "CCC", m["ccc"], _delta(m["ccc"], m_prev["ccc"]), "{:.1f}", " días",
             help_text=f"DIO + DSO ({DSO}) − DPO ({DPO}). Menor es mejor.",
             clave_umbral="ccc", delta_inverso=True)
    kpi_card(c4, "Inventario promedio", m["inventario_prom"],
             _delta(m["inventario_prom"], m_prev["inventario_prom"]), "${:,.0f}",
             help_text="Promedio del valor de inventario del periodo.")

    kpi_card(c5, "DSO", DSO, None, "{:,.0f}", " días",
             help_text="Días de cobro. Supuesto declarado en el código.")
    kpi_card(c6, "DPO", DPO, None, "{:,.0f}", " días",
             help_text="Días de pago a proveedores. Supuesto declarado en el código.")

    pm = m["por_mes"]
    g1, g2 = st.columns(2)
    with g1:
        fig = px.bar(pm, x="mes", y="inventario", title="Valor de inventario por mes (USD)",
                     color_discrete_sequence=[PALETA[4]])
        _grafico(_layout(fig), "flujo-inventario")
    with g2:
        fig = px.line(pm, x="mes", y="dio", markers=True, title="DIO por mes (días)",
                      color_discrete_sequence=[PALETA[2]])
        _grafico(_layout(fig), "flujo-dio")


# =============================================================================
# 12) TAB: VISTA DIRECTIVA
# =============================================================================


def tab_directiva(m, m_prev):
    """Vista Directiva: solo lo esencial para un directivo."""
    st.subheader(":material/monitoring: Vista Directiva")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    kpi_card(c1, "Ingresos netos", m["ingresos_netos"],
             _delta(m["ingresos_netos"], m_prev["ingresos_netos"]),
             "${:,.0f}", help_text="Ingresos brutos − descuentos − devoluciones.")
    kpi_card(c2, "Margen bruto %", m["margen_bruto_pct"],
             _delta(m["margen_bruto_pct"], m_prev["margen_bruto_pct"]),
             "{:.1f}", "%", help_text="(Ingresos netos − COGS) / Ingresos netos.",
             clave_umbral="margen_bruto_pct")
    kpi_card(c3, "Margen contribución %", m["margen_contrib_pct"],
             _delta(m["margen_contrib_pct"], m_prev["margen_contrib_pct"]),
             "{:.1f}", "%",
             help_text="Neto − COGS − envío − fee − marketing.",
             clave_umbral="margen_contrib_pct")
    kpi_card(c4, "Margen neto %", m["margen_neto_pct"],
             _delta(m["margen_neto_pct"], m_prev["margen_neto_pct"]),
             "{:.1f}", "%",
             help_text="Utilidad neta / Ingresos netos.",
             clave_umbral="margen_neto_pct")
    kpi_card(c5, "AOV", m["aov"],
             _delta(m["aov"], m_prev["aov"]),
             "${:,.0f}", help_text="Ingresos netos / número de órdenes.")
    kpi_card(c6, "ROAS", m["roas"],
             _delta(m["roas"], m_prev["roas"]),
             "{:.2f}", "x",
             help_text="Ingresos netos de canales de pago / gasto en esos canales.",
             clave_umbral="roas")

    resumen_directivo(m, m_prev)


def resumen_directivo(m, m_prev):
    """Cruza varias métricas y redacta un diagnóstico para el directivo:
    qué está mal, qué significa y qué podría hacerse.

    Los textos llevan "$" sin escapar; se escapan una sola vez al mostrarlos.
    """
    criticos, avisos, fortalezas = [], [], []

    # 1) Cadena de márgenes: bruto -> contribución -> neto.
    fallas = []
    if m["margen_bruto_pct"] < UMBRALES["margen_bruto_pct"]["valor"]:
        fallas.append(f"margen bruto {m['margen_bruto_pct']:.1f}%")
    if m["margen_contrib_pct"] < UMBRALES["margen_contrib_pct"]["valor"]:
        fallas.append(f"margen de contribución {m['margen_contrib_pct']:.1f}%")
    if m["margen_neto_pct"] < UMBRALES["margen_neto_pct"]["valor"]:
        fallas.append(f"margen neto {m['margen_neto_pct']:.1f}%")
    if fallas:
        destino = criticos if len(fallas) >= 2 else avisos
        destino.append((
            "La rentabilidad no llega al umbral",
            "Los indicadores muestran " + ", ".join(fallas)
            + f", con una utilidad neta de ${m['utilidad_neta']:,.0f}. "
            "El negocio vende, pero retiene poco de cada venta.",
            "Revisar primero el margen de contribución: precio, costo de "
            "mercancía y peso de la publicidad. Los gastos fijos se atacan "
            "después, porque recortarlos no arregla un margen variable débil.",
        ))
    else:
        fortalezas.append((
            "Los tres márgenes están dentro de lo esperado",
            f"Bruto {m['margen_bruto_pct']:.1f}%, contribución "
            f"{m['margen_contrib_pct']:.1f}% y neto {m['margen_neto_pct']:.1f}%. "
            "La estructura de costos deja espacio para crecer sin perder dinero.",
            "Usar ese espacio para invertir en los canales y SKU con mejor "
            "retorno, en lugar de recortar costos.",
        ))

    # 2) Eficiencia de marketing y economía del cliente.
    if m["ltv_cac"] < UMBRALES["ltv_cac"]["valor"]:
        criticos.append((
            "Captar clientes cuesta más de lo que devuelven",
            f"El LTV : CAC es {m['ltv_cac']:.2f}x frente a un umbral de "
            f"{UMBRALES['ltv_cac']['valor']:.2f}x. Cada cliente deja "
            f"${m['ltv']:,.0f} de margen y cuesta ${m['cac']:,.0f} conseguirlo, "
            "así que el crecimiento se está financiando con caja del negocio.",
            "Subir la recompra y el ticket promedio antes de aumentar la "
            "inversión publicitaria; si no, cada campaña nueva empeora la caja.",
        ))
    if m["pct_publicidad"] > UMBRALES["pct_publicidad"]["valor"]:
        criticos.append((
            "El marketing se está comiendo el margen",
            f"La publicidad representa {m['pct_publicidad']:.1f}% de los ingresos "
            f"netos, por encima del {UMBRALES['pct_publicidad']['valor']:.1f}% "
            f"definido. El ROAS es {m['roas']:.2f}x y el MER {m['mer']:.2f}x.",
            "Pausar las campañas con peor retorno y reasignar ese presupuesto "
            "al canal con mejor ROAS; medir el efecto en el margen, no solo en ventas.",
        ))
    if (m["pct_publicidad"] <= UMBRALES["pct_publicidad"]["valor"]
            and m["ltv_cac"] >= UMBRALES["ltv_cac"]["valor"]):
        fortalezas.append((
            "La inversión en marketing es eficiente",
            f"Cada dólar de marketing genera {m['mer']:.2f} de ingreso neto y "
            f"publicidad consume solo {m['pct_publicidad']:.1f}% de las ventas.",
            "Sostener el presupuesto y vigilar el costo de adquisición mes a mes.",
        ))

    # 3) Devoluciones: erosionan margen y caja.
    if m["tasa_devolucion"] > UMBRALES["tasa_devolucion"]["valor"]:
        avisos.append((
            "Las devoluciones están por encima del límite",
            f"Se devuelve {m['tasa_devolucion']:.1f}% de lo facturado "
            f"(${m['devoluciones']:,.0f}), cuando el umbral es "
            f"{UMBRALES['tasa_devolucion']['valor']:.1f}%. Cada devolución "
            "cuesta logística inversa y, muchas veces, mercancía que no se recupera.",
            "Identificar los SKU y canales con más devoluciones y revisar "
            "tallas, descripciones y expectativas de entrega.",
        ))

    # 4) Caja e inventario.
    if m["ccc"] > UMBRALES["ccc"]["valor"]:
        avisos.append((
            "El dinero queda atrapado demasiado tiempo",
            f"El ciclo de caja es de {m['ccc']:.1f} días: la mercancía tarda "
            f"{m['dio']:.1f} días en venderse y el ciclo suma {DSO} días "
            f"de cobro menos {DPO} de pago. Hay "
            f"${m['inventario_prom']:,.0f} inmovilizados en inventario promedio.",
            "Priorizar la liquidación de inventario de baja rotación y negociar "
            "plazos de pago más largos con proveedores para liberar caja.",
        ))

    # 5) Recompra: dependencia de clientes nuevos.
    if m["tasa_recompra"] < UMBRALES["tasa_recompra"]["valor"]:
        avisos.append((
            "El negocio depende demasiado de conseguir clientes nuevos",
            f"Solo {m['tasa_recompra']:.1f}% de los compradores vuelve a comprar, "
            f"por debajo del {UMBRALES['tasa_recompra']['valor']:.1f}% esperado. "
            "Sin recompra, cada venta empieza de cero y el CAC nunca baja.",
            "Lanzar acciones de recompra sobre quienes ya compraron y medir su "
            "efecto en el LTV antes de ampliar la inversión en adquisición.",
        ))

    # 6) Fortaleza concreta: canal con mejor retorno.
    pc = m["por_canal"]
    if not pc.empty:
        mejor = pc.sort_values("roas", ascending=False).iloc[0]
        fortalezas.append((
            f"El canal con mejor retorno es {mejor['canal']}",
            f"Genera {mejor['roas']:.2f} de ingreso neto por cada dólar de "
            f"marketing y deja un margen de contribución de "
            f"{mejor['margen_contrib_pct']:.1f}%.",
            "Concentrar ahí la siguiente ronda de inversión y usarlo como "
            "referencia para exigir más retorno en los demás canales.",
        ))

    # 7) Fortaleza concreta: SKU que más aporta.
    sku = m["por_sku"]
    if not sku.empty:
        top = sku.sort_values("contribucion", ascending=False).iloc[0]
        fortalezas.append((
            f"El producto que más aporta es {top['nombre_producto']}",
            f"Deja ${top['contribucion']:,.0f} de contribución con un margen de "
            f"{top['margen_contrib_pct']:.1f}% y {top['unidades']:,.0f} unidades.",
            "Asegurar su disponibilidad y usarlo como ancla en campañas, sin "
            "descuidar los SKU que están por debajo del umbral de margen.",
        ))

    principales = criticos + avisos
    seleccion = []
    for i, hallazgo in enumerate(principales[:4]):
        nivel = "critico" if i < len(criticos) else "atencion"
        seleccion.append((nivel,) + hallazgo)
    if not seleccion:
        seleccion = [(
            "sin_alerta",
            "Todos los umbrales principales se cumplen",
            "No hay alertas críticas de margen, marketing, caja ni recompra "
            "en el periodo seleccionado.",
            "Mantener el monitoreo y revisar si alguna métrica se acerca al "
            "límite antes de que se convierta en problema.",
        )]
    if fortalezas:
        seleccion.append(("fortaleza",) + fortalezas[0])

    # --- Tarjeta con el diagnóstico ---
    with st.container(key="kpi-directiva-resumen"):
        st.markdown("#### :material/insights: Lectura ejecutiva del periodo")
        texto = (
            f"Se vendieron **${m['ingresos_netos']:,.0f}** netos en "
            f"**{m['num_ordenes']:,}** órdenes, con un margen neto de "
            f"**{m['margen_neto_pct']:.1f}%**."
        )
        previo = m_prev["ingresos_netos"]
        if previo:
            variacion = (m["ingresos_netos"] / previo - 1) * 100
            sentido = "crecen" if variacion >= 0 else "caen"
            texto += (
                f" Los ingresos {sentido} **{abs(variacion):.1f}%** frente al "
                "periodo anterior de igual duración."
            )
        st.markdown(_md_moneda(texto))

        etiquetas = {
            "critico": ":red[**Crítico**]",
            "atencion": ":orange[**Atención**]",
            "sin_alerta": ":green[**Sin alertas**]",
            "fortaleza": ":green[**Fortaleza**]",
        }
        for nivel, titulo, detalle, accion in seleccion:
            st.markdown(_md_moneda(
                f"{etiquetas[nivel]} · **{titulo}.** {detalle} "
                f"*Qué hacer:* {accion}"
            ))


# =============================================================================
# 13) SIDEBAR, FILTROS Y AYUDA
# =============================================================================


def sidebar_filtros(tabla):
    """Dibuja la barra lateral y devuelve los filtros elegidos."""
    st.sidebar.header(":material/search: Filtros globales")

    fecha_min = tabla["fecha"].min().date()
    fecha_max = tabla["fecha"].max().date()

    rango = st.sidebar.date_input(
        "Rango de fechas",
        value=(fecha_min, fecha_max),
        min_value=fecha_min,
        max_value=fecha_max,
        help="Selecciona el periodo a analizar. Afecta a todos los tableros.",
    )
    if isinstance(rango, (tuple, list)):
        if len(rango) == 2:
            inicio, fin = rango
        elif len(rango) == 1:  # el usuario aún está eligiendo la fecha final
            inicio = fin = rango[0]
        else:
            inicio, fin = fecha_min, fecha_max
    else:
        inicio = fin = rango

    categorias_disp = sorted(tabla["categoria"].dropna().unique())
    categorias = st.sidebar.multiselect(
        "Categorías de producto",
        options=categorias_disp,
        default=categorias_disp,
        help="Filtra por categoría de producto.",
    )

    ciudades_disp = sorted(tabla["ciudad"].dropna().unique())
    ciudades = st.sidebar.multiselect(
        "Ciudades",
        options=ciudades_disp,
        default=ciudades_disp,
        help="Filtra por ciudad.",
    )

    canales_disp = sorted(tabla["canal"].dropna().unique())
    canal = st.sidebar.selectbox(
        "Canal de venta",
        options=[None] + canales_disp,
        format_func=lambda c: "Todos" if c is None else c,
        help="Opcional: enfoca un solo canal de venta.",
    )

    sidebar_umbrales()

    with st.sidebar.expander(":material/info: Acerca de este tablero"):
        st.markdown(
            "Este tablero analiza el desempeño financiero de un e-commerce "
            "a partir de un modelo estrella:\n\n"
            "- **Cabecera ↔ líneas** por `order_id`\n"
            "- **Líneas ↔ productos** por `sku`\n"
            "- **Cabecera ↔ clientes** por `customer_id`\n"
            "- **Cabecera ↔ canales** por `canal`\n"
            "- **Costos ↔ cabecera** por `mes + canal`\n\n"
            "Incluye ventas, márgenes, economía de cliente y flujo de caja."
        )

    return pd.Timestamp(inicio), pd.Timestamp(fin), categorias, ciudades, canal


def boton_ayuda():
    """Botón superior que abre el modal de ayuda."""
    col_izq, col_der = st.columns([9, 1])
    with col_der:
        if st.button(":material/help: Ayuda", width="stretch"):
            mostrar_ayuda()
    return col_izq


ICONOS_SECCION = {
    "Ventas e ingresos": ":material/payments:",
    "Rentabilidad": ":material/trending_up:",
    "Clientes y marketing": ":material/group:",
    "Flujo de caja e inventario": ":material/inventory_2:",
}


@st.dialog(":material/help: Guía de indicadores", width="large")
def mostrar_ayuda():
    """Modal con el significado de cada indicador, su fórmula y su umbral."""
    st.markdown(
        "Cada indicador responde una pregunta concreta del negocio. Aquí tienes "
        "qué significa en palabras simples, cómo se calcula y el umbral con el "
        "que el tablero lo marca en rojo. Los umbrales se pueden cambiar en el "
        "botón **Configurar umbrales** de la barra lateral."
    )

    secciones = [
        ("Ventas e ingresos", [
            ("Ingresos brutos",
             "Todo lo que facturamos antes de descuentos y devoluciones. Es el "
             "tamaño de la venta, no el dinero que finalmente entra.",
             r"$\sum \text{cantidad} \times \text{precio unitario}$", None),
            ("Ingresos netos",
             "El dinero que realmente ingresa por ventas: ya descontados los "
             "descuentos que dimos y lo que devolvieron los clientes.",
             r"$\text{Brutos} - \text{descuentos} - \text{devoluciones}$", None),
            ("AOV",
             "Ticket promedio. Cuánto gasta en promedio cada compra. Si sube "
             "sin caer el número de órdenes, el negocio está vendiendo mejor.",
             r"$\frac{\text{Ingresos netos}}{\text{N.º de órdenes}}$", None),
            ("Tasa de devolución",
             "Qué parte de lo facturado termina devuelto. Cada devolución "
             "cuesta logística, reposición y a veces mercancía perdida.",
             r"$\frac{\text{Devoluciones}}{\text{Ingresos brutos}} \times 100$", "tasa_devolucion"),
            ("Órdenes",
             "Cuántas compras distintas se hicieron en el periodo.",
             r"$\text{Conteo de } \texttt{order\_id} \text{ únicos}$", None),
            ("Clientes únicos",
             "Cuántas personas distintas compraron al menos una vez.",
             r"$\text{Conteo de } \texttt{customer\_id} \text{ únicos}$", None),
        ]),
        ("Rentabilidad", [
            ("COGS",
             "El costo directo de la mercancía vendida: lo que nos cuesta "
             "comprar o producir lo que salió del almacén. No incluye "
             "publicidad ni gastos del negocio.",
             r"$\sum \text{cantidad} \times \text{costo unitario}$", None),
            ("Margen bruto %",
             "De cada 100 pesos vendidos, cuántos quedan después de pagar la "
             "mercancía. Es el primer filtro: si es bajo, poco queda para "
             "operar y crecer.",
             r"$\frac{\text{Ingresos netos} - \text{COGS}}{\text{Ingresos netos}} \times 100$",
             "margen_bruto_pct"),
            ("Margen de contribución %",
             "De cada 100 pesos vendidos, cuántos quedan después de la "
             "mercancía y de los costos variables de vender (envío, comisión "
             "de pago y publicidad). Es lo que aporta cada venta al negocio.",
             r"$\frac{\text{Netos} - \text{COGS} - \text{envío} - \text{fee} - \text{marketing}}{\text{Netos}} \times 100$",
             "margen_contrib_pct"),
            ("Margen neto %",
             "La ganancia final: de cada 100 pesos vendidos, cuántos quedan "
             "después de absolutamente todos los costos, incluidos los gastos "
             "fijos. Es la rentabilidad real del negocio.",
             r"$\frac{\text{Utilidad neta}}{\text{Ingresos netos}} \times 100$", "margen_neto_pct"),
            ("Utilidad neta",
             "El dinero que gana el negocio en el periodo, en pesos. Es lo que "
             "queda para reinvertir, pagar deuda o repartir.",
             r"$\text{Contribución} - \text{gastos fijos}$", None),
            ("Gastos fijos",
             "Costos que se pagan aunque no se venda: arriendo, sueldos "
             "administrativos, servicios. Presionan la rentabilidad cuando "
             "las ventas bajan.",
             r"$\sum \texttt{GASTO\_FIJO} \text{ prorrateado por días}$", None),
            ("SKU",
             "Código único de cada producto. Sirve para comparar qué "
             "referencias aportan más dinero y cuáles destruyen margen.",
             "Identificador del maestro de productos", None),
        ]),
        ("Clientes y marketing", [
            ("Clientes nuevos",
             "Personas que compraron por primera vez en el periodo. Es el "
             "motor del crecimiento, pero también el que más dinero cuesta.",
             "Clientes cuya primera compra cae dentro del periodo", None),
            ("CAC",
             "Costo de adquisición de cliente: cuánto dinero de marketing hay "
             "que gastar, en promedio, para conseguir un cliente nuevo. Si "
             "sube mucho, crecer se vuelve caro.",
             r"$\frac{\text{Marketing total}}{\text{Clientes nuevos}}$", None),
            ("LTV",
             "Valor de vida del cliente: cuánto margen deja un cliente, en "
             "promedio, durante su relación con el negocio. Es lo que podemos "
             "permitirnos gastar para conseguirlo.",
             r"$\frac{\text{Ingresos netos}}{\text{Clientes}} \times \text{margen bruto \%}$", None),
            ("LTV : CAC",
             "Cuántas veces el valor del cliente supera lo que costó "
             "conseguirlo. Por debajo de 3 el crecimiento se paga con caja "
             "del negocio y no se sostiene en el tiempo.",
             r"$\frac{\text{LTV}}{\text{CAC}}$", "ltv_cac"),
            ("ROAS",
             "Retorno de la publicidad: cuántos pesos de ingreso neto genera "
             "cada peso invertido en anuncios. Un ROAS de 3 significa que "
             "cada peso invertido devuelve tres en ventas.",
             r"$\frac{\text{Ingresos netos (canales de pago)}}{\text{Gasto en esos canales}}$", "roas"),
            ("MER",
             "Eficiencia global de marketing: igual que el ROAS, pero mira "
             "todo el gasto de marketing, no solo el de anuncios. Es la "
             "medida más honesta de cuánto rinde el área.",
             r"$\frac{\text{Ingresos netos}}{\text{Marketing total}}$", "mer"),
            ("% ingresos en publicidad",
             "Qué parte de lo que vendemos se consume en marketing. Si crece "
             "más rápido que las ventas, la rentabilidad se deteriora.",
             r"$\frac{\text{Marketing total}}{\text{Ingresos netos}} \times 100$", "pct_publicidad"),
            ("Tasa de recompra",
             "Qué porcentaje de los compradores vuelve a comprar. Una tasa "
             "alta significa que el negocio no depende solo de conseguir "
             "clientes nuevos.",
             r"$\frac{\text{Clientes con} > 1 \text{ orden}}{\text{Clientes con} \geq 1 \text{ orden}} \times 100$",
             "tasa_recompra"),
        ]),
        ("Flujo de caja e inventario", [
            ("Rotación de inventario",
             "Cuántas veces al año el inventario se vende y se repone. Más "
             "rotación significa menos dinero dormido en bodega.",
             r"$\frac{\text{COGS anualizado}}{\text{Inventario promedio}}$", "rotacion"),
            ("DIO",
             "Días de inventario: cuántos días tarda en venderse lo que está "
             "en bodega. Mientras más alto, más caja inmovilizada.",
             r"$\frac{365}{\text{Rotación}}$", "dio"),
            ("DSO",
             "Días de cobro: cuánto tarda el negocio en recibir el dinero de "
             "una venta. En e-commerce suele ser bajo porque el pago es "
             "inmediato; aquí es un supuesto declarado.",
             "Días promedio entre la venta y el cobro", None),
            ("DPO",
             "Días de pago: cuánto tarda el negocio en pagar a sus "
             "proveedores. Financiarse con el proveedor alivia la caja.",
             "Días promedio entre la compra y el pago", None),
            ("CCC",
             "Ciclo de conversión de caja: los días que el dinero queda "
             "atrapado entre que se paga la mercancía y se cobra la venta. "
             "Mientras más corto, más sano el flujo de caja.",
             r"$\text{DIO} + \text{DSO} - \text{DPO}$", "ccc"),
            ("Inventario promedio",
             "Valor medio del inventario disponible en el periodo. Es caja "
             "convertida en producto esperando venderse.",
             "Promedio del valor de inventario del periodo", None),
        ]),
    ]

    for titulo, filas in secciones:
        st.markdown(f"### {ICONOS_SECCION.get(titulo, '')} {titulo}")
        lineas = [
            "| Indicador | Qué significa | Cómo se calcula | Umbral |",
            "|---|---|---|---|",
        ]
        for nombre, significado, formula, clave in filas:
            umbral = _umbral_corto(clave) if clave in UMBRALES else "Sin umbral"
            lineas.append(f"| **{nombre}** | {significado} | {formula} | {umbral} |")
        st.markdown("\n".join(lineas))

    st.caption(
        f"Supuestos del CCC: DSO = {DSO} días y DPO = {DPO} días "
        "(declarados en el código). Los umbrales mostrados son los vigentes en "
        "esta sesión y se editan en la barra lateral."
    )


# =============================================================================


# =============================================================================
# 14) EJECUCIÓN PRINCIPAL
# =============================================================================


def main():
    st.set_page_config(page_title="Dashboard Financiero E-commerce", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    _SECUENCIA_KPI["n"] = 0

    with boton_ayuda():
        st.title(":material/storefront: Dashboard Financiero E-commerce")

    # Cargar y procesar datos
    clientes = load_csv("maestro_clientes.csv", "maestro-clientes.csv")
    productos = load_csv("maestro_productos.csv", "maestro-productos.csv")
    canales = load_csv("maestro_canales.csv", "maestro-canales.csv")
    cabecera = load_csv("ordenes_cabecera.csv", "cabecera-de-ordenes.csv")
    lineas = load_csv("ordenes_lineas.csv", "lineas-de-ordenes.csv")
    costos = load_csv("costos_contables.csv", "costos-contables-marketing-fijos-inventario.csv")
    datos = procesar_datos(clientes, productos, canales, cabecera, lineas, costos)

    # Umbrales y filtros
    aplicar_umbrales_guardados()
    inicio, fin, categorias, ciudades, canal = sidebar_filtros(datos)

    if inicio > fin:
        st.warning("La fecha inicial es posterior a la final.", icon=":material/event_busy:")
        return

    _, m = calcular_periodo(datos, costos, inicio, fin, categorias, ciudades, canal)
    if m is None:
        st.info("No hay datos para los filtros seleccionados. Ajusta el rango o los filtros.",
                icon=":material/filter_alt_off:")
        return

    # Periodo anterior de igual duración, solo si cabe completo en los datos.
    dias = (fin - inicio).days + 1
    fin_prev = inicio - pd.Timedelta(days=1)
    inicio_prev = fin_prev - pd.Timedelta(days=dias - 1)
    m_prev = None
    if inicio_prev >= datos["fecha"].min():
        _, m_prev = calcular_periodo(datos, costos, inicio_prev, fin_prev,
                                     categorias, ciudades, canal)
    if m_prev is None:
        m_prev = defaultdict(lambda: None)  # sin comparación: deltas vacíos

    t_ventas, t_rent, t_clientes, t_flujo, t_dir = st.tabs([
        ":material/payments: Ventas", ":material/trending_up: Rentabilidad",
        ":material/group: Clientes y marketing",
        ":material/inventory_2: Flujo de caja", ":material/monitoring: Vista directiva",
    ])
    with t_ventas:
        tab_ventas(m, m_prev)
    with t_rent:
        tab_rentabilidad(m, m_prev)
    with t_clientes:
        tab_clientes(m, m_prev)
    with t_flujo:
        tab_flujo(m, m_prev)
    with t_dir:
        tab_directiva(m, m_prev)


if __name__ == "__main__":
    main()
