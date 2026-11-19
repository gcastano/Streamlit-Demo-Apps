"""Lógica de StreamlitSDV (sin Streamlit): carga, metadata, esquema declarativo,
sintetizador, post-proceso, evaluación y exportación."""
from __future__ import annotations

import io
import json
import random
import re
import zipfile
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sdv.metadata import Metadata


# ======================================================================
# data_loader
# ======================================================================
SUPPORTED_EXTENSIONS = ["csv", "xlsx", "xls", "json"]


def _clean_table_name(name: str, used: set[str]) -> str:
    """Nombre de tabla seguro y único (sin espacios ni caracteres raros)."""
    base = re.sub(r"[^0-9a-zA-Z_]+", "_", str(name).strip()).strip("_") or "tabla"
    base = base[:64]
    candidate, n = base, 2
    while candidate in used:
        candidate = f"{base}_{n}"
        n += 1
    used.add(candidate)
    return candidate


def load_csv_bytes(raw: bytes, table_name: str) -> pd.DataFrame:
    for encoding in ("utf-8", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return pd.read_csv(io.BytesIO(raw), encoding="latin-1")


def load_uploaded_files(files) -> dict[str, pd.DataFrame]:
    """Convierte archivos subidos por Streamlit en {nombre_tabla: DataFrame}.

    - CSV  -> 1 tabla (nombre = stem del archivo)
    - XLSX/XLS -> 1 tabla por hoja (archivo__hoja)
    - JSON -> tabla simple (lista de registros) o multi-tabla (dict de listas)
    """
    tables: dict[str, pd.DataFrame] = {}
    used: set[str] = set()
    for f in files:
        raw = f.getvalue()
        stem = f.name.rsplit(".", 1)[0]
        ext = f.name.rsplit(".", 1)[-1].lower()
        if ext == "csv":
            tables[_clean_table_name(stem, used)] = load_csv_bytes(raw, stem)
        elif ext in ("xlsx", "xls"):
            sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None)
            for sheet_name, df in sheets.items():
                tables[_clean_table_name(f"{stem}__{sheet_name}", used)] = df
        elif ext == "json":
            payload = json.loads(raw.decode("utf-8"))
            if isinstance(payload, dict) and payload and all(
                isinstance(v, list) for v in payload.values()
            ):
                for key, records in payload.items():
                    tables[_clean_table_name(key, used)] = pd.DataFrame(records)
            elif isinstance(payload, list):
                tables[_clean_table_name(stem, used)] = pd.DataFrame(payload)
            else:
                raise ValueError(
                    f"JSON no reconocido en '{f.name}': se espera una lista de "
                    "registros o un objeto {tabla: [registros]}."
                )
        else:
            raise ValueError(f"Formato no soportado: {f.name}")
    tables = {k: v for k, v in tables.items() if not v.empty}
    if not tables:
        raise ValueError("Ningún archivo contenía datos.")
    return tables



def demo_tables() -> dict[str, pd.DataFrame]:
    """Dataset relacional de demostración (hotels -> guests).

    Datos de entrada inventados para probar el flujo; la salida sintética
    la genera SDV a partir de estos datos.
    """
    import numpy as np

    rng = np.random.default_rng(42)
    n_hotels, n_guests = 40, 300
    hotel_ids = [f"H_{i:04d}" for i in range(1, n_hotels + 1)]
    hotels = pd.DataFrame(
        {
            "hotel_id": hotel_ids,
            "city": rng.choice(["Madrid", "Bogotá", "CDMX", "Buenos Aires"], n_hotels),
            "stars": rng.integers(1, 6, n_hotels),
            "rooms": rng.integers(10, 400, n_hotels),
            "price_per_night": np.round(rng.uniform(50, 450, n_hotels), 2),
            "opened": pd.date_range("2000-01-01", periods=n_hotels, freq="90D"),
        }
    )
    guests = pd.DataFrame(
        {
            "guest_id": [f"G_{i:05d}" for i in range(1, n_guests + 1)],
            "hotel_id": rng.choice(hotel_ids, n_guests),
            "age": rng.integers(18, 90, n_guests),
            "country": rng.choice(["ES", "CO", "MX", "AR", "CL"], n_guests),
            "booking_channel": rng.choice(["web", "app", "agency"], n_guests),
            "nights": rng.integers(1, 15, n_guests),
            "total_paid": np.round(rng.uniform(40, 3000, n_guests), 2),
            "cancelled": rng.choice([True, False], n_guests, p=[0.15, 0.85]),
            "checkin_date": pd.date_range("2023-01-01", periods=n_guests, freq="1D")
            + pd.to_timedelta(rng.integers(0, 30, n_guests), unit="D"),
        }
    )
    return {"hotels": hotels, "guests": guests}


