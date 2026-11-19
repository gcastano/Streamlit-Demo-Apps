"""StreamlitSDV — Generador de datos sintéticos con SDV (Synthetic Data Vault).

Dos modos: (1) desde archivos de ejemplo, (2) creando la metadata en el diseñador.
Flujo por pasos con navegación superior: datos -> vista previa -> metadata ->
generar (sintetizador, nº de registros, reglas) -> evaluación y descarga.
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import sdv_core as core

st.set_page_config(page_title="StreamlitSDV", page_icon=":material/database:", layout="wide")

LOCALE_OPTIONS = {
    "en_US": "Inglés (Estados Unidos)",
    "en_GB": "Inglés (Reino Unido)",
    "es_ES": "Español (España)",
    "es_MX": "Español (México)",
    "es_CO": "Español (Colombia)",
    "es_AR": "Español (Argentina)",
    "es_CL": "Español (Chile)",
}

EPOCHS = 50  # CTGAN / TVAE / CopulaGAN

MODES = {
    "files": ":material/upload_file: Desde archivos de ejemplo",
    "schema": ":material/design_services: Crear metadata (diseñar tablas)",
}
NAV_ICONS = {
    "Cargar datos": "upload_file",
    "Diseñar tablas": "design_services",
    "Vista previa": "visibility",
    "Metadata": "account_tree",
    "Generar": "tune",
    "Evaluación": "bar_chart",
}
# Flujo por modo: cada modo tiene su propio primer paso.
MODE_PAGES = {
    "files": ["Cargar datos", "Vista previa", "Metadata", "Generar", "Evaluación"],
    "schema": ["Diseñar tablas", "Vista previa", "Metadata", "Generar", "Evaluación"],
}

# ---------------------------------------------------------------- estado
ss = st.session_state
ss.setdefault("mode", "files")
ss.setdefault("data", None)            # dict[str, DataFrame] real/semilla
ss.setdefault("metadata", None)        # objeto Metadata SDV
ss.setdefault("metadata_dirty", False)
ss.setdefault("synthesizer", None)
ss.setdefault("synthetic", None)       # dict[str, DataFrame] sintético
ss.setdefault("fitted", False)
ss.setdefault("schema_tables", None)   # list[dict] configuración declarativa
ss.setdefault("schema_loaded", False)  # True si los datos vienen del esquema
ss.setdefault("page", "Cargar datos")


def switch_mode(new_mode: str):
    """Cambia de modo limpiando estado para no mezclar datos de ambos flujos."""
    ss.mode = new_mode
    ss.data = ss.metadata = ss.synthesizer = ss.synthetic = None
    ss.fitted = False
    ss.metadata_dirty = False
    ss.schema_loaded = False
    ss.page = MODE_PAGES[new_mode][0]
    ss.notes = []


def reset_fitted():
    ss.fitted = False
    ss.synthesizer = None
    ss.synthetic = None
    ss.notes = []


def load_dataset(data: dict):
    """Fija datos cargados y detecta su metadata SDV."""
    ss.data = data
    ss.metadata = core.detect_metadata(data)
    ss.metadata_dirty = False
    ss.schema_loaded = False
    reset_fitted()


def locales_selector() -> list[str]:
    """Selector de locales Faker; recuerda la elección entre páginas."""
    sel = st.multiselect(
        "Locales (idioma de datos PII)", list(LOCALE_OPTIONS),
        default=ss.get("locales_sel") or ["en_US"], format_func=LOCALE_OPTIONS.get,
        help="Idioma/país de los valores Faker en columnas PII (nombres, "
             "emails, teléfonos, direcciones). Puedes elegir varios. "
             "Si no eliges ninguno se usa en_US.")
    ss.locales_sel = sel or ["en_US"]
    return ss.locales_sel


def pager():
    """Botones Anterior / Siguiente según el flujo del modo actual."""
    pages = MODE_PAGES[ss.mode]
    i = pages.index(ss.page)
    c1, _, c3 = st.columns([1, 4, 1])
    if i > 0 and c1.button(f":material/arrow_back: {pages[i - 1]}", key="pg_prev"):
        ss._goto = pages[i - 1]
        st.rerun()
    if i < len(pages) - 1 and c3.button(f"{pages[i + 1]} :material/arrow_forward:",
                                        key="pg_next", width="stretch"):
        ss._goto = pages[i + 1]
        st.rerun()


def status_row():
    """Insignias de estado del flujo."""
    n = len(ss.data) if ss.data else 0
    datos = (f":green-badge[:material/table: {n} tabla(s)]" if n
             else ":gray-badge[:material/table: Sin datos]")
    meta = (":green-badge[:material/account_tree: Metadata lista]" if ss.metadata
            else ":gray-badge[:material/account_tree: Sin metadata]")
    modelo = (":green-badge[:material/check_circle: Datos generados]" if ss.fitted
              else ":gray-badge[:material/pending: Sin generar]")
    st.markdown(f"{datos} {meta} {modelo}")


# ------------------------------------------------------------------ UI
st.title("StreamlitSDV", icon=":material/database:")
st.caption(
    "Genera datos sintéticos con [SDV](https://docs.sdv.dev/sdv) (Gaussian Copula, "
    "CTGAN, TVAE, CopulaGAN, HMA) desde tus propios archivos CSV, Excel o JSON, "
    "incluyendo tablas relacionadas, por cantidad exacta de registros."
)

# Redirecciones pedidas por la lógica (p. ej. tras cargar o generar).
if "_goto" in ss:
    ss.page = ss.pop("_goto")
if "_toast" in ss:
    st.toast(ss.pop("_toast"), icon=":material/check_circle:")

def _on_mode_change():
    if ss.mode_select and ss.mode_select != ss.mode:
        switch_mode(ss.mode_select)


def _on_nav_change():
    if ss.get(f"nav_{ss.mode}"):
        ss.page = ss[f"nav_{ss.mode}"]


# Los callbacks corren antes del rerun: el estado propio (ss.mode / ss.page) es la
# fuente de verdad y el widget solo lo refleja (también si se desmarca).
if ss.page not in MODE_PAGES[ss.mode]:
    ss.page = MODE_PAGES[ss.mode][0]
ss.mode_select = ss.mode
st.segmented_control(
    "Modo de trabajo", list(MODES), format_func=MODES.get,
    selection_mode="single", key="mode_select", on_change=_on_mode_change)

nav_key = f"nav_{ss.mode}"
ss[nav_key] = ss.page
steps = MODE_PAGES[ss.mode]
st.segmented_control(
    "Navegación", steps,
    format_func=lambda k: f":material/{NAV_ICONS[k]}: {steps.index(k) + 1}. {k}",
    selection_mode="single", key=nav_key, on_change=_on_nav_change,
    label_visibility="collapsed")
page = ss.page
status_row()

# --------------------------------------------------------------- páginas
if page == "Cargar datos":
    st.subheader("Cargar archivos de ejemplo", icon=":material/upload_file:")
    st.caption("Sube datos reales CSV, Excel o JSON (uno por tabla) o usa los datos "
               "demo. SDV detecta la metadata; la ajustas en «Metadata».")
    uploaded = st.file_uploader(
        "Archivos CSV / XLSX / XLS / JSON (varios a la vez)",
        type=core.SUPPORTED_EXTENSIONS, accept_multiple_files=True,
        help="Cada archivo es una tabla (Excel: una tabla por hoja). SDV aprende "
             "de ellos distribuciones, relaciones y tipos de columna.")
    c1, c2 = st.columns(2)
    if c1.button(":material/upload_file: Cargar archivos", type="primary",
                 width="stretch", help="Lee los archivos y detecta la metadata."):
        if not uploaded:
            st.warning("Sube al menos un archivo.")
        else:
            try:
                data = core.load_uploaded_files(uploaded)
                load_dataset(data)
                ss._goto = "Vista previa"
                ss._toast = (f"{len(data)} tabla(s) cargada(s): "
                             + ", ".join(f"{k} ({len(v)} filas)" for k, v in data.items()))
            except Exception as exc:  # noqa: BLE001
                st.error(f"Error al cargar: {exc}")
            else:
                st.rerun()
    if c2.button(":material/casino: Usar datos demo", width="stretch",
                 help="Carga dos tablas relacionadas: hotels (padre) y guests (hija)."):
        load_dataset(core.demo_tables())
        ss._goto = "Vista previa"
        ss._toast = "Demo cargada: hotels (padre) -> guests (hija)."
        st.rerun()
    if ss.data:
        st.caption("Datos actuales: " + ", ".join(
            f"{k} ({len(v)} filas)" for k, v in ss.data.items()))

elif page == "Diseñar tablas":
    st.subheader("Diseñar tablas sin subir archivos", icon=":material/design_services:")
    st.caption(
        "Define columnas y tipos de datos comunes, filas por tabla y relaciones "
        "(FK = `tabla_padre.pk`). La app crea la metadata SDV y entrena con una "
        "semilla Faker para luego muestrear la cantidad de filas que pidas."
    )
    if ss.schema_tables is None:
        ss.schema_tables = [core.default_schema()]
    b1, b2 = st.columns(2)
    if b1.button(f":material/person: Tabla única (clientes)"):
        ss.schema_tables = [core.default_schema()]
        ss.schema_loaded = False
        st.rerun()
    if b2.button(f":material/receipt_long: Demo relacional (clientes, pedidos)"):
        ss.schema_tables = core.demo_schema()
        ss.schema_loaded = False
        st.rerun()
    st.write("**Configuración de tablas**")
    type_options = list(core.COMMON_TYPES)
    type_groups = {
        "ID": core.ID_TYPES, "Numérico": core.NUMERIC_TYPES,
        "Fecha/Hora": core.DATETIME_TYPES,
        "Categórico": core.CATEGORICAL_TYPES,
        "PII (Faker)": core.PII_TYPES,
    }
    st.caption("Tipos: " + " | ".join(
        f"{k}: {', '.join(v)}" for k, v in type_groups.items()))
    for ti, tcfg in enumerate(ss.schema_tables):
        with st.expander(f"**{tcfg['name']}** ({len(tcfg['columns'])} columnas)",
                         expanded=(ti == 0)):
            tcfg["name"] = st.text_input("Nombre tabla", tcfg["name"],
                                         key=f"sname_{ti}")
            tcfg["rows"] = st.number_input("Filas semilla (referencia)", 10, 100000,
                                           int(tcfg.get("rows", 100)),
                                           key=f"srows_{ti}")
            st.write("Columnas:")
            for ci, col in enumerate(tcfg["columns"]):
                c1, c2, c3, c4, c5, c6 = st.columns(
                    [2.2, 1.8, 1.2, 1.2, 1.4, 0.9])
                col["name"] = c1.text_input("columna", col["name"],
                                            key=f"scol_{ti}_{ci}")
                col["type"] = c2.selectbox(
                    "tipo", type_options, index=type_options.index(col["type"]),
                    key=f"stype_{ti}_{ci}")
                col["min"] = c3.number_input("min", value=float(col.get("min", 0)),
                                             key=f"smin_{ti}_{ci}")
                col["max"] = c4.number_input("max", value=float(col.get("max", 100)),
                                             key=f"smax_{ti}_{ci}")
                col["nullable"] = c5.checkbox("nulo?", col.get("nullable", False),
                                              key=f"snul_{ti}_{ci}")
                if c6.button(":material/delete:", key=f"sdel_{ti}_{ci}"):
                    tcfg["columns"].pop(ci)
                    ss.schema_loaded = False
                    st.rerun()
            if st.button(f":material/add: Columna en {tcfg['name']}", key=f"sadd_{ti}"):
                tcfg["columns"].append({"name": f"col_{len(tcfg['columns']) + 1}",
                                        "type": "categorical"})
                ss.schema_loaded = False
                st.rerun()
            # valores permitidos (categoría) y relación (FK)
            cat_cols = [c for c in tcfg["columns"]
                        if c["type"] in ("categorical", "text")]
            for col in cat_cols:
                vals = col.get("values") or []
                txt = st.text_input(
                    f"Valores permitidos de `{col['name']}` (coma)",
                    ", ".join(map(str, vals)), key=f"svals_{ti}_{col['name']}")
                col["values"] = [v.strip() for v in txt.split(",") if v.strip()]
            other_tables = [t["name"] for t in ss.schema_tables if t["name"] != tcfg["name"]]
            fk_cols = [c for c in tcfg["columns"] if c.get("ref")]
            if other_tables:
                for col in fk_cols:
                    opts = []
                    for ot in other_tables:
                        otcfg = next(x for x in ss.schema_tables if x["name"] == ot)
                        for oc in otcfg["columns"]:
                            opts.append(f"{ot}.{oc['name']}")
                    current = col.get("ref") if col.get("ref") in opts else opts[0]
                    chosen = st.selectbox(
                        f"FK `{col['name']}` a", opts,
                        index=opts.index(current), key=f"sref_{ti}_{col['name']}")
                    col["ref"] = chosen
                    col["type"] = "auto_increment"
    locales = locales_selector()
    if st.button(f":material/settings: Generar metadata y semilla desde esquema",
                 type="primary"):
        try:
            names = [t["name"] for t in ss.schema_tables]
            if len(set(names)) != len(names):
                raise ValueError("Nombres de tabla duplicados.")
            for t in ss.schema_tables:
                cnames = [c["name"] for c in t["columns"]]
                if len(set(cnames)) != len(cnames):
                    raise ValueError(f"Columnas duplicadas en '{t['name']}'.")
            ss.data = core.build_seed_dataset(ss.schema_tables,
                                                        locales=locales)
            ss.metadata = core.metadata_from_dataset(ss.schema_tables,
                                                               locales=locales)
            core.validate_metadata(ss.metadata, ss.data)
            ss.schema_loaded = True
            reset_fitted()
            ss._goto = "Vista previa"
            ss._toast = f"Esquema cargado: {len(ss.data)} tabla(s)."
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))
        else:
            st.rerun()
    if ss.schema_loaded:
        st.caption("Esquema activo: " + ", ".join(
            f"{k} ({len(v)} filas semilla)" for k, v in ss.data.items()))

elif page == "Generar":
    st.subheader("Opciones de generación", icon=":material/tune:")
    if not ss.data:
        st.info("Primero " + ("carga archivos en «Cargar datos»."
                              if ss.mode == "files" else
                              "genera el esquema en «Diseñar tablas»."))
        pager()
        st.stop()
    col_left, col_right = st.columns(2, gap="large")
    with col_left:
        st.header("Sintetizador", icon=":material/psychology:")
        # SDV Community: multi-tabla SOLO admite HMA; single-tabla admite 4.
        effective_multi = len(ss.data) > 1
        effective_data, effective_metadata = ss.data, ss.metadata
        synth_options = (core.MULTI_TABLE_SYNTHESIZERS if effective_multi
                         else core.SINGLE_TABLE_SYNTHESIZERS)
        st.caption(
            f"Modo: **{'multi-tabla (HMA)' if effective_multi else 'single-tabla'}** - "
            f"Disponibles: {', '.join(synth_options)}")
        if effective_multi:
            st.caption("SDV Community solo ofrece `HMASynthesizer` para varias tablas "
                       "relacionadas. Con una sola tabla puedes usar los demás algoritmos.")
        synth_name = st.selectbox(
            "Algoritmo", synth_options, index=0,
            help="GaussianCopula: rápido, buena base. CTGAN/CopulaGAN: redes "
                 "generativas, capturan relaciones no lineales, más lentos. "
                 "TVAE: autoencoder variacional, rápido y estable. "
                 "HMA: único para varias tablas relacionadas.")
        if ss.mode == "files":
            locales = locales_selector()
        else:
            locales = ss.get("locales_sel") or ["en_US"]
            st.caption("Locales de la semilla: " + ", ".join(locales)
                       + " (se cambian en «Diseñar tablas»).")
    with col_right:
        st.header("Cantidad de registros", icon=":material/format_list_numbered:")
        if effective_multi:
            gen_mode = st.radio("Modo multi-tabla",
                                ["Escala (scale)", "Filas exactas (tabla raíz)"],
                                help="Escala: multiplica el tamaño de todas las tablas. "
                                     "Filas exactas: fija las filas de la tabla raíz "
                                     "(sin padre) y las hijas se ajustan en proporción.")
            scale = st.number_input("Escala (1.0 = mismo tamaño)", 0.1, 10.0, 1.0,
                                    step=0.1, disabled=gen_mode != "Escala (scale)",
                                    help="1.0 = mismo tamaño que los datos reales; "
                                         "2.0 = el doble; 0.5 = la mitad.")
            num_rows = st.number_input(
                "Filas exactas en tabla raíz (hijas proporcionales)",
                1, 1_000_000, 100,
                disabled=gen_mode != "Filas exactas (tabla raíz)",
                help="Cantidad exacta de filas de la tabla raíz. Las tablas "
                     "hijas se generan en proporción a la cardinalidad aprendida.")
        else:
            gen_mode, scale = "exacto", None
            num_rows = st.number_input(
                "Filas sintéticas", 1, 1_000_000, 1000,
                help="Cantidad exacta de registros sintéticos a generar.")

        st.header("Reglas padre a hija (post-proceso)", icon=":material/rule:")
        st.caption("HMA aprende la cardinalidad aprox.; estas reglas la garantizan "
                   "tras muestrear. La suma en encabezado se recalcula exacta.")
        use_post = False
        post_cfg = None
        rels_ui = []
        if effective_multi and ss.metadata is not None:
            rels_ui = core.metadata_as_dict(ss.metadata).get("relationships", [])
        if rels_ui:
            use_post = st.checkbox(
                "Aplicar reglas al generar", value=True,
                help="Tras muestrear, fuerza el mínimo/máximo de hijos por padre "
                     "y recalcula la columna agregada del encabezado.")
            if use_post:
                rel_labels = [f"{r['parent_table_name']} -> {r['child_table_name']}"
                              for r in rels_ui]
                rel_idx = st.selectbox("Relación", range(len(rels_ui)),
                                       format_func=lambda i: rel_labels[i],
                                       help="Relación padre -> hija a la que se aplican las reglas.")
                r = rels_ui[rel_idx]
                p_df = effective_data[r["parent_table_name"]]
                c_df = effective_data[r["child_table_name"]]
                real_counts = c_df.groupby(r["child_foreign_key"]).size()
                st.caption(
                    f"Hijos por padre (real): min={real_counts.min()}, "
                    f"max={real_counts.max()}, media={real_counts.mean():.1f}")
                c1, c2 = st.columns(2)
                min_c = c1.number_input("Mín. hijos por padre", 0, 1000,
                                        int(real_counts.min()),
                                        help="Cada padre tendrá al menos estos hijos.")
                use_max = c2.checkbox(
                    "Aplicar máximo", value=True,
                    help="Si se desactiva, no se limita el máximo de hijos.")
                max_c = c2.number_input("Máx. hijos por padre", 0, 1000,
                                        int(real_counts.max()), disabled=not use_max,
                                        help="Ningún padre tendrá más hijos que esto.")
                agg_op = st.selectbox("Encabezado = agregación del detalle",
                                      ["sum (suma)", "mean (promedio)", "count (conteo)",
                                       "ninguna"],
                                      help="Recalcula una columna numérica del "
                                           "encabezado (padre) como suma, promedio o "
                                           "conteo de las filas hijas, p. ej. total "
                                           "del pedido = suma de sus líneas.")
                header_col = detail_col = None
                if agg_op != "ninguna":
                    header_col = st.selectbox(
                        "Columna del encabezado (padre)",
                        list(p_df.select_dtypes(include="number").columns),
                        help="Columna del padre que se sobrescribe con el resultado.")
                    if not agg_op.startswith("count"):
                        detail_col = st.selectbox(
                            "Columna del detalle (hija)",
                            list(c_df.select_dtypes(include="number").columns),
                            help="Columna de las hijas que se agrega.")
                post_cfg = dict(rel=r, min_c=int(min_c),
                                max_c=int(max_c) if use_max else None,
                                agg_op=agg_op.split(" ")[0],
                                header_col=header_col, detail_col=detail_col)
        else:
            st.caption("Sin relaciones: carga varias tablas relacionadas.")

        if st.button(f":material/fitness_center: Entrenar y generar",
                     help="Entrena el sintetizador con los datos actuales y "
                          "genera los registros sintéticos.",
                     type="primary", width="stretch"):
            if not effective_data or effective_metadata is None:
                st.warning("Primero carga datos (archivos o demo).")
            else:
                notes = []
                try:
                    errors = core.validate_metadata(
                        effective_metadata, effective_data)
                    if errors:
                        for e in errors:
                            st.error(e)
                            if "unknown references" in e:
                                st.info("Hay FK huérfanas: revisa «Metadata» (la "
                                        "relación padre a hija puede estar mal detectada).")
                    else:
                        with st.spinner("Entrenando sintetizador SDV… (puede tardar)"):
                            synth = core.create_synthesizer(
                                effective_metadata, effective_data, synth_name,
                                epochs=EPOCHS,
                                enforce_min_max_values=True, locales=locales)
                            core.fit_synthesizer(synth, effective_data)
                            use_scale = float(scale) if (effective_multi and gen_mode.startswith("Escala")) else None
                            result = core.sample_synthesizer(
                                synth, effective_data,
                                num_rows=int(num_rows), scale=use_scale)
                        ss.synthesizer = synth
                        synthetic = core.ensure_dict_result(
                            result, effective_data)
                        if use_post and post_cfg and effective_multi:
                            r = post_cfg["rel"]
                            child_pk = core.metadata_as_dict(
                                effective_metadata)["tables"][r["child_table_name"]].get(
                                    "primary_key")
                            synthetic, card_report = core.enforce_cardinality(
                                synthetic, parent=r["parent_table_name"],
                                child=r["child_table_name"],
                                parent_pk=r["parent_primary_key"],
                                child_fk=r["child_foreign_key"],
                                min_children=post_cfg["min_c"],
                                max_children=post_cfg["max_c"],
                                child_pk=child_pk)
                            if card_report:
                                notes.append(f"Cardinalidad ajustada en {len(card_report)} "
                                        f"padre(s): {dict(list(card_report.items())[:5])}")
                            if post_cfg["agg_op"] != "ninguna":
                                synthetic, _ = core.apply_aggregation(
                                    synthetic, parent=r["parent_table_name"],
                                    child=r["child_table_name"],
                                    parent_pk=r["parent_primary_key"],
                                    child_fk=r["child_foreign_key"],
                                    header_column=post_cfg["header_col"],
                                    detail_column=post_cfg["detail_col"],
                                    operation=post_cfg["agg_op"])
                                notes.append(f"Encabezado recalculado: "
                                        f"{post_cfg['agg_op']}({post_cfg['detail_col']}) "
                                        f"-> {r['parent_table_name']}."
                                        f"{post_cfg['header_col']}")
                        ss.synthetic = synthetic
                        ss.fitted = True
                        ss.notes = notes
                        ss._goto = "Evaluación"
                        ss._toast = "Datos sintéticos generados."
                        st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Error en entrenamiento/muestreo: {exc}")

elif page == "Vista previa":
    st.subheader("Vista previa de datos", icon=":material/visibility:")
    if not ss.data:
        st.info("Carga archivos o usa los datos demo en «Generar»."
                if ss.mode == "files" else
                "Genera primero el esquema desde «Diseñar tablas».")
    else:
        for tname, df in ss.data.items():
            with st.expander(
                    f"**{tname}** — {df.shape[0]} filas x {df.shape[1]} columnas"):
                st.dataframe(df.head(20), width="stretch")
                with st.expander("describe()"):
                    st.dataframe(df.describe(include="all").T, width="stretch")

elif page == "Metadata":
    st.subheader("Metadata y relaciones SDV", icon=":material/account_tree:")
    if ss.metadata is None:
        st.info("Sin metadata todavía. Carga datos primero.")
    else:
        mdict = core.metadata_as_dict(ss.metadata)
        for tname, tinfo in mdict["tables"].items():
            cols = tinfo.get("columns", {})
            rels = [r for r in mdict.get("relationships", [])
                    if r.get("child_table_name") == tname]
            st.write(f"**{tname}** - PK: `{tinfo.get('primary_key')}` - "
                     f"{len(cols)} columnas - relaciones entrantes: {len(rels)}")
            with st.expander(f"Editar sdtypes: {tname}"):
                editor = pd.DataFrame(
                    {"columna": list(cols), "sdtype": [c.get("sdtype", "unknown") for c in cols.values()]})
                edited = st.data_editor(editor, key=f"ed_{tname}", hide_index=True,
                                        column_config={"sdtype": st.column_config.SelectboxColumn(
                                            options=core.SDTYPE_CHOICES)})
                if st.button(f"Aplicar sdtypes ({tname})", key=f"ap_{tname}"):
                    try:
                        pk = tinfo.get("primary_key")
                        fk_cols = {r["child_foreign_key"]
                                   for r in mdict.get("relationships", [])
                                   if r["child_table_name"] == tname}
                        for _, row in edited.iterrows():
                            if row["columna"] in (pk, *fk_cols) and row["sdtype"] != "id":
                                raise ValueError(
                                    f"La columna '{row['columna']}' es PK/FK de una "
                                    "relación y debe seguir siendo sdtype 'id'.")
                            core.apply_column_edit(
                                ss.metadata, tname, row["columna"], row["sdtype"])
                        ss.metadata_dirty = True
                        reset_fitted()
                        st.success("Metadata actualizada.")
                    except Exception as exc:  # noqa: BLE001
                        st.error(str(exc))
            with st.expander(f"Formato ID, rangos numéricos y nombres: {tname}"):
                st.caption(
                    "ID: `regex_format` (p. ej. `C-[0-9]{4}`). Numérico: "
                    "`range_min`/`range_max`. Nombres: sdtype `first_name`/"
                    "`last_name` genera nombres NUEVOS con Faker (no copia los "
                    "reales; usa los Locales de «Generar»). Categoría: "
                    "`range_values` = listado permitido (productos): el sintético "
                    "reutiliza valores de tu lista.")
                real_df = ss.data[tname]
                pending = []
                for col, info in cols.items():
                    sdtype = info.get("sdtype", "unknown")
                    c_head, c_body = st.columns([1, 3])
                    c_head.write(f"**{col}** `{sdtype}`")
                    kwargs = {}
                    if sdtype == "id":
                        p_regex = core.parent_regex(
                            ss.metadata, tname, col)
                        p_children = core.pk_children(
                            ss.metadata, tname, col)
                        if p_regex:
                            c_body.text_input(
                                "regex_format bloqueado (definido en tabla base)",
                                p_regex, key=f"regex_{tname}_{col}", disabled=True)
                            c_body.caption(
                                "FK: el formato lo define el PK padre y no se "
                                "puede cambiar aquí. Cámbialo en la tabla base.")
                            kwargs["regex_format"] = p_regex
                        else:
                            preset = c_body.selectbox(
                                "Preset de formato ID",
                                ["Personalizado", *core.ID_FORMAT_PRESETS],
                                key=f"preset_{tname}_{col}")
                            default = info.get("regex_format", "")
                            if preset != "Personalizado":
                                default = core.ID_FORMAT_PRESETS[preset]
                            kwargs["regex_format"] = c_body.text_input(
                                "regex_format", default, key=f"regex_{tname}_{col}")
                            if p_children:
                                c_body.caption(
                                    f"PK referenciada por {p_children}: al aplicar, "
                                    "este formato se propagará a las FK hijas.")
                    elif sdtype == "numerical":
                        real_min = real_max = None
                        try:
                            ser = pd.to_numeric(real_df[col], errors="coerce")
                            real_min, real_max = float(ser.min()), float(ser.max())
                        except Exception:  # noqa: BLE001
                            pass
                        use_real = c_body.checkbox(
                            "Usar min/max reales", value=True,
                            key=f"usereal_{tname}_{col}")
                        lo = c_body.number_input(
                            "range_min", value=info.get("range_min", real_min or 0.0),
                            key=f"rmin_{tname}_{col}", disabled=use_real)
                        hi = c_body.number_input(
                            "range_max", value=info.get("range_max", real_max or 0.0),
                            key=f"rmax_{tname}_{col}", disabled=use_real)
                        kwargs["range_min"] = real_min if use_real else float(lo)
                        kwargs["range_max"] = real_max if use_real else float(hi)
                    elif sdtype == "categorical":
                        vals = info.get("range_values", [])
                        txt = c_body.text_area(
                            "range_values (uno por línea)", "\n".join(map(str, vals)),
                            key=f"vals_{tname}_{col}", height=80)
                        kwargs["range_values"] = [v.strip() for v in txt.splitlines()
                                                  if v.strip()]
                    elif sdtype in core.PII_SDTYPES:
                        c_body.info("PII: SDV generará valores nuevos (Faker). "
                                    "Ajusta los Locales en «Generar».")
                        kwargs["pii"] = True
                    if kwargs:
                        pending.append((col, sdtype, kwargs))
                st.write("**Generar nombres nuevos (maestros PII)**")
                name_cols = st.multiselect(
                    "Columnas a convertir en PII", list(cols),
                    key=f"namecols_{tname}")
                name_kind = st.selectbox(
                    "Tipo de dato nuevo",
                    ["first_name", "last_name", "email", "phone_number"],
                    key=f"namekind_{tname}")
                if st.button(f"Aplicar parámetros ({tname})", key=f"adv_{tname}"):
                    try:
                        propagated = []
                        for col, sdtype, kwargs in pending:
                            if sdtype == "id" and kwargs.get("regex_format"):
                                propagated += core.apply_id_format(
                                    ss.metadata, tname, col,
                                    kwargs["regex_format"])
                            else:
                                core.apply_column_metadata(
                                    ss.metadata, tname, col, sdtype, **kwargs)
                        for col in name_cols:
                            core.apply_column_metadata(
                                ss.metadata, tname, col, name_kind, pii=True)
                        core.validate_metadata(ss.metadata, ss.data)
                        ss.metadata_dirty = True
                        reset_fitted()
                        st.success("Parámetros aplicados y metadata válida.")
                        if propagated:
                            st.info(f"Formato ID propagado PK-FK: {propagated}")
                        st.rerun()
                    except Exception as exc:  # noqa: BLE001
                        st.error(str(exc))
        st.subheader("Relaciones (padre a hija)")
        st.caption("La autodetección crea FK cuando hijo y padre comparten nombre "
                   "de columna (p. ej. `hotel_id`). Añade o quita relaciones aquí.")
        rels = mdict.get("relationships", [])
        for i, r in enumerate(rels):
            c1, c2 = st.columns([4, 1])
            c1.write(f"**{r['parent_table_name']}** (`{r['parent_primary_key']}`) -> "
                     f"**{r['child_table_name']}** (`{r['child_foreign_key']}`)")
            if c2.button(":material/delete:", key=f"delrel_{i}"):
                core.remove_relationship(
                    ss.metadata, r["parent_table_name"], r["child_table_name"])
                ss.metadata_dirty = True
                reset_fitted()
                st.rerun()
        if len(mdict["tables"]) > 1:
            tables = list(mdict["tables"])
            c1, c2, c3, c4 = st.columns(4)
            parent = c1.selectbox("Padre", tables, key="rel_parent")
            child = c2.selectbox("Hija", [t for t in tables if t != parent], key="rel_child")
            parent_pk = c3.selectbox("PK padre", list(mdict["tables"][parent]["columns"]), key="rel_pk")
            child_fk = c4.selectbox("FK hija", list(mdict["tables"][child]["columns"]), key="rel_fk")
            if st.button(f":material/add: Añadir relación"):
                try:
                    core.add_relationship(ss.metadata, parent, child, parent_pk, child_fk)
                    ss.metadata_dirty = True
                    reset_fitted()
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))
        with st.expander("JSON de metadata (editable)"):
            json_txt = st.text_area("metadata.json", json.dumps(mdict, indent=2, ensure_ascii=False),
                                    height=320)
            if st.button("Validar y aplicar JSON"):
                try:
                    from sdv.metadata import Metadata

                    ss.metadata = Metadata.load_from_dict(json.loads(json_txt))
                    core.validate_metadata(ss.metadata, ss.data)
                    ss.metadata_dirty = True
                    reset_fitted()
                    st.success("Metadata JSON aplicada y validada.")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"JSON no válido: {exc}")

else:  # Evaluación
    st.subheader("Evaluación y descarga", icon=":material/bar_chart:")
    if not ss.fitted or not ss.synthetic:
        st.info("Aún no hay datos sintéticos. Ve a «Generar» y pulsa «Entrenar y generar».")
    else:
        for note in ss.get("notes", []):
            st.caption(note, help="Ajustes aplicados durante la generación.")
        for tname, syn_df in ss.synthetic.items():
            real_df = ss.data[tname]
            st.write(f"**Tabla: {tname}**")
            comp = core.compare_tables(real_df, syn_df)
            st.dataframe(pd.DataFrame({k: [v] for k, v in comp.items()
                                        if k not in ("medias_numericas",
                                                     "distribuciones_categoricas_top5")}).T,
                         width="stretch")
            if "medias_numericas" in comp:
                st.write("Medias numéricas (real vs sintético):")
                st.dataframe(comp["medias_numericas"], width="stretch")
                if "corr_medias_numericas" in comp:
                    st.metric("Correlación de medias numéricas",
                              comp["corr_medias_numericas"])
            for col, dist in comp.get("distribuciones_categoricas_top5", {}).items():
                st.write(f"Distribución top-5: `{col}` (%):")
                st.bar_chart(dist)
            st.write("Muestra sintética:")
            st.dataframe(syn_df.head(20), width="stretch")
            st.download_button(f":material/download: {tname}.csv",
                               core.df_to_csv_bytes(syn_df),
                               file_name=f"{tname}_sintetico.csv", mime="text/csv",
                               key=f"dl_{tname}")
        c1, c2 = st.columns(2)
        c1.download_button(":material/archive: Todo (ZIP con CSVs)",
                           core.tables_to_zip_bytes(ss.synthetic),
                           "datos_sinteticos.zip", "application/zip")
        c2.download_button(":material/data_object: metadata.json",
                           json.dumps(core.metadata_as_dict(ss.metadata),
                                      indent=2).encode(),
                           "metadata.json", "application/json")

pager()
st.caption("SDV: https://docs.sdv.dev/sdv - Hecho con Streamlit. "
           "Los datos sintéticos aprenden patrones estadísticos de tus datos reales; "
           "revisa siempre la evaluación antes de compartirlos.")
