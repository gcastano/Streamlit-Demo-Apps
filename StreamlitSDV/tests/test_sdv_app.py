"""Tests de humo: carga, metadata SDV y generación single/multi-tabla."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sdv_core as core  # noqa: E402


def test_clean_table_name():
    used = set()
    assert core._clean_table_name("mi archivo", used) == "mi_archivo"
    assert core._clean_table_name("mi archivo!", used) == "mi_archivo_2"


def test_demo_tables_relacionadas():
    data = core.demo_tables()
    assert set(data) == {"hotels", "guests"}
    assert data["guests"]["hotel_id"].isin(data["hotels"]["hotel_id"]).all()


def test_metadata_detect_y_validacion():
    data = core.demo_tables()
    md = core.detect_metadata(data)
    errors = core.validate_metadata(md, data)
    assert errors == [], errors
    rels = md.to_dict().get("relationships", [])
    assert any(r["parent_table_name"] == "hotels" for r in rels), rels


def test_single_table_por_numero_de_registros():
    data = {"t": core.demo_tables()["guests"].head(200)}
    md = core.detect_metadata(data, infer_keys=None)
    synth = core.create_synthesizer(md, data, "GaussianCopulaSynthesizer")
    core.fit_synthesizer(synth, data)
    out = core.ensure_dict_result(
        core.sample_synthesizer(synth, data, num_rows=123), data)
    assert len(out["t"]) == 123


def test_multi_table_por_registros_exactos():
    data = core.demo_tables()
    md = core.detect_metadata(data)
    synth = core.create_synthesizer(md, data, "HMASynthesizer")
    core.fit_synthesizer(synth, data)
    # SDV 2.x: filas exactas en la tabla raíz; hijas proporcionales
    out = core.sample_synthesizer(synth, data, num_rows=10)
    assert len(out["hotels"]) == 10 and len(out["guests"]) > 0


def test_metadata_avanzada_id_rango_pii():
    import re

    data = {"t": core.demo_tables()["guests"]
            .query("18 <= age <= 65").head(200)}
    md = core.detect_metadata(data, infer_keys="primary_only")
    core.apply_column_metadata(
        md, "t", "guest_id", "id", regex_format="C-[0-9]{4}")
    core.apply_column_metadata(
        md, "t", "age", "numerical", range_min=18, range_max=65)
    core.apply_column_metadata(
        md, "t", "country", "first_name", pii=True)
    assert core.validate_metadata(md, data) == []
    synth = core.create_synthesizer(md, data, "GaussianCopulaSynthesizer")
    core.fit_synthesizer(synth, data)
    out = core.ensure_dict_result(
        core.sample_synthesizer(synth, data, num_rows=50), data)["t"]
    assert out["guest_id"].astype(str).str.fullmatch(r"C-[0-9]{4}").all()
    assert out["age"].between(18, 65).all()


def test_formato_id_se_propaga_padre_a_hija():
    data = core.demo_tables()
    md = core.detect_metadata(data)
    affected = core.apply_id_format(md, "hotels", "hotel_id", "H-[0-9]{4}")
    assert ("guests", "hotel_id") in affected
    cols = md.to_dict()["tables"]
    assert cols["hotels"]["columns"]["hotel_id"]["regex_format"] == "H-[0-9]{4}"
    assert cols["guests"]["columns"]["hotel_id"]["regex_format"] == "H-[0-9]{4}"
    assert core.parent_regex(md, "guests", "hotel_id") == "H-[0-9]{4}"
    # Cambiar desde la hija propaga al padre (nunca formatos distintos)
    core.apply_id_format(md, "guests", "hotel_id", "HH-[0-9]{3}")
    cols = md.to_dict()["tables"]
    assert cols["hotels"]["columns"]["hotel_id"]["regex_format"] == "HH-[0-9]{3}"


def test_postproceso_cardinalidad_y_suma():

    tables = {
        "facturas": pd.DataFrame({"factura_id": ["F1", "F2"], "total": [0.0, 0.0]}),
        "lineas": pd.DataFrame({
            "linea_id": ["L1", "L2", "L3"],
            "factura_id": ["F1", "F1", "F2"],
            "importe": [10.0, 20.0, 5.0],
        }),
    }
    out, report = core.enforce_cardinality(
        tables, parent="facturas", child="lineas",
        parent_pk="factura_id", child_fk="factura_id",
        min_children=2, max_children=2, child_pk="linea_id")
    counts = out["lineas"].groupby("factura_id").size()
    assert (counts == 2).all()
    assert out["lineas"]["linea_id"].is_unique  # PKs nuevas sin colisión
    out, _ = core.apply_aggregation(
        out, parent="facturas", child="lineas",
        parent_pk="factura_id", child_fk="factura_id",
        header_column="total", detail_column="importe", operation="sum")
    # F2 se completó duplicando su única línea (5+5) hasta el mínimo=2
    assert out["facturas"].set_index("factura_id")["total"].to_dict() == {
        "F1": 30.0, "F2": 10.0}


def test_schema_builder_tipos_comunes():

    cols = [
        {"name": "id", "type": "auto_increment"},
        {"name": "full_name", "type": "full_name"},
        {"name": "email", "type": "email"},
        {"name": "age", "type": "integer", "min": 18, "max": 90},
        {"name": "salary", "type": "money"},
        {"name": "city", "type": "city"},
        {"name": "active", "type": "boolean"},
        {"name": "signup", "type": "date"},
    ]
    df = core.build_seed_table(cols, 50)
    assert len(df) == 50
    assert df["age"].between(18, 90).all()
    assert df["email"].str.contains("@").all()
    assert df["full_name"].str.contains(" ").all()
    assert set(df["active"].unique()) <= {True, False}
    assert df["signup"].notna().all()


def test_schema_multi_tabla_con_relaciones():

    tables = core.demo_schema()
    data = core.build_seed_dataset(tables, seed=1)
    assert set(data) == {"clientes", "pedidos"}
    assert data["pedidos"]["customer_id"].isin(data["clientes"]["customer_id"]).all()
    md = core.metadata_from_dataset(tables)
    assert core.validate_metadata(md, data) == []
    rels = md.to_dict()["relationships"]
    assert len(rels) == 1


def test_export_zip():
    tables = core.demo_tables()
    assert core.tables_to_zip_bytes(tables)[:2] == b"PK"