# ======================================================================
# metadata_builder
# ======================================================================
SDTYPE_CHOICES = [
    "unknown",
    "numerical",
    "categorical",
    "ordinal",
    "datetime",
    "boolean",
    "id",
    "pii",
    "phone_number",
    "ssn",
    "credit_card_number",
    "email",
    "first_name",
    "last_name",
    "address",
    "city",
    "postcode",
    "country_code",
    "latitude",
    "longitude",
    "ip_address",
    "username",
    "url",
]


def detect_metadata(data: dict[str, pd.DataFrame],
                    infer_keys: str | None = "primary_and_foreign") -> Metadata:
    """Autodetección de sdtypes, PK y FK (relaciones por nombre de columna)."""
    return Metadata.detect_from_dataframes(data=data, infer_keys=infer_keys)


def metadata_as_dict(metadata: Metadata) -> dict:
    return metadata.to_dict()


def validate_metadata(metadata: Metadata, data: dict[str, pd.DataFrame]) -> list[str]:
    """Devuelve lista de errores (vacía si es válido)."""
    errors: list[str] = []
    try:
        metadata.validate()
    except Exception as exc:  # noqa: BLE001 - SDV lanza InvalidMetadataError
        errors.append(f"Metadata inválida: {exc}")
    try:
        metadata.validate_data(data=data)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Los datos no coinciden con la metadata: {exc}")
    return errors


def apply_column_edit(metadata: Metadata, table: str, column: str,
                      sdtype: str) -> None:
    metadata.update_column(column_name=column, sdtype=sdtype, table_name=table)


ID_FORMAT_PRESETS = {
    "Cliente (C-0000)": "C-[0-9]{4}",
    "Numérico (0000)": "[0-9]{4}",
    "Prefijo 2 letras + 4 dígitos (AB-1234)": "[A-Z]{2}-[0-9]{4}",
    "UUID": "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    "Email genérico": "[a-z]+@[a-z]+\\.[a-z]+",
}

# sdtypes que SDV genera con Faker (nombres nuevos, no copia valores reales)
PII_SDTYPES = ["first_name", "last_name", "email", "phone_number", "ssn",
               "credit_card_number", "address", "city", "postcode", "country_code",
               "ip_address", "username", "url", "pii"]


def apply_column_metadata(metadata: Metadata, table: str, column: str,
                          sdtype: str, **kwargs) -> None:
    """Aplica sdtype + parámetros opcionales (regex_format, range_min/max,
    range_values, pii…). Los valores None/vacíos se ignoran."""
    clean = {k: v for k, v in kwargs.items()
             if v is not None and v != "" and v != []}
    metadata.update_column(column_name=column, sdtype=sdtype,
                           table_name=table, **clean)


def fk_parent(metadata: Metadata, table: str, column: str):
    """Si (table, column) es FK, devuelve (tabla_padre, pk_padre) o None."""
    for rel in metadata.to_dict().get("relationships", []):
        if (rel["child_table_name"] == table
                and rel["child_foreign_key"] == column):
            return rel["parent_table_name"], rel["parent_primary_key"]
    return None


def pk_children(metadata: Metadata, table: str, column: str):
    """Si (table, column) es PK referenciada, devuelve [(tabla_hija, fk), ...]."""
    return [(rel["child_table_name"], rel["child_foreign_key"])
            for rel in metadata.to_dict().get("relationships", [])
            if rel["parent_table_name"] == table
            and rel["parent_primary_key"] == column]


def parent_regex(metadata: Metadata, table: str, column: str):
    """regex_format del PK padre para una FK (None si no definido)."""
    parent = fk_parent(metadata, table, column)
    if not parent:
        return None
    cols = metadata.to_dict()["tables"][parent[0]]["columns"]
    return cols.get(parent[1], {}).get("regex_format")


def apply_id_format(metadata: Metadata, table: str, column: str,
                    regex_format: str) -> list[tuple[str, str]]:
    """Aplica regex_format a un ID manteniendo consistencia PK↔FK.

    Regla: una FK no puede tener formato distinto al PK padre. Definir el
    formato en el padre lo propaga a todas las hijas; definirlo en la hija
    lo propaga al padre. Devuelve lista de (tabla, columna) afectadas.
    """
    affected = [(table, column)]
    metadata.update_column(column_name=column, sdtype="id",
                           regex_format=regex_format, table_name=table)
    parent = fk_parent(metadata, table, column)
    if parent:  # FK -> propaga al PK padre
        metadata.update_column(column_name=parent[1], sdtype="id",
                               regex_format=regex_format, table_name=parent[0])
        affected.append(parent)
    for child_table, child_fk in pk_children(metadata, table, column):
        metadata.update_column(column_name=child_fk, sdtype="id",
                               regex_format=regex_format, table_name=child_table)
        affected.append((child_table, child_fk))
    return affected


def add_relationship(metadata: Metadata, parent: str, child: str,
                     parent_pk: str, child_fk: str) -> None:
    metadata.add_relationship(
        parent_table_name=parent,
        child_table_name=child,
        parent_primary_key=parent_pk,
        child_foreign_key=child_fk,
    )


def remove_relationship(metadata: Metadata, parent: str, child: str) -> None:
    metadata.remove_relationship(parent_table_name=parent, child_table_name=child)


# ======================================================================
# schema_builder
# ======================================================================
# ---------------------------------------------------------------- sdtypes comunes
NUMERIC_TYPES = ["integer", "decimal", "money"]
DATETIME_TYPES = ["datetime", "date"]
CATEGORICAL_TYPES = ["categorical", "boolean"]
ID_TYPES = ["uuid", "auto_increment"]
PII_TYPES = ["first_name", "last_name", "full_name", "email", "phone_number",
             "address", "city", "country", "postcode", "ssn", "company_name",
             "job_title", "website", "username"]

COMMON_TYPES = {
    # id
    "uuid": {"sdtype": "id", "regex_format": (
        "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")},
    "auto_increment": {"sdtype": "id", "regex_format": "[0-9]{1,9}"},
    # numéricos
    "integer": {"sdtype": "numerical", "decimal_places": 0},
    "decimal": {"sdtype": "numerical", "decimal_places": 2},
    "money": {"sdtype": "numerical", "decimal_places": 2,
              "range_min": 0.0, "range_max": 10000.0},
    # fecha/hora
    "date": {"sdtype": "datetime", "datetime_format": "%Y-%m-%d"},
    "datetime": {"sdtype": "datetime", "datetime_format": "%Y-%m-%d %H:%M:%S"},
    # categóricos
    "categorical": {"sdtype": "categorical"},
    "boolean": {"sdtype": "boolean"},
    # texto libre
    "text": {"sdtype": "categorical"},
    # PII (Faker)
    "first_name": {"sdtype": "first_name", "pii": True},
    "last_name": {"sdtype": "last_name", "pii": True},
    "full_name": {"sdtype": "categorical"},  # Faker nombres; SDV no tiene sdtype 'pii'
    "email": {"sdtype": "email", "pii": True},
    "phone_number": {"sdtype": "phone_number", "pii": True},
    "address": {"sdtype": "address", "pii": True},
    "city": {"sdtype": "city", "pii": True},
    "country": {"sdtype": "country_code", "pii": True},
    "postcode": {"sdtype": "postcode", "pii": True},
    "ssn": {"sdtype": "ssn", "pii": True},
    "company_name": {"sdtype": "categorical"},  # Faker compañías
    "job_title": {"sdtype": "categorical"},     # Faker cargos
    "website": {"sdtype": "url", "pii": True},
    "username": {"sdtype": "username", "pii": True},
}

TEXT_WORDS = ["alpha", "beta", "gamma", "delta", "omega", "sigma", "nova",
              "core", "prime", "apex", "vertex", "pulse", "orbit", "quantum"]


def _seed_id(kind: str, n: int) -> list:
    if kind == "uuid":
        import uuid

        return [str(uuid.uuid4()) for _ in range(n)]
    return [str(i + 1) for i in range(n)]


def _seed_text(n: int, rng: np.random.Generator) -> list:
    return [f"{rng.choice(TEXT_WORDS)}_{i}" for i in range(n)]


def _seed_faker(column_type: str, n: int, locales: list[str], seed: int) -> list:
    """Valores semilla con Faker para sdtypes PII (Faker usa su propio locale)."""
    from faker import Faker

    rng = np.random.default_rng(seed)
    locs = locales or ["en_US"]
    fk = Faker(locs)
    Faker.seed(seed)
    gen = {
        "first_name": fk.first_name, "last_name": fk.last_name,
        "email": fk.email, "phone_number": fk.phone_number,
        "address": lambda: fk.address().replace("\n", ", "),
        "city": fk.city, "country_code": lambda: fk.country_code(),
        "postcode": fk.postcode, "ssn": fk.ssn,
        "url": fk.url, "username": fk.user_name,
        "pii": lambda: fk.name() if rng.random() < 0.5 else fk.company(),
    }.get(column_type)
    if gen is None:  # full_name/company_name/job_title usan 'pii'
        gen = lambda: fk.name()  # noqa: E731
    return [gen() for _ in range(n)]


def build_seed_table(columns: list[dict], n_rows: int,
                     locales: list[str] | None = None,
                     seed: int = 42) -> pd.DataFrame:
    """Construye DataFrame semilla a partir de la configuración declarativa.

    columns: [{"name": str, "type": str, "min": Any, "max": Any,
               "values": list, "nullable": bool}]
    """
    rng = np.random.default_rng(seed)
    locales = locales or ["en_US"]
    data: dict[str, list] = {}
    for idx, col in enumerate(columns):
        name, ctype = col["name"], col["type"]
        params = COMMON_TYPES.get(ctype, COMMON_TYPES["categorical"])
        if ctype in ("uuid", "auto_increment"):
            vals = _seed_id(ctype, n_rows)
        elif ctype in NUMERIC_TYPES:
            lo = col.get("min", params.get("range_min", 0))
            hi = col.get("max", params.get("range_max", 100))
            lo, hi = float(lo), float(hi)
            if ctype in ("integer",):
                vals = rng.integers(int(lo), int(hi) + 1, n_rows).tolist()
            else:
                vals = np.round(rng.uniform(lo, hi, n_rows), 2).tolist()
        elif ctype in DATETIME_TYPES:
            days = int(col.get("max", 3650)) - int(col.get("min", 0))
            start = date(2000, 1, 1)
            vals = [start + timedelta(days=int(d))
                    for d in rng.integers(0, max(days, 1), n_rows)]
            if ctype == "datetime":
                vals = [f"{v} 12:00:00" for v in vals]
            vals = [str(v) for v in vals]  # ISO -> SDV verifica el formato
        elif ctype == "boolean":
            vals = rng.choice([True, False], n_rows).tolist()
        elif ctype == "categorical":
            options = col.get("values") or ["cat_a", "cat_b", "cat_c"]
            vals = rng.choice(options, n_rows).tolist()
        elif ctype == "text":
            vals = _seed_text(n_rows, rng)
        else:  # PII
            vals = _seed_faker(ctype, n_rows, locales, seed + idx)
        if col.get("nullable") and n_rows > 3:
            vals = [None if rng.random() < 0.1 else v for v in vals]
        data[name] = vals
    return pd.DataFrame(data)


def metadata_from_columns(columns: list[dict], table: str = "tabla",
                          locales: list[str] | None = None) -> dict:
    """Diccionario de columnas listo para Metadata (formato SDV)."""
    out: dict = {}
    for col in columns:
        params = COMMON_TYPES.get(col["type"], COMMON_TYPES["categorical"]).copy()
        entry: dict = {"sdtype": params.pop("sdtype")}
        if params:
            entry.update({k: v for k, v in params.items()
                          if v is not None and not (isinstance(v, float) and np.isnan(v))})
        # range_min/max solo son válidos en numéricas (las id/FK solo admiten
        # range_is_nullable); range_values solo en categóricas.
        if entry["sdtype"] == "numerical":
            if col.get("min") is not None:
                entry["range_min"] = col["min"]
            if col.get("max") is not None:
                entry["range_max"] = col["max"]
        if col.get("values") and entry["sdtype"] == "categorical":
            entry["range_values"] = col["values"]
        if col.get("nullable"):
            entry["range_is_nullable"] = True
        out[col["name"]] = entry
    return out


# ---------------------------------------------------------------- multi-tabla
def build_seed_dataset(tables_cfg: list[dict], *,
                       locales: list[str] | None = None,
                       seed: int = 42,
                       rows_default: int = 100) -> dict[str, pd.DataFrame]:
    """Seed de varias tablas configuradas. Si una tabla hija declara `fk`
    (p. ej. {"name": "customer_id", "ref": "customers.id"}), sus valores se
    muestrean de la PK del padre para mantener la integridad referencial.
    """
    data: dict[str, pd.DataFrame] = {}
    for idx, tcfg in enumerate(tables_cfg):
        name = tcfg["name"]
        cols = tcfg["columns"]
        n = int(tcfg.get("rows") or rows_default)
        df = build_seed_table(cols, n, locales=locales, seed=seed + idx)
        for col in cols:
            ref = col.get("ref")
            if ref and "." in ref:
                parent_table, parent_pk = ref.split(".", 1)
                if parent_table in data and parent_pk in data[parent_table]:
                    choices = data[parent_table][parent_pk].dropna().tolist()
                    if choices:
                        rng = np.random.default_rng(seed + idx)
                        df[col["name"]] = rng.choice(choices, len(df)).tolist()
        data[name] = df
    return data


def metadata_from_dataset(tables_cfg: list[dict],
                          locales: list[str] | None = None):
    """Metadata SDV a partir de la configuración: PK = 1ª columna id,
    FK/relaciones = columnas con `ref` = 'tabla_padre.pk'."""
    from sdv.metadata import Metadata

    tables: dict = {}
    for tcfg in tables_cfg:
        cols = metadata_builder_columns = metadata_from_columns(
            tcfg["columns"], tcfg["name"], locales)
        tables[tcfg["name"]] = {"columns": cols}
    md = Metadata.load_from_dict({"tables": tables, "relationships": []})
    for tcfg in tables_cfg:
        id_cols = [c["name"] for c in tcfg["columns"]
                   if COMMON_TYPES.get(c["type"], {}).get("sdtype") == "id"]
        if id_cols:
            md.set_primary_key(column_name=id_cols[0], table_name=tcfg["name"])
        for col in tcfg["columns"]:
            if col.get("ref") and "." in col["ref"]:
                parent, parent_pk = col["ref"].split(".", 1)
                if parent in tables:
                    md.add_relationship(
                        parent_table_name=parent, child_table_name=tcfg["name"],
                        parent_primary_key=parent_pk, child_foreign_key=col["name"])
    return md


def default_schema(name: str = "clientes", rows: int = 100) -> dict:
    """Configuración inicial: tabla única con los tipos más comunes."""
    return {
        "name": name,
        "rows": rows,
        "columns": [
            {"name": "id", "type": "auto_increment"},
            {"name": "full_name", "type": "full_name"},
            {"name": "email", "type": "email"},
            {"name": "age", "type": "integer", "min": 18, "max": 90},
            {"name": "city", "type": "city"},
            {"name": "active", "type": "boolean"},
        ],
    }


def demo_schema() -> list[dict]:
    """Configuración relacional: clientes → pedidos (HMA de SDV Community admite profundidad ≤ 2)."""
    return [
        {
            "name": "clientes", "rows": 50,
            "columns": [
                {"name": "customer_id", "type": "auto_increment"},
                {"name": "full_name", "type": "full_name"},
                {"name": "email", "type": "email"},
                {"name": "city", "type": "city"},
                {"name": "created_at", "type": "date"},
            ],
        },
        {
            "name": "pedidos", "rows": 200,
            "columns": [
                {"name": "order_id", "type": "auto_increment"},
                {"name": "customer_id", "type": "auto_increment",
                 "ref": "clientes.customer_id"},
                {"name": "total", "type": "money"},
                {"name": "status", "type": "categorical",
                 "values": ["pendiente", "pagado", "enviado", "cancelado"]},
                {"name": "order_date", "type": "date"},
            ],
        },
    ]


# ======================================================================
# synthesizer
# ======================================================================
SINGLE_TABLE_SYNTHESIZERS = ["GaussianCopulaSynthesizer", "CTGANSynthesizer",
                             "TVAESynthesizer", "CopulaGANSynthesizer"]
MULTI_TABLE_SYNTHESIZERS = ["HMASynthesizer"]


def is_multi_table(data: dict[str, pd.DataFrame]) -> bool:
    return len(data) > 1


def create_synthesizer(metadata: Metadata, data: dict[str, pd.DataFrame],
                       name: str, *, epochs: int = 50,
                       enforce_min_max_values: bool = True,
                       locales: list[str] | None = None, verbose: bool = False):
    """Instancia el sintetizador SDV elegido según nº de tablas."""
    locales = locales or ["en_US"]
    if is_multi_table(data):
        from sdv.multi_table import HMASynthesizer

        if name != "HMASynthesizer":
            raise ValueError("Multi-tabla solo admite HMASynthesizer (SDV Community).")
        return HMASynthesizer(metadata, locales=locales, verbose=verbose)

    from sdv import single_table as st

    cls = getattr(st, name)
    kwargs: dict = {
        "enforce_min_max_values": enforce_min_max_values,
        "locales": locales,
    }
    if name in ("CTGANSynthesizer", "TVAESynthesizer", "CopulaGANSynthesizer"):
        kwargs["epochs"] = epochs
        kwargs["verbose"] = verbose
    return cls(metadata, **kwargs)


def fit_synthesizer(synthesizer, data: dict[str, pd.DataFrame]):
    synthesizer.fit(data)


def _main_table(data: dict[str, pd.DataFrame], metadata=None) -> str:
    """Tabla raíz (padre) para el muestreo multi-tabla de SDV."""
    if metadata is not None:
        parents = {r.get("parent_table_name")
                   for r in metadata.to_dict().get("relationships", [])}
        for t in data:
            if t in parents:
                return t
    return next(iter(data))


def sample_synthesizer(synthesizer, data: dict[str, pd.DataFrame], *,
                       num_rows: int = 1000,
                       scale: float | None = None):
    """Genera datos sintéticos por cantidad de registros.

    - Single-table: sample(num_rows=n) — filas exactas.
    - Multi-table : sample_scale(scale) o sample(num_rows=n,
      main_table_name=<tabla raíz>) — n filas exactas en la tabla raíz;
      las tablas hijas crecen proporcionalmente (límite de SDV 2.x).
    """
    if is_multi_table(data):
        if scale is not None:
            return synthesizer.sample_scale(scale=scale)
        return synthesizer.sample(
            num_rows=num_rows,
            main_table_name=_main_table(data, synthesizer.get_metadata()))
    return synthesizer.sample(num_rows=num_rows)


def ensure_dict_result(result, data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Normaliza el resultado a {tabla: DataFrame} en ambos modos."""
    if isinstance(result, dict):
        return result
    return {next(iter(data)): result}


# ======================================================================
# postprocess
# ======================================================================
def child_counts(parent: pd.DataFrame, child: pd.DataFrame,
                 parent_pk: str, child_fk: str) -> pd.Series:
    """Nº de hijos por padre (padres sin hijos = 0)."""
    counts = child[child_fk].value_counts() if len(child) else pd.Series(dtype=int)
    return pd.Series({k: int(counts.get(k, 0)) for k in parent[parent_pk]})


def _new_pk_values(existing: pd.Series, n: int) -> list:
    """Genera n PK nuevas sin colisionar (incrementa el sufijo numérico)."""
    existing = [str(v) for v in existing]
    nums = [int(m.group(1)) for v in existing
            if (m := re.search(r"(\d+)\s*$", str(v)))]
    start = (max(nums) + 1) if nums else 1
    out = []
    for i in range(n):
        if nums:  # conserva prefijo del último valor con número
            base = re.sub(r"\d+\s*$", "", str(existing[-1]))
            out.append(f"{base}{start + i}")
        else:
            out.append(f"nuevo_{start + i}")
    return out


def enforce_cardinality(tables: dict[str, pd.DataFrame], *,
                        parent: str, child: str,
                        parent_pk: str, child_fk: str,
                        min_children: int = 0, max_children: int | None = None,
                        child_pk: str | None = None,
                        seed: int = 42) -> tuple[dict, dict]:
    """Ajusta nº de hijos por padre al rango [min, max].

    - Faltan hijos: duplica filas hijas existentes del mismo padre (o de
      cualquier padre si no tiene ninguna), con PK nueva si hay PK.
    - Sobran hijos: elimina aleatoriamente las filas excedentes.
    Devuelve (tablas, reporte {padre: antes -> después}).
    """
    rng = np.random.default_rng(seed)
    out = {k: v.copy() for k, v in tables.items()}
    parents, children = out[parent], out[child]
    if parents.empty or children.empty:
        return out, {}
    counts = child_counts(parents, children, parent_pk, child_fk)
    report: dict = {}
    keep_idx: list = []
    extra_frames: list[pd.DataFrame] = []
    grouped = {k: g for k, g in children.groupby(child_fk)}
    for pk_val, n in counts.items():
        target = n
        if n < min_children:
            target = min_children
        elif max_children is not None and n > max_children:
            target = max_children
        if target == n:
            keep_idx.extend(grouped.get(pk_val, pd.DataFrame()).index.tolist())
            continue
        report[str(pk_val)] = {"antes": int(n), "despues": int(target)}
        rows = grouped.get(pk_val)
        if target < n:  # recorta
            keep_idx.extend(rng.choice(rows.index, size=target, replace=False).tolist())
        else:  # completa duplicando
            if rows is None or rows.empty:
                rows = children.sample(n=min(5, len(children)), random_state=seed)
            keep_idx.extend(rows.index.tolist())
            need = target - n
            dup = rows.sample(n=need, replace=True, random_state=seed).copy()
            dup[child_fk] = pk_val
            if child_pk and child_pk in dup.columns:
                dup[child_pk] = _new_pk_values(children[child_pk], need)
            extra_frames.append(dup)
    new_children = pd.concat([children.loc[keep_idx], *extra_frames],
                             ignore_index=True) if (keep_idx or extra_frames) else children
    out[child] = new_children.sample(frac=1, random_state=seed).reset_index(drop=True)
    return out, report


def apply_aggregation(tables: dict[str, pd.DataFrame], *,
                      parent: str, child: str,
                      parent_pk: str, child_fk: str,
                      header_column: str, detail_column: str | None,
                      operation: str = "sum") -> tuple[dict, dict]:
    """Sobrescribe header_column del padre con agg(detalle) por FK.

    operation: sum | mean | count (count ignora detail_column).
    Padres sin hijos reciben 0 (sum/count) o NaN (mean).
    """
    out = {k: v.copy() for k, v in tables.items()}
    parents, children = out[parent], out[child]
    if operation == "count":
        agg = children.groupby(child_fk).size()
    else:
        s = pd.to_numeric(children[detail_column], errors="coerce")
        agg = s.groupby(children[child_fk]).agg(operation)
    mapped = parents[parent_pk].map(agg)
    fill = 0 if operation in ("sum", "count") else np.nan
    out[parent][header_column] = mapped.fillna(fill).astype(
        parents[header_column].dtype, errors="ignore")
    return out, {header_column: f"{operation}({detail_column or '*'}) -> {parent}"}


# ======================================================================
# evaluation
# ======================================================================
def compare_tables(real: pd.DataFrame, synthetic: pd.DataFrame) -> dict:
    out: dict = {
        "filas_real": len(real),
        "filas_sintetico": len(synthetic),
        "columnas": len(real.columns),
        "nulos_real_%": round(float(real.isna().mean().mean() * 100), 2),
        "nulos_sintetico_%": round(float(synthetic.isna().mean().mean() * 100), 2),
    }
    num_real = real.select_dtypes(include=[np.number])
    num_syn = synthetic.select_dtypes(include=[np.number])
    common = [c for c in num_real.columns if c in num_syn.columns]
    if common:
        means = pd.DataFrame({"real": num_real[common].mean(),
                              "sintetico": num_syn[common].mean()})
        out["medias_numericas"] = means
        # Correlación entre medias reales y sintéticas (cercana a 1 = buena señal)
        if len(common) > 1:
            out["corr_medias_numericas"] = round(
                float(means["real"].corr(means["sintetico"])), 4)
    cat_real = real.select_dtypes(include=["object", "category", "bool"])
    cat_syn = synthetic.select_dtypes(include=["object", "category", "bool"])
    common_cat = [c for c in cat_real.columns if c in cat_syn.columns]
    if common_cat:
        dist = {}
        for col in common_cat[:5]:
            r = real[col].astype(str).value_counts(normalize=True).head(5)
            s = synthetic[col].astype(str).value_counts(normalize=True).head(5)
            dist[col] = pd.DataFrame({"real_%": r, "sintetico_%": s}).fillna(0) * 100
        out["distribuciones_categoricas_top5"] = dist
    return out


# ======================================================================
# exporter
# ======================================================================
def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def tables_to_zip_bytes(tables: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, df in tables.items():
            zf.writestr(f"{name}.csv", df_to_csv_bytes(df))
    return buf.getvalue()
